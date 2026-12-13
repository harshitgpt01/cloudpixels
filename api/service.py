"""Job registration and owner-scoped access."""
import hashlib
import base64
import binascii
import json
import re
import time
from uuid import uuid4

from boto3.dynamodb.types import TypeDeserializer
from worker.jobs import DAY
from .validation import registration

GRANT_SECONDS = 300


class ApiError(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message


class Service:
    def __init__(self, jobs, s3, input_bucket, output_bucket, clock=time.time):
        self.jobs, self.s3, self.input_bucket, self.output_bucket, self.clock = jobs, s3, input_bucket, output_bucket, clock

    def create(self, owner, data):
        name, content_type, size, custom = registration(data)
        now = int(self.clock())
        key = f"uploads/{uuid4().hex}"
        job_id = hashlib.sha256(f"{self.input_bucket}\0{key}".encode()).hexdigest()
        job = dict(owner=owner, bucket=self.input_bucket, key=key, status="awaiting_upload", attempts=0,
                   created=now, upload_deadline=now + GRANT_SECONDS, expires_at=now + 30 * DAY,
                   filename=name, content_type=content_type, size=size)
        if custom is not None:
            job["custom"] = custom
        self.jobs.save(job_id, None, job)
        url = self.s3.generate_presigned_url("put_object", Params={"Bucket": self.input_bucket, "Key": key,
            "ContentType": content_type, "IfNoneMatch": "*"}, ExpiresIn=GRANT_SECONDS, HttpMethod="PUT")
        return {"jobId": job_id, "status": "awaiting_upload", "upload": {"url": url, "method": "PUT",
                "headers": {"Content-Type": content_type, "If-None-Match": "*"}, "expiresIn": GRANT_SECONDS}}

    def owned(self, owner, job_id):
        job = self.jobs.read(job_id)
        if not job or job.get("owner") != owner:
            raise ApiError(404, "Job not found")
        return job

    def describe(self, job_id, job):
        now = int(self.clock())
        status = job["status"]
        if now >= job["expires_at"] or (status == "awaiting_upload" and now >= job["upload_deadline"]) or (status in ("queued", "processing") and now >= job.get("input_until", job["expires_at"])) or (status == "succeeded" and now >= job.get("output_until", 0)):
            status = "expired"
        outputs = {}
        if status == "succeeded":
            outputs = {name: {k: v for k, v in item.items() if k in ("width", "height", "format")}
                       for name, item in job.get("outputs", {}).items()}
        return {"jobId": job_id, "status": status, "createdAt": int(job["created"]), "attempts": job["attempts"],
                "durationMs": job.get("duration_ms"), "outputs": outputs}

    def status(self, owner, job_id):
        return self.describe(job_id, self.owned(owner, job_id))

    def list_jobs(self, owner, cursor=None):
        args = dict(TableName=self.jobs.table, IndexName="owner-created",
                    KeyConditionExpression="library_owner = :owner",
                    ExpressionAttributeValues={":owner": {"S": owner}},
                    ScanIndexForward=False, Limit=20)
        if cursor:
            try:
                if not isinstance(cursor, str) or len(cursor) > 512:
                    raise ValueError
                value = json.loads(base64.urlsafe_b64decode(cursor + '=' * (-len(cursor) % 4)))
                if not isinstance(value, list) or len(value) != 2 or not all(isinstance(x, str) for x in value):
                    raise ValueError
                sort, job_id = value
                if not re.fullmatch(r"[0-9]{20}#[0-9a-f]{64}", sort) or not re.fullmatch(r"[0-9a-f]{64}", job_id) or not sort.endswith('#' + job_id):
                    raise ValueError
                args['ExclusiveStartKey'] = {'library_owner': {'S': owner}, 'library_sort': {'S': sort}, 'job_id': {'S': job_id}}
            except (ValueError, TypeError, binascii.Error, UnicodeDecodeError):
                raise ApiError(400, 'Invalid page token') from None
        response = self.jobs.client.query(**args)
        items = []
        for row in response.get('Items', []):
            job = TypeDeserializer().deserialize(row['job'])
            if job.get('owner') == owner and int(self.clock()) < job['expires_at']:
                items.append(self.describe(row['job_id']['S'], job))
        last = response.get('LastEvaluatedKey')
        next_cursor = None
        if last:
            next_cursor = base64.urlsafe_b64encode(json.dumps([last['library_sort']['S'], last['job_id']['S']], separators=(',', ':')).encode()).decode().rstrip('=')
        return {'jobs': items, 'nextCursor': next_cursor}

    def download(self, owner, job_id, variant, disposition='inline'):
        if disposition not in ('inline', 'attachment'):
            raise ApiError(400, 'Invalid disposition')
        job = self.owned(owner, job_id)
        now = int(self.clock())
        if now >= min(job["expires_at"], job.get("output_until", job["expires_at"])):
            raise ApiError(410, "Job expired")
        if job["status"] != "succeeded":
            raise ApiError(409, "Job is not complete")
        output = job.get("outputs", {}).get(variant)
        if not output or variant not in ("thumbnail", "custom"):
            raise ApiError(404, "Output not found")
        seconds = min(GRANT_SECONDS, job["output_until"] - now, job["expires_at"] - now)
        params = {"Bucket": self.output_bucket, "Key": output["key"]}
        if disposition == 'attachment':
            formats = {'JPEG': 'jpg', 'PNG': 'png', 'WEBP': 'webp'}
            extension = formats.get(output.get('format'), 'bin')
            params['ResponseContentDisposition'] = f'attachment; filename="cloudpixels-{variant}.{extension}"'
        url = self.s3.generate_presigned_url("get_object", Params=params, ExpiresIn=seconds)
        return {"url": url, "expiresIn": seconds}
