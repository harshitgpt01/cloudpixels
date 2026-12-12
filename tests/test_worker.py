import json
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from threading import Barrier, Event, Lock
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from botocore.exceptions import ClientError
from PIL import Image

from worker.events import parse, records
from worker.jobs import DAY, LEASE, Jobs, LostClaim, claim, reconcile
from worker.poller import Worker
from worker.protection import TaskProtection


class Conflict(Exception):
    pass


class Table:
    """In-memory conditional writes using DynamoDB wire values."""
    exceptions = SimpleNamespace(ConditionalCheckFailedException=Conflict)

    def __init__(self):
        self.items = {}

    def get_item(self, *, TableName, Key, ConsistentRead):
        assert ConsistentRead
        row = self.items.get(Key["job_id"]["S"])
        return {"Item": row} if row else {}

    def update_item(self, *, Key, ExpressionAttributeValues, ConditionExpression, **kwargs):
        values = ExpressionAttributeValues
        key = Key["job_id"]["S"]
        old = self.items.get(key)
        if old is None:
            if ConditionExpression != "attribute_not_exists(job_id)":
                raise Conflict
        elif old["revision"] != values.get(":old"):
            raise Conflict
        self.items[key] = dict(revision=values[":next"], job=values[":job"], expires_at=values[":ttl"])


def event(key="a%2Bb+c%2Ftest.png"):
    return {
        "eventSource": "aws:s3", "eventName": "ObjectCreated:Put",
        "eventTime": "2026-12-12T10:00:00.000Z", "awsRegion": "ap-south-1",
        "s3": {"bucket": {"name": "inputs"}, "object": {"key": key, "eTag": "a" * 32}},
    }


@pytest.fixture
def env():
    upload = parse(event(), "inputs")
    sqs, s3 = Mock(), Mock()
    jobs = Jobs(Table(), "jobs")
    clock = Mock(return_value=upload.created + 1)
    worker = Worker(sqs, s3, jobs, "queue", "inputs", "outputs", clock)
    buf = BytesIO()
    with Image.new("RGB", (640, 320), "red") as image:
        image.save(buf, "PNG")
    data = buf.getvalue()
    s3.get_object.side_effect = lambda **kw: dict(Body=BytesIO(data), ContentLength=len(data))
    message = {"Body": json.dumps({"Records": [event()]}), "ReceiptHandle": "handle"}
    sqs.receive_message.return_value = {"Messages": [message]}
    return SimpleNamespace(worker=worker, jobs=jobs, clock=clock, message=message, s3=s3,
                           sqs=sqs, upload=upload, key=upload.job_id)


def test_success_and_duplicate(env):
    env.worker.poll()
    job = env.jobs.read(env.key)
    assert job["status"] == "succeeded" and job["attempts"] == 1
    assert job["expires_at"] == env.upload.created + 30 * DAY
    assert job["input_until"] == env.upload.created + DAY
    assert job["output_until"] == env.upload.created + 7 * DAY
    env.s3.get_object.assert_called_once_with(Bucket="inputs", Key="a+b c/test.png",
                                             IfMatch='"' + "a" * 32 + '"')
    request = env.s3.put_object.call_args.kwargs
    assert request["IfNoneMatch"] == "*" and request["Bucket"] == "outputs"
    assert request["Key"] == job["outputs"]["thumbnail"]["key"]
    with Image.open(BytesIO(request["Body"])) as image:
        assert image.size == (300, 150)
    env.worker.poll()
    assert env.sqs.delete_message.call_count == 2
    assert env.s3.put_object.call_count == 1


def test_registered_custom(env):
    env.jobs.save(env.key, None, dict(bucket="inputs", key=env.upload.key, attempts=0,
                  status="awaiting_upload", expires_at=env.clock() + 30 * DAY,
                  upload_deadline=env.clock() + 60, custom=[100, 100]))
    env.worker.poll()
    outputs = env.jobs.read(env.key)["outputs"]
    assert outputs["custom"]["width"] == 100 and outputs["custom"]["height"] == 50
    assert len(outputs) == 2


