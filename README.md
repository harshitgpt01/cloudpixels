# CloudPixels

CloudPixels is a UC15 event-driven image processing demo. A user signs up with email, signs in, selects a JPEG, PNG or WebP image, optionally supplies resize bounds, and uploads it. The worker creates an aspect-preserving thumbnail fitting within **300 × 300**, plus an optional custom-sized variant. The page shows upload and processing status, previews and downloads, and a My Images library for the signed-in user's jobs.

```mermaid
flowchart LR
  B[Browser: React UI] -->|HTTPS| GW[API Gateway HTTP API]
  B <-->|sign up / sign in with PKCE| C[Cognito hosted pages]
  GW -->|public UI routes| U[Frontend Lambda]
  U -->|read private build| UI[Private UI S3 bucket]
  GW -->|JWT-protected job routes| A[API Lambda]
  A <--> D[(DynamoDB jobs)]
  A -->|signed PUT / GET grants| B
  B -->|upload| I[Private input S3]
  I -->|object notification| Q[SQS queue]
  Q -->|poll| W[ECS Fargate worker]
  Q -->|failed messages| DLQ[Dead-letter queue]
  W -->|read / write status| D
  W -->|processed variants| O[Private output S3]
  B -->|signed preview / download| O
```

The deployed frontend is served through API Gateway and the frontend Lambda from private S3, not a CloudFront distribution. The worker is a container, published through ECR; CloudWatch and ECS Service Auto Scaling respond to queue depth. See [infrastructure](docs/INFRASTRUCTURE.md), the [API contract](docs/API.md), and [current status and evidence](docs/PROJECT_STATUS.md).

## Run locally

To try the complete browser interaction **in mock mode**, without Cognito or AWS, make sure `VITE_API_BASE_URL` is unset and run:

```bash
cd frontend
npm ci
npm run dev
```

Open the local Vite URL. Select an image, optionally enter width and height, upload, then preview or download the output and open My Images. The mock processes images in the browser and stores mock history locally; it does not demonstrate real authentication, S3, queues or Fargate. For a production build run `npm run build`. [App operations](docs/HTTP_RECOVERY.md) describes the public settings for connected mode.

From the repository root, for local worker and API tests, use Python 3.14 and a virtual environment:

```bash
python3.14 -m venv .venv
.venv/bin/python -m pip install --only-binary=:all: -r requirements-dev.txt
.venv/bin/python -m pytest -q -p no:cacheprovider
.venv/bin/python -m tests.local_demo
python3 -m unittest discover -s ci
```

On Windows use `.venv\Scripts\python.exe`. The offline worker demo creates a synthetic image and checks duplicate handling with simulated services; it is not a live scaling test. [Delivery checks](docs/DELIVERY.md) and [infrastructure](docs/INFRASTRUCTURE.md) cover container and Terraform verification.

## UC15 evidence map

The criteria below follow the repository's [requirements](docs/REQUIREMENTS.md); a separate rubric spreadsheet was not found in the repository. Live evidence is summarized in the status history; private raw material is not included here.

| Criterion | Code and evidence | Remaining evidence |
|---|---|---|
| A1: S3 → SQS and DLQ | [Pipeline storage](infra/pipeline/storage.tf), [queue configuration](infra/pipeline/events.tf), [burst and DLQ test](docs/PROJECT_STATUS.md#burst-and-dlq-live-tests-13-december-2026) | The single-image test did not capture its S3 event payload; retain a shareable redacted event-to-message trace. |
| A2: Fargate worker and thumbnails | [Worker](worker/), [Dockerfile](Dockerfile), [live scaling and image test](docs/PROJECT_STATUS.md#first-live-scaling-and-image-test-13-december-2026) | Preserve a shareable correlated task, digest, result and checksum record. |
| A3: queue-driven scaling | [Scaling Terraform](infra/pipeline/scaling.tf), [burst test](docs/PROJECT_STATUS.md#burst-and-dlq-live-tests-13-december-2026) | Produce an annotated shareable timeline/graph; intermediate thresholds and task protection were not independently observed. |
| A4: DynamoDB metadata | [Job store](worker/jobs.py), [API tests](tests/test_api.py), [live test](docs/PROJECT_STATUS.md#first-live-scaling-and-image-test-13-december-2026) | Retain shareable live metadata-to-object and duplicate-processing evidence. |
| A5: Terraform | [Infrastructure stages](infra/), [runbook](docs/INFRASTRUCTURE.md), [deployment history](docs/PROJECT_STATUS.md) | Review current drift and prepare a redacted as-built plan/evidence for submission. |
| A6: CI/CD | [Delivery workflow](.github/workflows/delivery.yml), [CI/CD guide](docs/DELIVERY.md), [rollback procedure](docs/ROLLBACK_EVIDENCE.md) | A real automatic delivery, verified processing on its digest, and a verified rollback are still pending. |

[Release operations](docs/RELEASE.md) covers approvals, rollback and cleanup; [production considerations](docs/PRODUCTION.md) remain separate from this academic demonstration.
