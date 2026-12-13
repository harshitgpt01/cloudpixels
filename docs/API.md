# Local API contract

HTTP API payload format 2.0; responses are JSON. Cognito JWT authorizer supplies `requestContext.authorizer.jwt.claims.sub`; clients cannot select an identity. Local tests inject this same event shape. Errors contain `error` and use 400, 401, 404, 409 or 410.

- `POST /jobs`: JSON `{filename, contentType, size, width?, height?}`. JPEG, PNG or WebP, 1–10,000,000 bytes; dimensions are an optional pair of integers in 1–4096. Returns 201 `{jobId, status, upload: {url, method, headers, expiresIn}}`. PUT the file with the supplied headers. The grant uses `If-None-Match: *`; declared size is checked at registration and actual bytes by the worker, not enforced by S3. Signed URLs are bearer credentials.
- `GET /jobs?cursor=...`: owner-scoped newest-first page of up to 20 jobs with `createdAt`, status and output metadata, and an optional `nextCursor`. The index is eventually consistent. Metadata past its expiry is not returned. Cursors never choose an owner; the JWT subject supplies it.
- `GET /jobs/{id}`: owner-only status, attempts, duration and available output metadata. Expired jobs report `expired`; no S3 keys are returned.
- `GET /jobs/{id}/download?variant=thumbnail|custom&disposition=inline|attachment`: owner-only, completed and unexpired output; returns `{url, expiresIn}`. The default is `inline`; `attachment` signs a download content-disposition. Downloads are capped by the output deadline and five minutes. Unknown jobs and other owners both return 404.

The worker derives the identifier from SHA-256 of bucket, NUL, key. Registration uses its revision-conditional store and immutable random key. Upload grants last five minutes; metadata lasts 30 days, original 24 hours and outputs seven days from upload. Abandoned uploads display expired after their deadline; no reconciliation write is required for display. A queued or processing job whose input expires is displayed as expired. TTL and lifecycle deletion are asynchronous.

## Local UI and future wiring

The proposed deployment sequence, unresolved prerequisites and smoke test are in [API deployment proposal](API_DEPLOYMENT_PLAN.md).

Run `npm install` and `npm run dev` in `frontend/`; mock mode is enabled by default and processes images entirely in the browser. `npm run build` checks types and builds. For a deployed API set `VITE_API_BASE_URL` and `VITE_COGNITO_TOKEN` in a local environment; the latter is only a development convenience, not a production sign-in flow. Never commit tokens.

Later Terraform work must package the API and worker job modules with dependencies for Lambda, configure HTTP API JWT authorization against the Cognito issuer and audience on every route, and pass the table and private bucket names. Scope the Lambda role to conditional job reads/writes and presigning only the intended input PUT and output GET; no worker or admin privileges. Configure input S3 CORS for the UI origin, PUT, `Content-Type` and `If-None-Match`, output CORS for preview, and API CORS for the UI origin and authorization header. Host the built UI in a private S3 bucket behind CloudFront with appropriate origin access and security policies. Review signed PUT size enforcement, quotas, authentication UX, CORS, lifecycle boundaries, costs and exact Terraform plan before deployment; none of this wiring is provisioned here.
