# ADR-0015: Sandbox worker replaces Docker socket access in the API container

Status: accepted for implementation, 2026-11-29. Gap: G-01 (`docs/FINAL_GAP_REGISTER.md`). Threat model:
[`docs/security/SANDBOX_WORKER_THREAT_MODEL.md`](../security/SANDBOX_WORKER_THREAT_MODEL.md). Operations:
[`docs/operations/SANDBOX_WORKER.md`](../operations/SANDBOX_WORKER.md).

## Context

The production API container mounted `/var/run/docker.sock` and joined the socket's group. Whoever controls that process
controls the host daemon, which is root on the host: start a privileged container, mount `/`, read every secret. The
engine needs containers (the GnuCOBOL oracle, the Java build and run lanes, the JCL job lane, the producers), so the
capability cannot simply be removed.

Audit of the code at `3328a27`: thirteen `docker run` sites (plus the probe, inspect and cleanup calls) build their argv with `subprocess.run(["docker", ...])`
(oracle, javac, java exec, maven build, spring-boot exec, version probes, JCL lane, producer, simulators, OCESQL
PostgreSQL). Every one uses the shared hardening flags, `--network none`, `--memory/--cpus/--pids-limit`, and bind
mounts that `engine/execution/sandbox_paths.py` places under one staging root. Four further verbs appear:
`image inspect`, `inspect`, `stop`/`rm -f` (cleanup) and the `info`/`ps` probes. Nothing else (`build`, `pull`, `exec`,
`cp`, `network`, `volume`) is used. The vocabulary is small and closed, which is what makes a policy possible.

## Decision

1. **A separate sandbox worker container is the only holder of the Docker socket.** It listens on an `internal`
   compose network and exposes one endpoint, `POST /v1/exec`, plus an unauthenticated `GET /healthz` that discloses
   only up/down.
2. **The worker never runs a client's argv.** `engine/sandbox/policy.py` parses the arguments, refuses anything outside
   an allowlist, and *rebuilds* the command: `--pull never`, `--network none`, `--cap-drop ALL`,
   `no-new-privileges`, `--user 10001:10001`, a `systemaops.sandbox=1` label, memory/CPU/pid/file-size/tmpfs
   ceilings (defaults filled in when absent, an explicit weaker or larger value is refused). Allowed: `run` of an
   allowlisted image repository (or an image id that resolves to one), bind mounts only strictly below the staging
   root with no symbolic link in the path, `info`/`ps`, `image inspect`/`inspect --format` of an allowlisted image,
   and `stop`/`rm -f`/`inspect` of a container carrying the sandbox label.
3. **Authenticated channel.** Requests carry an HMAC-SHA256 over method, path, timestamp, single-use nonce and body
   hash; replies are signed over the request nonce and body, so a peer cannot forge an oracle or build result
   (evidence integrity depends on those results). Skew window 30 s, bounded nonce cache, two secrets accepted at once
   for rotation.
4. **The API image carries a `docker` shim, not the CLI.** `/usr/local/bin/docker` runs `engine/sandbox/shim.py`, so the
   thirteen run sites, their tests and the 110 generation hashes are untouched. The shim fails closed: any
   configuration, transport, authentication or response fault is `docker: ...` with exit 125, the status
   `engine.docker_cli.is_docker_infrastructure_exit` already treats as infrastructure failure, never as a program
   result.
5. **Resource and failure behaviour in the worker:** wall-clock ceiling (`SANDBOX_MAX_RUN_SECONDS`, 900), output cap
   (64 MiB) with forced container removal, stdin cap, concurrency gate with a bounded queue wait (refuses rather than
   queueing forever), housekeeping that removes labelled containers older than an hour, JSON audit line per decision.
