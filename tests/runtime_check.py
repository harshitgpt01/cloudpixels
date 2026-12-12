"""Pipe into python in the final image. Requires no network or AWS credentials."""

import os
import ssl
from importlib.util import find_spec
from io import BytesIO

from PIL import Image

from worker.__main__ import main
from worker.images import transform


def check():
    if os.getuid() != 10001 or os.getgid() != 10001:
        raise RuntimeError("Unexpected runtime user or group")
    if any(find_spec(name) for name in ("pip", "ensurepip", "pytest")):
        raise RuntimeError("Installer or test tools present in the worker")
    if not ssl.create_default_context().get_ca_certs():
        raise RuntimeError("Missing trust store")
    for fmt in ("JPEG", "PNG", "WEBP"):
        with Image.new("RGB", (640, 320), "blue") as source, BytesIO() as data:
            source.save(data, fmt)
            output = transform(data.getvalue())["thumbnail"]
        with Image.open(BytesIO(output)) as image:
            image.load()
            if image.size != (300, 150) or image.format != fmt:
                raise RuntimeError("Unexpected runtime thumbnail")
    # Never let a local configuration cause a real poll during this check.
    os.environ.pop("QUEUE_URL", None)
    try:
        main()
    except SystemExit as exc:
        if exc.code != "Missing worker configuration":
            raise
    else:
        raise RuntimeError("Worker accepted incomplete configuration")
    print("Runtime checks passed")


if __name__ == "__main__":
    check()
