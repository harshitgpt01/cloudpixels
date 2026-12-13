# CloudPixels

CloudPixels is an image-processing application. Upload a JPEG, PNG or WebP image and it produces an aspect-preserving thumbnail that fits within **300 × 300 pixels**. You can also request a custom resize, preview and download either result, and revisit your jobs in **My Images**.

## How it works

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

The React frontend is served over HTTPS by API Gateway and a small frontend Lambda, which reads the build from a private S3 bucket. Users sign in through Cognito's hosted pages; the browser client uses the authorization-code flow with PKCE.

For an upload, the browser sends file metadata and optional resize bounds to the JWT-protected API Lambda. The API records an owner-scoped job in DynamoDB and returns a short-lived signed URL for its unique input key. The browser uploads directly to private input S3. An S3 event enters SQS, and a containerized worker on ECS Fargate polls the queue, processes the image and writes the outputs to private S3. The worker updates the job in DynamoDB as it progresses. The frontend polls for status and requests fresh signed output links for preview or download. My Images queries the signed-in user's jobs; output links expire under the retention rules described in the [API contract](docs/API.md).

## Design decisions

- **SQS between upload and processing:** the upload can finish independently of image processing, and the queue buffers work for the worker to consume. The tradeoff is asynchronous status and retry handling: standard queues can redeliver messages, so the worker uses conditional job claims and a dead-letter queue for failures.
- **Containerized Fargate worker:** image decoding and resizing run in a packaged worker on ECS without managing servers, while the container and Dockerfile make the worker independently runnable. This adds image, task, networking and scaling configuration to operate.
- **Scale to zero:** queue-driven scaling can stop idle worker tasks to reduce compute use. A new upload then waits for alarms and task startup before processing; Fargate, public IPv4 and other services can still incur costs.
- **Private buckets and signed URLs:** the browser can upload and retrieve objects without making the image buckets public or routing image bytes through the API Lambda. Signed URLs are temporary bearer grants and must be protected. The API checks the declared upload size, but the worker checks actual bytes only after upload, so an oversized upload can still incur charges.
- **DynamoDB job tracking:** conditional updates coordinate worker claims and store status, output metadata and the owner used by My Images. This requires lease and retry logic, and the owner/time index used for history is eventually consistent, so a recent job may not appear immediately.

See the [infrastructure runbook](docs/INFRASTRUCTURE.md) for scaling, networking and operational tradeoffs.

## Local quickstart

Run the browser flow in **mock mode** with Node.js and npm. Leave `VITE_API_BASE_URL` unset:

```bash
cd frontend
npm ci
npm run dev
```

Open the Vite URL, select an image, optionally enter dimensions, and try upload, preview, download and My Images. The mock processes the image in the browser and stores mock history locally; it does not test Cognito, AWS, SQS or Fargate. Use `npm run build` to type-check and build the frontend. For connected configuration and a browser smoke test, see [app operations](docs/HTTP_RECOVERY.md).

## CI and delivery

GitHub Actions runs checks for pull requests and main pushes. The delivery workflow runs the same checks for a main push, then selects the changed API, frontend and worker components for deployment using scoped AWS OIDC roles. CD is reported as configured and enabled; a complete live automatic deployment is still pending verification. See [CI and delivery](docs/DELIVERY.md) and the [release runbook](docs/RELEASE.md) for plan checks and rollback.

[ESE submission evidence](docs/PROJECT_STATUS.md#uc15-evidence-map)
