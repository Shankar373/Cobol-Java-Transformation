# SystemaOps - Prototype Handoff

Branch: `impl/enterprise-platform` (never merged into `main`). Written 2026-11-11 from the repository state and the
evidence cited below; nothing here is asserted without a commit, a workflow run or a command output behind it.

**Verdict: READY WITH DOCUMENTED LIMITATIONS (prototype).** **Production readiness: NOT READY** (section 9).
The prototype verdict applies to the certified commit `407e601` (section 1), whose three required workflows are green
(section 3); the earlier certified commit `cefa768` is green too.

## 0. Final audit addendum (2026-11-12)

A repository-wide audit of `4c11615` found the certified subset sound and the roadmap far from complete. Read
[FINAL_MASTER_AUDIT_REPORT.md](FINAL_MASTER_AUDIT_REPORT.md), [FINAL_GAP_REGISTER.md](FINAL_GAP_REGISTER.md) and
[FINAL_DOCUMENTATION_COVERAGE.md](FINAL_DOCUMENTATION_COVERAGE.md). Verdict: **READY FOR CONTROLLED PILOT - DOCUMENTED
LIMITATIONS**; production NOT READY. Metrics (judgement-based, weights stated there): certified subset 74/100, full
enterprise roadmap about 45 %, documentation coverage 81 % strict. `4c11615` is docs-only on top of `407e601`; the
corpus certification of record for both is run 43083693133 (45/55 VERIFIED x 4 runtimes, AGREE 45/45). The audit's own
changes are documentation-only. Evidence on the audit commit `f0fb581`: SystemaOps CI
[43143318343](https://github.com/Shankar373/Cobol-Java-Transformation/actions/runs/43143318343) success (10/10 jobs), supply chain
[43143318364](https://github.com/Shankar373/Cobol-Java-Transformation/actions/runs/43143318364) success, and corpus certification, skipped on push by design (it needs
`[certify]` or a manual dispatch), run manually on that exact HEAD as
[43172901037](https://github.com/Shankar373/Cobol-Java-Transformation/actions/runs/43172901037): success on all four runtimes, 45/55 VERIFIED each, AGREE 45/45. The handoff
commit that records this is itself docs-only and does not re-trigger certification; its code is identical to `f0fb581`.

## 0b. Validation summary and the local "candidate exit -1" diagnosis (2026-11-12)

`GET /runs/{id}/validation-summary` (`engine/verification/validation_summary.py`, tests in
`tests/verification/test_validation_summary.py`) derives Conversion, Compilation (with the recorded JDK), Runtime and Business
equivalence from stored evidence only; see the README section "Validation summary and what is not proven". JDK used: the Maven
build image and the pinned `eclipse-temurin:21-jdk` runtime run OpenJDK 21.0.12 and the generated poms set
`maven.compiler.release` 21 (floor required: 17).

A local `plain_java` run of `fixtures/workload-arithmetic` ended ERROR with the candidate at exit -1. **Root cause (proven):**
not a Windows bug. The adapter refuses to build when the local Maven image id differs from the identity pinned in
`test-artifacts/docker-image-provenance.json` (local `sha256:2300...` vs pinned `sha256:aea0...`); the candidate is then
recorded as a build that did not complete, and the platform compares an empty candidate. With the pin satisfied (checked by
overriding the expected identity in memory, no file changed) the same project builds and prints the oracle's output with exit 0.
Fix for a developer: after rebuilding the Maven image run `python scripts/record_docker_image_provenance.py` (CI does this in
`certification.yml`). It is intentionally fail-closed, so no code change was made; the summary shows it as Compilation FAIL with
the stated basis.

Evidence for the summary feature (all verified, none estimated):
- Code commit `801d231` (`[certify]`): corpus certification [43188835053](https://github.com/Shankar373/Cobol-Java-Transformation/actions/runs/43188835053) success on all four runtimes; its
  summaries are committed in `docs/reports/evidence/validation_summaries/` (46 per runtime, 45 PASS/PASS/PASS/PASS plus one
  Compilation FAIL / NOT_EVALUATED, identical on the four runtimes, JDK 21.0.12 in every row).
- CI on `801d231` ([43188835001](https://github.com/Shankar373/Cobol-Java-Transformation/actions/runs/43188835001)) **failed** at "Dependency map is current" (I regenerated the map while the new
  module was untracked). Fixed in `af79342`; this is the only failing gate and it was a documentation-artifact defect, not a code defect.
- `af79342`: SystemaOps CI [43198594347](https://github.com/Shankar373/Cobol-Java-Transformation/actions/runs/43198594347) success 10/10, supply chain [43198594348](https://github.com/Shankar373/Cobol-Java-Transformation/actions/runs/43198594348) success,
  corpus certification skipped by design (no `[certify]`; the code is identical to `801d231`).
- Local checks run before pushing: pinned ruff 0.14.0 clean; mypy ratchet clean (209 known); dependency map current;
  validation-summary tests 22 passed; API/gate focused set 166 passed.

## 0c. Old checkout disposition (2026-11-12)

The old `feat/phase3-coverage` checkout (23 modified + 10 untracked) was discarded on the owner's instruction after its backup was re-verified (`dirty.tar` and `tracked.diff` SHA-256 OK; same 33 paths as the live tree). It is now clean at `d68331f`. The backup is outside the repo, on the audit machine only: `C:/pwv/backup-phase3-dirty-2026-11-12/`. No unique work was lost (see G-18 in `FINAL_GAP_REGISTER.md`).

## 0e. Priority 2: production readiness and security hardening, first increment (2026-11-29)

Started from the exact head `3328a274eef8674f7e3ed7082a30916f0b9c171a` on `codex/enterprise-phases-continuation`; code commit `55aa5c4`
(not pushed, not merged into `main`). **Production readiness: still NOT READY.**

* **G-01 partially closed.** The API container has no Docker socket, socket group or CLI; a policy-bound sandbox worker is the only
  holder (ADR-0015, `docs/security/SANDBOX_WORKER_THREAT_MODEL.md`, `docs/operations/SANDBOX_WORKER.md`). Open: the worker is itself
  root-equivalent if compromised, G-33 bind-source race, G-34 unencrypted channel, **G-35 the topology has not run against a live
  daemon or in CI**.
* **G-02, G-03 audited, unchanged, and not simulated.** Static role tokens and hash/HMAC seals remain; the integration design and the exact
  owner inputs are in `docs/security/IDENTITY_AND_SIGNING_DESIGN.md`.
* **G-04 re-audited.** The existing PostgreSQL leased-worker is `VsamJobService` only; main runs are still daemon threads. No second
  queue was built; adopting the lease code for main runs is a separate unit that first needs idempotent stages.
* **Continuation (2026-11-29):** CI repaired (`25a3863`); first live compose run passed 27/27 and two runtimes E2E (exact export of `bb6e493`) after fixing two defects it exposed; G-33 closed by worker custody (`2b7d8ea`); G-01 residual and G-34 evaluated, blocked on owner decisions (`docs/security/WORKER_ISOLATION_OPTIONS.md`); G-04 stage boundaries defined (ADR-0016, no code); G-02/G-03 untouched (no owner inputs). Ledger unit 45. **P2 not complete.**
* Evidence: 163 sandbox tests plus the deployment, CI-level, shell-contract, container-hardening and phase-4 security suites pass locally;
  generation hashes identical (110); ruff/mypy clean on the new code. No CI run, no four-runtime certification and no live compose smoke test
  exist for `55aa5c4`. Ledger unit 44.

## 0d. Release-confidence validation of the branch head (2026-11-29)

Validated **code head `bd00465`** (parent `47ec19e`, both on top of `76b496e`) on branch `codex/enterprise-phases-continuation`. Both
commits were pushed in one event, so every workflow ran on that exact SHA; `bd00465` carries `[certify]` and `[full]` in its message,
which is what triggers corpus certification and the full integration lane on a push. Nothing was merged into `main`. Full tables
(job-by-job counts, read from the logs, none estimated): [reports/EXACT_HEAD_ENTERPRISE_BASELINE.md](reports/EXACT_HEAD_ENTERPRISE_BASELINE.md)
section 5.

| Workflow | Run | Result |
|---|---|---|
| SystemaOps CI (level A) | [46248655829](https://github.com/Shankar373/Cobol-Java-Transformation/actions/runs/46248655829) | success, 10/10 jobs |
| Supply chain (SBOM + scanning) | [46248655886](https://github.com/Shankar373/Cobol-Java-Transformation/actions/runs/46248655886) | success (the report-only Trivy image scan runs only on a schedule, a dispatch or a release tag, so it is skipped on push by design; the gating Python and frontend audits ran) |
| Full integration validation (level B) | [46248655949](https://github.com/Shankar373/Cobol-Java-Transformation/actions/runs/46248655949) | success, 10/10 jobs |
| Corpus certification, four runtimes | [46248655921](https://github.com/Shankar373/Cobol-Java-Transformation/actions/runs/46248655921) | success, 5/5 jobs |

Headline numbers: hermetic Linux **10,399 passed / 680 skipped / 8 xfailed** (the same suite under coverage, TOTAL 91 % against the 88 %
floor); hermetic Windows **10,391 passed / 688 skipped / 8 xfailed**; Docker lane **11,087 test cases executed = 11,087 collected**
(11,067 passed over 6 shards, the completeness job proved every required proof ran and no test dropped); capability gate 1,426 passed
(Linux and Windows); fast backend 2,464 + 1,375 + 8; frontend 226 tests / 25 files on both OSes; generation hashes **identical, 110
builds**; certification **45 VERIFIED / 9 refused by name / 1 UNAVAILABLE of 55, independent AGREE 45/45, CERTIFIED on each of
plain_java, spring_boot, quarkus and micronaut**, `certified=True toolchain_provenance_complete=True`.

Two defects of the branch were found by running the complete suite and fixed before pushing; neither was hidden by weakening a test:

1. `47ec19e` - two tests executed only by the full integration lane were stale at `76b496e` (level A runs neither file): the
   fast-backend matrix assertion after `3c41a97` added the control-plane service group, and a VSAM-discovery API fixture whose fake
   service lacked `source_binding`, so the discovery route answered 500. Gap **G-30**.
2. `bd00465` - checkpoints sealed without `SYSTEMAOPS_STORE_KEY` were refused the moment the key is configured (Stage 1 D4 makes the key
   mandatory in production), which blocked every pin, materialisation and reuse of such a store. The migration
   (`enterprise/discovery/checkpoint_migrate.py`, CLI `scripts/migrate_checkpoint_seals.py`) is dry-run by default, verifies the
   unkeyed seal and every recorded hash of the checkpoint before touching anything, rewrites only `checkpoint.json` atomically with
   HMAC-bound `seal_upgraded_from` provenance, re-verifies under the key, restores read-only modes, and rolls back to the original bytes
   on any failure; a store keyed under another key or unverifiable is refused, never repaired. Procedure: `operations/RUNBOOK.md`.
   Gap **G-31** (residual: offline operator step, not key rotation).

Also executed for this validation, on Linux (WSL, Ubuntu 24.04) because this host is Windows: the git symlink refusal, directory-link and
checkpoint-integrity tests, **102 passed / 4 skipped** (the Windows-only junction cases), and six related ingestion/extraction suites,
**159 passed**. Gap **G-32**.

Local runs on this machine, independently of CI: the whole hermetic suite on Windows **10,381 passed, 698 skipped, 8 xfailed** in 27m27s
(0 failed) and on Linux in WSL **10,399 passed, 680 skipped, 8 xfailed** in 18m20s (exit 0) - the same counts CI's two hermetic lanes
reported. `ruff check .` clean, `tools/mypy_gate.py --check` clean against the baseline (208 known errors), `tools/dependency_map.py
--check` current, `tools/generation_hashes.py --check` identical (110 builds).

**What this validation does not establish.** The Docker oracle and candidate lanes, the coverage run and the four-runtime corpus were
executed only in CI (the local machine has no running Docker daemon); the certification evidence lives in that run's artifacts, not in
this repository; the Windows-only junction tests have no lane that runs them. This documentation commit is itself tagged `[full]` and
`[certify]`, so level B and the four-runtime corpus re-run on the exact head this file ships at (code identical to `bd00465`); their
run IDs and counts are recorded in the follow-up documentation-only commit, which does not re-trigger them in turn - its own level A and
supply-chain runs are read at the branch head. Section 9 (production readiness: NOT READY) and the open blockers in
`FINAL_GAP_REGISTER.md` (G-01..G-09, G-13, G-19, G-31 residual) are unchanged by this validation.

## 1. What this is

A deterministic, rule-based COBOL to Java modernization platform with **no LLM anywhere in the pipeline**. It parses a
supported COBOL / VSAM subset, generates a Java project for one of four runtimes (Plain Java, Spring Boot, Quarkus,
Micronaut), runs the original COBOL under GnuCOBOL 3.1.2 and the generated Java in sandbox containers, and compares
stdout, stderr and exit status. Anything it cannot prove is refused by name, not approximated.

* **Certified commit: `407e601`** - all three required workflows succeeded on it (section 3). It contains everything in section 2:
  the CORRESPONDING feature (`8a9f6ac`), the runtime-selection and deployment fixes, and the documentation reconciliation.
  `cefa768` (before CORRESPONDING) is also fully green. `a3bb8cd` and `0d61f2c` have no workflow run of their own; they are
  covered by `407e601`.
* This file records those results, so it is committed afterwards in a documentation-only commit with its own workflow runs;
  read that commit's conclusions in GitHub Actions (the branch head).
* Evidence classes used: `VERIFIED` (GnuCOBOL 3.1.2 differential), SQL via OCESQL + PostgreSQL 14, and
  `SIMULATOR_VERIFIED` (in-repo simulators). **There is no IBM runtime evidence, so no IBM equivalence is claimed.**

## 2. Commits of this stage (oldest first, on top of `f0418a1`)

| Commit | Purpose |
|---|---|
| `442d5f5` | image builds report runner DNS, retry five times, host-network retry |
| `c221fb1` | **the user must choose the runtime**: required API field, no default in service / store, UI starts on "Select a runtime", frontend wait budget and test timeout widened |
| `8fc2999` | `build-production.sh` builds through the retrying `build-image.sh` |
| `dbbadc9` | `HTTPS_BIND` selects the edge interface (default unchanged) |
| `ff4fce2` | apt mirror fallback (first version, `azure.archive.ubuntu.com`) |
| `e6215db` | UI placeholder ellipsis stored as UTF-8 (a Windows edit wrote cp1252 and broke a CI test) |
| `7c5f8f6` | fixes from the first real staging deployment (provenance mount, executable scripts, nginx healthcheck, standalone verify, env LF, e2e script) |
| `1b14dcb` | temporary network-probe workflow (removed in `6c51c61`) |
| `6c51c61` | mirror fallback changed to `mirrors.edge.kernel.org` after the probe showed every `*.ubuntu.com` name failing on the runners |
| `3461769`, `fc419cb` | backup records the deployed tag; WSL path translation only for `/mnt/<drive>`; rollback ignores an inherited `IMAGE_TAG`; a stray CR byte fixed |
| `cefa768` | dependency map regenerated from the committed tree |
| `91648d7`, `cfe2064`, `f61d205` | pushed by another session: remove `docs/CURRENT_DELIVERY_STATUS.md`, `docs/reports/CURRENT_PROJECT_STATE.md` and `docs/reports/EXECUTION_LEDGER.md` as superseded duplicates (kept in git history) |
| `8a9f6ac` | MOVE / ADD / SUBTRACT CORRESPONDING (section 7) |
| `a3bb8cd` | `staging_e2e.py`: checks the approval gate and requires a `VERIFIED` verdict |
| `0d61f2c` | untrack the generated `tsbuildinfo` cache, fix archived README links, correct the RBAC statement in `ENVIRONMENT.md` |

Earlier in the same effort (already green, see `docs/audits/EXECUTION_LEDGER.md`): `db153e8`, `3162d6e`, `8dca85d`,
`f0ac5f4`, `5cacad3` (alternate-key browsing gate and position rules), numeric-edited PIC (`b756493`, `2c2ff0a`,
`eecbaad`, fast-forwarded in as `c8cdc98`), `24cf522` (VSAM capability docs), `14736fa` (NEXT SENTENCE),
`f0418a1` (nested IF / EVALUATE CONTINUE parser fix).

## 3. CI, supply chain and certification (exact commits)

All runs: <https://github.com/Shankar373/Cobol-Java-Transformation/actions>

| Commit | SystemaOps CI | Supply chain | Four-runtime certification |
|---|---|---|---|
| `fc419cb` | run 43049525627: **every job green except the Linux Capability truth gate**, which failed only because `DEPENDENCY_MAP.md` was stale (fixed by `cefa768`) | run 43049525619 success | run 43049525614 success |
| **`407e601` (certified, includes CORRESPONDING)** | run 43071564188: **success, all 10 jobs** | run 43071563913: **success** | run 43071563815: **success, all four runtime jobs** |
| `8a9f6ac` (CORRESPONDING) | run 43071267633: **success, all 10 jobs** | run 43071267644: success | run 43071267672: success |
| `cefa768` (previous certified commit) | run 43061320217: **success, all 10 jobs** | run 43061320347: **success** | run 43061320287: **success, all four runtime jobs** |

Run URLs: `https://github.com/Shankar373/Cobol-Java-Transformation/actions/runs/<id>` for 43071564188 (CI), 43071563913 (supply chain),
43071563815 (certification) of `407e601`; 43071267633, 43071267644, 43071267672 (`8a9f6ac`); 43061320217, 43061320347, 43061320287
(`cefa768`); 43049525627, 43049525619, 43049525614 (`fc419cb`, red only on the stale dependency map, fixed by `cefa768`).

Test evidence on `407e601` (run 43071564188, read from the job logs):

* Docker lane (backend + GnuCOBOL / Java oracle suites): **6187 passed**, 1 h 11 min (6176 on `cefa768`; the difference is the CORRESPONDING tests).
* Backend hermetic (Linux): 5575 passed, 612 skipped; (Windows): 5565 passed, 622 skipped.
* Capability truth gate: 1313 passed, 89 skipped, 3 deselected on Linux and on Windows; coverage floor job green; lint and
  the type check ratchet (209 known errors, no new class) green.
* Frontend: 22 files, **192 tests passed** on Linux and Windows, TypeScript clean, production build and bundle-secret guard OK.
* Certification (each of spring_boot, plain_java, quarkus, micronaut, run 43071563815): 55 applications, **45 `VERIFIED`,
  1 `UNAVAILABLE`, 9 with no verdict (refused by name)**; independent verifier **AGREE 45/45**; `CERTIFIED`.
* GnuCOBOL differential sweeps run during this effort: alternate-key browsing 18 seeds / 450 programs / 0 mismatches
  (`docs/audits/evidence/alternate_key_browse_sweep_2026-11-11.json`); NEXT SENTENCE 100 programs / 0 mismatches; CONTINUE
  fix 60 programs / 0 mismatches; CORRESPONDING 7 seeds / 140 programs / 0 mismatches
  (`docs/audits/evidence/corresponding_sweep_2026-11-11.json`).
* Local checks before the CORRESPONDING commit: hermetic transformation + capability + CORRESPONDING suites 2308 passed,
  55 skipped (Docker-only); ruff clean; type ratchet clean.

CI infrastructure note: runs of `f0418a1`, `442d5f5`, `ff4fce2` failed because the GitHub runner resolver
(168.63.129.16) could not resolve `archive.ubuntu.com`, `security.ubuntu.com` or `azure.archive.ubuntu.com` during the
GnuCOBOL image build. A probe (run 43045798482) showed `mirrors.edge.kernel.org` resolves and serves the archive; the build
now falls back to it from the second attempt, only when `archive.ubuntu.com` does not resolve. Pins are unchanged
(`ubuntu:22.04@sha256:5ec03bb3...`, `gnucobol3=3.1.2-5`, smoke test `cobc (GnuCOBOL) 3.1.2.0`); default and mirror builds
were compared and have the identical 144-package set.

## 4. Runtime selection (explicit, no default, no substitution)

* `POST /applications` requires `target_runtime` in `plain_java | spring_boot | quarkus | micronaut`; absent or empty is
  422, unknown or uncertified (for example `jakarta_ee`) is rejected, and the value is stored and returned unchanged.
* The service parameter and the stored record have no default; the UI starts on "Select a runtime", Start is disabled until
  a runtime is chosen, and a choice the server stops offering is cleared, never replaced.
* Pinned by `tests/test_runtime_selection.py` (rejects, stores unchanged, and generation produces the selected runtime's
  project and no other) and by the frontend tests.
* Staging proof: all four runtimes ran the whole workflow over HTTPS with a `VERIFIED` verdict, and each downloaded project
  contained only its own runtime (`pom.xml` markers: spring-boot / quarkus / micronaut; Plain Java has none).
* Existing rows created before the column existed keep `spring_boot` (migration default); this is historical data, not a
  fallback for new requests.

## 5. Staging deployment (real, isolated, localhost only)

Deployed from an exact LF export of `7c5f8f6` inside Ubuntu 24.04 (WSL2, Docker 29.8.2), production Compose, edge bound to
`127.0.0.1:8443`, TLS (self-signed, SAN `localhost` / `127.0.0.1`, trusted by path, never `-k`), a 64-character
random token, `CONTROL_PLANE_ENV=production`. Recipe: `docs/deployment/PRODUCTION.md` (section "Staging / evaluation").

| Check | Result |
|---|---|
| Compose refuses to render without token / oracle digest / `DOCKER_GID` | yes (fail closed) |
| `verify-production.sh` | **20 / 20 PASS**: containers healthy, TLS `/health` and `/ready`, 401 without token, provenance mounted, candidate adapter AVAILABLE, sandbox `--network none`, staging writable as uid 10001, frontend routing |
| Listener | `127.0.0.1:8443` only; both containers `healthy` |
| `scripts/deploy/staging_e2e.py` per runtime | auth (no token 401, wrong token 401), create without runtime 422, uncertified 400, ingest, modernize, **`VERIFIED`**, download 409 until approval, approve, download 200, project matches the chosen runtime: quarkus, spring_boot, micronaut, plain_java all `E2E: OK` |
| Restart | API container restarted (start time changed), ready again, 10 / 10 applications retained |
| Backup (`QUIESCE=1`) + self-verification | OK; records `api-image.json` (deployed tag) and the provenance file |
| Restore | marker record created after the backup is gone after the restore (11 to 10); post-restore verify OK |
| Rollback / roll forward | API switched `stg-7c5f8f6` to `stg-ff4fce2` and back, verify OK each time, data intact |

Defects this drill found and fixed (each pinned by `tests/test_deploy_staging_contracts.py`): the Java candidate adapter was
always `UNAVAILABLE` in the shipped topology because the image-provenance record never reached the container (every run ended
`ERROR`); deploy / backup / CI shell scripts were committed non-executable; the nginx healthcheck was always unhealthy;
`verify-production.sh` could not render compose standalone; backup recorded no release identity for a tagged release; `wslpath`
translation broke backup / restore against a Linux daemon; an exported `IMAGE_TAG` made rollback a silent no-op.

Not verified: the staging stack ran `7c5f8f6`, three script fixes (`backup.sh`, `restore.sh`, `rollback.sh`) were copied into
it from `3461769` / `fc419cb` for the drills; no staging redeploy of `cefa768` was done. No public exposure was made.

## 6. Supported COBOL / VSAM subset (summary; authoritative: `docs/CAPABILITY_MATRIX.md`, `docs/SEMANTIC_PROOF_MATRIX.md`, `docs/audits/CAPABILITY_STATUS.md`)

Proven against GnuCOBOL 3.1.2 (seeded fuzz and fixture corpora): sequential / indexed / relative file I-O with the file-status
surface; indexed alternate keys (random access; **browsing certified for one shape only**: ACCESS DYNAMIC, two alternate keys
- one WITH DUPLICATES, one unique -, PIC X(2) fields, FILE STATUS only, OPEN OUTPUT / I-O, START `= > >=` on an alternate key and
`= > >= <` on the primary); numeric-edited PICTURE; qualified names; intrinsic functions; EVALUATE ALSO; GO TO DEPENDING ON;
SEARCH / SET INDEX; STRING / UNSTRING / INSPECT (alphanumeric operands); SIZE ERROR; NEXT SENTENCE as the last statement of a
branch of a single `IF ... ELSE` sentence; CALL and copybooks; binary and packed fields. SQL via OCESQL + PostgreSQL 14 (not DB2).
JCL, IMS, MQ and CICS exist as simulators or runners with limited coverage and are `SIMULATOR_VERIFIED` at most.

## 7. Known limitations (refused by name, not silently approximated)

* **No IBM evidence.** GnuCOBOL 3.1.2 is the oracle; behavior that differs from IBM Enterprise COBOL is not detected.
* Alternate-key browsing outside the one shape above, ESDS and RRDS, EBCDIC data and collation, INSPECT with data-name operands,
  SORT INPUT / OUTPUT PROCEDURE with RELEASE / RETURN, OCCURS DEPENDING ON, NEXT SENTENCE in nested / EVALUATE / END-IF shapes.
* DB2 is only checked through PostgreSQL; CICS, IMS and MQ are simulators; Levels 2 to 4 of the roadmap are not done.
* **CORRESPONDING (MOVE / ADD / SUBTRACT)** is committed as `8a9f6ac`, separately from this documentation. Supported and
  proven: a single-line statement between two groups, pairing by name and qualification in source order, nested same-name
  subgroups, alphanumeric / unsigned / signed / decimal items (140 programs, 7 seeds including 3 held out, 0 mismatches). Refused by
  name: OCCURS / REDEFINES, ROUNDED / SIZE ERROR, wrapped or nested statements, non-group operands, ambiguous names. Unverified:
  COMP / COMP-3 / edited members, more than three levels or groups, IBM behaviour. CI, supply chain and certification are green on
  `8a9f6ac` and `407e601`. The original uncommitted work is still backed up on branch
  `backup/corresponding-wip-2026-11-10` (`48e4226`).
* Real customer programs have not been tested; the corpus is the repository's own fixtures.
* Local keyed-file Docker suites were never run on the development machine (memory); the CI Docker lane (6176 passed) is the evidence.
* Frontend: no browser-level (end to end) test; the UI was exercised through component tests and the API through `staging_e2e.py`.

## 8. Open pull requests - audit of all 22 (nothing was merged or closed)

Method: `gh pr list`, `gh pr view` (state, checks), `gh pr diff`; ancestry with `git merge-base --is-ancestor` against
`impl/enterprise-platform`; Dependabot patches tested with `git apply --check` on `cefa768`; the tests of #1, #3 and #6 run
against the current code. All 18 Dependabot PRs target `main`, which this branch has diverged from; none has a complete green
CI (most runs were cancelled by newer pushes). Branches survive a PR close, so closing loses no commit.

| PR | Base <- head | What it is | Evidence | Recommendation |
|---|---|---|---|---|
| #8 | fix/false-success-baseline <- feat/phase2-e2e-validation | Phase 2 end-to-end validation (52 files) | head `6072460` **is an ancestor** of `impl/enterprise-platform`; CI green | **Close** (fully included); needs owner OK |
| #6 | codex/universal-core <- codex/arithmetic-overflow-fix | `Math.multiplyExact` for COBOL multiply | DIRTY; its CI failed; the PR's own test file has a syntax error (`\n` inside an assertion); current code follows GnuCOBOL size-error / truncation semantics (differentially proven) which a throwing multiply would contradict | **Close** as superseded and incorrect for COBOL semantics |
| #1 | codex/remote-docker-ci <- codex/universal-hardening | readiness gate (`completeness_gate.py`) + discovery diagnostics | CI failed (old base); discovery diagnostics already exist (`discovery_errors`); the gate is a self-contained module whose 5 tests **pass against the current code** but it is not wired in | **Keep open / extract**: only the gate module and its test are unique; decide whether to wire it in (owner) |
| #3 | main <- codex/p0-validation-check | "P0 validation completion candidate": 212 commits, 96 files, +16956/-1856 | DIRTY vs `main`; its CI green on its own base; 212 commits not in this branch; of its 15 files absent here, the 12 test files fail against the current code because they target APIs that do not exist here (`discovery_complete`, `compiler_matches_declared`, `BLOB_FORMAT`, `UploadLimitError`, `source_name=`, `partial_constructs`) or expect UNSTRING to be UNSUPPORTED (now implemented and proven) | **Keep open, do not merge**: a divergent parallel lineage; the intents (fail-closed provenance, oracle identity, discovery completeness, safe persistence, upload limits) are covered here by other mechanisms (oracle digest pin, `CONTROL_PLANE_MAX_*` limits, capability gates) but **equivalence is not proven**; owner review needed before closing |
| #10 | main <- ubuntu 26.04 | base image of `Dockerfile.gnucobol` | applies; CI 4 failures | **Close**: would break the oracle pin (`gnucobol3=3.1.2-5` exists for jammy) |
| #11 | main <- python 3.15-slim | base image of `Dockerfile.production` | applies; CI 2 failures | **Close**: changes the digest-pinned runtime base to an unvalidated Python version; revisit only as a deliberate, tested upgrade |
| #12 | main <- maven temurin 26 | `Dockerfile.maven-offline` | applies | **Close**: changes the pinned Java runtime (21); runtime pins are not to be changed without approval |
| #13 #14 #19 #25 | main <- uvicorn / starlette / pydantic / fastapi | raise lower bounds in `requirements.txt` | apply; no usable CI | **Defer**: dependencies are hash-locked in `requirements*.lock`; bump together in one re-locked PR against this branch with full CI and supply-chain scan, then close these |
| #20 #22 | main <- pyyaml / httpx | `requirements-dev.txt` bounds | apply; no usable CI | **Defer**: same single re-lock PR |
| #15 #16 #18 #26 | main <- setup-python / setup-node / checkout / upload-artifact | GitHub Actions bumps | **conflict** with this branch's workflows | **Close and let Dependabot recreate** against this branch once it is the base (or one manual PR); do not merge into `main` |
| #17 | main <- typescript 7.0.2 | major frontend bump | **conflicts** (lockfile) | **Defer**: major version; evaluate separately with the frontend suite |
| #21 #23 | main <- vitest / jsdom 30 | frontend test tooling | **conflict** (lockfile) | **Defer**: re-test with the widened timeouts in `frontend/vite.config.ts`; jsdom 30 is a major bump |
| #24 #27 | main <- plugin-react 6 / react | frontend runtime / plugin | apply; no usable CI | **Defer**: validate together with the frontend lockfile on this branch |

Preservation: the only unique, unreviewed content is #1's gate module and #3's lineage; both stay reachable (open PR and
branch). Nothing else in the 22 carries work that is missing from this branch.

## 9. Production readiness: NOT READY (reasons)

* Single host, single replica, SQLite, in-process workers: no HA, no horizontal scale (documented in `docs/deployment/PRODUCTION.md`).
* Sandbox execution no longer needs the socket in the API container (`55aa5c4`, ADR-0015) but the new topology is unvalidated live and in CI (G-35), the worker remains root-equivalent if compromised, and rootless/remote daemon isolation is an owner decision.
* Authentication is one shared bearer token by default; an optional role mode (`CONTROL_PLANE_ROLE_TOKENS`: viewer / operator /
  approver, `api/rbac.py`) exists, but the approver name on an approval is caller-supplied text, not a verified identity, the UI
  has no login, and there is no OIDC (owner decision).
* TLS in staging is self-signed; a real certificate, DNS name and renewal are not provisioned. No public deployment was made.
* Secrets management, log shipping / alerting, scheduled backups (the script exists, no scheduler), disk and retention
  policy, capacity limits under load, and a security review of the staged topology are not done.
* Coverage is a subset proven against GnuCOBOL only; see section 7.

## 10. Owner decisions needed

1. Approve (or refuse) merging `impl/enterprise-platform` into `main`; it has **not** been done.
2. CORRESPONDING: run its sweep and commit it, or keep it as an unfinished backup.
3. PR dispositions in section 8, in particular #3 (keep or close) and #1 (wire in the gate or drop).
4. Provide a real certificate / DNS / secrets store if a non-local deployment is wanted.
5. Decide whether IBM runtime evidence will be obtained; until then no IBM equivalence is claimed.
6. Whether to broaden the narrow alternate-key / NEXT SENTENCE shapes (needs wider generators and sweeps) before Levels 2 to 4.

## 11. Setup, build and test (commands verified in this effort)

Prerequisites: Python 3.11, Node 22 + npm, Docker (the GnuCOBOL oracle and the Java candidates run in containers), Linux or WSL2 for
the production Compose stack.

```bash
python -m pip install --require-hashes -r requirements-dev.lock
python -m uvicorn api.app:app --port 8000                       # backend
(cd frontend && npm ci && npm run dev)                          # UI at http://localhost:5173/app/
docker build --pull -f Dockerfile.gnucobol -t gnucobol-ocesql:latest .        # GnuCOBOL 3.1.2 oracle image
docker build --pull -f Dockerfile.maven-offline -t maven-offline-springboot:latest .
python scripts/record_docker_image_provenance.py                # after rebuilding the Maven image
python -m pytest -q                                             # hermetic backend suite
RUN_DOCKER_TESTS=1 python -m pytest -q tests/integration        # Docker / oracle suites (needs both images)
(cd frontend && npm test && npm run lint && npm run build)      # frontend tests, tsc, production build
ruff check . && python tools/mypy_gate.py && python tools/dependency_map.py --check   # lint, type ratchet, map
```

Corpus certification (four runtimes) runs in GitHub Actions for commits tagged `[certify]` and on manual dispatch of
`certification.yml`; deployment: `docs/deployment/PRODUCTION.md`.

## 12. Next recommended engineering actions

1. Read the conclusions of the workflows on the branch head (the documentation commit that records these results) in GitHub Actions.
2. Owner review of the PR audit (section 8), then close #8, #6, #10, #11, #12 and the four Actions bumps; fold the Python and frontend
   bumps into one re-locked, fully tested dependency PR against this branch; decide #1 and #3.
3. Remaining Level 1 work: INSPECT with data-name operands, SORT procedures with RELEASE / RETURN, OCCURS DEPENDING ON, EBCDIC,
   ESDS / RRDS; widen the alternate-key and NEXT SENTENCE shapes behind new sweeps.
4. Production blockers in section 9, starting with a real certificate and a decision on identity (OIDC) and secrets storage.
5. Only then Levels 2 to 4 (JCL / DB2 depth, CICS / IMS / MQ, runtime-dependency elimination).
