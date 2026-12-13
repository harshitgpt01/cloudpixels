# Worker rollback evidence proposal

The latest reported setup has CD enabled. The known-good record procedure below remains a proposal, and no completed live rollback is established in the retained evidence. See [current status](PROJECT_STATUS.md).

## Record and trust boundary

The rollback gate reads `known-good/<project>-worker/<64-hex-digest>.json` from the existing private versioned state bucket with an expected account owner. A record contains `service`, `digest`, `processing_verified: true`, and a nonempty `evidence_reference`; the reader requires an exact service and digest match. It does not itself verify the underlying evidence. Consequently, the record is trustworthy only if writers and deletion are restricted independently of the deployment role. The deployer gets only `s3:GetObject` on the exact service prefix. It must not receive write, delete or version-delete permissions there. A separately controlled evidence publisher and bucket policy should prevent unauthorized overwrite, delete markers and version deletion; review their exact IAM and lifecycle plans before use. Preserve records while their digest is an approved rollback candidate and retain their backing artifacts through the agreed retention/cleanup review. Versioning alone does not prevent a privileged actor changing the current record.

## First proposed record — review required

14 December read-only recheck: friend account matched; the original ECR tag resolves to the candidate digest and the current intended ECS service's configured image uses it. The service is ACTIVE with zero running tasks, which does not prove current processing. The retained thumbnail decodes to 300 × 169 and matches the retained summary SHA-256; the summary reports success. The retained timeline's first digest-match observation and thumbnail observation both occur at 11:11:12 UTC, while recorded job completion is 11:11:09 UTC. The local test script used the candidate as the expected digest, but this mutable `/tmp` script is not tamper-evident and the retained timeline contains only match booleans; it does not prove the observed task was the exact task that processed the job. This is supporting, not conclusive, evidence for a known-good seed. A later authorized synthetic canary correlated a successful job log stream to its ECS task and reported digest, with matching thumbnail dimensions and checksum; see [current status](PROJECT_STATUS.md). Durable evidence and record protections are still required.

The current operator's identity-policy simulation reports PutObject, GetObject and DeleteObject allowed on the proposed key, but simulation alone does not establish effective permissions or safe conditional creation after bucket policy, boundaries, session and organization controls. Broad delete access is not a safe trust boundary for permanent evidence. Inspect effective policies, prefix lifecycle and independent evidence ownership before any seed. No record has been written.

After that verification, a candidate JSON for review is:

```json
{
  "service": "cloudpixels-ese26k7m4q9-worker",
  "digest": "sha256:54689c0e9a17e6d7101ae746b7f3b9d840b8c7d223d61936c7cf5c1428beaf9a",
  "processing_verified": true,
  "evidence_reference": "<reviewed durable redacted smoke-evidence reference>"
}
```

Do not create this record with the placeholder reference or before independent reconciliation. The narrow proposed seed permission is `s3:PutObject` for this one record key, conditioned on `s3:if-none-match = *`; the deployer needs only `s3:GetObject` for this service's known-good prefix. Protect the prefix from overwrite, delete markers and version deletion for the record's approved lifetime, including against other principals and lifecycle rules. The seed operator's effective permissions and this protection are not yet verified.

Candidate image: `sha256:54689c0e9a17e6d7101ae746b7f3b9d840b8c7d223d61936c7cf5c1428beaf9a`, service `<approved-project-prefix>-worker`. The recorded 13 December synthetic smoke test observed a running task using the expected ECR digest and a successful 1920 × 1080 to 300 × 169 output with matching metadata checksum. See the first live scaling and image test in [project status](PROJECT_STATUS.md) and private sanitized evidence `.local/live-test-9bf310d34ea2/`. Before signing a record, the owner must independently review the newer task-correlated canary and durable evidence for this candidate; the stored status alone is not a signed attestation. Only after that review and separate authorization should the evidence publisher conditionally create the record, with a redacted durable evidence reference. No record has been created by this proposal.

## Future automatic canary record — proposal, not implemented

A future automated canary job with its own role can upload one bounded synthetic fixture and verify the matching job and output, decoded dimensions and checksum, and a running task's exact ECR digest on the intended ECS service. Require an actually running task: a zero-task configured revision proves configuration only. On success it may conditionally create a record for that service and digest, tied to immutable redacted evidence (commit, UTC time, account/region, job correlation and checksums). On any missing correlation, error, time limit or mismatch it must create no record. Isolate the canary writer from the deployment role; constrain it to this service's record prefix and conditional creation, with no delete/overwrite and no general state writes. Review rate limits, cost, lifecycle, evidence integrity and exact IAM and Terraform plans, then obtain authorization before implementing or activating this cloud operation. A canary role must not be able to certify arbitrary digests without the independent verification steps.

## Offline rehearsal coverage

`ci/test_rehearsal.py` simulates publish → rollout → rollback using fresh plans, rejects absent and mismatched evidence, rejects unrelated plan changes before apply, rejects a wrong running digest, and confirms a zero-task service is reported as configuration-only. Related unit tests cover manifest validation, scoped plan review and task identity. These are mocks, not evidence of live S3 policy enforcement, an actual worker canary, or a successful AWS rollback.
