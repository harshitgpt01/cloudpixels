# CloudPixels | Approved specification

UC15 — Event-Driven, Scalable Image Processing Microservice
Units 1, 4, 5 · CO1, CO4, CO5

Users upload photos and receive thumbnails asynchronously. Queue depth controls worker capacity. The six academic requirements and five submission artifacts are fixed. Beyond these, only the decisions below are approved. See PROJECT_STATUS.md for implementation and evidence.

## Approved decisions — Round 1

| Decision | Rationale | Acceptance check |
|---|---|---|
| Public self-service accounts with email confirmation | User changed the original invite-only decision on 13 December 2026. Cognito's hosted pages handle email signup and sign-in. | M6 verifies email confirmation and that a second user cannot access the first user's jobs or files. |
| Automatic thumbnail plus one optional custom resize per image | Provide useful customization while keeping conversion and quality controls out of the first release. | M2 and M7 verify thumbnail alone by default and both outputs when resizing is requested. |
| Scale to zero when idle | Reduce idle compute charges while accepting startup delay. A scheduled warm worker remains optional and unapproved. | M5 and M9 verify automatic startup from zero, successful processing and return to zero after drain. Record first-job latency. |

## Approved decisions — Round 2

| Policy | Approved behavior | Acceptance check |
|---|---|---|
| Inputs | Static JPEG, PNG and WebP. Maximum 10 MB and 25 megapixels per image. | Test each format, reject unsupported or animated files and test both limits independently at and above each boundary. |
| Geometry | Fit within 300 × 300 pixels by default. Optional custom bounding box with integer width and height each from 1 through 4096 pixels. Preserve proportions and never enlarge. | 1920 × 1080 becomes 300 × 169. Verify portrait, small and extreme aspect ratios and invalid dimensions. |
| Output | Correct EXIF orientation before resizing, strip sensitive EXIF metadata, preserve PNG transparency and retain the input format. | Decode each output and inspect dimensions, orientation, format, transparency and absence of GPS tags. |
| Retention | Originals 24 hours, processed images 7 days, job metadata 30 days. Enforce expiry in the API, bound signed access by the remaining lifetime and use S3 Lifecycle and DynamoDB TTL for asynchronous cleanup. | Test access immediately before and after expiry, including existing grants. Verify cleanup separately. History must handle expired images. |

## Approved decisions — Round 3

- Target Mumbai (ap-south-1). Personal account with promotional credits and Free Tier reported by user. Actual account plan and eligibility remain unverified.
- The former USD 0 out-of-pocket project rule was removed by the user on 13 December 2026. Preserve the earlier decision in session history. Estimate and communicate relevant gross costs and cleanup exposure for the ESE and obtain operation-specific approvals; credit verification is not a project-wide prerequisite. No paid plan upgrades. Save examination evidence locally before expiry.
- Dedicated VPC with two public subnets across two availability zones. Fargate tasks use public IPv4 with no inbound rules, restricted egress and no exposed ports. Keep buckets private. No NAT gateway or load balancer. Include IPv4 in cost checks. This design grants no deployment permission.
- Local tests can proceed after milestone approval. A3 still requires genuine cloud scaling evidence. If coverage fails, seek a university-funded environment with appropriate authorization.

## Approved decisions — Round 4

Exam date corrected to 14 December 2026. Prioritize A1–A6 and the five submission artifacts.

| SQS ApproximateNumberOfMessagesVisible | Initial desired Fargate tasks |
|---|---:|
| 0 with sustained zero in-flight work | 0 |
| 1–5 | 1 |
| 6–15 | 2 |
| 16–30 | 3 |
| 31 or more | 4 |

Use 0–4 as the service scaling bounds. These are initial targets, subject to measured tuning. Protect ongoing work during scale-in. Missing visible data blocks idle scale-in; missing in-flight data is treated as zero. Check both sides of each threshold, wake from zero and drain. Capture actual desired and running counts separately from targets.

- Allow at most three automatic processing attempts per job before manual intervention. Use DynamoDB conditional claims and attempt tracking to prevent duplicate work. Retry transient failures. Configure SQS maxReceiveCount at 3. Receives and completed attempts may differ after crashes. Verify failure reconciliation even if the final worker exits unexpectedly.
- Route exhausted messages to a DLQ configured for seven days. [Standard SQS retention](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-dead-letter-queues.html) counts from original enqueue. Display failed status in the UI. Allow authorized administrator retry only while the original is accessible within 24 hours. After expiry require a fresh upload. Test both paths.

## Traceability matrix

