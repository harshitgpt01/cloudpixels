# CloudPixels app stage

> Superseded by the [API Gateway frontend recovery plan](HTTP_RECOVERY.md). CloudFront creation was denied, and the current recovery plan uses the API Gateway HTTPS origin and a frontend Lambda. The earlier plan and sequence below are retained as historical context only.

The single app stage targets the friend account in `ap-south-1` (CloudFront is global). It uses separate state and existing `${name}-inputs`, `${name}-outputs` and `${name}-jobs`. Lambda can read/update the table, put under `uploads/`, read output objects and write its own logs. The HTTP API routes require Cognito JWTs. The user pool permits administrator-created users only; its public client uses OAuth authorization code with PKCE, no secret and exact CloudFront callback/logout URLs. The UI bucket blocks public access; CloudFront uses signed OAC requests and an ARN-restricted bucket policy. The app stage does not manage pipeline notifications, SQS, ECS or scaling.

## Local build and verification

Use CPython 3.12, pip and the pinned requirements. The script builds a ZIP containing `api/`, `worker/jobs.py` and pinned SDK dependencies. It needs network access or a populated package cache. The ZIP is private and Git-ignored.

```bash
mkdir -p .local/app
PYTHON=python3.12 api/package.sh "$(pwd)/.local/app/lambda.zip"
python3.12 -I -c 'import sys; sys.path.insert(0, sys.argv[1]); from api.handler import handler; print("handler import OK")' "$(pwd)/.local/app/lambda.zip"
python3.12 -m pytest -q -p no:cacheprovider
cd frontend
npm ci
npm run build
```

The current package was also imported using Python 3.12.16 in the AWS Lambda Python 3.12 base image. Rebuild, inspect and test the exact package before planning again; the plan embeds its content hash. The browser mock is selected when `VITE_API_BASE_URL` is unset and contacts neither Cognito nor AWS.

## Current private plan

The friend-account plan `.local/app/app.tfplan` uses the S3 backend key `app/terraform.tfstate` and the verified account allowlist. SHA-256: `b3ee75a1446c19930bec4fc287f9a0eb8ec1dcae001d5f5e4c1a4c38487060c5`. It reports 22 additions, zero changes and zero deletions: HTTP API (API, JWT authorizer, integration, three routes and stage), Lambda, permission, runtime role and policy, log group, user pool/client/domain, private UI bucket and its three settings/policy, CloudFront distribution and OAC. Lambda ZIP SHA-256: `88c7c42ac9fe8c34db90f5b76d0b8476d8cf9ddc3e7ab0da2758b38faef90c3f`.

The plan was read-only and generated with `-lock=false` after confirming the separate app state key and lock prefix had no versions or delete markers. It is **not safe to apply without coordination**: no lock was held and another actor could have initialized this state. Recheck state, identity, owner authorization, costs and checksum, then coordinate normal state locking and generate/review a fresh plan if anything changed. The distribution domain, callback URLs and some policy values are unknown in the plan and must be checked as they become available. Keep plans, state, local backend settings and logs private; never commit or display tokens or signed URLs.

## After separate approvals

1. Check the exact plan and roles, account, cost eligibility and coverage through cleanup; obtain owner authorization and explicit apply approval. Review CloudFront, Cognito, Lambda, API Gateway, logging, S3, transfer and worker costs. Stop if personal charges are possible. Recheck identity, state and plan hash before execution. This session does not authorize apply.
2. After an approved apply, obtain outputs `site_url`, `api_url`, `cognito_authority`, `cognito_domain`, `cognito_client_id` and `ui_bucket` from app state. Verify site origin, Cognito callbacks/logout and API CORS agree. CloudFront deployment may take time.
3. Prepare a **separate pipeline plan** with `browser_origin` set to the exact `site_url` and existing approved release digest, log retention and scaling inputs retained. Expect only two CORS resources. Review the full refreshed plan and refuse unexpected changes, especially image-bucket notifications, lifecycle, ECS service, task definitions or scaling. Coordinate with live tests. The CORS follow-up needs separate owner authorization, cost check and explicit plan approval before apply.
4. After separate approval, invite a demo user through an administrative Cognito workflow. Never put passwords or tokens in Terraform or build variables. In `frontend/`, build with these **public** outputs:

```bash
VITE_API_BASE_URL='<api_url>' \
VITE_COGNITO_AUTHORITY='<cognito_authority>' \
VITE_COGNITO_DOMAIN='<cognito_domain>' \
VITE_COGNITO_CLIENT_ID='<cognito_client_id>' \
VITE_COGNITO_REDIRECT_URI='<site_url>/' npm run build
```

Replace placeholders locally without committing environment files. The client keeps the OAuth session and PKCE transaction in browser tab session storage; it embeds no JWT in the bundle. Users sign in again after expiry. Sign-out clears local session and redirects through Cognito logout. Issued JWTs can remain valid until expiry. Protect the UI against XSS before production use. Do not enable automated publish/apply until CI enforces the existing approval, identity, exact-plan and zero-exposure gates.
5. After separate publication approval, publish reviewed `frontend/dist` to `ui_bucket` with a scoped publishing identity, then verify CloudFront serves current assets. Cache invalidation requires separate review and approval. Neither is part of this plan.
6. Obtain separate owner approval for a bounded cloud smoke test, recheck costs, then follow the [browser procedure](API_DEPLOYMENT_PLAN.md#browser-smoke-test-future-after-prerequisites-and-approval): sign in, upload a synthetic 640 × 320 image with 100 × 100 bounds, track progress, preview and download the 300 × 150 thumbnail and 100 × 50 custom result. Check cross-user access and sign-out. Redact credentials, private images and signed URLs from evidence.

The PUT grant validates declared length only; S3 does not cap actual bytes for this grant. The worker checks actual length after upload, so an oversized object can incur charges before rejection. Invited users are not a spending cap. Further abuse and upload limits are required before production.
