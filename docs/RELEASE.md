# Release and operations runbook

[Delivery](DELIVERY.md) is the authoritative description of CI, automatic component selection, OIDC and plan checks. The latest reported setup has CD enabled; live automatic delivery and rollback remain unverified in the recorded evidence. The manual [rollback workflow](../.github/workflows/release.yml) is a recovery path, not a second automatic publisher. There is no per-run approval secret or required GitHub reviewer in the current demo workflow.

## Before an authorized release

Confirm the intended account, `ap-south-1`, main-only environments, actual role assumption, public app variables, exact commit, role scope and state/lock access. Estimate relevant Fargate, IPv4, ECR, S3, requests, logging, networking and cleanup costs and agree an abort/cleanup owner. Obtain the applicable owner and operation approvals under [project rules](../AGENTS.md); automatic delivery requires an agreed activation scope. Do not print tokens, signed URLs, raw plans or state.

Follow the [delivery workflow](../.github/workflows/delivery.yml) run for the exact commit. Confirm checks pass, only intended components are selected, and plan validation accepts only the intended update. Plans are generated and applied with locking by the delivery helpers. Investigate any failed or unexpected plan rather than weakening its checks. ECR commit tags are immutable: reconcile a tag and its digest before retrying a failed publication. For frontend publication retain the prior index version and assets until recovery and cleanup are reviewed.

## Worker verification and rollback

Record the registry manifest digest, ECS task definition, actual running task digest, synthetic job result, output dimensions and checksum, and UTC timestamps. A zero-task service demonstrates only configuration. Capture sanitized, shareable evidence without credentials, object grants or personal data.

Before rollback, the selected digest must have a service-specific, durable known-good record. The gate checks the record before generating a fresh plan; [rollback evidence](ROLLBACK_EVIDENCE.md) explains record trust, retention and outstanding protections. The configured rollback can be dispatched manually on main; it uses the same locked, validated worker plan path. After any failed apply or stabilization, inspect state, lock and ECS service before considering recovery; never force-unlock or retry blindly. Verify running digest and processing after recovery. A real rollback remains unverified.

## Cleanup

Inventory the account, region and all app, pipeline, registry, bootstrap and state resources before requesting a separate cleanup approval. Include retained S3 object versions, synthetic inputs/outputs, DynamoDB jobs and TTL, ECR images, CloudWatch logs, queue/DLQ contents, public IPv4 and state/lock objects. Estimate ongoing and deletion costs. Preserve approved evidence, verify no work is in flight, and account for scaling and possible resource recreation before deleting anything. Review fresh Terraform destroy plans by stage and scope; retain state and backups until dependencies are reconciled. Cleanup is not automatic.

## Offline verification

`python3 -m unittest discover -s ci` includes mocked selection, plan and rollback gates. These tests do not assume roles, run Terraform against AWS, publish images or prove rollback.
