"""Optimistic concurrency for immutable source keys. All writers rotate revision."""

from uuid import uuid4

from boto3.dynamodb.types import TypeDeserializer, TypeSerializer

DAY = 86400
LEASE = 90
MAX_ATTEMPTS = 3


class LostClaim(Exception):
    pass


class Jobs:
    def __init__(self, client, table):
        self.client = client
        self.table = table

    def read(self, job_id):
        response = self.client.get_item(
            TableName=self.table, Key={"job_id": {"S": job_id}}, ConsistentRead=True
        )
        if "Item" in response:
            item = response["Item"]
            return TypeDeserializer().deserialize(item["job"]) | {"revision": item["revision"]["S"]}

    def save(self, job_id, old, new):
        revision = uuid4().hex
        values = {
            ":next": {"S": revision},
            ":job": TypeSerializer().serialize({k: v for k, v in new.items() if k != "revision"}),
            ":ttl": {"N": str(new["expires_at"])},
        }
        condition = "attribute_not_exists(job_id)"
        update = "SET #rev = :next, #job = :job, expires_at = :ttl"
        names = {"#job": "job", "#rev": "revision"}
        if old is None and new.get("owner") and type(new.get("created")) is int:
            values[":library_owner"] = {"S": new["owner"]}
            values[":library_sort"] = {"S": f"{new['created']:020d}#{job_id}"}
            update += ", library_owner = :library_owner, library_sort = :library_sort"
        if old is not None:
            condition = "#rev = :old"
            values[":old"] = {"S": old["revision"]}
        try:
            self.client.update_item(
                TableName=self.table, Key={"job_id": {"S": job_id}},
                ConditionExpression=condition,
                UpdateExpression=update,
                ExpressionAttributeNames=names,
                ExpressionAttributeValues=values,
            )
        except self.client.exceptions.ConditionalCheckFailedException:
            raise LostClaim from None
        return new | {"revision": revision}


def matches(job, upload):
    return (job["bucket"] == upload.bucket and job["key"] == upload.key
            and job.get("etag", upload.etag) == upload.etag
            and job.get("uploaded_at", upload.created) == upload.created)


def claim(store, upload, now):
    old = store.read(upload.job_id)
    if old is None:
        job = dict(bucket=upload.bucket, key=upload.key, attempts=0,
                   expires_at=upload.created + 30 * DAY)
    else:
        job = old
        if not matches(job, upload):
            return False
        if job["status"] == "succeeded":
            return True
        if job["status"] not in ("awaiting_upload", "queued", "processing"):
            return False
        if job["status"] == "awaiting_upload" and upload.created >= job["upload_deadline"]:
            return False
        if job.get("lease", 0) > now:
            return False
        if job["attempts"] >= MAX_ATTEMPTS or now >= job.get("input_until", upload.created + DAY):
            reconcile(store, upload.job_id, now)
            return False
    if not upload.created <= now < upload.created + DAY:
        return False
    start = job.get("uploaded_at", upload.created)
    if now >= min(start + DAY, job["expires_at"]):
        return False
    return store.save(upload.job_id, old, job | dict(
        etag=upload.etag, uploaded_at=start, input_until=start + DAY,
        output_until=start + 7 * DAY, status="processing",
        started=now, attempts=job["attempts"] + 1, lease=now + LEASE,
    ))


def reconcile(store, job_id, now, *, dead=None, missing=False):
    """Pass a parsed Upload from a verified DLQ receipt or confirmed absence."""
    job = store.read(job_id)
    if dead is not None and (dead.job_id != job_id or dead.created > now or missing):
        return
    if job is None:
        if dead is None or now >= dead.created + 30 * DAY:
            return
        job = dict(bucket=dead.bucket, key=dead.key, attempts=0,
                   expires_at=dead.created + 30 * DAY, status="queued")
        old = None
    else:
        old = job
    if job.get("lease", 0) > now or now >= job["expires_at"]:
        return
    if dead is not None:
        if job["status"] not in ("awaiting_upload", "queued", "processing") or not matches(job, dead):
            return
        if job["status"] == "awaiting_upload" and dead.created >= job["upload_deadline"]:
            return
        job = job | dict(etag=dead.etag, uploaded_at=dead.created, input_until=dead.created + DAY,
                         output_until=dead.created + 7 * DAY, error="dead_letter")
        status = "failed"
    elif job["status"] == "awaiting_upload":
        if not missing or now < job["upload_deadline"]:
            return
        status = "expired"
    elif job["status"] in ("processing", "queued"):
        if job["attempts"] >= MAX_ATTEMPTS:
            status = "failed"
        elif now >= job["input_until"]:
            status = "expired"
        else:
            return
    else:
        return
    return store.save(job_id, old, job | dict(status=status, finished=now, lease=0))
