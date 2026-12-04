# Production Security

## TLS

Termination is at nginx only. The compose stack exposes **:443**;
there is no :80 listener, so plaintext HTTP is refused, not served.
Requirements: TLS 1.2+, strong cipher list, HSTS (`max-age=31536000;
includeSubDomains`, also set by the app). Certificates are provisioned
out of band (ACME/certbot or org CA) and mounted read-only; the nginx
container fails to start without them — intentional, no plaintext
fallback. Uvicorn runs with `--proxy-headers` + restricted
`--forwarded-allow-ips` (RFC1918) so `X-Forwarded-Proto` is trusted only
from the proxy network. Renewal/reload: replace the mounted files and
`docker compose ... exec nginx nginx -s reload` (zero-downtime).

## Secrets

Today: env-file only (`.env.production`, mode `0600`, owned by the
deploy user, never committed — `.gitignore` covers `.env*`). No vault/
KMS integration exists; that is a documented gap, not a silent default.
`CONTROL_PLANE_API_TOKEN` is compared in constant time and is required
in production — with `CONTROL_PLANE_ENV=production` (set by the start
script, compose, and `.env.production.example`) the control plane itself
refuses to start without it and answers 401 on every route except the
`/health` and `/ready` probes (and CORS preflight `OPTIONS`, see below),
in addition to the start script and compose guards.

