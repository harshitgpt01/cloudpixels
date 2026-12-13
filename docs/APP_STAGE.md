# App stage

The app Terraform stage in [infra/app](../infra/app) uses separate state and reuses the pipeline's job table and private image buckets. It configures Cognito email self-service signup with verification, the HTTP API and JWT authorizer, the API and frontend Lambdas, and the private UI bucket. Public frontend routes serve the UI through API Gateway and the frontend Lambda; all job routes require JWTs. The abandoned CloudFront distribution proposal is historical and was not the deployed frontend path.

[HTTP app operations](HTTP_RECOVERY.md) is the authoritative build, publication and browser smoke runbook. [API contract](API.md) covers ownership and retention; [My Images](MY_IMAGES.md) covers the owner index and conditional backfill. The app stage does not own S3 event notifications, the worker service or scaling; those remain in [pipeline Terraform](../infra/pipeline).