def test_live_lease_and_stale_writer(env):
    first = claim(env.jobs, env.upload, env.clock())
    env.worker.poll()
    env.s3.get_object.assert_not_called()
    env.sqs.delete_message.assert_not_called()
    env.clock.return_value += LEASE
    env.worker.poll()
    with pytest.raises(LostClaim):
        env.jobs.save(env.key, first, first | {"status": "failed"})
    assert env.jobs.read(env.key)["status"] == "succeeded"


def test_concurrent_initial_claims(env, monkeypatch):
    barrier, lock = Barrier(2), Lock()
    read, save = env.jobs.read, env.jobs.save

    def snapshot(key):
        value = read(key)
        barrier.wait(timeout=3)
        return value

    def atomic_save(*args):
        with lock:
            return save(*args)

    def contender():
        try:
            return claim(env.jobs, env.upload, env.clock())["revision"]
        except LostClaim:
            return None

    monkeypatch.setattr(env.jobs, "read", snapshot)
    monkeypatch.setattr(env.jobs, "save", atomic_save)
    with ThreadPoolExecutor(max_workers=2) as pool:
        claims = [pool.submit(contender) for _ in range(2)]
    assert {result.result() for result in claims} == {None, read(env.key)["revision"]}
    assert read(env.key)["attempts"] == 1


def test_crash_after_write(env, monkeypatch):
    save = env.jobs.save

    def interrupt(key, old, new):
        if new["status"] == "succeeded":
            raise TimeoutError
        return save(key, old, new)

    monkeypatch.setattr(env.jobs, "save", interrupt)
    env.worker.poll()
    env.sqs.delete_message.assert_not_called()
    key = env.s3.put_object.call_args.kwargs["Key"]
    env.clock.return_value += LEASE
    monkeypatch.setattr(env.jobs, "save", save)
    env.s3.put_object.side_effect = ClientError({"Error": {"Code": "PreconditionFailed"}}, "PutObject")
    env.worker.poll()
    assert env.s3.put_object.call_args.kwargs["Key"] == key
    assert env.jobs.read(env.key)["attempts"] == 2
    env.sqs.delete_message.assert_called_once()


def test_three_attempts(env):
    env.s3.get_object.side_effect = TimeoutError
    for _ in range(5):
        env.worker.poll()
    assert env.s3.get_object.call_count == 3
    assert env.jobs.read(env.key)["status"] == "failed"
    env.sqs.delete_message.assert_not_called()


def test_crash_on_final_attempt(env):
    for _ in range(3):
        claim(env.jobs, env.upload, env.clock())
        assert reconcile(env.jobs, env.key, env.clock(), dead=env.upload) is None
        env.clock.return_value += LEASE
    assert reconcile(env.jobs, env.key, env.clock())["status"] == "failed"
    env.worker.poll()
    env.s3.get_object.assert_not_called()


def test_confirmed_abandoned_upload(env):
    env.jobs.save(env.key, None, dict(status="awaiting_upload", attempts=0,
                  upload_deadline=env.clock(), expires_at=env.clock() + 30 * DAY))
    assert reconcile(env.jobs, env.key, env.clock() - 1, missing=True) is None
    assert reconcile(env.jobs, env.key, env.clock()) is None
    assert reconcile(env.jobs, env.key, env.clock(), missing=True)["status"] == "expired"


@pytest.mark.parametrize("size", [4, 10_000_001])
def test_invalid_input(env, size):
    stream = BytesIO(b"junk")
    env.s3.get_object.side_effect = None
    env.s3.get_object.return_value = dict(Body=stream, ContentLength=size)
    env.worker.poll()
    assert stream.closed
    assert env.jobs.read(env.key)["error"] == "invalid_image"
    env.s3.put_object.assert_not_called()
    env.sqs.delete_message.assert_not_called()


