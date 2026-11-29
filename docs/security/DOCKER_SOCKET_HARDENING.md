## Docker socket exposure (hardening note)

**Superseded 2026-11-29 (`55aa5c4`, ADR-0015).** The production compose file no longer mounts `/var/run/docker.sock` into
the API container, and the API image no longer contains the Docker CLI. Only the `sandbox-worker` service mounts the
socket; it accepts HMAC-signed requests on an internal network and runs only commands that
`engine/sandbox/policy.py` allows (and rebuilds itself), so a compromised API can no longer start a privileged container,
mount the host, use another image or reach any other docker verb.

Read: [ADR-0015](../decisions/ADR-0015_SANDBOX_WORKER.md), [threat model](SANDBOX_WORKER_THREAT_MODEL.md),
[operations](../operations/SANDBOX_WORKER.md).

What this is not: the worker is still root-equivalent if it is itself compromised, a bind-source race remains (G-33), the
channel is not encrypted (G-34), and the new topology has not yet been run against a live daemon or in CI (G-35). The
previous accepted-risk note and the `tecnativa/docker-socket-proxy` suggestion are retired: a verb/path proxy cannot
refuse `Privileged: true` inside `POST /containers/create`.

Still true and unchanged: sandbox containers run non-root (uid 10001), `--cap-drop ALL`, `no-new-privileges`, no network,
memory/CPU/pid limits via `engine/execution/container_hardening.py`. Never grant any service `--privileged` or a writable
socket on an untrusted host. Policy for hosts that forbid even the worker's socket: rootless Docker or a remote sandbox
host behind the worker (owner/infrastructure decision, `OWNER_DECISIONS.md` row 3).
