"""Run with python -m tests.local_demo. No AWS clients or credentials."""

import json
from datetime import datetime, timezone
from hashlib import md5, sha256
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock
from uuid import uuid4

from PIL import Image, ImageDraw

from worker.events import parse
from worker.jobs import Jobs
from worker.poller import Worker
from .test_worker import Table, event


def sample():
    with Image.new("RGB", (1920, 1080), "#14263b") as image, BytesIO() as data:
        draw = ImageDraw.Draw(image)
        for i, color in enumerate(("#71d6c6", "#f6ca71", "#f18167")):
            x = 300 + i * 480
            draw.rounded_rectangle((x, 270, x + 360, 810), 96, fill=color)
            draw.ellipse((x + 90, 450, x + 270, 630), fill="#14263b")
        image.save(data, "PNG")
        return data.getvalue()


def run():
    data = sample()
    record = event("sample+input.png")
    record["s3"]["object"]["eTag"] = md5(data, usedforsecurity=False).hexdigest()
    upload = parse(record, "inputs")
    messages, objects = Mock(), Mock()
    messages.receive_message.return_value = {"Messages": [{
        "Body": json.dumps({"Records": [record]}), "ReceiptHandle": "synthetic"
    }]}
    objects.get_object.side_effect = lambda **kw: dict(Body=BytesIO(data), ContentLength=len(data))
    jobs = Jobs(Table(), "jobs")
    worker = Worker(messages, objects, jobs, "demo", "inputs", "outputs",
                    clock=lambda: upload.created + 1)
    worker.poll()
    worker.poll()
    job = jobs.read(upload.job_id)
    if not job or job["status"] != "succeeded" or job["attempts"] != 1:
        raise RuntimeError("Expected one successful attempt")
    if objects.put_object.call_count != 1 or messages.delete_message.call_count != 2:
        raise RuntimeError("Duplicate was not handled correctly")
    output = objects.put_object.call_args.kwargs["Body"]
    meta = job["outputs"]["thumbnail"]
    with Image.open(BytesIO(output)) as thumb:
        thumb.load()
        if thumb.size != (300, 169) or thumb.size != (meta["width"], meta["height"]):
            raise RuntimeError("Incorrect output dimensions")
        if thumb.format != "PNG" or sha256(output).hexdigest() != meta["sha256"]:
            raise RuntimeError("Incorrect format or checksum")
    report = {
        "scope": "Local simulation with synthetic time and mocked S3, SQS and DynamoDB",
        "run_utc": datetime.now(timezone.utc).isoformat(),
        "input_pixels": [1920, 1080], "output_pixels": [int(meta["width"]), int(meta["height"])],
        "output_sha256": meta["sha256"], "status": job["status"], "attempts": int(job["attempts"]),
        "mock_acknowledgements": messages.delete_message.call_count,
        "mock_output_writes": objects.put_object.call_count,
    }
    return data, output, report


if __name__ == "__main__":
    original, thumbnail, report = run()
    folder = Path(".local") / f"demo-{uuid4().hex[:12]}"
    folder.mkdir(parents=True)
    (folder / "input.png").write_bytes(original)
    (folder / "thumbnail.png").write_bytes(thumbnail)
    summary = json.dumps(report, indent=2)
    (folder / "report.json").write_text(summary + "\n", encoding="utf-8")
    print(summary)
    print("Saved under .local/" + folder.name)
