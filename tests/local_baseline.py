"""Bounded local measurement. No AWS clients, network or scaling simulation."""

import json
from datetime import datetime, timezone
from io import BytesIO
from statistics import median
from time import perf_counter
from unittest.mock import Mock

from .local_demo import sample
from .test_worker import Table, event
from worker.events import parse
from worker.jobs import Jobs
from worker.poller import Worker


def measure():
    image = sample()
    queue, objects = Mock(), Mock()
    objects.get_object.side_effect = lambda **kw: dict(Body=BytesIO(image), ContentLength=len(image))
    table = Table()
    now = parse(event(), "inputs").created + 1
    worker = Worker(queue, objects, Jobs(table, "jobs"), "local", "inputs", "outputs",
                    clock=lambda: now)
    samples = []
    for i in range(21):
        queue.receive_message.return_value = {"Messages": [{
            "Body": json.dumps({"Records": [event(f"unique-{i}.png")]}),
            "ReceiptHandle": str(i),
        }]}
        start = perf_counter()
        worker.poll()
        elapsed = perf_counter() - start
        if (queue.delete_message.call_count != i + 1 or objects.put_object.call_count != i + 1
                or len(table.items) != i + 1):
            raise RuntimeError("Incomplete local sample")
        if i:
            samples.append(elapsed)
    return {
        "scope": "Local serial worker.poll with mocked AWS and no ECS agent",
        "fixture": "1920x1080 synthetic PNG, default thumbnail",
        "utc": datetime.now(timezone.utc).isoformat(),
        "warmups": 1,
        "jobs": len(samples),
        "jobs_per_second": round(len(samples) / sum(samples), 2),
        "median_ms": round(median(samples) * 1000, 2),
        "p95_nearest_rank_ms": round(sorted(samples)[18] * 1000, 2),
        "samples_ms": [round(s * 1000, 3) for s in samples],
    }


if __name__ == "__main__":
    print(json.dumps(measure(), indent=2))
