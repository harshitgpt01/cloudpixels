# CloudPixels | Session handoff

**12 December 2026 | M0 approved | M1 project profile authenticated | M2 local and container tests passed | M3 in progress**

Read [instructions](../AGENTS.md), [requirements](REQUIREMENTS.md) and [production review](PRODUCTION.md). Exam on 14 December 2026. No release, deployment, spending or push approval.

## Decisions

- User approved M0 and recommendations, including deferring AWS verification to M1 and prioritizing A1-A6 and submission artifacts before M6-M7. Preserve the independent academic pipeline. Production readiness is now an explicit goal. Proposed release gates still need evidence and owner decisions.
- Use CPython 3.14.10 with pinned wheels and a digest-pinned slim base. Interpret 10 MB as decimal bytes. Keep 768 MiB as a local test budget pending measurements with the full worker.
- Stay local. Personal Free Tier and credits are user-reported. Account ownership, plan, eligibility, expiry, remaining credit and worst-case cost remain unverified. No AWS change or test while personal charges are possible.

## Evidence

- M0 inspection found Git 2.56.0, Terraform 1.15.8, Docker client 29.8.2, Node 24.20.0 and npm 11.19.0. AWS CLI registration existed but no executable was found.
- M1 found an existing empty main repository. Baseline 698f33c. Used a per-command Git safe.directory for this workspace due to sandbox ownership. Checked ignore rules for secrets, plans, state and virtual environments. No global configuration changed.
- M2 commit 0dea875. Fresh tracked-file export under .local/check with a new virtual environment, pinned wheel install and pip check passed. README pytest command passed 32 tests in 1.06 s. Covers static formats, fits, custom dimensions, orientation, GPS removal, transparency, corrupt and animated files and byte/pixel boundaries. Disabled optional pytest cache after a sandbox permission warning.
- M1 follow-up. AWS CLI 2.43.7 now available. Read-only Mumbai STS check returned InvalidClientTokenId. No verified account, AWS changes, scaling evidence or CI/CD runs.
- M2 bac0e66. Docker Desktop 29.8.2 built the pinned test image. 33 tests passed on Windows (2.52 s) and Linux (3.24 s), including a 25 MP alpha PNG resized to 4096 square and corrupt and oversized inputs. UID 10001, one CPU, read-only root, offline, 32 MiB tmpfs, no swap. Cgroup peak 586592256 of 805306368 bytes with zero OOM events. This measures one synthetic suite only. Scoped pytest discovery to tests after Windows denied access to an old cache directory.
- M3 37db9bb. Terraform 1.15.8 with signed AWS provider 6.75.0 passed fmt -check, validate and two mock runs for storage, routing, redrive, TTL and wrong-region rejection. Made standard queue types explicit after a null mock default. Proposed 120-second visibility timeout needs M4 measurement. No real plan or apply.

- M1 correction. The default profile failed STS. The cloudpixels profile authenticated in Mumbai. Ownership and temporary credential source still need verification.
- M3 registry e6199fc, pipeline 51507c7 and bootstrap 924f627. Terraform 1.15.8 fmt -check and validate passed for all three. Eight mock runs passed (2 registry, 4 pipeline, 2 bootstrap), including region, tag rejection, idle foundation, synthetic digest release and private state. The first release test exposed invalid random mock ARNs. Replaced those with synthetic ARN fixtures. The two new stages reused the locally installed AWS 6.75.0 provider with identical lock files and matching executable SHA-256 across all stages. Local mirror initialization did not independently authenticate the signature.
- Keep the registry independent so foundation tests need no worker image. Log retention has no release default. Proposed 0.5 vCPU and 1 GiB require measurement. See [infrastructure review](INFRASTRUCTURE.md) for state migration, release deletion risk and proposed recovery rules. No AWS calls, real plans, deployments or pushes in this infrastructure session.

## Resume here

1. Continue locally with M4 synthetic S3 event parsing, duplicate and lease recovery tests. Resolve how abandoned uploads and exhausted attempts are reconciled while the service is idle. The poller and runtime entry point remain absent.
2. M3 remains open for deployment roots, backend locking, scoped deployment access and authorized real verification. Use --profile cloudpixels for read-only checks. Keep changes and cloud tests blocked pending ownership, cost verification, plan review and explicit approvals. Seek authorized university funding if needed.
3. Agree log retention, performance and recovery targets and an operations owner before production. Collect genuine A1–A6 evidence only when authorized. No AWS scaling or CI/CD evidence yet.
