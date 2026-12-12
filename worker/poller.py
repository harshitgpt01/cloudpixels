"""One message at a time. SQS owns redrive. Never log customer payloads."""

import logging
import time
from contextlib import nullcontext
from threading import Event, Thread

from .events import parse, records
from .images import InvalidImage
from .jobs import LEASE, MAX_ATTEMPTS, LostClaim, claim
from .objects import process

VISIBILITY = 120
HEARTBEAT = 30
LOG = logging.getLogger(__name__)


class Worker:
    def __init__(self, sqs, s3, jobs, queue, source, destination, clock=time.time, *, protection=None):
        if source == destination:
            raise ValueError("Buckets must differ")
        self.sqs, self.s3, self.jobs = sqs, s3, jobs
        self.queue, self.source, self.destination = queue, source, destination
        self.clock = clock
        self.protection = protection
        self.stop = Event()

    def handle(self, upload, receipt):
        started = time.monotonic()
        job = claim(self.jobs, upload, int(self.clock()))
        if isinstance(job, bool):
            return job
        done, lost = Event(), Event()

        def guard():
            if lost.is_set() or self.clock() >= min(job["lease"], job["input_until"]):
                raise LostClaim

        def heartbeat():
            nonlocal job
            while not done.wait(HEARTBEAT):
                try:
                    guard()
                    if self.protection:
                        self.protection.renew()
                    self.sqs.change_message_visibility(**receipt, VisibilityTimeout=VISIBILITY)
                    guard()
                    renewed = job | {"lease": int(self.clock()) + LEASE}
                    job = self.jobs.save(upload.job_id, job, renewed)
                except Exception:
                    lost.set()
                    return

        thread = Thread(target=heartbeat, daemon=True)
        thread.start()
        result = {}
        try:
            result = {"outputs": process(self.s3, self.destination, upload, job, guard)}
            status = "succeeded"
        except InvalidImage:
            status = "failed"
            result = {"error": "invalid_image"}
        except Exception:
            status = "failed" if job["attempts"] >= MAX_ATTEMPTS else "queued"
        finally:
            done.set()
            thread.join()
        guard()
        now = int(self.clock())
        updated = job | result | dict(status=status, lease=0, duration_ms=int(
            (time.monotonic() - started) * 1000))
        if status != "queued":
            updated["finished"] = now
        self.jobs.save(upload.job_id, job, updated)
        LOG.info("job=%s attempt=%d status=%s", upload.job_id, job["attempts"], status)
        return status == "succeeded"

    def poll(self):
        response = self.sqs.receive_message(
            QueueUrl=self.queue, MaxNumberOfMessages=1, WaitTimeSeconds=20,
            VisibilityTimeout=VISIBILITY,
        )
        for message in response.get("Messages", []):
            receipt = dict(QueueUrl=self.queue, ReceiptHandle=message["ReceiptHandle"])
            items = records(message["Body"], self.source)
            if self.stop.is_set():
                return
            with self.protection.active() if self.protection and items else nullcontext():
                self.process_records(items, receipt)

    def process_records(self, items, receipt):
        ok = True
        for index, record in enumerate(items):
            if self.stop.is_set():
                return
            if index:
                if self.protection:
                    self.protection.renew()
                self.sqs.change_message_visibility(**receipt, VisibilityTimeout=VISIBILITY)
            try:
                if not self.handle(parse(record, self.source), receipt):
                    ok = False
            except Exception as exc:
                LOG.warning("Record deferred (%s)", type(exc).__name__)
                ok = False
        if ok:
            self.sqs.delete_message(**receipt)

    def run(self):
        while not self.stop.is_set():
            try:
                self.poll()
            except Exception as exc:
                LOG.warning("Poll deferred (%s)", type(exc).__name__)
                self.stop.wait(2)
