# Sandbox worker: root-equivalence (G-01) and transport (G-34) - options and the owner decisions that block closure

Status 2026-11-29. Companion to ADR-0015 and the threat model. Nothing below was implemented: each option needs an infrastructure or PKI
decision that is the owner's. What is *not* open: the API can no longer reach host root (verified live; see the execution ledger).

## G-01 residual: the worker holds the daemon socket

Compromise of the worker process still yields daemon access. Options, evaluated against this deployment (single host, Docker Compose,
GnuCOBOL/Maven/JDK images, bind-mounted staging, now worker custody copies):

| Option | Removes root-equivalence? | Fits today's topology | Cost / risk | Evidence we have |
|---|---|---|---|---|
| A. Rootless Docker for the worker's daemon (user namespace) | yes: a daemon escape lands as an unprivileged host user | yes, same socket protocol; ownership of staging/custody (10001) must be re-mapped and `--user 10001` re-verified | host prerequisites (newuidmap, rootless networking, cgroup v2 delegation), slower I/O, a separate image store (images must be rebuilt or loaded for it) | none: no rootless daemon was available on the development host |
| B. Remote sandbox host (worker talks to a daemon on a dedicated VM) | yes for the control-plane host; the sandbox VM becomes the blast radius | custody already copies data in and out of the sandbox; extending it to a network copy channel is the natural step | a second host to operate and patch, a network path, key management | custody design is compatible (G-33) |
| C. gVisor (`runsc`) or Kata as the sandbox container runtime | no (daemon unchanged) but removes the container-escape path (threat T8) | yes: the policy would pin `--runtime` | JVM and GnuCOBOL compatibility, performance, host install | none |
| D. Keep as is | no | n/a | residual documented | live verification 27/27, two runtimes VERIFIED end to end |

**Recommendation:** A for a single host, B for a multi-tenant or regulated deployment; C is complementary. **Blocking owner decision:**
which of A/B (and whether C) is approved, the target host and OS, and permission to change the daemon the control plane uses. G-01 therefore
stays *partially closed*.

## G-34: authenticated but unencrypted channel

Today: HMAC request signatures, signed replies, single-use nonces, an `internal: true` two-member network, a manually rotated shared key.
mTLS would add confidentiality of stdin/stdout/commands in transit, per-party identity (the worker tells the API from any other peer
without a shared secret) and certificate rotation/revocation.

Proposed design (**not approved, not implemented**): a deployment-local CA whose key is kept offline; short-lived (30-90 day) leaf
certificates for `api` and `sandbox-worker` issued by a script and mounted as file secrets; the worker requires a client certificate whose
subject is the API identity (`ssl.CERT_REQUIRED`, TLS 1.2+ only); the shim pins the CA and the worker name; the HMAC layer stays as
defence in depth. Failure tests to write with it: expired, wrong-CA and wrong-subject clients refused, wrong-name server refused by the
shim, plaintext refused, rotation with overlap, missing CA fails closed.

**Blocking owner decisions:** who runs the CA (a private CA the deployment generates, the customer's PKI, or a service mesh), validity and
rotation period, revocation expectation, and whether a CA key on the deployment host is acceptable custody. Until decided the channel is
documented as unencrypted (G-34 OPEN).