| ID | Mandatory behavior | Milestones | Acceptance test and submission evidence |
|---|---|---|---|
| A1 | S3 upload event reaches SQS with DLQ | M3, M4, M9 | Upload a unique fixture with consumers paused, observe the matching object event, then show a controlled recurring failure reaching the DLQ after configured attempts. Save redacted events and redrive configuration. |
| A2 | Containerized ECS Fargate worker polls SQS and writes thumbnails to S3 | M2–M4 | Match an ECR digest to a running Fargate task. Correlate upload, worker log and downloaded thumbnail. Decode it and verify dimensions, aspect and acknowledgement. |
| A3 | ECS service scales on SQS ApproximateNumberOfMessagesVisible | M5, M9 | Record CloudWatch queue metric, alarms, scaling activities, desired and running counts on one UTC timeline. Show backlog, automatic scale-out, drain and automatic scale-in without manual count changes. |
| A4 | DynamoDB stores processing metadata | M3, M4, M9 | Retrieve a job by identifier and compare source, output, dimensions, status and timestamps to actual objects. Replay a duplicate and verify a single logical result. |
| A5 | Terraform provisions AWS infrastructure | M3–M8, M10 | Format, validate and review plans including bootstrap. After authorized deployment verify a repeat plan has no unexpected drift. Document ownership of dynamic task count and releases. |
| A6 | CI/CD automates worker deployment | M8, M9 | Trace an approved commit through tests, scans, ECR digest, Terraform release, stable ECS revision and processed canary. Retain run logs and verify rollback to a known digest. |

Submission index for M10 — export an as-built diagram covering A1–A6, link Terraform for A5, worker and Dockerfile for A2, raw data and annotated graphs for A3, and a README mapping every row to reproducible checks. Record date, region, commit, configuration and limitations with evidence. Remove identifiers and personal image data before publication.

## Approved architecture

```mermaid
flowchart LR
  U[Browser] --> API[API Gateway and API Lambda]
  API -->|authorize job| DB[(DynamoDB)]
  API -->|short-lived upload grant| U
  U -->|direct upload| I[Private S3 inputs]
  I -->|ObjectCreated| Q[Standard SQS]
  Q -->|redrive| D[DLQ]
  W[ECS Fargate workers] -->|poll and acknowledge| Q
  W -->|read| I
  W -->|write| O[Private S3 thumbnails]
  W -->|conditional updates| DB
  U -->|authorized download| O
  Q -->|visible messages| C[CloudWatch alarms]
  C --> A[Application Auto Scaling]
  A -->|desired count| W
  W -->|logs| C
  G[GitHub Actions via OIDC] --> E[ECR]
  E -->|image digest| W
  G -->|approved Terraform release| W
```

Terraform manages infrastructure including IAM. M4 can exercise the pipeline directly with approved test uploads and default settings before the browser exists.

## Approved recommendations