**Token strength floor.** The same import-time check
(`verify_production_auth_configuration()`, `api/app.py`) also refuses a
production token shorter than **32 characters** — non-emptiness alone
used to let `x` satisfy every guard. The failure message prints the
generator: `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
Unrecognised `CONTROL_PLANE_ENV` values fail closed as well;
development/test accept any length (historical behaviour). The start
script only rejects an *empty* token, so a short token dies one layer
later — at API import — and the container never serves.

Rotate by writing a new token and redeploying (single replica → seconds
of downtime; accepted for this single-node design). Never log or echo the
token; it must not appear in `docker inspect` dumps shared externally
(use `docker compose config` with values redacted).

**Frontend bundle guard.** `npm run build` in `frontend/` runs
`frontend/scripts/verify-bundle-secrets.mjs` after `vite build` and **fails the
build** when `VITE_CONTROL_PLANE_API_TOKEN` is set for that build, or
when any built asset in `dist/` contains an inlined
`"VITE_CONTROL_PLANE_API_TOKEN":"<value>"` signature (Vite inlines
`VITE_*` into `dist/assets/*.js`, readable by any anonymous browser —
the value also survives rotation in every cached copy).
`ALLOW_BUNDLED_API_TOKEN=1 npm run build` overrides the failure and
prints a WARNING instead; that override is for closed internal
deployments only. The supported path is the runtime override
(`localStorage.systemaops.apiToken` / `setApiToken()`).

## Network and ports

- Host-exposed: **443 only**. The API's 8000 is `expose:`-only on the
  internal `edge` network.
- Egress: the API container has normal egress (it pulls nothing at
  runtime, but uvicorn/pip are not firewalled). Sandbox executions always
  run with `--network none` (engine-enforced).
- The API container has **no Docker socket and no Docker CLI** (`55aa5c4`, ADR-0015). Its `docker` is a shim that sends
  HMAC-signed requests to the `sandbox-worker` service, the only holder of the socket, which runs only commands its
  policy allows and rebuilds itself (no privileged, no host network, mounts only under the staging root, allowlisted
  images). A compromised API can therefore no longer start a privileged container or mount the host. Residual risk: the
  worker is root-equivalent if it is itself compromised; see `docs/security/SANDBOX_WORKER_THREAT_MODEL.md`. Not yet
  validated against a live daemon or in CI (G-35). Other controls unchanged: `no-new-privileges`, fixed non-root uid,
  no published API port, bearer auth on every route except the `/health` and `/ready` probes (plus CORS preflight
  `OPTIONS`, below). Hosts that forbid even the worker's socket: rootless Docker or a remote sandbox host behind the
  worker (owner decision).

## Container isolation and limits

- API: `mem_limit 2g`, `cpus 2.0`, `pids_limit 512`, `cap_drop: ALL`,
  `no-new-privileges:true`, non-root `10001:10001`, `/app/tmp` as
  `noexec,nosuid` tmpfs. (Filesystem is NOT fully read-only because
  SQLite + per-app workspaces live in the container paths backed by named
  volumes — that is why volumes, not overlay, hold state.)
- Sandbox (per execution, engine code): `--network none`, memory 512m,
  cpus 1.0, pids 256, `--ulimit fsize=128 MiB` per written file, hard
  timeout (default 30s), read-only source mounts, Maven `target/` on
  `tmpfs`, container removed after run. Total disk use of the
  host-backed staging directory is not capped by the engine: put
  `SANDBOX_HOST_STAGING_DIR` on its own filesystem or quota (operator).
- Reading results back (Phase 4): the API reads every file a sandbox left
  with `lstat` + `O_NOFOLLOW` and fails the run on a symbolic link, a
  special file, a linked directory, a file over 64 MiB or more than
  256 MiB in total (`engine/execution/workspace_files.py`). Before this,
  a program could link `/proc/self/environ` (the API token) or the
  SQLite database into its output and the API would read it.
- nginx: `cap_drop: ALL` plus exactly `CHOWN SETUID SETGID
  NET_BIND_SERVICE`; the TLS key must be readable by root without
  `DAC_OVERRIDE` (root-owned, or mode 0644).
- Volumes `systemaops-control-plane-data` / `-work` must be `root`-owned
  host dirs restricted to `0700` (or Docker-managed volumes with default
  root ownership); the in-container uid 10001 must own `/app/data`,
  `/app/workspaces` (the image sets this at build).

## CORS, auth, headers

- Auth: bearer token (`Authorization: Bearer` or `X-API-Key`) on all
  routes except the `/health` and `/ready` probes; 401 otherwise. CORS
  preflight `OPTIONS` requests pass the auth middleware without a token:
  browsers never attach `Authorization` to a preflight, so requiring it
  answered 401 *before* `CORSMiddleware` could reply and made the
  allowlist unusable in exactly the configuration that enables it (token
  + allowed origins). A preflight carries no payload; the data-bearing
  `GET`/`POST` that follows is still fully authenticated. Rate limits
  (Phase 4, BL-114 defaults — tune per deployment under D-7) are per
  client address at nginx: 50 requests/s (burst 100) overall and 30
  POSTs/min (burst 10) — POSTs start uploads, discovery and Docker work;
  ingest also takes a concurrent-job slot (429 when full).
  Tune the rates for your clients; put a WAF in front if exposed beyond
  trusted users. Every 401 is logged as `auth.failed` (method, path,
  client address, whether a credential was presented — never the
  credential). `/docs`, `/redoc` and `/openapi.json` are not served when
  `CONTROL_PLANE_ENV=production`. Anonymous `/ready` callers in
  production get `ok` per check only (no paths, error text or load).
- CORS: deny-by-default; the middleware is only added when
  `CONTROL_PLANE_ALLOWED_ORIGINS` is a non-empty comma-separated
  allowlist, and only `GET,POST` (+ `Authorization`, `X-API-Key`,
  `Content-Type` headers) are permitted.
- Headers: HSTS, `nosniff`, `DENY` framing, legacy XSS block,
  strict referrer policy, locked-down permissions policy, restrictive
  CSP, `no-store` on API responses. Uploads: bounded request/file/count
  limits enforced before buffering, path traversal + drive-letter
  rejection, no tracebacks in error responses. Filesystem paths: in
  production, absolute paths under the workspace, staging and temp roots
  are returned as `<server>/...` in application, upload, ingest, run,
  report and detail responses; an unexpected background exception is
  reported as its type plus the run id (full text in the server log);
  discovery messages name files relative to the upload. (Before Phase 4
  these responses carried absolute server paths and raw exception text.)

## Temporary storage and logs

- Per-run sandbox staging lives under `SANDBOX_STAGING_DIR` (host
  bind-mounted, removed after each run); Maven `target/` is a tmpfs in
  the build container; `/app/tmp` does not survive container replacement
  by design. The generated application bundle is created inside the run's
  durable output directory under `CONTROL_PLANE_WORKSPACE_DIR` (before
  Phase 4 it was created in `$TMPDIR` and lost on restart).
- Logs: `json-file` driver capped at `10m` × 5 files per service to bound
  disk. App logging is configured by `api/logging_config.py`
  (`CONTROL_PLANE_LOG_LEVEL`, `CONTROL_PLANE_LOG_FORMAT`; JSON by default
  in production): one `event=http.request` line per request with method,
  path, status and `duration_ms` — never headers, never tokens — plus run
  lifecycle events carrying `run_id`. No secrets are logged by the app
  (auth failures return a bare 401 and the token is never a log field).
  The rest of the stream is uvicorn/nginx access+error. Ship to your
  aggregator from the Docker driver; redact `Authorization` headers at
  the collector.
