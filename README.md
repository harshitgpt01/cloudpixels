# CloudPixels

UC15 asynchronous thumbnail service. See [approved design and rubric](docs/REQUIREMENTS.md), [current evidence](docs/PROJECT_STATUS.md) and [release checks](docs/PRODUCTION.md).

The local API contract, browser mock, setup commands and future deployment wiring are described in [API documentation](docs/API.md). The API and UI have not been deployed.

## Local checks

Use CPython 3.14.10. In PowerShell from a clean checkout, use the full path to python.exe if the Windows app alias takes precedence.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
```

On Linux use python3.14 and .venv/bin/python. Tests use synthetic images and require no AWS account. Runtime packages are pinned separately from test tools. Keep local fixtures and unredacted evidence under .local/ and evidence/raw/ respectively.

## Offline worker demo

After the local setup, run this command from the repository root.

```powershell
.\.venv\Scripts\python.exe -m tests.local_demo
```

Open the printed folder under `.local/` to compare `input.png` (1920 × 1080) and `thumbnail.png` (300 × 169). Check `report.json` for the output checksum, one processing attempt, one output write and two acknowledgements. The demo delivers the same event twice. It uses the real worker and Pillow with simulated time and in-memory AWS services. It cannot demonstrate AWS delivery, redrive or scaling.

### Worker behavior

- The [poller](worker/poller.py) receives one message at a time, validates [S3 records](worker/events.py) and deletes the message after all records succeed, including already completed duplicates. A matching S3 test notification needs no image work. A failed record leaves the entire message available for redelivery. SIGTERM stops new work and lets the current record finish if time permits.
- [Job tracking](worker/jobs.py) uses a hash of the bucket and immutable key as the partition key. Conditional writes rotate a revision on each change. Claims expire after 90 seconds. A 30-second heartbeat renews both SQS visibility (120 seconds) and the claim. Three automatic claims are allowed. Queue receives can outnumber claims.
- [Object processing](worker/objects.py) matches the event ETag on reads and uses conditional writes to content-addressed keys. A retry can reuse an existing object after a crash. This assumes exclusive worker write access. Direct academic uploads default to thumbnail only. A registered job can specify a custom width and height pair.
- The job map stores output keys, dimensions, hashes, timestamps and attempt count. Top-level `expires_at` drives TTL. Every job writer must honor the revision condition. An external caller must still supply verified DLQ events or confirmed missing uploads to `reconcile`. No background reconciler runs while the worker count is zero.

Do not deploy from this checkout. Account ownership, cost coverage and production readiness are unverified. See [project rules](AGENTS.md) for approval requirements.

## Container test

With a running Linux Docker engine, build and exercise the test stage locally.

```powershell
docker build --target test -t cloudpixels-engine-test .
docker run --rm --network none --memory 768m --memory-swap 768m --cpus 1 --read-only --tmpfs /tmp:rw,noexec,nosuid,size=32m --cap-drop ALL --security-opt no-new-privileges cloudpixels-engine-test python -m tests.container_check
```

The check requires cgroup v2, verifies UID 10001 and reports peak memory and OOM events for the suite. The 768 MiB limit is a local test budget. The Python base is pinned by digest. The default image runs `python -m worker` and requires `QUEUE_URL`, `INPUT_BUCKET`, `OUTPUT_BUCKET` and `JOBS_TABLE`. For a local startup check, leave these unset. Expect exit code 1 and `Missing worker configuration` before any client is created.

```powershell
docker build -t cloudpixels-worker-local .
docker run --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges cloudpixels-worker-local
```

The transform accepts at most 10,000,000 bytes and 25,000,000 pixels. Pass a tuple of integer bounds for one optional custom output. The caller must enforce the byte limit while reading the object and handle invalid inputs separately from transient errors.

## Local infrastructure checks

Use Terraform 1.15.8. Review the [infrastructure stages and release risks](docs/INFRASTRUCTURE.md). Initialization downloads the locked provider. All test runs use a mocked AWS provider, including simulated applies. No AWS credentials are needed.

```powershell
foreach ($stage in 'access','bootstrap','registry','pipeline') {
    terraform "-chdir=infra/$stage" init -backend=false -input=false -lockfile=readonly
    if ($LASTEXITCODE) { throw "Initialization failed for $stage" }
    terraform "-chdir=infra/$stage" fmt -check
    if ($LASTEXITCODE) { throw "Formatting failed for $stage" }
    terraform "-chdir=infra/$stage" validate
    if ($LASTEXITCODE) { throw "Validation failed for $stage" }
    terraform "-chdir=infra/$stage" test
    if ($LASTEXITCODE) { throw "Tests failed for $stage" }
}
```

This covers the storage and event configuration for A1, A4 and part of A5. Only the input bucket emits events. S3 lifecycle and DynamoDB TTL handle asynchronous cleanup. The worker sets `expires_at` in Unix seconds for 30-day metadata retention. The API must separately enforce access deadlines. The visibility timeout and heartbeat still need live measurements.

## Deployment status

**Offline CD demo** — Run `python ci/test_rehearsal.py` from the repository root with Python 3.12 or later. No cloud credentials are needed. The [demo guide](docs/RELEASE.md#offline-verification) explains the simulated release, rollback and failure cases.

The [worker CD pipeline](docs/RELEASE.md#automatic-release-sequence) can start after all five main-branch checks pass. It stays disabled until the release controls are approved and configured. Separate reviews gate ECR publication and Terraform rollout to ECS. Rollback requires a new reviewed plan. The [release workflow](.github/workflows/release.yml) does not publish the frontend or Lambda functions.

The initial operator sign-in was verified. The [state bucket role and cost review](docs/INFRASTRUCTURE.md#state-bucket-permissions-and-cost) are proposals. The role is disabled by default. State migration, live delivery, redrive and scaling remain unverified. See the [release runbook](docs/RELEASE.md) before any deployment.