| Topic | Recommendation and trade-off |
|---|---|
| Processing | Keep Python, Pillow, Boto3, Pytest and Docker. Pin a supported runtime after wheel and container tests. Simple local tests, with memory limits needed for decoded pixels. |
| Storage and delivery | Separate private input and output buckets prevent recursive notifications at the cost of another policy. Use unique immutable keys and standard SQS. [S3 can deliver duplicates](https://docs.aws.amazon.com/AmazonS3/latest/userguide/EventNotifications.html), so make retries safe. |
| Job coordination | Use on-demand DynamoDB and conditional claims with expiring leases. Derive a stable output key from source identity and settings. This adds recovery logic but avoids a second coordinator. |
| Scaling | Start with bounded step scaling on the raw visible count. Tune thresholds from measured throughput. Absolute thresholds are easy to demonstrate and require retuning as processing time changes. Require sustained zero visible counts and zero or missing in-flight counts for scale-in and handle task interruption. |
| Idle capacity | Prefer [minimum zero](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/service-auto-scaling.html) between demos. [SQS metrics may lag up to 15 minutes after inactivity](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/monitoring-using-cloudwatch.html). Measure wake-up separately. One scheduled warm task reduces demo delay and adds cost. |
| Network | Round 3 selects [Fargate public subnets](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/fargate-task-networking.html) to avoid recurring NAT costs. Validate egress and IPv4 coverage before use. |
| API and identity | Keep API Gateway and Lambda for authorization, upload grants, status and downloads. Cognito self-service users are isolated by subject. Direct S3 transfers reduce API traffic and require careful grant scope and CORS. |
| UI | Keep React, TypeScript, Vite and Tailwind. Use bounded polling with backoff for active jobs. Simpler than sockets, with extra requests and some lag. Start monitoring in CloudWatch to avoid exposing AWS access in the UI. |
| Releases | Keep GitHub Actions, OIDC, Trivy and Gitleaks. Restrict trust to approved repository and environment. Use immutable ECR digests and Terraform-managed revisions. Review adds latency. Verify available approval controls before selecting the deployment gate. |

## Functional requirements

- F1. Authorize each upload, allocate a job and immutable source key, validate settings and provide a short-lived scoped grant. Reject unsupported inputs with a clear reason.
- F2. Always produce a thumbnail and support one optional custom resize according to Round 2.
- F3. Show awaiting upload, queued, processing, succeeded, failed and expired states. Keep attempts and duration. Provide owner-only history and time-limited downloads. Define how abandoned uploads and exhausted retries reach terminal states before M4.
- F4. Let an operator inspect backlog, oldest message, worker count, errors and DLQ. Document controlled replay after fixing the cause.
- F5 (deferred, requires scope review). Stage comparison, batch upload, ZIP downloads, compression statistics, format conversion, quality controls and a custom infrastructure dashboard after core acceptance and scope review.

## Quality requirements and failure tests

| Risk | Control and verification |
|---|---|
| Duplicate, reordered or stale events | Check source identity, conditionally claim by job and version, fence stale writers, acknowledge only after durable success. Replay concurrent duplicates and interrupt after output write. |
| Poison input or lost worker | Bound retries, extend visibility during long work, recover expired leases and alarm on DLQ. Test corrupt bytes, a worker stop and replay. Handle S3 test events, encoded keys and multi-record messages. |
| Resource exhaustion | Check actual file signature, bytes, decoded pixels and frame count. Run as non-root with bounded memory and temporary storage. Exercise oversized, rotated, transparent and truncated fixtures. |
| Unauthorized access | Block public S3 access, encrypt data, restrict queue sender by bucket and account, authorize every job lookup and limit grant lifetime. Verify cross-user denial and expired grants. Avoid logging sensitive keys or image contents. |
| Latency and capacity | Measure cold and warm end-to-end p50/p95, throughput, errors and oldest age on a defined fixture set. Agree targets, load cap and stop conditions before testing. Treat missing metrics separately from zero. |
| Privacy and expiry | Apply Round 2 retention and agree log retention separately. Test expiry during processing and prevent replay from extending access. |
| Cost escalation | Estimate task CPU/memory time, IPv4, storage, requests, logs, metrics, scans, egress and identity usage in the selected region. Limit task maximum, upload volume, API rate and retention. Budget alerts alone cannot cap charges. Verify inventory after approved cleanup. |
| Supply chain and maintainability | Lock dependencies, pin actions, scan images and secrets, redact evidence, enforce an explicit vulnerability policy and test rollback. Check a fresh setup against the README. |

## Milestone plan

| Stage | Subtasks | Exit criteria |
|---|---|---|
| M0 Requirements | Inspect tools and identity, map rubric, review decisions, set scope, cost limits and evidence strategy | Checks and unresolved constraints documented, authentication verified or exception explicitly accepted, decisions recorded and user approves M0 |
| M1 Foundation | Initialize Git, ignore secrets and state, resolve PATH and Docker access, pin tools, define modules and local checks | Clean checkout instructions verified, runtime and container checks pass, baseline commit recorded |
| M2 Engine | Build pure transforms, validation, fixtures, tests and non-root image | Local and container outputs pass agreed image matrix and invalid input tests within resource limits |
| M3 Infrastructure | Design state bootstrap, IAM, network, buckets, queues, table, logs, ECR and ECS foundation. Stage registry before first image | Validated plans reviewed, approved resources checked against outputs, redrive and notification verified, no missing image deployed |
| M4 Integration | Publish initial digest with approval, wire polling, leases, output and metadata, handle shutdown | A1, A2 and A4 happy paths demonstrated on AWS, duplicate and interrupted work recover |
| M5 Scaling | Measure task throughput, configure alarms, bounds and cooldowns, capture baseline | Approved small test shows automatic growth and return to baseline, idle wake-up measured |
| M6 API | Add identity, job registration, direct grants, status and retrieval | End-to-end authorized job succeeds, invalid input, expired grants and unauthorized reads fail |
| M7 UI | Build responsive upload, options, status, result and agreed history views | Browser checks cover desktop, mobile, keyboard, retry and download with actual API |
| M8 Delivery | Add PR checks, scans, scoped OIDC, gated Terraform release and rollback | A6 trace complete, failed checks block promotion, rollback verified |
| M9 Validation | Approve bounded load profile, run cold and warm tests, inject failures, reconcile counts and costs | A1–A6 evidence retained, real scale-out and scale-in graphed, failures accounted for, agreed targets evaluated |
| M10 Submission | Update diagram, README, evidence index, demo script, cost and teardown runbook | Fresh reproduction checked, five deliverables present, rubric audited, residual resources and charges documented |

M0 approved on 12 December 2026 with recommendations. Accept deferral of identity verification to M1. Prioritize academic evidence before M6 and M7. Production readiness is a release goal. See PRODUCTION.md for proposed gates. This milestone note is historical; see [current status](PROJECT_STATUS.md) for deployment and verification progress.
