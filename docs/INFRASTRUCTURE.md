# CloudPixels infrastructure review

The recorded deployment uses Mumbai (`ap-south-1`) and separate state for bootstrap, registry, pipeline and app. The backend templates support account restrictions and locking. See [current status](PROJECT_STATUS.md) for what has been deployed and [release operations](RELEASE.md) for credentials, approvals and cleanup. Keep machine-specific configuration, state and plans outside Git. Do not use the default profile for this project.

## Operator access

The standalone [access stage](../infra/access) is for an owner who lacks a delegated identity. Review the specific account and plan before authorizing any change. It creates one IAM user and attaches [SignInLocalDevelopmentAccess](https://docs.aws.amazon.com/aws-managed-policy/latest/reference/SignInLocalDevelopmentAccess.html). Review the current managed policy version before applying because AWS can change it. IAM is global. The provider uses Mumbai and requires one approved account. Keep local state encrypted and access controlled.

This stage grants no resource management permissions. It creates no login profile or access key. After a separate review the owner can set a private console password and enroll MFA directly in AWS, then use temporary CLI sessions. Verify the new identity before reviewing any additional role. Never share passwords or MFA codes. Do not use the root session for routine deployments. Deactivation, policy removal and deletion require separate authorization.

## State bucket permissions and cost

The [optional bootstrap role](../infra/access/bootstrap.tf) defaults to off. The proposed access plan takes a private environment prefix and an explicit RFC3339 start time. Only the operator can assume the role. Both trust and access expire one hour after the start. Only bucket configuration is in scope. No state objects, IAM administration, application deployment or OIDC setup belong in this step.

Before activation, confirm a new, unused bucket name. Review the role plan and bucket plan separately. The [S3 permissions](https://docs.aws.amazon.com/AmazonS3/latest/userguide/using-with-s3-policy-actions.html) allow bucket policy and public access block changes, which could persist beyond the role window. Apply only the reviewed configuration, verify the TLS denial, encryption, versioning and all public access blocks, and inspect the resulting policy before storing anything. Stop on unexpected resources or denied provider reads. Time limits do not prevent policies from granting persistent access. Removing the role and migrating state each require separate approval.

**Illustrative USD estimate for Mumbai state storage only.** The [regional AWS S3 price list](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonS3/current/ap-south-1/index.json) published 10 December 2026 gives the following first-tier rates. The scenario includes later state activity.

| Usage assumption | Unit price | USD |
|---|---:|---:|
| 0.1 GB-month of S3 Standard including retained versions | 0.025 per GB-month | 0.0025 |
| 200 Tier 1 requests | 0.000005 per request | 0.0010 |
| 1,000 Tier 2 requests | 0.0000004 per request | 0.0004 |
| Total before credits and taxes | | 0.0039 |

This estimate assumes no chargeable transfer, additional services or excess requests. It is not a spending cap. Versions accrue storage until removed. Review actual inventory, usage and cleanup exposure and communicate the estimated costs before requesting operation-specific approval.

## Stage ownership and future change review

1. **State storage** — Review [bootstrap](../infra/bootstrap) independently. Its initial state would need encrypted, access-controlled local storage until the private versioned bucket is verified. Then migrate under separate approval to an encrypted S3 backend with native locking (`use_lockfile = true`). Use distinct keys for bootstrap, registry and pipeline. Verify state lineage and a clean follow-up plan after migration. Limit lock deletion to the corresponding lock object. Retain recovery copies securely. Version storage, requests, recovery and eventual deletion need cost review. The bucket has a destruction guard.
2. **Registry** — [Registry](../infra/registry) owns a private repository with immutable tags. Use the same unique environment name for all stages. A future approved publisher must build the Docker runtime stage with a real poller, scan it, publish a unique tag and record its repository digest. Preserve the previous known-good digest for rollback. Neither task role can publish.
3. **Foundation** — [Pipeline](../infra/pipeline) creates the image buckets, notification, queues, jobs table, network, roles and cluster. A null release skips image lookup, logging, task definition and service. Do not upload fixtures before the consumer and test budget are approved.
4. **Worker release** — Explicitly select an existing repository digest and approved log retention. The configuration looks up the digest in ECR and initializes a Fargate service at zero. Terraform owns revisions. M5 scaling must own subsequent desired counts. Once released, **omitting the release would propose deletion** of the service and logs. Reject such plans outside separately reviewed cleanup. Roll back by reviewing a release with the previous digest. A zero-task service cannot demonstrate health without an approved canary.

Each stage needs current identity, owner authorization and review of the exact plan, estimated costs, risks and cleanup. Stop on any changed plan. The latest reported setup has automatic CD enabled; its first live verification remains pending. See [delivery](DELIVERY.md). There is no automatic teardown.

## Review points

- The two public subnets share an internet gateway route. Only the task requests a public IPv4 address. The security group permits outbound TCP 443 to any IPv4 destination and no inbound rules. This restricts ports but does not restrict destinations to AWS. Review IPv4 costs and egress before deployment. See [Fargate networking](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/fargate-task-networking.html).
- The execution role pulls the worker image and creates log streams. The runtime role consumes the work queue, reads inputs, writes outputs and gets or updates job records. Both trust ECS tasks with account and region conditions. Verify actual denials separately, including DLQ access, output deletion and unrelated resources. See [ECS task roles](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/task-iam-roles.html).
- Proposed task sizing is 0.5 vCPU and 1 GiB. The local image tests exclude the queue client and heartbeat. Measure with the complete worker. The recorded deployed worker uses seven-day log retention; production retention is undecided.

## M5 scaling and verification

[Scaling configuration](../infra/pipeline/scaling.tf) requires both a digest release and explicit `enable_scaling`. It defaults off. Enabling it adds an Application Auto Scaling target, two policies and three CloudWatch alarms. The switch is a staging control. It grants no approval and cannot guarantee zero spend. Disabling it on a running service removes control of desired count and can leave tasks running. Always verify actual service counts during approved cleanup.

| Work queue observation | Configured action |
|---|---|
| 1–5 visible | Request 1 task |
| 6–15 visible | Request 2 tasks |
| 16–30 visible | Request 3 tasks |
| 31 or more visible | Request 4 tasks |
| Visible maximum zero and in-flight maximum zero or missing for three consecutive one-minute periods | Request 0 tasks |
| Missing visible data or positive in-flight count | No idle action |

The backlog alarm uses the one-minute maximum and a threshold of one. [Step scaling](https://docs.aws.amazon.com/autoscaling/application/userguide/step-scaling-policy-overview.html) uses offsets from that threshold, so the lower bounds are 0, 5, 15 and 30. The positive steps use exact capacity. A lower positive target can be below current demand for running tasks. Track requested and running capacity separately. The proposed cooldowns are 60 seconds for backlog and 180 seconds for idle.

The idle expression fills missing visible data with one and missing in-flight data with zero. A missing in-flight sample can therefore permit scale-in when no waiting messages are observed, even if work is in flight. Task protection protects active jobs when it is effective. Verify [CloudWatch data](https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/using-metric-math.html) timestamps and task protection during a live test. The separate DLQ alarm observes visible failures. It has no notification recipient or scaling action.

The runtime requires the [ECS agent protection endpoint](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/task-scale-in-protection-endpoint.html) supplied via `ECS_AGENT_URI`. The worker requests five minutes of protection before claiming work, checks for renewal during heartbeats and between records, refreshes after two minutes and clears protection after processing and acknowledgement. A rejected request defers processing and consumes a queue receive. A failed clear can delay shutdown until expiry. Verify agent support and the cluster-scoped task role before any live demonstration.

### Local checks and evidence limits

For reproducible Terraform formatting, backend-disabled initialization, validation and mock tests across all stages, including app ZIP fixtures, follow the [Terraform CI job](../.github/workflows/checks.yml). The pipeline mock tests inspect the configured target, steps at 0, 1, 5, 6, 15, 16, 30, 31 and 999 messages, idle expression, action wiring and DLQ selection. They do not execute CloudWatch evaluation. The Python tests exercise protection with a simulated agent.

After local setup, run `.\.venv\Scripts\python.exe -m tests.local_baseline` in PowerShell. The script times 20 serial calls after one warm-up with a repeated 1920 × 1080 synthetic PNG and distinct keys. Its wall-clock samples include local transforms and mock adapters. They exclude real queue waits, network, ECS protection and task startup. Do not use these samples as Fargate capacity or A3 results.

For authorized A3 evidence, agree a maximum fixture count, elapsed time, abort conditions and cleanup authority first. Capture one UTC timeline with queue samples, alarm transitions, scaling activity, desired and running counts, first completion and drain time. Include a wake from zero, both sides of every boundary and a protected in-flight job. Record absent samples as unknown. No manual desired-count changes are allowed in the evidence window.

## Proposed M4 recovery rules

- For abandoned uploads, check the immutable input after the upload deadline. Queue reconciliation for an existing valid object if notification was missed. Expire a missing upload with a conditional update. Treat access failures as unknown and retry.
- Fence each claim with an attempt identifier and lease deadline. A recovering worker must preserve the original expiry and output identity. Conditional writes must reject stale completion and cap automatic claims at three.
- Reconcile expired final leases and DLQ messages independently of active workers. Mark unresolved jobs failed only after checking durable completion and live claims. Preserve DLQ evidence and require an authorized administrator for retry inside the original access window.
- The owner and execution schedule for reconciliation are open. A zero-task service cannot reconcile itself while idle. Test these transitions locally before choosing any extra infrastructure.
