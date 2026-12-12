# Releasing the worker

[CloudPixels release](../.github/workflows/release.yml) is manual and disabled by default. The repository variable `CLOUDPIXELS_CD_ENABLED` must equal `true`. Keep it unset while any prerequisite is open. This path has only local and mocked evidence. A release has two distinct operations, publication and promotion. Each requires its own authorization.

## Owner setup before activation

1. Verify the intended account with temporary, delegated credentials. Never use root for deployment. Confirm Mumbai service eligibility, Free plan status, credit amount and expiry, automatic upgrade exclusions and zero personal liability through cleanup. Include concurrent usage, retained versions, request volume, image storage, compute time, IPv4, logs, alarms, networking and retries in the gross estimate. Unbounded uploads or runtime invalidate a finite budget. If any charge can reach the user, stop. Obtain the user's and account owner's explicit approval for each exact operation after showing account, region, costs, rollback risks and the redacted plan.
2. Protect main with required code review and the source, worker and terraform checks. Restrict workflow changes. Configure `cloudpixels-publish` and `cloudpixels-deploy` with a single custom branch policy for main, independent required reviewers, no self-approval and no administrator bypass. Restrict environment secret administration to the owner. Verify the actual OIDC subject matches the numeric repository and owner IDs in Terraform. Test denial of a failed check, a fork and a non-main branch before trusting the setup.
3. In a private clean copy of each [infrastructure stage](INFRASTRUCTURE.md), use Terraform 1.15.8, locked providers and temporary credentials from the environment. Copy the stage's `backend.tf.template` to `backend.tf` in this copy only. Supply `approved_account` and `name` as private input variables. Initialize the backend with the exact `bucket` of `<name>-state` and `allowed_account_ids` containing only that account. Use the default workspace. Never embed profiles or credentials in plans. For the initial bootstrap only, use `local.tf.template` instead on encrypted storage. Separately authorize migration to the versioned, locked S3 backend. Inspect each saved plan and recheck identity immediately before applying that exact file.
4. If the GitHub issuer is absent, review a separate bootstrap plan setting `github_provider_account` to the verified account. Keep this value for subsequent plans. If an approved issuer already exists, leave the input null. Review registry creation and the `publisher` input separately. Verify immutable tags, issuer, audience and trust. The deployer stays off until independently approved via `enable_deployer`. Never grant either role general infrastructure or IAM administration. Registering task definitions and writing pipeline state remain sensitive permissions.
5. Review and provision the pipeline foundation with a null release and scaling off. Publish a worker using the operation below. A separate operator plan must create the initial service with the verified digest, finite log retention, zero desired tasks and scaling off. The routine workflow rejects initial creation. Verify the actual state, service, log group and image. Scaling, load, canary and cleanup require separate plans or explicit scope and approvals.

## One dispatch per approval

Dispatch on current protected main. While the job waits for review, the owner sets the environment secret `RELEASE_APPROVAL` to a fresh private JSON object matching this run. Never paste authorization, plans or credentials in logs, issues or Git. The reviewer compares it with the private approval record before unlocking the job. No reruns. Remove the secret after use.

| Fields | Required evidence |
|---|---|
| `operation`, `commit`, `run_id` | Exact dispatch choice, full main SHA and decimal run ID as a string |
| `name`, `account`, `region` | Approved CloudPixels prefix, 12-digit account string and `ap-south-1` |
| `expires`, `cleanup_by`, `credits_expire` | ISO timestamps with UTC offsets, strictly increasing. Approval expires within one hour. Allow time for cleanup before either expiry of coverage. |
| `estimated_usd`, `max_total_usd` | Positive gross estimate and conservative aggregate upper bound including existing exposure. Remaining USD credits must exceed both. |
| `user_approved`, `owner_approved`, `eligible`, `no_upgrade`, `zero_personal_cost`, `cleanup_and_risks_reviewed` | Boolean attestations only after independent verification. Never infer these from remaining credits. |
| `image_commit`, `digest`, `plan_sha256`, `version` | Promotion only. Full image source SHA, ECR sha256 digest, lowercase saved-plan SHA-256 hex and non-null S3 version ID |
| `previously_verified` | Rollback only. Verify the prior digest against known-good evidence before attesting true. |

**Publish** builds, smoke tests and scans the runtime, pushes the same image as `git-<commit>` and checks the registry digest. On an interrupted push, reconcile the immutable tag before retrying.

**Rollout** uses the current commit's published digest. A delegated planner prepares a fresh saved binary plan in a private Linux x86-64 checkout at the dispatch SHA. Keep the same backend, Terraform version, provider locks, log retention and scaling inputs. Review the redacted diff and cost impact privately. Only a task replacement followed by a service revision update is allowed. The old revision is deregistered. Separately authorize storage of this exact plan in the versioned state bucket under `reviewed/<commit>/<plan_sha256>.tfplan`. Record the returned version. Retain sensitive versions only under a reviewed retention and cleanup plan. The workflow downloads that version, verifies its checksum, checks the plan, rechecks identity and coverage, and applies that file with locking. Never substitute a new plan on failure.

**Rollback** follows the same process on current main with a new plan and an earlier verified image commit. If apply or stabilization fails, pause releases and privately reconcile the state lock, state serial, task revisions and service events. Changes may already have occurred. Never force-unlock or retry blindly.

Service stability and a configured image prove only configuration. Record running task digests and an approved synthetic end-to-end result separately. A zero-task service supplies no processing or scaling evidence.

## Offline verification

Run `python -m unittest discover -s ci` and the checks in [delivery review](DELIVERY.md). The synthetic fixtures exercise denial cases and a mocked saved-plan application. They cannot establish live IAM permissions, backend access, hosted environment enforcement or the exact shape of a provider-generated release diff. Investigate any rejected plan privately. Do not loosen the gate to bypass review.
