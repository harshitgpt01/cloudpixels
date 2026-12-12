"""Read only the notified object and publish immutable content-addressed results."""

from contextlib import closing
from decimal import Decimal
from hashlib import sha256
from io import BytesIO

from botocore.exceptions import ClientError
from PIL import Image

from .images import MAX_BYTES, InvalidImage, transform


def process(s3, destination, upload, job, guard):
    guard()
    response = s3.get_object(Bucket=upload.bucket, Key=upload.key, IfMatch=f'"{upload.etag}"')
    with closing(response["Body"]) as stream:
        if response["ContentLength"] > MAX_BYTES:
            raise InvalidImage("Too large")
        data = stream.read(MAX_BYTES + 1)
        if len(data) != response["ContentLength"]:
            raise IOError("Incomplete read")
    custom = job.get("custom")
    bounds = None
    if custom is not None:
        if (not isinstance(custom, list) or len(custom) != 2 or
                any(type(n) not in (int, Decimal) or not 1 <= n <= 4096 or n != int(n)
                    for n in custom)):
            raise ValueError("Invalid stored dimensions")
        bounds = tuple(int(n) for n in custom)
    outputs = {}
    for kind, content in transform(data, bounds).items():
        guard()
        with Image.open(BytesIO(content)) as image:
            fmt, width, height = image.format, image.width, image.height
        digest = sha256(content).hexdigest()
        variant = "300x300" if kind == "thumbnail" else f"{bounds[0]}x{bounds[1]}"
        key = f"{upload.job_id}/{upload.etag}/{kind}-{variant}-{digest}.{fmt.lower()}"
        try:
            s3.put_object(Bucket=destination, Key=key, Body=content,
                          ContentType=Image.MIME[fmt], IfNoneMatch="*")
        except ClientError as exc:
            # Only the worker can create these keys. Identical retries converge.
            if exc.response["Error"]["Code"] != "PreconditionFailed":
                raise
        outputs[kind] = dict(key=key, width=width, height=height, format=fmt, sha256=digest)
    return outputs
