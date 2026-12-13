# M8 delivery review

## Checks implemented locally

[CloudPixels checks](../.github/workflows/checks.yml) targets pull requests into main and pushes to main. It grants read-only repository contents access, disables persisted checkout credentials and uses no AWS secrets, OIDC permission, deployment environment or publishing step. There is no cloud release path in this workflow.

| Job | Expected result |
|---|---|
| source | Validate Actions YAML with actionlint and scan full fetched Git history with redacted Gitleaks output. SHA-256 checks precede tool extraction. |
| worker | Run pytest offline as a non-root user under the README limits. Check the final image separately for image codecs, trusted CAs, non-root execution, missing configuration and absence of packaging and test tools. Scan the saved worker image with digest-pinned Trivy. |
| app | Run API and UI server tests and import the packaged Lambda handlers. |
| frontend | Install locked dependencies and build the TypeScript UI. |
| terraform | Check formatting, initialize without backends using read-only provider locks, validate and run mock tests for access, bootstrap, registry, pipeline and app. |

Proposed initial policy enforced by the workflow file means any high or critical vulnerability blocks the worker check, including findings without a fix. Tool or database download failures also fail the job. Review distribution advisories and affected code before changing this policy. A passing workflow becomes a merge requirement only after the repository owner configures and verifies branch rules. Hosted CI passed on 301587a. Required-check enforcement remains open.

## Runtime verification

The [Dockerfile](../Dockerfile) pins CPython 3.14.10 on Alpine 3.24 by digest and pins OS fixes from the same distribution. Maintain those pins alongside the base digest. If the repository retires a revision, review its replacement and rebuild. Keep the full Alpine package database for scanning. The worker copies the filesystem after removing pip and ensurepip. Test tools are installed in a separate stage. The test image inherits the worker filesystem and adds those tools.

After the README container tests, check the actual runtime in PowerShell. This uses a local image and does not contact AWS.

```powershell
docker build --target worker -t cloudpixels-worker-m8:local .
Get-Content tests/runtime_check.py -Raw | docker run --rm -i --network none --read-only --cap-drop ALL --security-opt no-new-privileges cloudpixels-worker-m8:local python -
```

Review Trivy's detected OS, package counts and database timestamp. A missing package inventory or unknown distribution requires investigation even if the scan returns zero. Run the workflow scan on each candidate. Keep the high and critical gate in force and review lower-severity findings separately.

Keep raw reports, plans, state and image archives out of Git. Record the source revision, platform, scanner version, database timestamp, image digest, tests and sanitized findings when collecting approved evidence. A Docker image ID alone does not identify the registry manifest.

## Publisher role design

The [optional publisher](../infra/registry/publisher.tf) is disabled when the registry's `publisher` input is null. Keep it null until the account owner approves a reviewed plan and the GitHub controls are verified. The module expects an existing GitHub OIDC provider in the approved account. It does not manage that shared provider.

The proposed protected environment is `cloudpixels-publish`. Before activation, verify the actual [immutable subject format](https://docs.github.com/en/actions/reference/security/oidc) and numeric owner and repository IDs through trusted metadata. The subject includes the environment, so enforce the main-only branch restriction in GitHub. Require an independent reviewer. Stop if the subject or environment protection differs. Never print a token to verify it.

The role follows [AWS ECR push permissions](https://docs.aws.amazon.com/AmazonECR/latest/userguide/image-push-iam.html). Registry authentication and the read-only Free plan check use wildcard resources. Upload and manifest access target the single worker repository. Do not use this role to apply Terraform, manage IAM or deploy ECS. No job in the checks workflow can request an OIDC token.

## Release and rollback controls

See the [worker release runbook](RELEASE.md) for the separate, default-off workflow that follows successful main checks. Publication and rollout each wait for independent approval.

1. Protect main and review changes to workflows, roles and Terraform. Require all five checks on the exact release revision. Verify a failing fixture blocks promotion in an isolated PR. Never run untrusted PR code in a privileged release job.
2. Confirm owner authorization, temporary credential source, intended AWS account and Mumbai region. Estimate and communicate gross exposure and cleanup costs; recheck scope before each operation. The existing disabled release workflow currently enforces additional credit and zero-spend checks; changing that code requires separate review.
3. Verify [protected environments](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments) support the required reviewers, self-review restrictions and main-only access. Restrict [AWS OIDC trust](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws) to the exact repository and environment subject and STS audience. Use separate minimal publisher, planning and deployment permissions. No trust wildcard for forks or branches.
4. After approval for the exact publication, scan and push the same immutable worker image to the dedicated ECR repository. Resolve and record the registry digest. Verify it belongs to the approved repository and commit.
5. Generate a private saved Terraform plan with locked state and the approved digest. Bind approval to the account, region, revision, image, cost review and plan checksum. Present the redacted changes to the owner. Reject stale plans, changed inputs, unexpected deletion and unapproved IAM changes. Recheck identity and apply only the reviewed plan after explicit approval.
6. Record the ECS revision, deployment status and actual running digest. A zero-task service needs an approved canary to demonstrate processing. Correlate a synthetic upload, acknowledgement, decoded result, metadata and eventual drain. Retain a UTC timeline.
7. To roll back, select a previously verified digest and repeat review and approval for a new plan. Preserve scaling ownership and active work. Verify the same canary and record the outcome. Cleanup needs a separate inventory, cost review and explicit approval.

A6 remains open until there is a real approved release, verified blocked promotion and rollback evidence.
