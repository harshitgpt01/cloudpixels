# Releasing the worker

The worker pipeline requires verified zero personal exposure through cleanup, current plan and credit checks, and operation-specific user and owner approval. Keep releases disabled if any of those conditions are unresolved.

[CloudPixels release](../.github/workflows/release.yml) is disabled by default. Keep the repository variable `CLOUDPIXELS_CD_ENABLED` unset until setup and activation are separately approved. This pipeline covers the ECS worker. Frontend and Lambda publication remain separate.

## Automatic release sequence

1. A push to protected main runs [CloudPixels checks](../.github/workflows/checks.yml). After a successful [workflow_run](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#workflow_run), preflight checks the triggering workflow path, original repository, branch, first attempt, exact current SHA and all five job conclusions. No upstream artifacts or caches are consumed. Both protected environments must exist before publication.
2. The [worker operation](../.github/workflows/worker-operation.yml) waits for publication review. Use the **release run ID**, separate from the upstream checks run ID. Verify that this commit needs a worker release before approval. Decline unnecessary releases, including documentation-only updates. Approve only the reviewed publication scope and cost.
3. The job rebuilds, tests and scans the worker, obtains short-lived OIDC credentials and publishes the verified image. Its summary records the manifest digest. The rollout job starts automatically with this digest and waits for separate deployment review. No second dispatch is required.
4. Prepare and review the exact private rollout plan as described below. Use the same release run ID and commit, a new environment-specific approval, and the exact published digest. A missing or different digest blocks the rollout. Stop if the worker image is unchanged or anything outside the release scope would change. A new main commit invalidates pending authorizations.
5. After approval the job applies the saved plan and checks ECS. Retain the checks and release links, commit, digest, stable revision and observed counts. Zero tasks verify configuration only. A separate approved canary and rollback are required for A6.

Manual dispatch remains available for individually approved publication, rollout or rollback. This route runs the checks again. Never reuse an old approval. If an image was already published, reconcile the immutable tag before requesting a manual rollout. Never republish that tag.

## Owner setup before activation

1. Verify the intended account with temporary, delegated credentials. Never use root for deployment. Include concurrent usage, retained versions, request volume, image storage, compute time, IPv4, logs, alarms, networking and retries in the gross estimate. Unbounded uploads or runtime invalidate a finite budget. Obtain the user's and account owner's explicit approval for each exact operation after showing account, region, costs, rollback risks and the redacted plan. The disabled workflow additionally enforces the legacy credit gates listed below.
2. Protect main with required code review and the source, worker, app, frontend and terraform checks. Restrict workflow changes. Configure `cloudpixels-publish` and `cloudpixels-deploy` with a single custom branch policy for main, independent required reviewers, no self-approval and no administrator bypass. Restrict environment secret administration to the owner. Verify the actual OIDC subject matches the numeric repository and owner IDs in Terraform. Test denial of a failed check, a fork and a non-main branch before trusting the setup.
3. In a private clean copy of each [infrastructure stage](INFRASTRUCTURE.md), use Terraform 1.15.8, locked providers and temporary credentials from the environment. Copy the stage's `backend.tf.template` to `backend.tf` in this copy only. Supply `approved_account` and `name` as private input variables. Initialize the backend with the exact `bucket` of `<name>-state` and `allowed_account_ids` containing only that account. Use the default workspace. Never embed profiles or credentials in plans. For the initial bootstrap only, use `local.tf.template` instead on encrypted storage. Separately authorize migration to the versioned, locked S3 backend. Inspect each saved plan and recheck identity immediately before applying that exact file.
4. If the GitHub issuer is absent, review a separate bootstrap plan setting `github_provider_account` to the verified account. Keep this value for subsequent plans. If an approved issuer already exists, leave the input null. Review registry creation and the `publisher` input separately. Verify immutable tags, issuer, audience and trust. The deployer stays off until independently approved via `enable_deployer`. Never grant either role general infrastructure or IAM administration. Registering task definitions and writing pipeline state remain sensitive permissions.
5. Review and provision the pipeline foundation with a null release and scaling off. Publish a worker using the operation below. A separate operator plan must create the initial service with the verified digest, finite log retention, zero desired tasks and scaling off. The routine workflow rejects initial creation. Verify the actual state, service, log group and image. Scaling, load, canary and cleanup require separate plans or explicit scope and approvals.

## One approval per operation

While each job waits for review, the owner sets its [environment secret](https://docs.github.com/en/actions/how-tos/reuse-automations/reuse-workflows) `RELEASE_APPROVAL` to a fresh private JSON object matching this run and operation. Never paste authorization, plans or credentials in logs, issues or Git. The reviewer compares it with the private approval record before unlocking the job. No reruns. Remove the secret after use.

| Fields | Required evidence |
|---|---|
| `operation`, `commit`, `run_id` | Exact dispatch choice, full main SHA and decimal run ID as a string |
| `name`, `account`, `region` | Approved CloudPixels prefix, 12-digit account string and `ap-south-1` |
| `expires`, `cleanup_by`, `credits_expire` | ISO timestamps with UTC offsets, strictly increasing. Approval expires within one hour. Allow time for cleanup before either expiry of coverage. |
| `estimated_usd`, `max_total_usd` | Positive gross estimate and conservative aggregate upper bound including existing exposure. Remaining USD credits must exceed both. |
| `user_approved`, `owner_approved`, `eligible`, `no_upgrade`, `zero_personal_cost`, `cleanup_and_risks_reviewed` | Boolean attestations only after independent verification. Never infer these from remaining credits. |
| `image_commit`, `digest`, `plan_sha256`, `version` | Promotion only. Full image source SHA, ECR sha256 digest, lowercase saved-plan SHA-256 hex and non-null S3 version ID |
| `previously_verified` | Rollback only. Verify the prior digest against known-good evidence before attesting true. |

**Publish** builds, smoke tests and scans the runtime, pushes the same image as `git-<commit>` and checks the registry digest. The release build targets Linux amd64 and disables inline provenance attestations to keep one image manifest. The gate rejects an image index because its digest can differ from the platform manifest reported by ECS. On an interrupted push, reconcile the immutable tag before retrying.

**Rollout** uses the current commit's published digest. A delegated planner prepares a fresh saved binary plan in a private Linux x86-64 checkout at the dispatch SHA. Keep the same backend, Terraform version, provider locks, log retention and scaling inputs. Review the redacted diff and cost impact privately. Only a task replacement followed by a service revision update is allowed. The old revision is deregistered. Separately authorize storage of this exact plan in the versioned state bucket under `reviewed/<commit>/<plan_sha256>.tfplan`. Record the returned version. Retain sensitive versions only under a reviewed retention and cleanup plan. The workflow downloads that version, verifies its checksum, checks the plan, rechecks identity and coverage, and applies that file with locking. Never substitute a new plan on failure.

**Rollback** follows the same process on current main with a new plan and an earlier verified image commit. If apply or stabilization fails, pause releases and privately reconcile the state lock, state serial, task revisions and service events. Changes may already have occurred. Never force-unlock or retry blindly.

After stabilization the job checks the configured revision, lists service tasks in the worker cluster and compares every running container's [image digest](https://docs.aws.amazon.com/AmazonECS/latest/APIReference/API_Container.html) with the approved manifest. An incomplete response, stale revision or inconsistent count stops verification. Scaling during the snapshot may also cause a mismatch. Inspect the service before considering a new deployment. A zero-task service proves configuration only. Processing and scaling evidence still require a separately approved test.

## Offline verification

From the repository root, use Python 3.12 or later. These commands use the standard library only.

```powershell
python ci/test_rehearsal.py
python -m unittest discover -s ci
```

The [rehearsal](../ci/test_rehearsal.py) runs the preflight, role selection and execution paths in [release.py](../ci/release.py). It substitutes in-memory responses for GitHub, AWS, Terraform and Docker. It blocks network calls through the release HTTP client and blocks subprocess execution. It makes no requests for real credentials. All approvals, checks, image digests, roles and service revisions in this demo are synthetic.

### Two-minute presentation

1. Open [the release workflow](../.github/workflows/release.yml) and show the successful-main trigger. Point to the two separate approval environments in [the worker operation](../.github/workflows/worker-operation.yml). A passing pull request alone cannot publish a worker.
2. Run the rehearsal. Read the first scenario from top to bottom. Publication stores image B while revision 1 still serves A. Rollout uses the verified digest of B at revision 2. Rollback uses a separately reviewed plan to restore image A at revision 3. Restoring an older image creates a new revision.
3. Show the rejection scenarios. An unverified rollback leaves B in place. A changed plan blocks apply. A stale running image after apply blocks success reporting. In the last case the service may already have changed, so investigate before requesting another deployment.
4. Finish with the [evidence checklist](#live-evidence-checklist). State explicitly that this demonstration validates release logic offline. It does not demonstrate an AWS release.

### OIDC and IAM checks

With the locked Terraform providers already initialized, run the following offline checks. The Terraform test files use mock AWS providers. Stop if initialization is missing and follow the [local setup](../README.md#local-infrastructure-checks) in a clean checkout.

```powershell
foreach ($stage in 'bootstrap','registry','pipeline') {
    terraform "-chdir=infra/$stage" validate
    if ($LASTEXITCODE) { throw "Invalid stage $stage" }
    terraform "-chdir=infra/$stage" test
    if ($LASTEXITCODE) { throw "Mock tests failed for $stage" }
}
```

The [issuer](../infra/bootstrap/github.tf) and both registry roles default to disabled. Reuse an approved provider if present. Before activation compare the account, [GitHub subject format](https://docs.github.com/en/actions/reference/security/oidc), numeric repository and owner IDs, audience and environment names with the trust conditions. The [registry tests](../infra/registry/registry.tftest.hcl) check the exact issuer ARN, separate environment subjects, lock and plan paths, worker service and [role passing](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_use_passrole.html) for the runtime and execution roles. No new IAM privileges are needed for this rehearsal.

The environment check must receive an explicit false value for `can_admins_bypass` for both stages of an automatic release. A missing value blocks release. Verify the actual response with the workflow token before enabling CD. Keep the gate intact if GitHub omits a field or denies a read.

### Live evidence checklist

Keep the following separate from rehearsal output. Use sanitized records and exclude credentials, private approval data, state and binary plans.

| Evidence | Record after an authorized run |
|---|---|
| Revision and CI | Main commit, five successful jobs, checks and release run links, UTC timestamps |
| Publication | Approved scope, immutable tag, verified ECR digest and scan result |
| Promotion | Reviewed change summary, stable ECS revision, desired and running counts, observed running digest |
| Canary | Separately approved synthetic image, processing result, decoded thumbnail dimensions and checksum, drain time |
| Rollback | Known-good source and digest, independent approval, new ECS revision, matching runtime digest and repeated canary |
| Closure | Remaining resources, cleanup approval and follow-up cost reconciliation |

An idle service only confirms configuration. The existing [delivery review](DELIVERY.md) describes the remaining live checks.
