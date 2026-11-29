# Sandbox worker threat model (G-01, ADR-0015)

Scope: how the control plane runs containers after the Docker socket was removed from the API container. Decision and
alternatives: [`ADR-0015`](../decisions/ADR-0015_SANDBOX_WORKER.md). This document states what the design stops, what it
does not, and which tests pin each claim. It does **not** say the platform is production ready; see the gap register.

## Assets

| Asset | Why it matters |
|---|---|
| Host root (the Docker daemon) | Whoever can create arbitrary containers owns the host |
| Customer source, generated bundles, evidence, checkpoints | Confidentiality and integrity of what we sell |
| Oracle / build / run **results** | A forged "oracle output" makes a wrong program look verified |
| Sandbox capacity (CPU, memory, disk, pids) | Availability of the verification lane |

## Actors

* **A1 compromised API process** (RCE through ingestion, a dependency, a parsing bug). Holds the link key, the staging
  directory and the database.
* **A2 other container on the `sandbox-calls` network.** Today there is none besides the API; the network is
  `internal: true`.
* **A3 untrusted program inside a sandbox container** (customer COBOL, generated Java): the workload itself.
* **A4 compromised sandbox worker.** Out of scope for prevention; bounded by its small surface and hardening.
* **A5 operator** with host access. Trusted; out of scope.

## Threats and controls

| # | Threat | Control | Pinned by |
|---|---|---|---|
| T1 | A1 starts a privileged container / mounts `/` / joins the host network to reach host root | Policy refuses `--privileged`, every unknown flag, any network other than `none`, any user other than `10001:10001`, any capability change, any mount outside the staging root; the worker builds the final argv itself | `test_policy.py` (139 cases incl. `--privileged`, `--network host`, `-v /:/host`, `--pid host`, `--device`, `--security-opt` weakening) |
| T2 | A1 runs an attacker-chosen image (pulled or built) | Repository allowlist, `--pull never`, no `build`/`pull`/`load`/`tag`; image ids only if they resolve to an allowlisted repository | `test_policy.py::test_non_allowlisted_image_is_refused`, `test_other_docker_commands_are_unreachable` |
| T3 | A1 mounts another host path through a symbolic link in staging | Source must be strictly below the staging root, normalised, `realpath(source) == source`, and exist | `test_policy.py::test_mount_through_a_symlink...`, `test_worker_end_to_end.py::test_mounts_are_checked_against_the_real_filesystem` (Linux) |
| T4 | A1 stops or removes containers it does not own (the worker itself, other services) | `stop`/`rm`/`inspect` only for a container carrying the `systemaops.sandbox` label, checked by the worker before acting; the label is set by the worker and `--label` from a client is refused | `test_stop_and_rm_only_touch_labelled_containers` |
| T5 | A2 or any network peer calls the worker | HMAC over method/path/timestamp/nonce/body; skew window 30 s; single-use nonces; unauthenticated requests never reach the policy or Docker; `internal: true` network, no published port | `test_bad_authentication_never_reaches_docker`, `test_replayed_request_is_rejected` |
| T6 | A peer forges a result (a fake oracle output or build) | Replies are signed over the request nonce and body; the shim rejects an unsigned or wrongly signed reply with exit 125 | `test_shim_fails_closed[wrong_secret]` |
| T7 | A1 or A3 exhausts the host: huge output, endless run, many containers | Wall-clock ceiling, 64 MiB output cap with forced removal, stdin and body caps, concurrency gate that refuses when saturated, per-container memory/CPU/pid/file/tmpfs ceilings (a larger request is refused, a missing one is defaulted), hourly housekeeping of leaked labelled containers | `test_run_past_its_budget...`, `test_output_beyond_the_cap...`, `test_saturated_worker_refuses...` |
| T8 | A3 escapes the container | Unchanged from before: non-root, all capabilities dropped, no-new-privileges, no network, read-only source mounts, `fsize` rlimit. gVisor/rootless remain an owner decision | `tests/test_container_hardening.py` (existing) |
| T9 | Misconfiguration silently re-opens access (no key, no URL, short key) | The shim and the worker both fail closed: exit 125 / refuse to start; compose refuses without `DOCKER_GID`; `verify-production.sh` checks that the API has no socket and that the worker refuses a privileged request | `test_shim_fails_closed`, `test_config_refuses_an_unsafe_environment`, `tests/deployment/test_sandbox_topology.py` |
| T10 | Information disclosure through probes | `info` and `ps` return only a status; the worker log carries a bounded request summary, never stdin or program output | `test_probe_does_not_disclose_daemon_output` |

## What is NOT prevented (residual risk, owned by the register)

1. **The worker is root-equivalent.** If an attacker gets code execution inside it (a flaw in the request parser, the
   standard-library HTTP server, or the pinned CLI), they have the socket. The surface is one endpoint with a closed
   grammar, no shell and no `eval`, a read-only root, no capabilities and no outbound network; that is risk
   reduction. Removing it needs rootless Docker, a remote sandbox host or a user-namespace runtime (owner decision).
2. **Bind-source race (G-33).** The policy checks that the source has no symbolic link and exists; the daemon opens it
   a moment later. A1 owns the staging directory and could swap a directory for a link between the two. A sandbox
   container (non-root, no capabilities) could then see whatever host path that link targets that uid 10001 can read
   or write. Closing it needs worker-created staging or a daemon-side mount that does not follow links. Until then
   this is an accepted residual, narrower than the removed socket but real.
3. **A compromised API can still use the capability it legitimately has**: run allowlisted images against staged
   directories, read other runs' staging data, and submit as many policy-conforming runs as the gate allows. There
   is no per-run authorization binding between a request and an application.
4. **No transport encryption (G-34).** The channel is authenticated and integrity-protected but not encrypted. The
   network is `internal` and has two members; program input/output and compile commands cross it. mTLS with a
   certificate authority is the follow-up and needs an owner decision on PKI.
5. **The link key is shared.** A1 holds it, so the key protects against *other* peers, not against A1. Rotation is
   manual (`docs/operations/SANDBOX_WORKER.md`).
6. **Allowlist is by repository name.** The engine still pins digests per lane (oracle digest, build identity, runtime
   digest); the worker does not re-verify them. An operator who tags a hostile image `gnucobol-ocesql:latest` on the
   host defeats it (A5, out of scope).
7. **Not exercised against a live daemon in this change.** The policy, protocol, worker and shim are tested with a fake
   `docker`; the compose topology is tested at source level and `verify-production.sh` carries the live checks, but
   a full `docker compose up` smoke test of the new topology has not been run (Docker was not running on the
   development host). CI's Docker lane exercises the adapters on a local daemon, not through the worker.

## Verification checklist for an operator (after deploy)

`./scripts/deploy/verify-production.sh` must print PASS for: sandbox worker healthy; API has no docker socket mount;
API has no daemon socket; a privileged request is refused; a host-root mount is refused; a conforming `cobc --version`
runs through the worker. Any FAIL means the isolation is not in place: do not serve customer traffic.
