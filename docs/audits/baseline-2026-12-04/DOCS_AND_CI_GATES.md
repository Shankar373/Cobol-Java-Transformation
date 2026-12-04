> **Static audit, 2026-12-04, base `0c4f38f`.** Read-only code/doc inspection; no product tests or Docker were run to produce this file. Labels are conservative. GnuCOBOL 3.1.2 evidence never implies IBM/z/OS equivalence. Findings marked "suspected" are unconfirmed until reproduced by a test.

# Docs / CI / PR audit (read-only) - branch release/green-baseline-2026-12-04 @ 0c4f38f, audited 2026-12-04

Working tree note: `git status` shows 207 modified files (fixtures/*, frontend/*, mypy.ini, opencode.md, locks...). `git diff --ignore-cr-at-eol` is empty: it is CRLF/LF noise (autocrlf on Windows), not content. Do not commit it; set `core.autocrlf=false` / rely on .gitattributes before any commit or hash check (generation-hash and certification manifests are byte-sensitive).

## Newest evidence (ground truth used)
- 0c4f38f == head of PR #30 (`codex/enterprise-phases-continuation`). Runs on exactly 0c4f38f (push): CI 46275640102 success, Full integration 46275640144 success (10/10), Corpus certification 46275640131 success (5/5), Supply chain 46275640097 success; PR-event CI 46292235851 and Supply chain 46292235880 success.
- 5c46574 (parent) had Full integration FAILURE 46273762548 (missing exec bit on scripts/deploy/lib-sandbox-secret.sh, fixed by 0c4f38f). Same failure on branch codex/p2-ci-repair 46278158867.
- Committed corpus manifest (docs/reports/evidence/certification/certification_summary.json): 55 apps (fixtures dir has 56 `workload*` dirs; extra `workload-jcl` is JCL-only, no workload.py, not in corpus), per runtime x4: 45 VERIFIED / 9 refused by name / 1 UNAVAILABLE (workload-studentproc, cobc rejects), independent AGREE 45/45, CERTIFIED. Its `source.commit_sha` is 801d231, run 43188835053 and the file itself says commit/run are "asserted", toolchain image identities "not captured". So the 45/9/1/55 numbers agree with the manifest and with every current doc, but the manifest is not tied to 0c4f38f; the exact-SHA evidence lives only in CI artifacts (G-13 residual).
- ledger/gap register newest dates: 2026-11-29. Neither records CI evidence for 0c4f38f (ledger unit 45 says "see the follow-up docs commit"; unit 44 still says "none yet: not pushed"). The only record of the 0c4f38f runs is PR #30's body.

## Part 1 - Document reconciliation

| Doc | Last commit date | SHA(s) cited | Status vs newest evidence |
|---|---|---|---|
| README.md | 2026-11-29 (6af3d07) | b0c1f6b (as `main`) | Mostly honest ("not production-ready", no IBM claim). STALE: (a) says sandbox-worker topology "not yet validated live or in CI" - ledger/gap register show live 27/27 (bb6e493) and CI green on 0c4f38f; (b) "Branch note: work happens on impl/enterprise-platform; main = 44/54 b0c1f6b" - active line is codex/enterprise-phases-continuation / release/green-baseline (impl/enterprise-platform origin 116152f is an ancestor of HEAD); (c) states VSAM "KSDS, RRDS, ESDS" certified, but G-28 says RRDS BLOCKED and ESDS RBA refused; (d) 45/55 count current. |
| MASTER_IMPLEMENTATION_README.md | 2026-11-12 (e9fa4ef) | none | Has HISTORICAL SNAPSHOT banner. Contains "Universal ..." objective language (lines 201-214, 1470-1476) but line 247 says must NOT be represented as universal. Keep labelled historical. |
| STAGE_1_FINAL_COMPLETION_REPORT.md | 2026-11-15 (b2455ce) | b754599, f06e78e, c962efe, b0c1f6b | Verdict "STAGE 1 PARTIALLY COMPLETE until section 9 filled in" never updated; PR #28 head c962efe is fully contained in HEAD. Should be marked historical/superseded by docs/audits/STAGE_1_ACCEPTANCE_2026-11-27.md and baseline docs. Honest (nothing IBM-verified, not production-ready). |
| docs/README.md (index) | 2026-11-13 (d035327) | none | STALE: names `impl/enterprise-platform` as the branch to read; "Current truth" table points at reports/PHASE5_FINAL_CERTIFICATION.md and PHASE5_RELEASE_READINESS.md (2026-11-02, 44/54) first; omits release/green-baseline and the 2026-11-29 ledger state. |
| docs/PROJECT_STATUS.md, VERIFICATION_STATUS.md, SYSTEMAOPS_PRODUCT_STATUS.md, CONTRACT_STATUS.md | 2026-11-12 | fedb7dd, 32cf586, 7e1a0d1 | Carry "Dated snapshot (2026-11-02) 44/54, not current" banner - labelled correctly. Bodies still describe `codex/universal-core`; fine as history. Should be moved/labelled superseded (index still lists them as status docs). |
| docs/CAPABILITY_MATRIX.md | 2026-11-23 (84d6869) | 6145e89, 2e2f4ca, deeb855, a3ad2f0 | Header baseline note is 2026-10-22 (reconciled partially to 11-13). Row-level claims narrow and honest; header SHAs stale; no coverage of sandbox-worker/G-33 (not needed). Needs a "verified at" line pointing to 0c4f38f. |
| docs/SEMANTIC_PROOF_MATRIX.md | 2026-11-13 (d035327) | none | No date/SHA header in file; cannot be tied to evidence; recommend adding "as of" header. |
| docs/KNOWN_ISSUES.md | 2026-11-25 (bd6ce0d) | fedb7dd, c0c4f9b, b79f348, a6f4dad | Own banner says dated snapshot (BL-009, 2026-10-10); line 120 still "44 VERIFIED"; no entries for G-33/34/35. Historical. |
| docs/FINAL_GAP_REGISTER.md | 2026-11-29 (5c46574) | 4c11615, f0fb581, a3ad2f0, bb6e493 | Newest; titled "2026-11-12 audit" but rows updated 11-29. Header still says audited base 4c11615 / CI 4308...; G-13 (committed evidence is 44/54 baseline; fixed? summary json now 45/55 but cites 801d231) - status OPEN is itself stale. G-35 says "CI has not run on the commit" in the Gap cell while Status cell says partially closed; no entry for 0c4f38f green. G-18 says numeric-edited work "discarded 2026-11-12" while OWNER_DECISIONS #9 and ledger "Operational notes" say it is held uncommitted on feat/phase3-coverage - CONTRADICTION (repo memory says WIP kept safe; backup at C:/pwv/backup-phase3-dirty-2026-11-12 - verify). |
| docs/audits/EXECUTION_LEDGER.md | 2026-11-29 (5c46574) | 8b63eb7, 81802c7, b0c1f6b, bd00465 | Newest. Gaps: unit 44 "CI none yet" and unit 45 "see follow-up" never resolved; baseline table still shows `main` b0c1f6b / 44/54 (accurate for main). Operational notes: Dependabot PRs "#10-#27" - now also #29 and #31 open. |
| docs/audits/OWNER_DECISIONS.md | 2026-11-29 (6af3d07) | 55aa5c4 | Rows 1-3 map to G-02/G-03/G-01. G-34 mTLS/PKI decision is NOT a row in this file (only in G-34 / WORKER_ISOLATION_OPTIONS.md). Row 12 still says merge `impl/enterprise-platform`; actual proposed merge is PR #30 from codex/enterprise-phases-continuation. Row 9 conflicts with G-18 (above). |
| docs/baseline/* (5 files) | 2026-11-18 (3b7b64c, dd82031) | b2455ce(certified Stage 1), 9d8fab1 | Baseline of 2026-11-18; REMAINING_WORK item 1 ("which branch is base; PR #28 open") is resolved/obsolete (PR #28 contained; PR #30 exists). KNOWN_LIMITATIONS says certified SHA b2455ce - superseded by 0c4f38f runs. FEATURE_STATUS honest (VERIFIED narrow). SECURITY_STATUS (docker socket / Docker CLI finding) predates 55aa5c4 socket removal - stale. |
| docs/deployment/{ENVIRONMENT,PRODUCTION}.md | 2026-11-29 | 55aa5c4, 7c5f8f6 | Current. |
| docs/security/* | 2026-11-29 | 55aa5c4, 3328a27, bb6e493 | Current. DOCKER_SOCKET_HARDENING.md correctly marked Superseded (55aa5c4). IDENTITY_AND_SIGNING_DESIGN.md and WORKER_ISOLATION_OPTIONS.md are design-only (explicit "nothing implemented"). |
| docs/operations/* | CI_LEVELS 11-23, RUNBOOK 11-29, SANDBOX_WORKER 11-29, BACKUP_RECOVERY 11-03, CERTIFICATION_EVIDENCE 11-14 | 95e2c7a, cacdf60, 276fe67 | CI_LEVELS matches workflows (coverage >= 88, [full]/[certify]). BACKUP_RECOVERY/CERTIFICATION_EVIDENCE older than the worker topology; check for socket references. |

### Claims lacking evidence / needing care
- No doc found asserting "production-ready" positively; README, STAGE_1 report, SUBMISSION_GUIDE:239 and PR #30 all deny it. No positive IBM-equivalence claim: G-07, README, SEMANTIC_PROOF_MATRIX deny it. "Universal" appears only as roadmap/IR naming and explicit negations.
- Soft over-claims to fix: README "certified" VSAM "KSDS, RRDS, ESDS" vs G-28 (RRDS BLOCKED, ESDS RBA refused, alternate index structures not built); docs/README "Current truth" listing 44/54 reports first; README "Evidence: 45 of 55" is a fixture corpus (55 purpose-built apps) - it demonstrates a subset, not estate-scale compatibility (docs say so; keep wording); "every claim ... backed by a recorded comparison" is true only for the 45; G-01 "Partially closed" = worker is still root-equivalent.
- Stale numbers: "44 VERIFIED / 54 apps / 108 builds" in PROJECT_STATUS, VERIFICATION_STATUS, SYSTEMAOPS_PRODUCT_STATUS, CONTRACT_STATUS (banner'd), KNOWN_ISSUES:120, RUNTIME_ADAPTERS.md:21 (NOT banner'd - "corpus certification, 44/54 VERIFIED"), ENTERPRISE_ALIGNMENT_AUDIT, FULL_AUDIT_2026-11-03, ledger baseline row, README branch note, docs/reports/evidence/phase5/* (G-13).
- "45 VERIFIED / 9 refused / 1 unavailable per runtime across 55 apps" is sourced from: certification_summary.json (committed, schema systemaops.certification_summary), PROTOTYPE_HANDOFF.md:94,190 (run 43071563815 / 43083693133), FINAL_MASTER_AUDIT_REPORT.md:30,71,77, FINAL_DOCUMENTATION_COVERAGE.md:43, README:21, baseline/FEATURE_STATUS.md. Current manifest AGREES (45/9/1, 55 apps, all four runtimes identical, 9 refused = by-value, call-linkage, cics, claims, db2, dynamic-call, dynamic-call-valid, multiprog, redefines). Caveat: manifest cites 801d231 / run 43188835053 and does not capture image identities; exact-SHA proof for 0c4f38f is CI run 46275640131 artifacts only (could be refreshed with a [certify] commit that regenerates the summary).
- Docs that should be labelled historical/superseded: MASTER_IMPLEMENTATION_README.md (already), STAGE_1_FINAL_COMPLETION_REPORT.md, docs/PHASE*_COMPLETION_REPORT.md / PHASE_6_7_FINAL_REPORT / PHASE5D1 review, PROTOTYPE_HANDOFF.md (check - is "live record" but dated 11-12/13), opencode.md, docs/BACKLOG.md (599 KB), FILE_LEVEL_AUDIT.md, AUDIT_4_COMMITS.md, CODE_AUDIT_REPORT.md, CODE_OPTIMIZATION_REPORT.md, COBOL_UNIVERSALITY_ROADMAP.md (baseline fedb7dd), SUBMISSION_GUIDE.md (2026-10-21), the four 44/54 status docs, docs/baseline/* (2026-11-18), ARCHITECTURE_AUDIT_2026-11-01, FULL_AUDIT_2026-11-03, ENTERPRISE_ALIGNMENT_AUDIT, DOCKER_RUNTIME_IMAGE_AUDIT_2026-10-22, PROLEAP_PARSER_EVALUATION_2026-10-23.

### Open gap IDs
| ID | Sev | Gap | Status (as of 11-29 register) |
|---|---|---|---|
| G-01 | HIGH | Docker socket / sandbox | PARTIALLY CLOSED: API has no socket; worker holds it; live 27/27 + E2E spring_boot,quarkus (bb6e493). Open: worker root-equivalent. OWNER-BLOCKED (rootless Docker / remote host / gVisor choice + target host) |
| G-02 | HIGH | RBAC = 3 static bearer tokens, no OIDC/users/rotation | OWNER+EXT BLOCKED: no IdP config supplied; nothing implemented |
| G-03 | MED | Seal is hash/HMAC, not signature; no key custody | OWNER+EXT BLOCKED: no Sigstore/KMS/HSM choice; design only |
| G-04 | MED | SQLite + daemon-thread jobs not durable | ACCEPT pilot / OPEN prod; ADR-0016 (proposed, no code) defines S0-S4 stage boundaries; needs idempotent stages first |
| G-05 | MED | API open if no token outside prod | ACCEPT (dev only) |
| G-06 | MED | Git ingestion not in product API/UI | OPEN (library core exists; Stage 1 acceptance says Git/ZIP/dir ingestion done - register row stale) |
| G-07 | HIGH(claim) | No IBM Enterprise COBOL/JCL/DB2 evidence | EXT (IBM licence/runtime) |
| G-08 | HIGH(scope) | CICS/IMS/MQ simulator only | OPEN (Stage 3) |
| G-09 | MED | No real VSAM engine | OPEN; subset engine certified vs GnuCOBOL |
| G-10/11/12 | LOW-MED | Docs contradictions / banners | FNV (CI pending) - now CI green; should flip to FV |
| G-13 | LOW | Committed evidence 44/54 vs 45/55 | OPEN (summary json now 45/55 but cites 801d231) |
| G-18 | INFO | Old feat/phase3-coverage checkout discarded | CONTRADICTS OWNER_DECISIONS #9 |
| G-19 | INFO | ruff/mypy not installed locally | ACCEPT (stale: tools/mypy_gate exists; locks present) |
| G-28 | MED | VSAM RDW/ESDS/RRDS/alt-index | PARTIALLY CLOSED; RRDS BLOCKED (needs IBM ref); alt index not built |
| G-29 | LOW | Layout (SYNCHRONIZED, ODO, COMP-1/2) | PARTIAL/OPEN (needs IBM sample) |
| G-31 | MED | Pre-key checkpoint seals | PARTIALLY CLOSED (migration tool) |
| G-34 | LOW | Worker channel HMAC not encrypted, shared key, manual rotation | OPEN; OWNER-BLOCKED on PKI decision (CA, validity, revocation, custody) |
| G-35 | HIGH(valid.) | Worker topology validation | PARTIALLY CLOSED; live passed; CI green on 0c4f38f (not recorded in ledger) |
Closed: G-14..G-17, G-20..G-27, G-30, G-32, G-33 (2b7d8ea, live-verified bb6e493). G-16 resolved comment-only.

### Owner-blocked decisions
| Gap | OWNER_DECISIONS row | Blocked on |
|---|---|---|
| G-01 residual | #3 | Choice of daemon isolation (rootless/remote sandbox host/gVisor) + target host/orchestrator |
| G-02 | #1 | OIDC issuer/client/audience, claim-to-role mapping, token-validation library |
| G-03 | #2 | Signing identity (Sigstore keyless policy or KMS/HSM), evidence retention, key rotation owner |
| G-34 | none (missing row) | PKI: CA, validity, revocation, key custody for mTLS |
Other owner rows: #4 target DBs, #5 real DB2, #6 CICS/IMS entitlement (BL-132), #7 IBM MQ licence (BL-131), #8 runtime pin moves, #9 numeric-edited merge, #10 close Dependabot PRs, #11 service hosting, #12 merge to main.

## Part 2 - CI gates (python 3.11, ubuntu-24.04 / windows-2022)
Local env check: Python 3.11.9, Docker Desktop server 29.8.2, Node v22.23.4 (.nvmrc 22) all present.

| Gate | Workflow / job | Exact command | Local on Windows+Docker? |
|---|---|---|---|
| Capability truth | ci.yml `capability-truth` (+ `-windows`) | `pip install --require-hashes -r requirements-gate.lock`; `python -m pytest -q $(grep -v '^#' tests/capability_truth.txt \| grep -v '^$' [\| tr -d '\r'])` | Yes (needs bash; Windows job needs JDK 21 on host) |
| Dependency map | ci.yml capability-truth | `python tools/dependency_map.py --check` | Yes |
| Lint | `lint` | `pip install --require-hashes -r requirements-lint.lock`; `ruff check .` | Yes |
| mypy | `typecheck` | install requirements-dev.lock + requirements-typecheck.lock; `python tools/mypy_gate.py --check` (baseline tests/mypy_baseline.txt) | Yes |
| Generation hashes | `generation-hashes` | `python tools/generation_hashes.py --check docs/audits/generation_hashes.json` (110 builds) | Yes, but CRLF working tree can break byte-identity; use clean checkout/worktree |
| Fast backend | `fast-backend` x4 | `python -m pytest -q -W error::pytest.PytestWarning <paths>` groups: tests/discovery tests/evidence tests/tools; tests/transformation; tests/test_layer14_background_gate.py tests/test_layer14_readiness_assessment_bound.py; tests/sandbox tests/deployment/test_sandbox_topology.py | Yes (a few POSIX-only skips) |
| Frontend | `frontend`, `frontend-windows` | in frontend/: `npm ci`; `npm test`; `npm run build` | Yes |
| Hermetic suite | ci-full `backend-hermetic` / `-windows` | `python -m pytest -q -W error::pytest.PytestWarning tests` (requirements-dev.lock) | Yes (Windows variant is exactly local; Linux variant via WSL) |
| Coverage floor | ci-full `coverage` | `pip install --require-hashes -r requirements-coverage.lock`; `coverage run -m pytest -q tests`; `coverage report --fail-under=88` | Possible but long; threshold **88** (last recorded TOTAL 91 %) |
| Docker shards | ci-full `backend-oracle` x6 + `backend-oracle-complete` | build images (`bash scripts/ci/build-image.sh Dockerfile.gnucobol gnucobol-ocesql:latest`, s390x via QEMU, `Dockerfile.ocesql-pg ocesql-pg:latest`, `Dockerfile.maven-offline maven-offline-springboot:latest`), pull pinned runtime digest and tag eclipse-temurin:21-jdk, record provenance, `python tools/ci_shards.py --shards 6 --check/--index N`, `RUN_DOCKER_TESTS=1 SYSTEMAOPS_TEST_POSTGRES_DSN=... pytest -ra $(cat shard-files.txt)`, then `tools/ci_shard_proofs.py` (collected == executed) | Partially: image builds and a shard can run on Docker Desktop (needs bash/WSL for scripts, a Postgres service, no QEMU s390x lane on Windows without binfmt); full 6-shard + completeness proof is CI-only in practice (~15 min warm on CI) |
| Certification | certification.yml `certify` x4 runtimes + `summarize` | build gnucobol + maven images; `python scripts/e2e/run_fixture_apps.py` (E2E_TARGET=<runtime>), `scripts/e2e/verify_independent.py`, `scripts/e2e/certify_corpus.py --runtime R ...`, `python -m tools.certification_run_summary run-summary` | One runtime is runnable locally in WSL/Docker (hours); the exact-SHA four-runtime record is CI-only |
| Supply chain | supply-chain.yml | `pip_audit -r` on requirements.lock/-dev/-typecheck/-coverage; cyclonedx_py SBOMs; frontend `npm audit --omit=dev`, `tools/npm_audit_gate.py`, `npm sbom`; `scripts/supply-chain/build_release_manifest.py`; Trivy image scan only on schedule/dispatch/tag (report-only) | pip-audit/npm audit runnable locally (network); Trivy scan CI-only |

### Triggering full + cert on a new SHA
- ci.yml: every push; PR only to `main`. Supply chain: every push, PR to main, dispatch, weekly Mon 06:00 UTC.
- ci-full.yml (Level B) runs automatically on push to `main`, any `release/**` branch (this branch qualifies automatically), tags, nightly 02:00 UTC, workflow_dispatch, or a push whose head commit message contains `[full]`. The `[full]` match uses `github.event.head_commit.message` = only the LAST commit of the push; PR-event runs never trigger it.
- certification.yml (Level C) runs only on workflow_dispatch or push whose head commit message contains `[certify]` (again head commit only). Four runtimes spring_boot, plain_java, quarkus, micronaut, 180 min timeout, then `summarize`.
- No workflow defines `workflow_dispatch.inputs` (no parameters). Dispatch: `gh workflow run ci-full.yml --ref <branch>` and `gh workflow run certification.yml --ref <branch>` (also `ci.yml`, `supply-chain.yml`); dispatch on a pushed branch tests that branch head SHA. Trivy `image-scan` additionally needs dispatch/tag/schedule. Commit message must not be amended into an already-tested SHA: use a new commit tagged `[certify] [full]` (as 5c46574 / 0c4f38f did). Concurrency groups are per SHA, cancel-in-progress only for PR events.

## Part 3 - PRs
### PR #28 (stage1/vsam-completion -> impl/enterprise-platform)
Fully contained. `git merge-base --is-ancestor stage1/vsam-completion HEAD` = true; head c962efe (local == origin == PR headRefOid); `git log HEAD..stage1/vsam-completion` = 0 commits; `git cherry` empty; merge-base == c962efe. Also origin/impl/enterprise-platform (116152f) and origin/main are ancestors of HEAD. PR #30's body says PR #28 "should not be merged separately"; it can be closed as superseded (owner authorization needed).

### PR #31 (dependabot maven 3.9-eclipse-temurin-21 -> 3.10.0-eclipse-temurin-27), base main
Changes only Dockerfile.maven-offline FROM line (digest sha256:a83dca2f...). Runs on 846621b: CI 46535092976 (push) and 46535105285 (PR) FAILURE; supply chain success; certification skipped. Failing jobs: "Backend and COBOL/Java Docker tests" and step "Build project Maven image" (`scripts/ci/build-image.sh Dockerfile.maven-offline`, 3 retries).
Root cause (from `gh run view --log-failed`): the precache layer `RUN ... mvn -B -C -DskipTests dependency:go-offline package` (Dockerfile line 16-19) fails at once with `[FATAL] Non-resolvable parent POM for precache:precache:0.0.1: ... org.springframework.boot:spring-boot-starter-parent:pom:3.2.5 (absent): Could not find artifact ... in central (https://repo.maven.apache.org/maven2) and 'parent.relativePath' points at wrong local POM @ line 1, column 52`. It logs "Downloading from central" and fails ~16 ms later, i.e. the new Maven 3.10.0 / JDK 27 base cannot fetch/resolve the Spring Boot 3.2.5 parent POM from Central in the build (same Dockerfile with the 3.9/JDK21 base resolves it on every other run). It is a base-image incompatibility (Maven 3.10.0 resolver behaviour or JDK 27 TLS/transport), not a transient network error (identical on all 3 retries). Independently, the bump would change JDK 21 -> 27 in the build image, which conflicts with the pinned oracle/runtime identity (OWNER_DECISIONS #8: pin moves invalidate the certified corpus; Dockerfile comment pins Spring Boot 3.2.5 deliberately). Exact Maven/resolver root cause beyond the log was not reproduced (no fix attempted). Recommendation: do not merge; close/ignore with a Dependabot ignore rule; the exact-Maven repro would be `docker build -f Dockerfile.maven-offline` on that digest.
The same dependabot Docker bumps (#29 ubuntu 25.10, #11 python 3.15) touch pinned bases and fall under the same decision #8.

### Other open PRs vs docs
- #30 (codex/enterprise-phases-continuation -> main; head 0c4f38f; mergeable; 860 files, 68 under docs/README/MASTER/STAGE_1): the integration PR; body lists exact green runs and "not production approval". Its docs are the set audited above; any doc edits from this review should land on that branch/PR.
- #8 (feat/phase2-e2e-validation -> fix/false-success-baseline, 2026-11-01, 9 doc files incl. CAPABILITY_MATRIX, KNOWN_ISSUES, TRUST_BOUNDARY, CHANGE_LEDGER, DEPENDENCY_MAP): stale Phase-2 line; will conflict with / is superseded by #30. Close.
- #3 (codex/p0-validation-check -> main, CONFLICTING, 96 files, 5 doc files), #6 (CONFLICTING, 2 files), #1 (old, 10 files): stale 2026-09/10 candidates; close after #30.
- #29, #11-#27 Dependabot (README/docs not touched; #29 touches one Dockerfile). #11-#27 pre-date b0c1f6b and conflict with the pin policy; triage per OWNER_DECISIONS #8/#10.
