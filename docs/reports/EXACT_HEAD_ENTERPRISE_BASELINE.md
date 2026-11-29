# Exact-head enterprise baseline (2026-11-13)

Branch `impl/enterprise-platform`. Every number here comes from a workflow run observed to finish, a file in this repository, or a
command run for this report; anything not yet finished is marked PENDING. Nothing is carried over from an older run without saying so.
Companions: [FINAL_MASTER_AUDIT_REPORT.md](../FINAL_MASTER_AUDIT_REPORT.md), [FINAL_GAP_REGISTER.md](../FINAL_GAP_REGISTER.md),
[ACTIVE_ENGINEERING_CHECKPOINT.md](ACTIVE_ENGINEERING_CHECKPOINT.md), [research report](../research/REAL_ENTERPRISE_COBOL_TO_JAVA_REQUIREMENTS.md).

## 1. Commits and workflow runs

Run links: `https://github.com/Shankar373/Cobol-Java-Transformation/actions/runs/<id>`.

| Commit | What it is | SystemaOps CI | Supply chain | Corpus certification |
|---|---|---|---|---|
| `251af829` | start of this work (docs only on top of certified code) | success, [43248260172](https://github.com/Shankar373/Cobol-Java-Transformation/actions/runs/43248260172) | success, 43248259983 | skipped by design, 43248260195 |
| `a3ad2f02` | G-14, G-15, G-17, Stage 1 model | **failure**, 43386580797 (its Docker job failed; reason not examined, superseded by the next commit) | success, 43386580750 | success, 43386580824 |
| `b44b86a9` | review fixes + docs | **failure**, 43388072306: manifest-hash test (4 jobs) and 7 Docker-lane wiring tests | success, 43388072338 | success, [43388072287](https://github.com/Shankar373/Cobol-Java-Transformation/actions/runs/43388072287) |
| `06d7b03b` | fixes for both failures above | **failure**, 43397714066: three jobs failed - the Linux hermetic suite and the coverage floor on the manifest-hash test (path ordering differed by platform), and the Docker job, whose suite contains the same test (its log was not read separately); Windows hermetic passed | success, 43397714109 | success, [43397714086](https://github.com/Shankar373/Cobol-Java-Transformation/actions/runs/43397714086) |
| `801047b8` | platform-independent manifest ordering | **success**, [43399142871](https://github.com/Shankar373/Cobol-Java-Transformation/actions/runs/43399142871): all 10 jobs, including the Docker/GnuCOBOL job, the Linux and Windows hermetic suites and the coverage floor | success, 43399142343 | skipped (no `[certify]` tag), 43399142766 |
| `4a90d2d1` | Stage 1 field-aware conversion, docs | **success**, 43400942381 (all 10 jobs) | success, 43400942506 | skipped (no `[certify]` tag), 43400942378 |
| `2ed124c9` | docs only on top of `4a90d2d`, tagged `[certify]`: **the exact certified code head of the first sprint** | **success**, [43405692271](https://github.com/Shankar373/Cobol-Java-Transformation/actions/runs/43405692271) (all 10 jobs, Docker job included) | success, 43405692597 | **success**, [43405692405](https://github.com/Shankar373/Cobol-Java-Transformation/actions/runs/43405692405) |
| `d0353279` | second sprint final: G-22..G-25, G-16, G-21, layout/migration, review fixes **failure**, 43420553706: the Docker job failed one test (`test_none_java_application_fails_run`: its generator fake reported no entrypoint, so the entrypoint-agreement check fired first); 6591 passed; fixed in `fdf6f00` (test fake only, assertions unchanged) | success, 43420553829 | **failure**, 43420553717: the four runtime jobs succeeded; the new `summarize` job failed on `build_identity` (image-id kind rejected by my check); fixed in the next commit and replayed on the real artifacts (certified=True) |
| `eb14eed0` | certification summary provenance check made kind-aware | **failure**, 43423723951: the same Docker-job test as `d035327` (fixed next) | success, 43423723895 | **success**, [43423724085](https://github.com/Shankar373/Cobol-Java-Transformation/actions/runs/43423724085): four runtime jobs and `Certification summary (exact run)` succeeded; the `exact-run-certification-summary` artifact was downloaded and read: certified=True, 55 fixtures, 45 verified / 9 refused / 1 unavailable, agreement 45 on every runtime, provenance complete, JDK 21.0.12.1 |
| `fdf6f00` | test fix for the no-JavaApplication generator fake; **current baseline head** | **success**, 43429795022 (all jobs, Docker job included) | success, 43429795028 | skipped (no `[certify]` tag), 43429795029; the certified code is `eb14eed0` (identical engine code) |
| `f39d1a64` | docs only (certification of record recorded); **start of the second sprint** | **success**, [43409106279](https://github.com/Shankar373/Cobol-Java-Transformation/actions/runs/43409106279) | success, 43409106431 | skipped (no `[certify]` tag), 43409106292 |

The three CI failures (`a3ad2f0`, `b44b86a`, `06d7b03`) were defects of mine, found only in CI, and fixed in the next commit each time (details in the checkpoint). None was
fixed by weakening or skipping a test.

**Is the exact head corpus-certified?** Yes, for the head `2ed124c`: run 43405692405 ran on exactly that SHA (all four jobs success; section 2). The only commit after it adds this file's update and the checkpoint (documents only), so its code is identical. `4a90d2d` and `801047b` were not certified themselves; `engine/` and `api/` changed between `06d7b03` and the head only inside `engine/vsam/` (offline modules on no product path).

## 2. Certification result (run 43405692405, commit `2ed124c9`, all four jobs success)

Evidence downloaded from the run's artifacts and compared with `docs/reports/evidence/phase3/*`.

| Runtime | Applications | VERIFIED | Refused by name | UNAVAILABLE | Independent re-check | Verdicts equal accepted evidence |
|---|---|---|---|---|---|---|
| plain_java | 55 | 45 | 9 | 1 | AGREE 45/45 | yes |
| spring_boot | 55 | 45 | 9 | 1 | AGREE 45/45 | yes |
| quarkus (command mode) | 55 | 45 | 9 | 1 | AGREE 45/45 | yes |
| micronaut (command mode) | 55 | 45 | 9 | 1 | AGREE 45/45 | yes |

The same counts, with the same per-application verdicts, were obtained on `06d7b03` (run 43397714086) and `b44b86a` (run 43388072287).

Refused by name (9, no verdict, from the capability gate): `workload-by-value`, `workload-call-linkage`, `workload-cics`,
`workload-claims`, `workload-db2`, `workload-dynamic-call`, `workload-dynamic-call-valid`, `workload-multiprog`,
`workload-redefines`. UNAVAILABLE (1): `workload-studentproc` (GnuCOBOL rejects the source, so there is no reference).

### The six dimensions, kept separate (from the validation summaries of the run)

| Dimension | Result on each of the 4 runtimes (46 applications that reached a run) |
|---|---|
| Source transformation | SUCCESS 46 |
| Java compilation | PASS 45, FAIL 1 (`workload-studentproc`: build-phase exit 1) |
| Java runtime | PASS 45, NOT_RUN 1 |
| Behavioural equivalence | PASS 45, NOT_EVALUATED 1 (all comparators MATCH vs GnuCOBOL on the recorded input) |
| Evidence integrity | checked by the verdict engine per run; independent re-check AGREE 45/45 |
| Final verdict | 45 VERIFIED, 9 refused, 1 UNAVAILABLE |

### Toolchain and evidence identity

- Reference: GnuCOBOL 3.1.2. JDK recorded in the evidence: `openjdk version "21.0.12.1" 2026-08-18 LTS` (required floor 17).
- Image digests: **not captured** for this run. The workflow records `docker-image-provenance.json` but does not upload it, so the
  summary states `image_identities: null` (gap G-25). The committed `test-artifacts/docker-image-provenance.json` is from an older build.
- Evidence artifact hashes (SHA-256, CRLF normalised; first 16 hex digits) for run 43405692405:

| Runtime | `certification_corpus_*.jsonl` | `*_independent.jsonl` | `validation_summaries_*.jsonl` |
|---|---|---|---|
| plain_java | 833b0ff63b51e15a | ca763867b9a398bb | 33f061a71391e323 |
| spring_boot | 5c6a43caa784c269 | e5046a807471d7a3 | aadde7132c6ff7a9 |
| quarkus | 66252fde91e635ad | 2534e087749c3444 | 31db0351dee0bd5a |
| micronaut | 52cfff29ff75b88e | eb2fd42084668398 | 7b96d0d3f03e158e |

- Machine-checked summary: [`docs/reports/evidence/certification/certification_summary.json`](evidence/certification/certification_summary.json),
  built by `tools/certification_summary.py` for run 43188835053 on `801d2315` from the committed evidence. Its commit and run id are
  asserted by whoever built it (no evidence file records them). It has not been rebuilt for runs 43397714086 or 43405692405; the committed accepted
  evidence is unchanged and equals both runs' verdicts.

## 3. Local verification (this work)

| Check | Result |
|---|---|
| Hermetic suite (Windows, includes Docker-free tests), broad run | 2,420 passed, 53 skipped in the run that followed the review fixes; earlier run exposed 5 tests that pinned removed guesses |
| `RUN_DOCKER_TESTS=1` on `test_modernization_integration_p0.py`, `test_spring_boot_canonical_p0.py`, `test_entry_program_resolution.py` | 37 passed (reproduced the CI failures first, then fixed) |
| VSAM tests (`test_vsam_model_reconcile.py`, `test_vsam_convert.py`) | 71 passed |
| `tools/certification_summary.py check` and `tests/test_certification_summary.py` | consistent; 27 passed |
| ruff 0.14.0 (pinned), mypy ratchet (209 known), dependency map | clean |
| Docker oracle/candidate lanes, frontend build, supply chain | CI only |

Tests changed because they pinned a removed guess (none skipped or weakened): `test_file_invalid_key_lane` (WRITE without FD now refused; FD-backed
variant added), `test_rewrite_binding` (undeclared record refused), `test_application_generator_p0` (helper requests an entrypoint; fallback test now a
refusal test), `test_modernization_p0` (2), `test_copybook_integration_m7` (2: a requested copybook model is refused, not replaced),
`test_runtime_adapter_architecture` (failure message now names the unmatched entrypoint at generation), `test_modernization_integration_p0` and
`test_spring_boot_canonical_p0` (request `ALPHA`).

## 4. What this baseline does not establish

No IBM runtime evidence; equivalence is GnuCOBOL 3.1.2 on recorded inputs. Quarkus and Micronaut are command mode only; Jakarta EE is not
certified; REST/HTTP behaviour is not verified. Production readiness is NOT READY (G-01 to G-05).

## 5. Release-confidence validation of the branch head (2026-11-29)

Branch `codex/enterprise-phases-continuation`, validated **code head `bd00465`** (parent `47ec19e`, both on top of `76b496e`).
Both commits were pushed in one event, so every workflow below ran on that exact SHA; `bd00465` carries `[certify]` and `[full]` in
its message, which is what triggers certification and the full integration lane on a push. Nothing was merged into `main`.

Run links: `https://github.com/Shankar373/Cobol-Java-Transformation/actions/runs/<id>`.

| Workflow | Run | Result | Jobs |
|---|---|---|---|
| SystemaOps CI (level A) | [46248655829](https://github.com/Shankar373/Cobol-Java-Transformation/actions/runs/46248655829) | **success** (2m09s) | 10/10: Python lint, Python type check, capability truth gate (Linux + Windows), fast backend regression (transformation / discovery+evidence+tools / control-plane service), frontend (Linux + Windows), generation hashes |
| Supply chain | [46248655886](https://github.com/Shankar373/Cobol-Java-Transformation/actions/runs/46248655886) | **success** (1m12s) | Python audit + SBOM, frontend audit + SBOM, release dependency manifest succeeded; `Image + Java dependency scan (Trivy, report-only)` skipped by design - it runs only on a schedule, a manual dispatch or a release tag (`supply-chain.yml:194`), and gates nothing |
| Full integration validation (level B, `[full]`) | [46248655949](https://github.com/Shankar373/Cobol-Java-Transformation/actions/runs/46248655949) | **success** (15m11s) | 10/10: coverage floor, backend hermetic (Linux), backend hermetic (Windows), Docker shards 1-6, Docker lane completeness |
| Corpus certification, four runtimes (`[certify]`) | [46248655921](https://github.com/Shankar373/Cobol-Java-Transformation/actions/runs/46248655921) | **success** (16m25s) | 5/5: certify plain_java, spring_boot, quarkus, micronaut, certification summary (exact run) |

### Counts observed in those runs (read from the logs, none estimated)

| Lane | Result |
|---|---|
| Capability truth gate (Linux and Windows) | 1,426 passed, 89 skipped, 3 deselected |
| Fast backend: transformation | 2,464 passed, 52 skipped, 8 xfailed |
| Fast backend: discovery, evidence, tools | 1,375 passed, 5 skipped |
| Fast backend: control-plane service | 8 passed |
| Frontend (Linux and Windows) | 25 test files, 226 tests passed; TypeScript and production build in the same job |
| Hermetic suite, Linux (level B) | 10,399 passed, 680 skipped, 8 xfailed (5m27s); the same suite under coverage: 10,399 passed, coverage report **TOTAL 91 %** (34,024 statements, floor 88 %) |
| Hermetic suite, Windows (level B) | 10,391 passed, 688 skipped, 8 xfailed (10m57s) |
| Docker lane (6 shards) | 1,389 + 2,024 + 2,137 + 1,760 + 1,813 + 1,944 = **11,067 passed**, 12 skipped, 8 xfailed; the completeness job proves `6/6 shard reports, 11087 test cases executed, 11087 collected` (every required proof ran, no test dropped) |
| Generation hashes | `identical: 55 apps x 2 runtimes = 110 builds (92 generated, 18 refused)` |
| Certification, each runtime | `55 apps {'None': 9, 'UNAVAILABLE': 1, 'VERIFIED': 45}; independent AGREE 45/45; CERTIFIED` - identical on plain_java, spring_boot, quarkus and micronaut; summary job: `certified=True toolchain_provenance_complete=True` |

### What this validation found and changed

* Two tests were stale at `76b496e` and are executed only by the full integration lane, so no push of this branch had run them
  (G-30 in the gap register): reconciled in `47ec19e`, no assertion removed, relaxed or skipped.
* Checkpoints sealed without `SYSTEMAOPS_STORE_KEY` were refused as soon as the key was configured; the migration added in `bd00465`
  re-keys them offline, refusing anything it cannot verify and restoring the original bytes on failure (G-31, runbook procedure).
* Neither change touches generation, verdict or oracle code: the 110 generation hashes are byte-identical, and certification reports the
  same 45/55 x 4 runtimes as the accepted evidence.

### Local runs on this machine (independent of CI)

| Check | Result |
|---|---|
| Hermetic suite, Windows (whole `tests` tree) | **10,381 passed, 698 skipped, 8 xfailed** in 27m27s, 0 failed (the pre-fix run of this branch reported 10,375 passed / 1 failed / 698 skipped: the stale VSAM API test, plus the reconciled `test_ci_levels` cases) |
| Hermetic suite on Linux (WSL, Ubuntu 24.04, JDK 21 on `PATH`) | **10,399 passed, 680 skipped, 8 xfailed** in 18m20s, exit 0 - the same counts CI's Linux lane reported. Before the two test fixes the same run failed 19 tests (18 `FileNotFoundError: 'javac'` from the missing JDK in WSL, 1 the stale VSAM API test) |
| Symlink refusal, directory links, checkpoint integrity (WSL) | 102 passed, 4 skipped (the Windows-only junction cases) |
| `test_remote_git_http`, `test_safe_extract`, `test_github_ingest`, `test_upload_hostile_paths`, `test_l9_generation_record`, `test_candidate_generation_binding` (WSL) | 159 passed |
| Checkpoint seal migration tests | 21 passed |
| `python tools/generation_hashes.py --check docs/audits/generation_hashes.json` | `identical: 55 apps x 2 runtimes = 110 builds (92 generated, 18 refused)` |
| `python -m ruff check .` | All checks passed |
| `python tools/mypy_gate.py --check` | type check clean against the baseline (208 known errors) |
| `python tools/dependency_map.py --check` | exit 0 (current) |
| Docker oracle/candidate lanes | not run locally (no Docker daemon on this machine) - CI only |

**The documentation commit.** This section is committed in a documentation-only commit tagged `[full]` and `[certify]`, so level B and
the four-runtime certification run again on the exact head it ships at (code identical to `bd00465`). Those run IDs and counts are
recorded in the follow-up documentation-only commit, which is not tagged and therefore does not re-trigger them; its own level A and
supply-chain runs are read at the branch head.
