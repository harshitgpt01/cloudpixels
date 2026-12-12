# CloudPixels | Session handoff

**12 December 2026 | M0 approved | M1 project profile authenticated | M2 local and container tests passed | M3 in progress**

Read [instructions](../AGENTS.md), [requirements](REQUIREMENTS.md) and [production review](PRODUCTION.md). Exam on 14 December 2026. No release, deployment, spending or push approval.

## Decisions

- User approved M0 and recommendations, including deferring AWS verification to M1 and prioritizing A1-A6 and submission artifacts before M6-M7. Preserve the independent academic pipeline. Production readiness is now an explicit goal. Proposed release gates still need evidence and owner decisions.
- Use CPython 3.14.10 with pinned wheels and a digest-pinned slim base. Interpret 10 MB as decimal bytes. Keep 768 MiB as a local test budget pending measurements with the full worker.
- Stay local. Personal Free Tier and credits are user-reported. Identity, plan, eligibility, expiry, remaining credit and worst-case cost remain unverified. No AWS change or test while personal charges are possible.

## Evidence

- M0 inspection found Git 2.56.0, Terraform 1.15.8, Docker client 29.8.2, Node 24.20.0 and npm 11.19.0. AWS CLI registration existed but no executable was found.
- M1 found an existing empty main repository. Baseline 698f33c. Used a per-command Git safe.directory for this workspace due to sandbox ownership. Checked ignore rules for secrets, plans, state and virtual environments. No global configuration changed.
- M2 commit 0dea875. Fresh tracked-file export under .local/check with a new virtual environment, pinned wheel install and pip check passed. README pytest command passed 32 tests in 1.06 s. Covers static formats, fits, custom dimensions, orientation, GPS removal, transparency, corrupt and animated files and byte/pixel boundaries. Disabled optional pytest cache after a sandbox permission warning.
- M1 follow-up. AWS CLI 2.43.7 now available. Read-only Mumbai STS check returned InvalidClientTokenId. No verified account, AWS changes, scaling evidence or CI/CD runs.
- M2 bac0e66. Docker Desktop 29.8.2 built the pinned test image. 33 tests passed on Windows (2.52 s) and Linux (3.24 s), including a 25 MP alpha PNG resized to 4096 square and corrupt and oversized inputs. UID 10001, one CPU, read-only root, offline, 32 MiB tmpfs, no swap. Cgroup peak 586592256 of 805306368 bytes with zero OOM events. This measures one synthetic suite only. Scoped pytest discovery to tests after Windows denied access to an old cache directory.
- M3 37db9bb. Terraform 1.15.8 with signed AWS provider 6.75.0 passed fmt -check, validate and two mock runs for storage, routing, redrive, TTL and wrong-region rejection. Made standard queue types explicit after a null mock default. Proposed 120-second visibility timeout needs M4 measurement. No real plan or apply.

## Resume here

1. Continue local M3 with state bootstrap design, separate ECR stage, network, IAM, logs and ECS foundation. Define abandoned upload and exhausted job reconciliation before M4 synthetic queue tests. No poller yet.
2. Use --profile cloudpixels explicitly for read-only checks. Confirm intended account and temporary credential source before any deployment. Keep cloud changes and tests blocked pending identity, cost verification, reviewed plans and explicit approval. If coverage fails, seek authorized university funding.
3. Before production, agree load and latency targets, recovery objectives, retention for logs and the operations owner. For the exam, export verified evidence locally and label all remaining gaps.


Live recheck 2026-12-12 21:47 IST. Mumbai STS again returned InvalidClientTokenId for the active CLI credentials. Identity remains blocked pending credential refresh and another read-only check.

Follow-up on 12 December 2026. The failure above applies to the default profile. Read-only Mumbai STS succeeded with --profile cloudpixels. No credential changes needed for this check. Account ownership and cost gates remain open.
