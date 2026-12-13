# Production release review

Production readiness is a separate decision from the exam demo. These are proposed production gates; the recorded demo has partial evidence, but a production readiness review is pending. Keep dated, sanitized evidence tied to a commit and image digest. Record the reviewer and the outcome before release.

| Proposed gate | Required evidence |
|---|---|
| Isolation | Deny anonymous uploads, cross-account job access, key replacement, expired grants and unintended IAM actions. Confirm encryption and private buckets. Check that logs omit object keys, grants and personal data. |
| Hostile inputs | Run the M2 boundary suite in the non-root image with CPU, disk and memory limits. Measure peak memory on 25 MP inputs. Confirm malformed inputs cannot stop the poller. |
| Recovery | Race duplicate events, expire a lease and kill a worker after writing output. Verify a single durable result, bounded attempts, terminal status and authorized DLQ recovery within retention. Restore metadata in isolation and verify expiry still applies. |
| Capacity | Agree traffic, latency and error targets before testing. Record cold starts, p95 latency, backlog age, desired and running counts, drain time and errors under an approved load. Test missing metrics and interruption during scale-in. |
| Operations | Name an operator. Trigger and acknowledge alarms for stalled queues, DLQ, task failures and metadata errors. Rehearse incident response, rollback and cleanup. Agree recovery time, acceptable data loss and log retention. |
| Delivery | Reproduce from a clean checkout. Verify locked dependencies, image and secret scans, scoped OIDC, the agreed activation authorization and deployment of a validated plan and digest. Exercise blocked releases and rollback. |
| Cost | Verify account and region, estimate exposure including recovery and teardown, communicate costs, and obtain the required operation-specific approvals. |

The zero-worker policy trades response time for cost. If measured wake-up misses the agreed target, revisit the target or capacity with the owner before launch. A funded environment requires separate authorization. A local pass cannot substantiate AWS behavior.