def test_mixed_records(env):
    env.message["Body"] = json.dumps({"Records": [event("bad%zz"), event(), event("other")]})
    env.worker.poll()
    assert env.s3.put_object.call_count == 2
    env.sqs.delete_message.assert_not_called()


def test_test_event(env):
    env.message["Body"] = json.dumps({"Event": "s3:TestEvent", "Bucket": "inputs"})
    env.worker.poll()
    env.sqs.delete_message.assert_called_once()
    env.s3.get_object.assert_not_called()


@pytest.mark.parametrize("body", ["[]", "{}", "bad", '{"Records":[]}', '{"Event":"s3:TestEvent"}'])
def test_bad_envelope(body):
    with pytest.raises((KeyError, ValueError)):
        records(body, "inputs")


def test_expired_or_changed(env):
    env.clock.return_value += DAY
    env.worker.poll()
    env.s3.get_object.assert_not_called()
    env.clock.return_value -= DAY
    env.worker.poll()
    changed = event()
    changed["s3"]["object"]["eTag"] = "b" * 32
    env.message["Body"] = json.dumps({"Records": [changed]})
    env.worker.poll()
    assert env.sqs.delete_message.call_count == 1
    assert env.s3.get_object.call_count == 1


def test_shutdown_before_claim(env):
    env.worker.stop.set()
    env.worker.poll()
    env.s3.get_object.assert_not_called()
    env.sqs.delete_message.assert_not_called()


@pytest.mark.parametrize("fail", [False, True])
def test_heartbeat(env, monkeypatch, fail):
    monkeypatch.setattr("worker.poller.HEARTBEAT", 0.01)
    seen = Event()
    get = env.s3.get_object.side_effect

    def wait_for_renewal(**kwargs):
        assert seen.wait(3)
        return get(**kwargs)

    def visibility(**kwargs):
        assert kwargs == dict(QueueUrl="queue", ReceiptHandle="handle", VisibilityTimeout=120)
        seen.set()
        if fail:
            raise TimeoutError

    env.s3.get_object.side_effect = wait_for_renewal
    env.sqs.change_message_visibility.side_effect = visibility
    env.worker.poll()
    assert seen.is_set()
    if fail:
        assert env.jobs.read(env.key)["status"] == "processing"
        env.sqs.delete_message.assert_not_called()
    else:
        env.sqs.delete_message.assert_called_once()


def test_expiry_during_read(env):
    original = env.s3.get_object.side_effect

    def slow_read(**kwargs):
        env.clock.return_value += DAY
        return original(**kwargs)

    env.s3.get_object.side_effect = slow_read
    env.worker.poll()
    env.worker.poll()
    assert env.jobs.read(env.key)["status"] == "expired"
    env.s3.put_object.assert_not_called()
    env.sqs.delete_message.assert_not_called()


def test_delete_failure_and_replay(env):
    env.sqs.delete_message.side_effect = [TimeoutError, None]
    with pytest.raises(TimeoutError):
        env.worker.poll()
    env.worker.poll()
    assert env.s3.put_object.call_count == 1
    assert env.jobs.read(env.key)["attempts"] == 1


def test_dlq_with_fewer_than_three_claims(env):
    env.s3.get_object.side_effect = TimeoutError
    env.worker.poll()
    assert reconcile(env.jobs, env.key, env.clock(), dead=env.upload)["status"] == "failed"
    env.worker.poll()
    assert env.s3.get_object.call_count == 1


def test_untrusted_source(env, caplog):
    bad = event("sensitive-name")
    bad["s3"]["bucket"]["name"] = "foreign"
    env.message["Body"] = json.dumps({"Records": [bad]})
    env.worker.poll()
    assert "sensitive-name" not in caplog.text
    env.s3.get_object.assert_not_called()
    env.sqs.delete_message.assert_not_called()


