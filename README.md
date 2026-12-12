# CloudPixels

UC15 asynchronous thumbnail service. See [approved design and rubric](docs/REQUIREMENTS.md), [current evidence](docs/PROJECT_STATUS.md) and [release checks](docs/PRODUCTION.md).

## Local checks

Use CPython 3.14.10. In PowerShell from a clean checkout, use the full path to python.exe if the Windows app alias takes precedence.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
```

On Linux use python3.14 and .venv/bin/python. Tests use synthetic images and require no AWS account. Runtime packages are pinned separately from test tools. Keep local fixtures and unredacted evidence under .local/ and evidence/raw/ respectively.

The worker package owns image processing. Queue polling and AWS adapters belong in separate modules at M4. Terraform will own infrastructure and releases. API and UI work follows the academic pipeline.

Do not deploy from this checkout. AWS identity, cost coverage and production readiness are unverified. See [project rules](AGENTS.md) for approval requirements.

## Container test

With a running Linux Docker engine, build and exercise the test stage locally.

```powershell
docker build --target test -t cloudpixels-engine-test .
docker run --rm --network none --memory 768m --memory-swap 768m --cpus 1 --read-only --tmpfs /tmp:rw,noexec,nosuid,size=32m --cap-drop ALL --security-opt no-new-privileges cloudpixels-engine-test python -m tests.container_check
```

The check requires cgroup v2, verifies UID 10001 and reports peak memory and OOM events for the suite. The 768 MiB limit is a local test budget. The Python base is pinned by digest. The runtime stage contains the transform library only and needs the M4 SQS entry point before deployment.

The transform accepts at most 10,000,000 bytes and 25,000,000 pixels. Pass a tuple of integer bounds for one optional custom output. The caller must enforce the byte limit while reading the object and handle invalid inputs separately from transient errors.
