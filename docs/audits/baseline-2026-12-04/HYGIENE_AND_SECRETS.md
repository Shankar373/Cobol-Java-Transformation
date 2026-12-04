> **Static audit, 2026-12-04, base `0c4f38f`.** Read-only code/doc inspection; no product tests or Docker were run to produce this file. Labels are conservative. GnuCOBOL 3.1.2 evidence never implies IBM/z/OS equivalence. Findings marked "suspected" are unconfirmed until reproduced by a test.

# File-hygiene + secrets audit (read-only) - branch release/green-baseline-2026-12-04, 1535 tracked files, 625 commits

## 1. Tracked vs local-only
| Item | Tracked? | Ignore rule | Notes |
|---|---|---|---|
| `%TEMP%/` | NO (local only; contains empty `opencode/` dir) | .gitignore:449 `%TEMP%/` | Windows-expansion accident from Oct 15; safe to delete locally |
| `__pycache__/` (root + all pkgs) | NO | .gitignore:379 | no .pyc tracked |
| `tmp/` | NO | .gitignore:154 `tmp/` | local scratch: build_stage.sh, e2e_stage.sh, redeploy.sh, requirements-win.txt, up_stage.sh, codex-* pytest dirs (permission denied). Local only |
| `test-artifacts/` | PARTIAL: only `test-artifacts/docker-image-provenance.json` tracked (force-added) | .gitignore:195 | Referenced by ci-full.yml, certification.yml, docker-compose.production.yml, scripts/record_docker_image_provenance.py -> KEEP. Rest (~8 MB junit xml/logs) local only |
| `data/` (root) | NO (only control-plane.db, 1.8 MB) | `*.db` .gitignore:191 | `data/` dir itself is not ignored, only *.db; other tracked `data/` are fixtures (fixtures/workload-db2/data, tests/data) |
| `opencode.md` | YES (359 KB) | - | Already carries a HISTORICAL banner (2026-11-12); referenced by ~dozens of docs (ARCHITECTURE, BACKLOG, KNOWN_ISSUES, ...) |
| `STAGE_1_FINAL_COMPLETION_REPORT.md` | YES (root) | - | Not labeled historical; referenced by docs/execution/MASTER_EXECUTION_FINAL_REPORT.md and NEXT_EXECUTION_STATE.md (the latter points at nonexistent `docs/vsam/STAGE_1_FINAL_COMPLETION_REPORT.md`) |
| `PROJECT_LICENSE_DECISION.md` | YES (root) | - | Status DECIDED Apache-2.0; LICENSE + NOTICE present. FINAL_MASTER_AUDIT_REPORT.md line 64 records deliberate non-move (7 refs) |
Other local-only ignored: .venv-audit (via .git/info/exclude), .mypy_cache, .pytest_cache, .ruff_cache, .coverage. Ignore coverage is adequate; no gap found.

## 2. Dead / duplicate / orphan candidates (each grepped repo-wide)
Python modules: AST import graph over all tracked .py plus string-module refs, scripts/workflows/docs basename refs. Only candidate `enterprise/discovery/findings.py` = false positive (imported relatively by 8 siblings). **No orphan production modules.** tools/dependency_map.py + docs/audits/DEPENDENCY_MAP.md already track unreferenced top-level symbols (about 35 listed, each with test hits; not file-level removable).

