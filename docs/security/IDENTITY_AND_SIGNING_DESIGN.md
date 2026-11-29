# Identity (G-02) and artifact signing (G-03): design and what the owner must provide

Status 2026-11-29 at `3328a27` plus the sandbox worker change: **design only, nothing here is implemented.** This
document exists so the integrations can be built without guessing, and so nobody mistakes the current code for them.
No OIDC, KMS, HSM or signature is simulated anywhere in the product, and none will be until the inputs below exist.

## G-02 identity and authorization

### What exists (audited)

`api/rbac.py` (79 lines): three static bearer tokens mapped to `viewer` / `operator` / `approver`
(`parse_role_tokens`, `required_role`, `allows`, `role_for_token`), an optional admin token, 403 audit events and a
fail-closed production configuration. There are no users, no sessions, no expiry, no revocation, no rotation without a
restart, and no per-resource ownership: any `operator` can act on every application.

### Target

A `Principal(subject, roles, tenant, issued_at, expires_at)` produced by an `IdentityProvider` seam in front of
`rbac.allows`. Enforcement code does not change; only the source of the principal does. Resource ownership adds a
`tenant` (or owner) column on applications and runs and a check in every handler that loads one.

### What the owner must decide / provide (blocking, `OWNER_DECISIONS.md` row 1)

1. The identity provider and protocol (OIDC against which issuer; SAML is a different build).
2. Issuer URL, client id/audience, and the signing-key discovery endpoint (JWKS) the API may reach, or a network path to it.
3. The claim-to-role mapping (which group claim becomes `approver`) and the tenant claim, if any.
4. Session lifetime, whether refresh tokens are in scope, and the logout/revocation expectation.
5. A token-validation library decision (a maintained OIDC/JOSE library rather than hand-rolled JWT parsing).

### Acceptance tests to write with the integration (not before)

Expired, not-yet-valid, wrong issuer, wrong audience, wrong algorithm (`none`, HS256 with the public key), unknown `kid`,
JWKS fetch failure (fail closed), clock skew bounds, role from an untrusted claim, cross-tenant read/write refused, the
static tokens disabled when OIDC is on (or explicitly kept for service accounts, with their own audit trail).

### Honest interim

Static tokens remain the control. Operational mitigations (documented, not new claims): per-deployment random tokens,
rotation by restart, nginx rate limits, the 403/auth audit events. Do not describe this as SSO or per-user access.

## G-03 artifact signing and key custody

### What exists (audited)

`api/artifact_seal.py`: a SHA-256 seal over generated bundle files and `enterprise/discovery` HMAC checkpoint seals
keyed by `SYSTEMAOPS_STORE_KEY`. They detect filesystem substitution; a database writer can rewrite bytes and seal
(`docs/decisions/L3_7_TRUSTED_SIGNING_DECISION_RECORD.md`, threats T1-T5, status BLOCKED).
`SYSTEMAOPS_STORE_KEY` is a symmetric key held by the API: it gives tamper-evidence against writers who lack the key,
not authenticity or non-repudiation.

### Target

A `Signer` seam (`sign(digest) -> signature + key id + algorithm`, `verify(...)`) over the existing seal digest, with the
verifying side separable from the signing side so a consumer can verify without access to the signing key. The record
stores `key_id`, algorithm and signature next to the seal; approval and export refuse an unsigned or unverifiable
bundle when signing is required by policy (never silently downgrading `signed: true` to `false`, threat T2).

### Options and what each needs from the owner (blocking, `OWNER_DECISIONS.md` row 2)

| Option | Gives | Owner provides |
|---|---|---|
| Sigstore keyless (OIDC identity -> short-lived certificate, transparency log) | no long-lived key; public verifiability | the signing identity and workflow, acceptance of the public transparency log (metadata leaves the building), network egress from the signer |
| Cloud KMS asymmetric key (AWS KMS, Azure Key Vault, GCP KMS) | key never leaves the HSM-backed service; audit log; rotation | the cloud account, key policy, who may call `Sign`, rotation and retention policy |
| On-prem HSM / PKCS#11 | custody inside the customer's boundary | the device, slot, operator procedures |
| Local key file | simplest | not acceptable as the production answer: A3 (API compromise) holds the key |

Common to all: the retention period for evidence and signatures, who may rotate or revoke keys, how verifiers learn the
public key (key id registry), and a replay rule (a restored backup must not resurrect a stale approval: bind the
signature to the run id and a monotonic approval counter).

### Acceptance tests to write with the integration

Algorithm confusion refused; key id not in the registry refused; revoked key refused; downgrade refused; signature over
different bytes refused; backup-replay of an old approval refused; signing outage fails the export closed, never opens it.

### Honest interim

The seal is described everywhere as filesystem-substitution detection. No document may say "signed" for a bundle until a
`Signer` backed by an owner-chosen key custody exists and is verified in CI.

## Not in this change

The sandbox worker link key (ADR-0015) is an HMAC shared secret between two of our own containers. It is not a signing
identity, not evidence signing, and does not close G-03.