6. **Deployment:** worker on `sandbox-calls` only (`internal: true`), read-only root, `cap_drop: ALL`,
   no-new-privileges, own memory/CPU/pid caps, staging mounted read-only at the same path as on the host so the
   policy can `realpath` every mount source. The API loses `docker.sock`, the socket group and the CLI; it gains
   a file secret readable by one dedicated group. `scripts/deploy/start-production.sh` generates the key once;
   `verify-production.sh` proves the API has no socket and that a privileged request and a host-root mount are
   refused while a conforming run works.

## Alternatives considered

* **`tecnativa/docker-socket-proxy` (the previous hardening note's suggestion).** It filters by API verb and path, not
  by request content, and `POST /containers/create` is one verb: it cannot refuse `Privileged: true` or `Binds: ["/:/h"]`
  without allowing everything. Rejected as insufficient on its own.
* **Rootless Docker / remote sandbox host / gVisor.** Stronger, because the daemon itself is unprivileged or elsewhere,
  and compatible with this design (the worker would talk to that daemon). They are an infrastructure and owner
  decision (G-01 / `OWNER_DECISIONS.md` row 3) and are **not** replaced by this ADR; this ADR removes the API's
  path to host root without needing them.
* **Reuse the PostgreSQL leased-worker queue (`enterprise/db.py`, `enterprise/vsam/jobs.py`, `worker.py`).** Inspected
  first, as required. It solves durable *job* ownership for the VSAM migration service (claim, lease, heartbeat,
  crash recovery, bounded retries). The sandbox call is a synchronous, stateless, seconds-to-minutes request made
  from inside a stage that already holds its own state; the caller needs the stdout and exit status back in the same
  call. A queue would add latency and a database dependency to the one component that must stay minimal, and would
  not remove the socket. Not duplicated: the sandbox worker has **no** job table and no durability by design. Durable
  main-run jobs (G-04) remain a separate unit that should *adopt* the existing lease implementation.
* **API-side policy only.** Pointless: the threat is the compromised API.
* **mTLS instead of HMAC.** Preferable once the owner chooses a certificate authority; HMAC over an isolated two-service
  network needs no PKI today. Recorded as a follow-up, not claimed.

## Consequences

* A compromised API can no longer start a privileged container, mount the host, use another image, reach the network
  from a sandbox, or run any non-sandbox docker verb. It can still ask for policy-conforming runs of the allowlisted
  images with mounts under the staging root, which is the product's own capability.
* The worker is still root-equivalent if *it* is compromised; its surface is one authenticated endpoint with a closed
  grammar and no shell. This is risk reduction, not removal.
* Residuals are listed in the threat model and the register: bind-source symlink race (G-33), no transport
  encryption on the internal network (G-34), image allowlist is by repository name (the engine still pins digests
  per lane), no per-run authorization binding.
* Existing customer data, SQLite stores, checkpoint seals, workspace volumes and the staging layout are untouched; no
  schema or data migration. Upgrade: rebuild images, run `start-production.sh` (generates the key), done.
  Rollback: the previous compose file and image still work (they simply mount the socket again).
* Development hosts and CI run the engine directly against a local daemon and are unchanged.

## Update 2026-11-29: worker-controlled staging (G-33) and the first live run

The first real `docker compose up` found two defects the fake-docker tests could not: the worker image's uid (10002) could not even traverse the API's `0700` run directories (every mount looked non-existent), and the API image's shim `RUN` step was malformed. Both fixed (worker runs as uid 10001, the staging owner). The bind-source race was then closed by **custody**: mount sources are opened with `O_NOFOLLOW` descriptors, copied into a worker-only directory (`SANDBOX_CUSTODY_ROOT`, never mounted into the API), the container is started on the copy, and writable results are copied back by rename through descriptors. Without a custody root the worker refuses every mount. Alternatives rejected: rename-into-custody (EXDEV across bind mounts, and the API shares the uid so a same-mount custody directory is reachable), `/proc/self/fd` paths (resolved by the daemon in another namespace). Residual and owner-blocked items: `docs/security/WORKER_ISOLATION_OPTIONS.md`.
