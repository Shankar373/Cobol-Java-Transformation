# SystemaOps baseline status (canonical)

Audit date: **2026-12-04**. This is the single current-status document; older status reports are historical.
Repository: <https://github.com/Shankar373/Cobol-Java-Transformation>

| | |
|---|---|
| Evidence baseline | `codex/enterprise-phases-continuation` @ `0c4f38f6f0ba50c7d103f3f4240088b4a0be7754` (PR #30, draft) |
| Release branch | `release/green-baseline-2026-12-04` = evidence baseline + the changes listed in "What this baseline changed" |
| Release-branch CI | Recorded in the draft pull request for the release branch (a file in the commit cannot cite its own SHA). **Until those runs are green on that exact SHA, this branch is not GREEN.** |
| Verdict | **Engineering handover baseline. Controlled pilot only. NOT production ready.** |

## 1. What the product is

A control plane that ingests a COBOL source tree (ZIP, or Git on a separate Discovery path), analyses it, transforms it to Java for
one of four runtimes, compiles and runs the Java candidate and the original COBOL under GnuCOBOL (the oracle), compares them
differentially, seals the evidence, and issues a verdict. Download and approval are gated on a VERIFIED verdict.
Architecture and code map: `docs/ARCHITECTURE.md`, `docs/HANDOVER.md`.

## 2. Evidence for the baseline commit `0c4f38f`

All runs below are on the push event for that exact SHA and concluded `success`.

| Gate | Run |
|---|---|
| SystemaOps CI (lint, type, hermetic Linux and Windows, frontend, capability truth, dependency map, generation hashes, coverage floor 88) | [46275640102](https://github.com/Shankar373/Cobol-Java-Transformation/actions/runs/46275640102) (PR event: [46292235851](https://github.com/Shankar373/Cobol-Java-Transformation/actions/runs/46292235851)) |
| Full integration validation (Docker, GnuCOBOL oracle, 6 backend shards plus completeness proof) | [46275640144](https://github.com/Shankar373/Cobol-Java-Transformation/actions/runs/46275640144) |
| Corpus certification, four runtimes | [46275640131](https://github.com/Shankar373/Cobol-Java-Transformation/actions/runs/46275640131) |
| Supply chain (pip-audit, npm audit, SBOMs) | [46275640097](https://github.com/Shankar373/Cobol-Java-Transformation/actions/runs/46275640097) |

Corpus result (committed `certification_summary.json`, independent re-check 45/45): per runtime **45 VERIFIED, 9 refused by name,
1 UNAVAILABLE (`workload-studentproc`) across 55 applications**, for `plain_java`, `spring_boot`, `quarkus` (command mode) and
`micronaut` (command mode). The committed summary cites an earlier commit (`801d231`); the exact-SHA record is the CI artifact of run
46275640131. It was not re-measured locally.

**Disclosures.** The Trivy image scan is **report-only and was skipped** in those runs; it is not a blocking security gate.
Every VERIFIED result is **GnuCOBOL 3.1.2** evidence. Nothing is verified against IBM Enterprise COBOL or z/OS. SQL is
checked against OCESQL + PostgreSQL, not DB2. Test counts quoted elsewhere were not re-run in this audit.

## 3. Capability matrix (summary)

Labels: VERIFIED, IMPLEMENTED_TESTED, IMPLEMENTED_NOT_RUNTIME_VERIFIED, PARTIAL, UNSUPPORTED, REFUSED_BY_DESIGN, NOT_IMPLEMENTED,
BLOCKED_EXTERNAL, OWNER_DECISION_REQUIRED, NOT_TESTED. "VERIFIED" here means GnuCOBOL-oracle evidence for a **bounded subset**.
Row-level detail, files and tests: `docs/audits/baseline-2026-12-04/COBOL_MAINFRAME_MATRIX.md` and `PLATFORM_PIPELINE_MATRIX.md`
(static audits; nothing in them was executed by the audit).

| Area | Status |
|---|---|
| Control flow, arithmetic, sequential/indexed files, file status, SEARCH, SORT, MERGE, INSPECT, numeric-edited PIC, static CALL | VERIFIED (bounded subsets, GnuCOBOL) |
| Parsing/IR, numeric COMP family, COPYBOOK, REDEFINES/OCCURS, relative files, BY VALUE | PARTIAL |
| VSAM KSDS/alternate keys | PARTIAL (GnuCOBOL-proven narrow shapes); RRDS migration BLOCKED; ESDS RBA NOT_IMPLEMENTED |
| JCL preprocess | IMPLEMENTED_TESTED; JCL parse/execute, IDCAMS (DEFINE/LISTCAT/BLDINDEX/ALTER absent), DB2/EXEC SQL: PARTIAL |
| CICS, IMS, MQ | UNSUPPORTED in the product gate (simulators exist, IMPLEMENTED_TESTED; CICS mapping lane not wired) |
| ZIP ingestion, checkpoints, discovery, planning, codegen, compile, execute, oracle comparison, evidence, verdict | VERIFIED on the corpus path (GnuCOBOL) |
| Four runtimes: plain_java, spring_boot, quarkus, micronaut (command mode) | VERIFIED; `jakarta_ee` PARTIAL (generation profile only) |
| Git ingestion | PARTIAL (API and tests exist; no application-flow UI) |
| Decomposition | PARTIAL (read-only, no UI) |
| AuthN/AuthZ | PARTIAL: three static bearer tokens (G-02) |
| Sandbox worker | PARTIAL: socket held by worker only, still root-equivalent (G-01); channel not encrypted (G-34) |
| Persistence and job processing | PARTIAL: single process, SQLite, restart marks in-flight runs FAILED (G-04) |
| Monitoring | PARTIAL: JSON logs, `/health`, `/ready`; no metrics or alerting |
| IBM equivalence, real IdP, KMS/HSM signing, IBM CICS/IMS/MQ/DB2 | BLOCKED_EXTERNAL |
| Artifact signing, worker PKI, decomposed-service hosting, daemon isolation | OWNER_DECISION_REQUIRED |
| Production deployment | NOT READY |

## 4. Known defects found by this audit

Static findings; each says whether it was reproduced.

| ID | Finding | State |
|---|---|---|
| A1 | RBAC: a `viewer` could read VSAM migration reports and converted datasets because the dataset rule matched a path the live routes never use (`api/rbac.py`) | **Reproduced, fixed**, regression tests in `tests/test_rbac.py` |
| A2 | Approval and export gate (`api/service.py` `require_verified_evidence`, `api/app.py` `download_generated`) does not consult the integrated proof `central_status`, so a run with DB2/JCL/CICS dependencies can be approved and downloaded as verified while its integrated proof is not VERIFIED | Confirmed by reading; **not fixed, not reproduced by a test; behaviour change needs an owner decision** |
| A3 | ZIP/Git runs certify one execution on empty stdin/inputs and the verdict scope does not say so (`api/workload_contract.py`) | Suspected, not fixed |
| A4 | Seal/download follow symlinks (`api/artifact_seal.py`, `engine/sandbox/custody.py`) | Suspected, reachability unproven |
| A5 | RELATIVE file with sequential `READ NEXT` iterates an index the relative records are not stored in, giving an immediate AT END; classified SUPPORTED | Suspected, needs a GnuCOBOL differential |
| A6 | Zero-row SQL `UPDATE`/`DELETE` returns SQLCODE 0 where DB2 returns +100 | Suspected, not fixed |
| A7 | JCL parser silently drops JCLLIB, OUTPUT and DD LRECL; PARM is never passed to programs. Fix exists on unmerged `codex/stage2-jcl-policy-wip` | Reproduced for the parser; not fixed here |
| A8 | Two RRDS stories: the engine refuses it, `enterprise/vsam/migrate.py` migrates it with a repo-invented 4-byte RRN export format | Suspected, documentation-level conflict |
| A9 | The capability-truth gate checks that a proof file exists and contains an oracle marker string, not that the test ran | By design of the gate; it is weaker than its name implies |
| A10 | VSAM job service is not durable in the production topology (in-memory or SQLite) | Confirmed by reading |
| A11 | CORS allows GET/POST only; the frontend VSAM upload uses PUT (cross-origin deployments only) | Suspected |
| A12 | Sandbox worker reads up to 64 MB before checking the HMAC, no read timeout (denial of service only; auth and replay are sound) | Suspected |
| A13 | Frontend never calls `/ingest/git`, `/blueprint`, `/decomposition`, `/validation-summary`; response types omit `readiness` | Confirmed by reading |

Not found: false VERIFIED paths in verdict derivation (`engine/verdict/derivation.py`), archive-ingestion guard gaps, runtime-selection
mismatches on the main path, stale-worker races.

## 5. Production-readiness assessment

**Not production ready.** Blocking items (owner input needed): OIDC/SSO and tenant isolation (G-02), external signing (G-03),
daemon isolation (G-01), worker channel PKI (G-34), durable run queue (G-04, design only in ADR-0016), backup/restore drills,
monitoring and alerting, load and disaster-recovery testing, real IBM runtime evidence, and a customer COBOL estate with trusted
reference outputs. Details and acceptance criteria: `docs/audits/OWNER_DECISIONS.md`, `docs/FINAL_GAP_REGISTER.md`.

## 6. Security limitations

Static bearer tokens, no per-user identity (approver is a free-text string); seal is a hash/HMAC, not a signature; sandbox
daemon is root-equivalent; worker channel is a shared-key HMAC without encryption. Secret scan: no real secrets found in the
HEAD tree and the added lines of the last 300 of 625 commits (regex-based; all hits were test placeholders). **Full-history scanning
has not been done**; run gitleaks or trufflehog over all history before any public release.

## 7. Pull requests

- PR #30 is the integration PR and contains Stage 1 (PR #28 is fully contained, `git cherry` empty). #28 can be closed as superseded by the owner.
- PR #31 (Maven 3.10 / JDK 27) fails at `mvn dependency:go-offline` resolving the Spring Boot 3.2.5 parent POM, and moves the build JDK from 21 to 27, against the pinned-identity rule (OWNER_DECISIONS #8). **Do not merge.**
- Other Dependabot PRs were not evaluated.

## 8. Recommended next phase

1. Decide A2 (gate approval/export on `central_status`) and implement it with a test.
2. Reproduce and fix A5, A6, A7 with GnuCOBOL differentials.
3. Owner decisions for G-01/G-02/G-03/G-34, then durable job queue (G-04).
4. Wire Git ingestion and decomposition into the application UI.
5. Split the oversized engine files (`cobol_parser.py`, `cobol_to_java_mapping.py`, over 5,000 lines each).

## 9. What this baseline changed

- `api/rbac.py` and `tests/test_rbac.py`: defect A1.
- `frontend/package-lock.json`: `ws` 8.21.3 to 8.23.1 (dev-only, via `jsdom`) for GHSA-37g9-w4hg-h9qr, a high-severity advisory published after
  the 2026-11-29 green run. The supply-chain gate correctly failed on it on this branch's first push; after the bump `npm audit` reports 0.
  Frontend tests (25 files, 226 tests), production build and bundle secret guard pass locally.
- First push of this branch (`41b8a27`): SystemaOps CI passed; Supply chain failed on the `ws` advisory above; Full integration and Corpus
  certification each failed on infrastructure (a `curl` 429 downloading the pinned Temurin JDK for the OCESQL image, and a BuildKit
  containerd ingest-lock error building the Maven image). No Dockerfile was changed for those; re-run results are in the draft PR.
- Documentation: this file, `docs/HANDOVER.md`, README status corrections, historical banner on the Stage 1 report, four stale path
  fixes, two stale "44/54" figures, and the audit appendices under `docs/audits/baseline-2026-12-04/`.
- Nothing was deleted. No fixtures, evidence or lockfiles were touched.

## 10. Known documentation drift not yet fixed

`docs/SEMANTIC_PROOF_MATRIX.md` contradicts itself on `**`, intrinsics, MERGE/SEARCH/NEXT SENTENCE and alternate keys;
`docs/baseline/FEATURE_STATUS.md` (2026-11-18) overstates RRDS/variable-ESDS and understates DB2; G-18 and OWNER_DECISIONS #9
disagree on where the numeric-edited work is held; G-34 has no OWNER_DECISIONS row; the execution ledger has no record of the
`0c4f38f` runs. Treat those documents as historical until reconciled. Full list: `docs/audits/baseline-2026-12-04/DOCS_AND_CI_GATES.md`.
