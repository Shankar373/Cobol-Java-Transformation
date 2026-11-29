# Sandbox worker: operations

Design: [`ADR-0015`](../decisions/ADR-0015_SANDBOX_WORKER.md). Risks: [`SANDBOX_WORKER_THREAT_MODEL.md`](../security/SANDBOX_WORKER_THREAT_MODEL.md).

## What runs where

| Service | Docker access | Network | Notes |
|---|---|---|---|
| `api` | none (no socket, no CLI) | `edge`, `sandbox-calls` | `docker` is `engine/sandbox/shim.py` |
| `sandbox-worker` | `/var/run/docker.sock` | `sandbox-calls` (internal) | policy-bound, port 8765 not published |
| sandbox containers | n/a | none | started by the worker, labelled `systemaops.sandbox=1` |

## First deploy / upgrade from the socket-mounting stack

1. `./scripts/deploy/build-production.sh <tag>` (also builds `systemaops-sandbox-worker:<tag>`).
2. `ENV_FILE=.env.production ./scripts/deploy/start-production.sh`. It resolves `DOCKER_GID` (now consumed by the worker
   only), generates `deployment/secrets/sandbox-worker.key` once (48 random bytes, group `SANDBOX_LINK_GID`, default
   10003, mode 0440) and starts the stack. If it cannot set the group it prints the one `chgrp`/`chmod` to run as root.
3. It ends with `verify-production.sh`. Every line must PASS, including the G-01 checks.

No data migration: the SQLite store, workspaces, checkpoints and the staging directory are unchanged. Rollback: bring up the
previous compose file and image (they mount the socket again); remove nothing.

## Configuration (worker, environment)

| Variable | Default | Meaning |
|---|---|---|
| `SANDBOX_WORKER_SECRET_FILE` | required | current key (>= 32 bytes) |
| `SANDBOX_WORKER_SECRET_FILE_PREVIOUS` | none | previous key, accepted during rotation |
| `SANDBOX_STAGING_ROOT` | required | absolute staging path (the same as on the host) |
| `SANDBOX_ALLOWED_IMAGE_REPOS` | gnucobol-ocesql, maven-offline-springboot, eclipse-temurin, ocesql-pg, opensourcecobol/opensourcecobol4j | comma list; replaces the default |
| `SANDBOX_MAX_CONCURRENT` | 8 | simultaneous runs; others wait `SANDBOX_QUEUE_WAIT_SECONDS` (60) then are refused |
| `SANDBOX_MAX_RUN_SECONDS` | 900 | hard wall-clock ceiling per run |

The worker refuses to start without a valid key and staging root. API side: `SANDBOX_WORKER_URL`, `SANDBOX_WORKER_SECRET_FILE`
(set by compose); without them every `docker` call exits 125 and runs end in a Docker-infrastructure error, never a verdict.

## Rotating the link key

1. Copy the current key to `deployment/secrets/sandbox-worker.key.previous` (same group/mode).
2. Write the new key to `sandbox-worker.key`; set `SANDBOX_WORKER_SECRET_FILE_PREVIOUS` for the worker (a compose override
   adding the second secret) and restart both services. The worker accepts either key and signs each reply with the key that
   signed the request.
3. After the API has restarted on the new key, drop the previous key and restart the worker.

## Reading the worker log

One JSON line per decision on stdout (`docker compose logs sandbox-worker`): `allowed`, `denied` (with `reason`),
`busy`, `auth_failed` (peer address), `cleanup_failed`, `started`. A burst of `auth_failed` means something other than the API
is calling the worker; a `denied` with an unexpected reason after an upgrade usually means a new engine call site needs a policy
decision (add it to `engine/sandbox/policy.py` *and* its tests, do not loosen a flag globally).

## Failure behaviour

| Symptom | Meaning | What the product does |
|---|---|---|
| `docker: the sandbox worker is unreachable` | worker down or network | runs end ERROR (Docker infrastructure); `/ready` reports docker not ok |
| `docker: sandbox policy refused: <reason>` | request outside the policy | exit 125, run ends ERROR; never executed |
| `docker: sandbox run ended: timeout` (exit 124) | ceiling reached | container removed; run records a timeout |
| `docker: sandbox run ended: output_limit` | > 64 MiB of output | container removed |
| worker busy | gate saturated for 60 s | refused, retry later |

Restarting the worker kills nothing already running (the daemon owns the containers); leaked labelled containers older than
an hour are removed by the worker's housekeeping.