def test_late_upload(env):
    env.jobs.save(env.key, None, dict(bucket="inputs", key=env.upload.key, attempts=0,
                  status="awaiting_upload", expires_at=env.clock() + 30 * DAY,
                  upload_deadline=env.upload.created))
    env.worker.poll()
    env.s3.get_object.assert_not_called()
    env.sqs.delete_message.assert_not_called()


@pytest.mark.parametrize("registered", [False, True])
def test_dead_before_first_claim(env, registered):
    if registered:
        env.jobs.save(env.key, None, dict(bucket="inputs", key=env.upload.key, attempts=0,
                      status="awaiting_upload", expires_at=env.clock() + 30 * DAY,
                      upload_deadline=env.clock() + 60, custom=[50, 50]))
    failed = reconcile(env.jobs, env.key, env.clock(), dead=env.upload)
    assert failed["status"] == "failed" and failed["attempts"] == 0
    assert failed["input_until"] == env.upload.created + DAY
    if registered:
        assert failed["custom"] == [50, 50]
    assert reconcile(env.jobs, env.key, env.clock(), dead=env.upload) is None
    env.worker.poll()
    env.s3.get_object.assert_not_called()


def test_reconcile_ignores_foreign_stale_and_completed(env):
    foreign = parse(event("different"), "inputs")
    assert reconcile(env.jobs, env.key, env.clock(), dead=foreign) is None
    first = claim(env.jobs, env.upload, env.clock())
    env.clock.return_value += LEASE
    changed = event()
    changed["s3"]["object"]["eTag"] = "b" * 32
    assert reconcile(env.jobs, env.key, env.clock(), dead=parse(changed, "inputs")) is None
    assert env.jobs.read(env.key)["revision"] == first["revision"]
    env.worker.poll()
    assert reconcile(env.jobs, env.key, env.clock(), dead=env.upload) is None
    assert env.jobs.read(env.key)["status"] == "succeeded"


@pytest.fixture
def agent(env):
    guard = TaskProtection("http://agent.invalid/", env.clock)
    guard.http = Mock()
    env.worker.protection = guard

    def respond(method, url, **kwargs):
        assert method == "PUT" and url == "http://agent.invalid/task-protection/v1/state"
        assert not kwargs["redirect"] and not kwargs["retries"]
        return SimpleNamespace(status=200, data=json.dumps({"protection": kwargs["json"]}))

    guard.http.request.side_effect = respond
    return guard


def test_protection_spans_ack(env, agent):
    def ack(**kwargs):
        assert agent.http.request.call_count == 1
        assert env.jobs.read(env.key)["status"] == "succeeded"
        raise TimeoutError

    env.sqs.delete_message.side_effect = ack
    with pytest.raises(TimeoutError):
        env.worker.poll()
    assert [call.kwargs["json"] for call in agent.http.request.call_args_list] == [
        {"ProtectionEnabled": True, "ExpiresInMinutes": 5},
        {"ProtectionEnabled": False},
    ]


@pytest.mark.parametrize("status", [200, 403, 500])
def test_protection_not_confirmed(env, agent, status):
    agent.http.request.side_effect = None
    agent.http.request.return_value = SimpleNamespace(status=status, data=b'{"failure":{}}')
    with pytest.raises(RuntimeError, match="not confirmed"):
        env.worker.poll()
    assert env.jobs.read(env.key) is None
    env.s3.get_object.assert_not_called()
    env.sqs.delete_message.assert_not_called()


def test_protection_renewal(env, agent):
    with agent.active():
        env.clock.return_value += 119
        agent.renew()
        assert agent.http.request.call_count == 1
        env.clock.return_value += 1
        agent.renew()
        assert agent.http.request.call_count == 2
    assert agent.http.request.call_count == 3


def test_idle_does_not_protect(env, agent):
    env.sqs.receive_message.return_value = {}
    env.worker.poll()
    agent.http.request.assert_not_called()


def test_missing_agent_stops_runtime():
    with pytest.raises(SystemExit, match="endpoint is required"):
        TaskProtection(None)
