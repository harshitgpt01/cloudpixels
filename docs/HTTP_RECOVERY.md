# API Gateway frontend recovery plan

The partially deployed friend-account app remains in `ap-south-1`. CloudFront distribution creation was denied; the existing unused CloudFront OAC stays in state to preserve all 11 existing resources. The private UI bucket stays private. The separate `app/terraform.tfstate` stage now plans one HTTP API with:

- Public `GET /`, `GET /callback`, and `GET /assets/{proxy+}` routes to a small frontend Lambda. Its execution role can read only UI bucket objects and write its own logs. The handler maps the first two routes to `index.html`, allows only supported `/assets/` filenames and media types, rejects traversal and other paths, limits files to 4,000,000 bytes, and sends base64 API Gateway responses. The UI ZIP contains only source and uses the Lambda runtime's bundled SDK.
- JWT-protected `POST /jobs`, `GET /jobs/{id}` and `GET /jobs/{id}/download` routes still target the previously deployed API Lambda. The same API Gateway HTTPS origin serves the browser and API, so API CORS is unnecessary. Cognito uses `<api_url>/callback` for sign-in and `<api_url>/` for logout. PKCE uses the existing browser client.
- A TLS-only UI bucket policy and unchanged S3 public access blocks. Publication needs a separately authorized identity with UI bucket write permission. No image buckets, event notifications, ECS, queue or scaling resources are in this app stage.

## Reviewed plan and verification

Fresh read-only friend-account plan `.local/app-http-review/http-recovery.tfplan`, SHA-256 `aaea4a141701b3b605de3e9202fc90147d50569b7a476c5116bea58f1ceb6b34`: **19 additions, zero changes, zero deletions, 11 unchanged**. The friend-account identity matched, existing app state had 11 managed resources and its lock object was absent. The plan was created with `-lock=false` to avoid a cloud lock write; recheck state, account, provider configuration, planned artifact hashes and all changes under coordination before any apply. The API endpoint and resulting Cognito callback URLs remain unknown until creation. Previous saved app plans are stale or superseded. No apply or publication is authorized by this planning session.

Checks: 90 Python tests passed, including UI routes, missing objects, traversal, method and response-size paths; app Terraform validation and one AWS-mocked app test passed; nine mocked pipeline tests passed; mock and configured frontend builds passed; the UI ZIP imported in the AWS Lambda Python 3.12.16 runtime. These are local checks, not proof of AWS delivery, login or billing eligibility.

## After separate approvals

1. Recheck the friend account, lock/state, package hashes and exact plan. Review all IAM and planned resources. Estimate and communicate relevant costs through cleanup for API Gateway, both Lambda functions, CloudWatch logs, S3 requests and storage, Cognito, network transfer and worker activity. Obtain account-owner authorization and explicit approval for the new reviewed plan. Use state locking for any approved apply.
2. After apply, get the app Terraform outputs `api_url`, `cognito_authority`, `cognito_domain`, `cognito_client_id`, `ui_bucket`. Verify the default API URL is HTTPS in Mumbai, Cognito callback is exactly `<api_url>/callback`, logout is `<api_url>/`, all three job routes use JWT, all three frontend routes use the frontend Lambda, and UI bucket public access remains blocked. Do not create users or publish as part of the Terraform apply.
3. Create a **separate pipeline state plan** with `browser_origin` set to the exact API URL (no trailing slash) and the existing worker digest, log retention and scaling settings retained. The input-bucket CORS should allow this origin and PUT with `content-type` and `if-none-match`; output-bucket CORS allows GET/HEAD. Review the full refreshed plan and reject any unrelated change, especially S3 notifications, lifecycle, ECS and scaling. Obtain separate approval before applying it. CORS is not an authorization mechanism.
4. After separate approval and application of the self-service signup plan, users can register with email confirmation through Cognito's hosted login pages. After separate publication approval, build from `frontend/` with only these **public** values from the app outputs:

```bash
VITE_API_BASE_URL='<api_url>' \
VITE_COGNITO_AUTHORITY='<cognito_authority>' \
VITE_COGNITO_DOMAIN='<cognito_domain>' \
VITE_COGNITO_CLIENT_ID='<cognito_client_id>' \
VITE_COGNITO_REDIRECT_URI='<api_url>/callback' npm run build
```

Never embed a JWT, client secret or password. Verify `dist/index.html` references only `/assets/` files and each asset is within the 4 MB handler limit. With the approved identity scoped to the UI bucket, publish the reviewed files without deleting existing objects:

```bash
aws s3 cp frontend/dist/index.html 's3://<ui_bucket>/index.html' --profile friend-terraform --region ap-south-1
aws s3 cp frontend/dist/assets/ 's3://<ui_bucket>/assets/' --recursive --profile friend-terraform --region ap-south-1
```

The entry point is `no-store`; hashed assets are cached for one year. Keep old hashed assets until separately reviewed cleanup. Do not print tokens, signed URLs or image contents.

The UI bucket already contains the prior build. Publish new hashed assets first and replace `index.html` only after those assets are verified, under a separately approved publication operation. The currently deployed entry point still uses the old invite-only wording; the revised local build says sign in or sign up.
5. Following separate approval for a bounded live test and cost review, open `<api_url>/`, select sign up on Cognito's hosted page, register with an accessible email and password, enter the email confirmation code, then sign in. Upload a synthetic 640 × 320 PNG with 100 × 100 custom bounds, track status, preview and download the 300 × 150 thumbnail and 100 × 50 custom image. Verify a second user cannot read the job, and sign-out clears the local session. The signup and pipeline CORS plans must be approved and applied first; publish the revised UI separately.

The current signed PUT checks declared size at registration only. The worker checks actual object bytes after upload, so an oversized object can incur charges before rejection. Public registration increases abuse and spend exposure; rate limits, quotas and monitoring need separate review. Caches, credits and alarms do not cap spend.
