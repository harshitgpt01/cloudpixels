"""Run inside the test image on a cgroup v2 Docker host."""

import os
from pathlib import Path

import pytest


if __name__ == "__main__":
    if os.getuid() != 10001:
        raise SystemExit("Unexpected container user")
    status = pytest.main(["-q", "-p", "no:cacheprovider", "tests/test_images.py", "tests/test_sdk.py", "tests/test_worker.py"])
    for metric in ("memory.max", "memory.peak", "memory.events"):
        print(metric, Path("/sys/fs/cgroup", metric).read_text().strip())
    raise SystemExit(status)
