# HTTP app operations

The deployed design uses API Gateway HTTPS for public `/`, `/callback` and `/assets/{proxy+}` routes, served by the frontend Lambda from the private UI bucket. Cognito hosted pages provide public email signup with confirmation and sign-in via authorization code with PKCE; callback is `<api_url>/callback` and logout returns to `<api_url>/`. Job routes use a JWT authorizer. The original CloudFront distribution was denied; an unused OAC remains in app state. The UI bucket remains private.

The recorded history reports the signup and two image-bucket CORS rules applied and the UI assets reachable over HTTPS. It does **not** establish a completed authenticated end-to-end browser test; see [current status](PROJECT_STATUS.md). API and image-bucket CORS are distinct: preserve pipeline notifications, ECS and scaling when reviewing changes to image-bucket CORS.

## Build and publish

Obtain `api_url`, `cognito_authority`, `cognito_domain`, `cognito_client_id` and `ui_bucket` from the appropriate app-stage outputs. In `frontend/`, build with public configuration:

```bash
VITE_API_BASE_URL='<api_url>' \
VITE_COGNITO_AUTHORITY='<cognito_authority>' \
VITE_COGNITO_DOMAIN='<cognito_domain>' \
VITE_COGNITO_CLIENT_ID='<cognito_client_id>' \
VITE_COGNITO_REDIRECT_URI='<api_url>/callback' npm run build
```

Use `npm ci` first. Never embed passwords, JWTs, signed links or client secrets. For an authorized publication, the [frontend delivery helper](../ci/frontend_delivery.py) checks the account, bucket privacy and versioning, uploads and verifies referenced hashed assets before replacing `index.html`, and checks the homepage, callback and assets. Preserve the previous index version and old assets for recovery; review retained-version cleanup separately. Confirm artifacts respect the frontend Lambda's size and path limits. CI uses the same helper as described in [delivery](DELIVERY.md).

## Browser smoke test

After scope, cost and owner authorization, open the HTTPS origin, select Sign up, register with an accessible email and password, enter the confirmation code and sign in. The user enters secrets personally. Upload a synthetic 640 × 320 image with 100 × 100 custom bounds, watch upload and processing status, and preview and download both the 300 × 150 thumbnail and 100 × 50 custom output. Refresh and sign in again to check My Images; verify another account cannot list or open the job and expired downloads are rejected. Record only sanitized evidence. Review [My Images](MY_IMAGES.md) for backfill and index behavior.

Registration checks the **declared** upload size; the signed PUT does not enforce the actual byte count. The worker checks actual bytes after upload, so oversized uploads can incur charges before rejection. Public signup needs additional abuse controls, quotas and monitoring before production. See [release operations](RELEASE.md) for cost and cleanup procedures.
