import logging
import os
import signal

import boto3
from botocore.config import Config

from .jobs import Jobs
from .poller import Worker
from .protection import TaskProtection


def main():
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("botocore").setLevel(logging.ERROR)
    logging.getLogger("urllib3").setLevel(logging.ERROR)
    queue, source, destination, table = (
        os.environ.get(name) for name in ("QUEUE_URL", "INPUT_BUCKET", "OUTPUT_BUCKET", "JOBS_TABLE")
    )
    if not all((queue, source, destination, table)):
        raise SystemExit("Missing worker configuration")
    protection = TaskProtection(os.environ.get("ECS_AGENT_URI"))
    session = boto3.Session(region_name="ap-south-1")
    config = Config(connect_timeout=3, read_timeout=25, retries={"total_max_attempts": 2})
    worker = Worker(session.client("sqs", config=config), session.client("s3", config=config),
                    Jobs(session.client("dynamodb", config=config), table), queue, source, destination,
                    protection=protection)
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: worker.stop.set())
    worker.run()


if __name__ == "__main__":
    main()