Scripts/tools (basename ref counts outside own file): all referenced by tests/workflows/docs except one.
| Candidate | Evidence | Class |
|---|---|---|
| `scripts/label_historical_reports.py` | 0 references outside own file; only appears in docs/FILE_LEVEL_AUDIT.md (audit finding); one-shot banner-inserting tool, used in cadcd48 | ARCHIVE_OR_LABEL (move to scripts/archive or keep with "one-shot, already applied" docstring). Not SAFE_TO_DELETE: Master README sec. 78 cites its policy |
| `fixtures/workload-comp/cobol/p`, `fixtures/workload-comp3/cobol/p`, `tests/fixtures/call_byref/prog` (ELF binaries 96-104 KB, stray `cobc` outputs, added in aace245 / e8db971) | Referenced only by .gitattributes lines 27-29 (`binary`) and opencode.md:425 prose; no test/workload reads them by name | ARCHIVE_OR_LABEL (fixtures: do not delete without owner OK; if untracked, drop the 3 .gitattributes lines too and ignore pattern) |
| `opencode.md` | see sec. 1; huge, historical, widely linked | ARCHIVE_OR_LABEL (already labeled; moving to docs/archive would need ~dozens of link edits; prefer leave) |
| `STAGE_1_FINAL_COMPLETION_REPORT.md` | 2 doc refs; one stale path | ARCHIVE_OR_LABEL: add HISTORICAL banner, or move to docs/vsam/ (matches the already-written stale reference) and fix the other ref |
| `PROJECT_LICENSE_DECISION.md` | 3 doc refs, decision record | KEEP (ADR-like) |
| `MASTER_IMPLEMENTATION_README.md` | 13 doc refs | KEEP |
| `test-artifacts/docker-image-provenance.json` | workflows + compose | KEEP |
| Dated reports with no historical banner in first 15 lines: docs/AUDIT_4_COMMITS.md, CODE_OPTIMIZATION_REPORT.md, TEST_NAMING_AUDIT.md, audits/FULL_AUDIT_2026-11-03.md, audits/ARCHITECTURE_AUDIT_2026-11-01.md, audits/DOCKER_RUNTIME_IMAGE_AUDIT_2026-10-22.md, reports/UNIVERSAL_REQUIREMENTS_AUDIT_2026-10-21.md, reports/PHASE2_E2E_VALIDATION_2026-11-01.md, reports/PHASE3/4/5_*.md, execution/MASTER_EXECUTION_FINAL_REPORT.md, discovery/*_AUDIT.md (heuristic; header scan only) | cross-referenced by BACKLOG/FINAL_GAP_REGISTER/generation hashes context | ARCHIVE_OR_LABEL (banner only; do not delete - evidence) |
| "Orphan" md (basename referenced nowhere): ADR-0005_0008..., ADR-0010, 0011, 0012, 0016; architecture/ENTERPRISE_DATA_CONTRACTS, ENTERPRISE_INGESTION_ARCHITECTURE, LAYER11_DESIGN, SCALABILITY_AND_BENCHMARK_PLAN; baseline/KNOWN_LIMITATIONS, REMAINING_WORK; vsam/VSAM_CAPABILITY_MATRIX, VSAM_STREAMING_ARCHITECTURE; evidence/.../samples/*.md | ADRs are never deletable; others lack inbound links | KEEP; recommend linking from docs/README.md index (ADR index missing for 0010-0016) |
SAFE_TO_DELETE (tracked): none found.

Broken relative markdown links: 160 relative links checked across 185 .md files -> **0 broken**. Stale backtick path mentions (35 distinct, all in historical/audit docs, i.e. deleted-by-design files): `engine/execution/docker_runner.py` (9 in ARCHITECTURE.md, explicitly says "former ... deprecated BL-117" = fine), `docs/vsam/STAGE_1_FINAL_COMPLETION_REPORT.md` (execution/NEXT_EXECUTION_STATE.md; real), `scripts/verify-bundle-secrets.mjs` (docs/security/PRODUCTION_SECURITY.md; real path is `frontend/scripts/verify-bundle-secrets.mjs`), `docs/reports/EXECUTION_LEDGER.md` (PROTOTYPE_HANDOFF.md; real is docs/audits/EXECUTION_LEDGER.md), `docs/reports/CURRENT_PROJECT_STATE.md`, `docs/CURRENT_DELIVERY_STATUS.md` (BACKLOG), `docs/decisions/PHASE5E_TRANSFORMATION_VERTICAL_SLICE_PLAN.md`, `enterprise/leases.py` (ADR-0016; design name, real: enterprise/migrations/0002_job_leases + job code). Fix the 4 non-historical ones.

## 3. Largest tracked files / binaries
Top: docs/BACKLOG.md 593 KB; opencode.md 359 KB; docs/FILE_LEVEL_AUDIT.md 339 KB; engine/transformation/cobol_to_java_mapping.py 303 KB; cobol_parser.py 262 KB; docs/architecture/LAYER5_DESIGN.md 110 KB; frontend/package-lock.json 107 KB; api/service.py 107 KB; 3 ELF binaries ~100 KB; docs/audits/generation_hashes.json 85 KB; 24 validation_summaries .jsonl (<=79 KB, evidence). Nothing > 1 MB; no jars/zips/db/images beyond frontend/public/logo.png + logo.svg (68 KB) and tests/data *.DAT (<=61 KB, intentional, .gitattributes binary). Nothing unexpectedly large. Maintainability note (not hygiene): cobol_to_java_mapping.py (303 KB), cobol_parser.py (262 KB), api/service.py (107 KB), api/app.py (68 KB) exceed the 800-line soft ceiling by far.

## 4. Secret scan (HEAD tree + added lines of last 300 commits; values never printed)
Patterns: PEM private keys, ghp_/gho_, AKIA/ASIA, xox*, sk-/sk-ant, JWT, AIza, URL-embedded creds, quoted password/secret/api_key/token assignments (length>=8, docs excluded in tree pass).
- Private keys / .pem/.key/.p12/.jks tracked: none. `.env*` tracked: only `.env.production.example` (placeholders/limits, no secrets). In history (300 commits, additions) no .env/key files other than the example and secret-guard scripts/tests.
- AWS / GitHub (30+ char) / Slack / JWT / Google keys: none in tree or history.
- `frontend/src/__tests__/bundle-secret-guard.test.ts:24` (and 58-59): `sk-` prefixed literal - TEST PLACEHOLDER (fixture for the bundle-secret guard).
- `.github/workflows/ci-full.yml:241` (+ POSTGRES_PASSWORD at :151; also in ci.yml history 2948dfb): hard-coded `postgres:ci-...` DSN for the ephemeral CI service container - TEST PLACEHOLDER (low).
- `tests/discovery/test_remote_git.py:35,54,224`, `test_remotegit_policy.py:94,105,387`: `user:password@host` URLs and `ghp_SE...` token-shaped strings (26 chars, below real-token length) used to test credential redaction - TEST PLACEHOLDER.
- `tests/discovery/test_api.py:21-22`, `test_kg_api_security.py:63`, `tests/enterprise/test_github_ingest.py:281`, `frontend/.../auth-client.test.ts:27`, `client.ts:57` (storage key name, not a secret): test tokens - TEST PLACEHOLDER.
- `scripts/deploy/lib-sandbox-secret.sh:14`: file path, not a secret.
- Docs mention `deployment/secrets/sandbox-worker.key` only as a runtime-generated path; not tracked (verify: `git ls-files deployment` = 1 file, nginx conf).
Result: **no real secrets found.** Scan limit: last 300 of 625 commits and regex heuristics only; recommend running gitleaks/trufflehog on full history in CI for assurance.

## 5. Dependencies
requirements.txt (fastapi, python-multipart, uvicorn[standard], pydantic, starlette, psycopg[binary]): fastapi/pydantic/starlette/psycopg imported directly; uvicorn is the Dockerfile.production CMD; python-multipart is a runtime requirement of FastAPI Form/UploadFile (api/app.py reads multipart) - all justified. requirements-dev.txt: httpx (needed by starlette TestClient), pytest (372 test files), PyYAML (7 test files) - all used. Third-party import scan of all .py found no undeclared third-party packages (other hits are local test helper modules). frontend/package.json: react, react-dom, vite, @vitejs/plugin-react, typescript, vitest, jsdom (vite.config), @testing-library/react + jest-dom (src/test-setup.ts), @types/react(-dom) - all used. Declared-but-unused: none. Minor: five extra lockfiles (audit/coverage/gate/lint/typecheck) have no matching .txt/.in source in repo; confirm they are generated in workflows (all referenced by .github workflows or dependabot).

## Recommended actions
1. Local only: delete untracked `%TEMP%/`, root `tmp/`, root `data/control-plane.db` if stale (all ignored; not repo changes).
2. Banner or relocate `STAGE_1_FINAL_COMPLETION_REPORT.md` (move to docs/vsam/ and fix 2 refs) - resolves stale-path link.
3. Fix 4 stale doc paths: PRODUCTION_SECURITY.md (`frontend/scripts/verify-bundle-secrets.mjs`), PROTOTYPE_HANDOFF.md (docs/audits/EXECUTION_LEDGER.md), NEXT_EXECUTION_STATE.md, ADR-0016 `enterprise/leases.py`. Mind that docs hashes in generation_hashes.json may cover docs - run tools/generation_hashes.py --check after.
4. Add HISTORICAL banners (scripts/label_historical_reports.py, then retire it to scripts/archive) for the ~25 dated reports lacking one.
5. Decide on the 3 stray ELF binaries (untrack + remove .gitattributes lines) with owner approval; they are not used by tests.
6. Add ADRs 0010-0016 and orphan architecture/vsam docs to docs/README.md index.
7. Add full-history gitleaks step to supply-chain workflow.
