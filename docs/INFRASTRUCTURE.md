# CloudPixels infrastructure review

Local design only. No plan or deployment is authorized. These modules still need deployment roots with an explicit Mumbai provider, an approved account allowlist, temporary credentials, state locking and a separate deployment role. Keep machine-specific configuration, state and plans outside Git. Do not use the default profile for this project.

## Proposed sequence for review

1. **State storage** — Review [bootstrap](../infra/bootstrap) independently. Its initial state would need encrypted, access-controlled local storage until the private versioned bucket is verified. Then migrate under separate approval to an encrypted S3 backend with native locking (`use_lockfile = true`). Use distinct keys for bootstrap, registry and pipeline. Verify state lineage and a clean follow-up plan after migration. Limit lock deletion to the corresponding lock object. Retain recovery copies securely. Version storage, requests, recovery and eventual deletion need cost review. The bucket has a destruction guard.
2. **Registry** — [Registry](../infra/registry) owns a private repository with immutable tags. Use the same unique environment name for all stages. A future approved publisher must build the Docker runtime stage with a real poller, scan it, publish a unique tag and record its repository digest. Preserve the previous known-good digest for rollback. Neither task role can publish.
3. **Foundation** — [Pipeline](../infra/pipeline) creates the image buckets, notification, queues, jobs table, network, roles and cluster. A null release skips image lookup, logging, task definition and service. Do not upload fixtures before the consumer and test budget are approved.
4. **Worker release** — Explicitly select an existing repository digest and approved log retention. The configuration looks up the digest in ECR and initializes a Fargate service at zero. Terraform owns revisions. M5 scaling must own subsequent desired counts. Once released, **omitting the release would propose deletion** of the service and logs. Reject such plans outside separately reviewed cleanup. Roll back by reviewing a release with the previous digest. A zero-task service cannot demonstrate health without an approved canary.

Each stage needs current identity, owner authorization, verified zero personal exposure and review of the exact plan, costs, risks and cleanup. Stop on any changed plan. No CI release or automatic teardown is configured.

## Review points

- The two public subnets share an internet gateway route. Only the task requests a public IPv4 address. The security group permits outbound TCP 443 to any IPv4 destination and no inbound rules. This restricts ports but does not restrict destinations to AWS. Review IPv4 costs and egress before deployment. See [Fargate networking](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/fargate-task-networking.html).
- The execution role pulls the worker image and creates log streams. The runtime role consumes the work queue, reads inputs, writes outputs and gets or updates job records. Both trust ECS tasks with account and region conditions. Verify actual denials separately, including DLQ access, output deletion and unrelated resources. See [ECS task roles](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/task-iam-roles.html).
- Proposed task sizing is 0.5 vCPU and 1 GiB. The local image tests exclude the queue client and heartbeat. Measure with the complete worker. The seven-day log setting in tests is synthetic. Production retention is undecided.

## Proposed M4 recovery rules

- For abandoned uploads, check the immutable input after the upload deadline. Queue reconciliation for an existing valid object if notification was missed. Expire a missing upload with a conditional update. Treat access failures as unknown and retry.
- Fence each claim with an attempt identifier and lease deadline. A recovering worker must preserve the original expiry and output identity. Conditional writes must reject stale completion and cap automatic claims at three.
- Reconcile expired final leases and DLQ messages independently of active workers. Mark unresolved jobs failed only after checking durable completion and live claims. Preserve DLQ evidence and require an authorized administrator for retry inside the original access window.
- The owner and execution schedule for reconciliation are open. A zero-task service cannot reconcile itself while idle. Test these transitions locally before choosing any extra infrastructure.
