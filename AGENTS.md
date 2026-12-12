# CloudPixels project instructions

UC15 | Event-Driven, Scalable Image Processing Microservice | Units 1, 4, 5 | CO1, CO4, CO5

Read docs/PROJECT_STATUS.md and docs/REQUIREMENTS.md before work. Resume the active milestone. Update status with decisions, checks, evidence, blockers and next action each session. Keep proposals separate from approved scope. Ask small rounds of questions with recommendations and trade-offs. Record significant decisions and rationale. Obtain explicit M0 approval before M1. During M0 only inspect and document. No code, installation, Git initialization or cloud changes.

## Fixed requirements

- S3 uploads notify standard SQS with a DLQ. A Docker worker on ECS Fargate polls SQS and writes thumbnails to S3. Store processing metadata in DynamoDB. Use ECR, IAM, CloudWatch and ECS Service Auto Scaling driven by SQS ApproximateNumberOfMessagesVisible.
- Terraform is the infrastructure source of truth. Automate worker deployment through CI/CD. Lambda may serve API operations only. Keep the academic pipeline independently demonstrable.
- Deliver the architecture diagram, Terraform, worker source and Dockerfile, genuine scaling evidence under load and a complete README. Never fabricate metrics, tests or deployment outcomes.

## Operating rules

- Hard limit of USD 0 out of pocket. No paid plan upgrades or automatic upgrade triggers. Verify plan, service eligibility, remaining credit, expiry and total exposure before any cloud change or test. Credits and alarms alone cannot guarantee zero spend. If charges are possible, stay local and flag the AWS evidence gap. Target ap-south-1.

- Read-only AWS CLI inspection is permitted. Never print credentials, tokens, signed URLs or private data. Keep state, plans, secrets and machine configuration out of Git. Use least privilege, temporary credentials and separate runtime, execution and deployment roles.
- Before provisioning, IAM changes, Terraform apply, cloud load tests or deletion, explain the exact operation, account, region, estimated costs and risks. Show the reviewed Terraform plan where applicable. Wait for explicit user approval and any required account owner authorization. Recheck identity and scope before execution. Repeat for changed plans and cleanup. Enforce these gates in CI. Never modify unrelated resources.
- Minimize recurring spend. Avoid unnecessary NAT gateways, load balancers and idle services. Assume billable usage. No paid third-party APIs or subscriptions.
- Keep modules small. Test failure paths and verify each acceptance criterion before marking complete. Preserve user changes. From M1 use focused Git commits. Never push without explicit approval.
