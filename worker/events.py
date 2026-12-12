"""Direct S3 notifications delivered through standard SQS."""

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import unquote_plus


@dataclass(frozen=True)
class Upload:
    bucket: str
    key: str
    etag: str
    created: int

    @property
    def job_id(self):
        return hashlib.sha256(f"{self.bucket}\0{self.key}".encode()).hexdigest()


def records(body, bucket):
    event = json.loads(body)
    if not isinstance(event, dict):
        raise ValueError("Invalid envelope")
    if event.get("Event") == "s3:TestEvent" and event.get("Bucket") == bucket and "Records" not in event:
        return []
    items = event["Records"]
    if not isinstance(items, list) or not items:
        raise ValueError("Missing records")
    return items


def parse(record, bucket):
    s3 = record["s3"]
    obj = s3["object"]
    raw = obj["key"]
    created = datetime.fromisoformat(record["eventTime"])
    if (record["eventSource"] != "aws:s3" or record["awsRegion"] != "ap-south-1"
            or not record["eventName"].startswith("ObjectCreated:")
            or s3["bucket"]["name"] != bucket or not raw or created.tzinfo is None
            or re.search(r"%(?![0-9a-fA-F]{2})", raw)
            or not re.fullmatch(r"[0-9a-fA-F]{32}(?:-\d+)?", obj["eTag"])):
        raise ValueError("Unexpected source")
    return Upload(bucket, unquote_plus(raw, errors="strict"), obj["eTag"], int(created.timestamp()))
