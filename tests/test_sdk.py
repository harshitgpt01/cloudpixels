"""Offline request validation against the pinned botocore service models."""

import json
from io import BytesIO

import boto3
from botocore.response import StreamingBody
from botocore.stub import Stubber
from PIL import Image

from worker.jobs import Jobs
from worker.poller import Worker


def test_direct_pipeline():
    session = boto3.Session(region_name="ap-south-1", aws_access_key_id="synthetic",
                            aws_secret_access_key="synthetic")
    sqs, s3, db = (session.client(service) for service in ("sqs", "s3", "dynamodb"))
    queue = "https://example.invalid/work"
    body = json.dumps({"Records": [{
        "eventSource": "aws:s3", "eventName": "ObjectCreated:Put",
        "eventTime": "1970-01-01T00:00:01Z", "awsRegion": "ap-south-1",
        "s3": {"bucket": {"name": "inputs"}, "object": {"key": "image", "eTag": "a" * 32}},
    }]})
    with Image.new("RGB", (400, 300)) as source, BytesIO() as buf:
        source.save(buf, "JPEG")
        data = buf.getvalue()
    with Stubber(sqs) as messages, Stubber(s3) as files, Stubber(db) as jobs:
        messages.add_response("receive_message", {"Messages": [
            {"Body": body, "ReceiptHandle": "receipt"}
        ]}, dict(QueueUrl=queue, MaxNumberOfMessages=1, WaitTimeSeconds=20, VisibilityTimeout=120))
        messages.add_response("delete_message", {}, dict(QueueUrl=queue, ReceiptHandle="receipt"))
        jobs.add_response("get_item", {})
        jobs.add_response("update_item", {})
        jobs.add_response("update_item", {})
        files.add_response("get_object", dict(Body=StreamingBody(BytesIO(data), len(data)),
                                             ContentLength=len(data)))
        files.add_response("put_object", {})
        Worker(sqs, s3, Jobs(db, "jobs"), queue, "inputs", "outputs", clock=lambda: 10).poll()
        for stub in (messages, files, jobs):
            stub.assert_no_pending_responses()
