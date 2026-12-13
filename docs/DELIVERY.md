# CI and delivery

[CloudPixels checks](../.github/workflows/checks.yml) runs for pull requests and main pushes and is reused by [delivery](../.github/workflows/delivery.yml). The source job runs CI unit tests, pinned actionlint and a redacted full-history Gitleaks scan. Separate jobs exercise the non-root worker and runtime, scan the image with Trivy, test the API and UI server and package imports, build the frontend, and validate/mock-test Terraform stages. Check the workflow for exact commands and pins. Pull requests do not run deployment jobs.

The latest reported setup has CD configured and enabled; this documentation pass did not inspect GitHub settings or call AWS. A successful live automatic deployment is **not yet established by the retained evidence**. The workflow additionally requires `CLOUDPIXELS_CD_ENABLED` to equal `true`, the expected repository, a main push and passing checks from the same workflow run. Main need not be protected and the demo environments do not require reviewers or per-run approval secrets. See [release operations](RELEASE.md) for activation, state, rollback and cleanup.

## Automatic delivery

[Component selection](../ci/delivery_changes.py) compares the push's before and after commits: changes under `api/` or `worker/jobs.py` select API; `frontend/` or `ui_server/` select frontend; `worker/`, the Dockerfile, worker requirements or `.dockerignore` select worker. `worker/jobs.py` therefore selects both API and worker. Changes outside these paths do not trigger a deployment. A combined API/frontend change waits for API success before publishing the UI; frontend-only changes can run when API is skipped.

Each job requests a short-lived GitHub OIDC token and assumes its own AWS role for `cloudpixels-api`, `cloudpixels-frontend`, `cloudpixels-publish`, or `cloudpixels-deploy`. Terraform trust specifies the repository's immutable-ID subject, the exact environment and STS audience; the GitHub environments must be restricted to main. No long-lived AWS keys are stored in the workflow. A hosted subject probe passed for all four; subject matching alone does not prove STS assumption or the roles' full effective permissions.

- **API:** builds a Python Lambda ZIP, generates an app-state Terraform plan, rejects changes beyond the allowed API code scope, and applies the same saved plan with locking.
- **Frontend:** builds with public deployed settings, publishes and verifies referenced hashed assets before switching the versioned `index.html`, retains old assets and checks the HTTPS site and callback.
- **Worker:** builds and smoke-tests one Linux amd64 image, scans it, publishes an immutable commit tag, verifies the ECR digest, then generates, validates and applies a locked image-only pipeline plan. It checks ECS configuration and running task digests. If rollout fails, it attempts a fresh validated rollback plan only when the previous digest has a trusted known-good record.

Local tests and mock plan fixtures exercise failure cases; they are not a provider-generated positive release plan or an actual AWS deployment. Zero running tasks verify configuration only, not image processing. Retain hosted run links, plan-scope results, digest and a correlated canary when live verification is authorized. The rollback evidence prerequisite is described in [rollback evidence](ROLLBACK_EVIDENCE.md).

## Local container check

With a Linux Docker engine and cgroup v2, run from the repository root:

```bash
docker build --target test -t cloudpixels-test .
docker run --rm --network none --memory 768m --memory-swap 768m --cpus 1 --read-only --tmpfs /tmp:rw,noexec,nosuid,size=32m --cap-drop ALL --security-opt no-new-privileges cloudpixels-test python -m tests.container_check
```

This tests the worker locally with simulated services. The runtime smoke and Trivy commands are in the [checks workflow](../.github/workflows/checks.yml). Keep scan reports, state and image archives private.
