> **Static audit, 2026-12-04, base `0c4f38f`.** Read-only code/doc inspection; no product tests or Docker were run to produce this file. Labels are conservative. GnuCOBOL 3.1.2 evidence never implies IBM/z/OS equivalence. Findings marked "suspected" are unconfirmed until reproduced by a test.

# Platform + product/ops status matrix (read-only audit)

Repo: Cobol-Java-Transformation, branch release/green-baseline-2026-12-04 @ 0c4f38f. Audit method: code read of api/, engine/, enterprise/, frontend/src/api, docs ledgers, plus `gh run list --commit 0c4f38f` (read-only).
CI at head (read via gh, conclusions only, I did not open job logs): SystemaOps CI 46292235851 and 46275640102 success; Full integration validation 46275640144 success; Corpus certification 46275640131 success; Supply chain success. Counts quoted below (45/55 VERIFIED x 4 runtimes, 10,399 hermetic tests) come from docs/PROTOTYPE_HANDOFF.md and were not re-run here.
I executed nothing in the product (no Docker daemon, no tests). "VERIFIED" below therefore means "a green exact-head CI/corpus run is recorded", not "I ran it".

## A. Real execution path (stage trace)

Entry: `api/app.py` (FastAPI, single uvicorn worker, SQLite `api/store.py`, daemon threads `api/service.py:530 _launch`).

| # | Stage | Implementing files | API endpoint(s) | Frontend | Proving tests / evidence | Known failures / gaps | External / owner deps |
|---|---|---|---|---|---|---|---|
| 1 | Source ingestion ZIP | `api/ingestion.py:ingest_zip` (traversal, symlink, dup/case-fold, entry/size/ratio limits, discard on reject); second independent ZIP path `enterprise/discovery/zipsource.py` + `enterprise/ingest/safe_extract.py` for `/discovery/runs/zip`; `api/service.py:745-850` | `POST /applications/{id}/ingest`; `POST /discovery/runs/zip`; legacy `POST /applications/{id}/upload` | `client.ts:608 ingestApplication`, `:1034 discovery zip`; NewModernization/Discovery pages | `tests/discovery/test_zip_security_and_guards.py`, `tests/enterprise/test_safe_extract.py`, `tests/test_api_security.py`, `tests/discovery/test_source_pin.py`; symlink cases executed on Linux/WSL (G-32) | Two ZIP implementations (drift risk). `/upload` route bypasses ZIP checks and creates an unpinned tree (trust-on-first-use pin, `api/source_pin.py:65`). Windows junction cases have no CI lane. | none |
| 1b | Source ingestion Git | `api/service.py:849-887`, `enterprise/discovery/{remotegit,remotegit_policy,gitingest,gittree}.py` | `POST /applications/{id}/ingest/git` (https only), `POST /discovery/runs/git` | `client.ts:1038` only for the standalone Discovery page; NO call to `/applications/{id}/ingest/git` anywhere in `frontend/src` | `tests/discovery/test_application_git_ingest.py`, `test_git_ingestion.py`, `test_remote_git_http.py` | `api/ingestion.py:5` docstring and `FINAL_GAP_REGISTER` G-06 still say Git is not implemented/no endpoint: stale docs. UI cannot start a Git-sourced modernization. Live remote HTTPS clone not shown against a real host. | network egress policy (operator) |
| 2 | Discovery | `engine/transformation/application_discovery.py`, `api/ingestion.py:discover_application`, `enterprise/discovery/*` (inventory, scan_cobol/jcl/infra, readiness) | `GET /applications/{id}/discovery`, `/readiness`, `POST /readiness/refresh`, `/discovery/runs/*` | Discovery.tsx, `getReadiness` | `tests/discovery/*`, `tests/test_estate_api.py` | `GET /applications/{id}/discovery`, `/estate`, `/decomposition` re-scan the mutable workspace and do not verify the pin (`app.py:1080-1210`), so they can diverge from the sealed checkpoint. Two duplicate parser stacks (KNOWN_ISSUES). | none |
| 3 | Dependency analysis | `enterprise/discovery/graph.py`, `kg_*`, `engine/estate/*`, `api/estate.py`, `engine/semantic_facts/*` | `/discovery/runs/{id}/kg*`, `/applications/{id}/estate` | components/kg/*, EstatePanel | `tests/discovery/*`, `test_estate_api.py`, `frontend/__tests__/knowledge-graph.test.tsx` | `verified-by` edge not wired (KNOWN_ISSUES); inter-program data flow not done; 60-node capped UI. | none |
| 4 | Blueprint / immutable checkpoints | `enterprise/discovery/{checkpoint*,blueprint}.py`, `api/source_pin.py`, `scripts/migrate_checkpoint_seals.py` | `GET /applications/{id}/blueprint`, `POST /discovery/runs/{id}/verify`, `/discovery/runs/{id}/source` | verify button only; NO blueprint view (no `blueprint` call in `client.ts`) | `tests/discovery/test_blueprint.py`, `test_source_pin.py`, `test_checkpoint_integrity.py` | Seal is SHA-256 or HMAC with one shared `SYSTEMAOPS_STORE_KEY` (no signature, G-03). `/upload` route has no checkpoint-bound pin. | KMS/Sigstore decision (owner) |
| 5 | Semantic IR | `engine/application_ir/*`, `engine/transformation/ir.py`, `cobol_parser.py` | none direct (inside `/report`) | `ModernizationRun` report tab | `tests/application_ir/*`, `tests/semantic_facts/*` | Registry-proven subset only. | none |
| 6 | Capability analysis | `engine/modernization/capability_analyzer.py`, `engine/transformation/semantic_capability.py` | `GET /runs/{id}/report` | report tab | `tests/test_capability_*`, capability gate 1,426 tests (CI) | REPLACE/UNSTRING POINTER/etc PARTIAL/UNSUPPORTED by name. | none |
| 7 | Transformation planning | `engine/modernization/modernization_planner.py`, `transformation_plan.py`, `plan_*`, `engine/transformation/entrypoint.py` | `/runs/{id}/report` | report tab | 21 planner tests (G-24) | Unresolved entrypoint refused (good). | none |
| 8 | COBOL->Java transformation | `engine/transformation/cobol_to_java_mapping.py`, `java_ir.py`, many lowering modules | internal | n/a | Docker oracle tests (4 seeds x 25 programs, per ledger) | Unsupported constructs refused; numeric-edited PIC on separate unmerged branch; SEARCH ALL bounded; no SORT/MERGE. | none |
| 9 | Java generation / runtime assembly | `engine/transformation/runtime_adapters.py`, `runtime_registry.py`, `application_generator.py`, `java_to_spring_mapping.py` | internal | RuntimeSelector (`CERTIFIED_RUNTIMES` hard-coded in `client.ts`, `getRuntimes()` exists) | 110 generation hashes identical (CI) | `jakarta_ee` generated but uncertified; a pre-existing application with that target still runs (see defect 9). | none |
| 10 | Compilation | `engine/candidate/{docker_spring_boot_adapter,maven_adapter,docker_java_adapter}.py`, `image_provenance.py` | internal | stepper `BUILDING` | corpus certification | Local Maven image id differs from pinned id -> candidate "exit -1", UNAVAILABLE (documented G-21, intentionally fail-closed). | pinned image identity (owner approves moves) |
| 11 | Candidate execution | same adapters, `engine/execution/*`, `engine/docker_cli.py`, `engine/sandbox/*` via shim | internal | stepper | corpus certification, `tests/sandbox/*` (163) | Product path certifies a no-input run only (defect 3). | Docker daemon, sandbox worker |
| 12 | Original COBOL oracle | `engine/oracle/docker_adapter.py` (GnuCOBOL 3.1.2, OCESQL/PG14) | internal | stepper | corpus certification, oracle timeout split test | No IBM Enterprise COBOL evidence (G-07). | BLOCKED_EXTERNAL: IBM runtime/licence |
| 13 | Differential comparison | `engine/pipeline.py:_run_declaration_driven` (stdout/stderr/exit always compared, undeclared files compared byte-exact), `engine/comparators/*` | `GET /runs/{id}/verdict` | verdict view | `tests/comparators/*`, `test_comparison_contract_strength.py` | Comparison surface for API runs = default contract on empty input. | none |
| 14 | Evidence integrity | `engine/evidence/{models,integrity}.py`, `api/artifact_seal.py`, `Service._require_valid_evidence` | `/runs/{id}/artifacts` | artifacts list | `tests/evidence/*`, `tests/adversarial/*` | Hash seal, not signature; DB write access defeats it (G-03). | owner signing decision |
| 15 | Verdict generation | `engine/verdict/derivation.py` (single VERIFIED site), clamp `engine/pipeline.py:1218-1221` | `/runs/{id}/verdict`, `/validation-summary`, `/integrated-proof` | Verdict badge, IntegratedProof panel | `tests/` verdict suites | See defect 2 (verdict vs integrated proof). | none |
| 16 | Approval / download | `api/service.py:2019-2103`, `api/app.py:1271-1545`, `api/artifact_seal.py` | `GET/POST /runs/{id}/approval`, `GET /runs/{id}/download` | ApprovalPanel, download gating tests | `frontend/__tests__/download-approval-gating.test.tsx`, `approval-workflow.test.tsx`, API approval tests | Approver is a free-text string (not bound to token identity); approval/export do not consult the integrated-proof gate; approval has no seal check when run has no bundle outside production. | IdP (owner) |

## B. Suspected defects (file:line, test coverage)

Ordered by my confidence x impact.

1. **RBAC bypass on the enterprise VSAM router (viewer can read converted customer data).**
   `api/rbac.py:27` `_DATASET_DOWNLOAD_PATH` only matches `/applications/{id}/vsam/migrations/...`. The routes actually served by `api/vsam_routes.py:136` (`GET /vsam/migrations/{job_id}`) and `:141` (`GET /vsam/migrations/{job_id}/download`) do not match, so `required_role` returns `viewer` for them. I confirmed with the regex: `/vsam/migrations/abc/download` -> no match. Intent is stated in the rbac module comment ("reading either needs more than the read-only role"). Existing test `tests/test_vsam_migration_api.py:276-281` asserts only the legacy `/applications/...` path; no test covers the router paths. Not covered. (Role mode only; default single token unaffected.)

2. **Approval and export gate on the runtime verdict only, not on the integrated proof.**
   `api/service.py:2079 require_verified_evidence` and `api/app.py:1440 download_generated` check verdict==VERIFIED, evidence consistency/integrity and seal binding. They never read `central_status` / `overall_verification` from `_current_integrated_proof` (`service.py:2232`). `app.py:1379` docstring says JCL/DB2/CICS can never reach PROVEN so a workload declaring them resolves NOT_VERIFIED at application level, yet the bundle can still be approved and downloaded as "verified". Readiness allows NOT_SUPPORTED sources through (`api/readiness.py` / `service._require_ready`). Tests in `tests/integration/test_integrated_proof_api.py` check the proof endpoint; I found no test that approval or download refuses when central status is NOT_VERIFIED. Not covered. Severity depends on product claim; rated false-assurance risk (MEDIUM-HIGH).

3. **Product (ZIP/Git) path certifies a single no-input run.**
   `api/workload_contract.py:87 default_contract` (STDOUT + EXIT_STATUS plus the pipeline's file/stderr extras) and `:250` (any fixture-declared contract with `inputs` is refused). The API never stages stdin or input datasets (`grep input_files|stdin api/service.py` is empty). An ingested application that needs input data is compared on empty input. The verdict `supported_scope_statement` (`engine/verdict/derivation.py:~100`) does not say "no input data". The 45/55 certification is from fixture corpus with staged inputs through the CLI harness, not through this path. Covered by `tests/test_certification_contract.py` for the refusal, not for a scope disclosure in the verdict. Partially covered.

4. **Approval can be recorded without any seal check outside production when a run has no bundle.**
   `api/service.py:2046-2056`: `if bundle is not None: verify_generated_seal(...) elif _production_active(): raise`. In non-production a run with `bundle None` (uploaded-candidate run) is APPROVED after only the verdict/evidence gate. Production refuses. Test coverage: production branch covered (audit F2 comment); non-production branch is deliberate. Low.

5. **Seal and download follow symlinks.**
   `api/artifact_seal.py:90` and `:226` use `rglob("*")` + `is_file()`/`read_bytes()`, which follow links. `engine/sandbox/custody.py:103` keeps symlinks "inert" when bringing writable results home, i.e. a link a sandboxed process writes into a writable mount would survive into the bundle and then be hashed and exported by the API process reading the target. Requires the candidate (generated Java, deterministic) or a Maven plugin to create a link into the bundle dir; I did not prove it reachable. No `artifact_seal` symlink test (symlink tests exist for discovery, custody, generation record only). Not covered. Low-MEDIUM, defence-in-depth.

6. **Trust-on-first-use pin on the legacy upload path.**
   `api/source_pin.py:63-66`: an unpinned tree is pinned from the current assessment. `POST /applications/{id}/upload` (`api/service.py:941`) replaces `cobol_source_path` with a tree that has no ingest pin, so modernize then pins whatever was uploaded, with no ZIP archive limits and no origin hash. By design (documented UNPINNED) but weakens "immutable checkpoint" claim. Covered by test_source_pin.py for the UNPINNED behaviour (by design).

7. **Enterprise VSAM job service is not durable in the production topology.**
   `api/vsam_routes.py:66-71`: DB is `:memory:` when `CONTROL_PLANE_DB` is unset, else SQLite `<db>.vsam`; `docker-compose.production.yml` has no PostgreSQL service. The PostgreSQL leased-worker described in G-04/G-09 updates is library-level (`enterprise/db.py`, `enterprise/vsam/jobs.py`), not deployed. Upload slot state is lost on process restart (`recover_interrupted` only). Tests: PG tests need a real PG (full lane); no compose test. Not covered at deployment level.

8. **CORS preflight allow-list omits PUT.**
   `api/app.py:359` `allow_methods=["GET","POST"]`; the frontend uses PUT for `uploadVsamExport` (`client.ts:884`). Only matters for cross-origin deployments (CONTROL_PLANE_ALLOWED_ORIGINS); same-origin nginx path unaffected. Not covered.

9. **Uncertified runtime reachable for pre-existing applications.**
   `api/service.py:588-592` rejects uncertified runtimes only at create; `modernize` re-validates with `RuntimeTargetConfig` (accepts `jakarta_ee`, registry says generated-not-certified). A legacy application row with `jakarta_ee` can reach a VERIFIED verdict labelled as an ordinary run, with no "uncertified runtime" marking in the verdict. Low (needs legacy row or DB edit). Not covered.

10. **Sandbox worker pre-auth body read.**
   `engine/sandbox/worker.py:323` reads up to `MAX_BODY_BYTES` (64 MB) from the socket before verifying the HMAC, with no socket read timeout, on `ThreadingHTTPServer` (unbounded threads). Any peer on the internal network can hold threads/memory (DoS only, no auth bypass). Replay is blocked by nonce + 30 s skew (`NonceCache`). `tests/sandbox/test_worker_end_to_end.py` covers bad signature/replay; no slow-body test. Low.

11. **Contract / docs mismatches (not defects in verdicts).**
   - Frontend types omit backend fields: `IngestResponse.readiness` (`models.py IngestResponse`) and `ModernizeResponse.readiness` are absent from `client.ts:ingest/modernize` types; the UI fetches readiness separately via `getReadiness`. `DiscoveryResult` lacks `dataset_flows`, `checkpoint_id`, `blueprint_id`.
   - Frontend never calls `/applications/{id}/ingest/git`, `/blueprint`, `/decomposition`, `/runs/{id}/validation-summary` (grep of `frontend/src`).
   - Stale statements: `api/ingestion.py:5` ("Git ... not implemented"), G-06 text in `docs/FINAL_GAP_REGISTER.md`, and `api/rbac.py` docstring vs approval route says "no role-based access control" (`api/models.py ApprovalRequest`, `app.py:1277` docstring) although RBAC exists.

12. **Run lifecycle notes (no bug found, limits).** `api/store.py:124` allows COMPLETED from any non-terminal stage; stale workers are fenced by `validation_generation` (`store.py:741-760`, `service.py:2046`), terminal write retried 3x (`service.py:1241`), restart marks non-terminal runs FAILED (`store.py:1029`). Single process only (`Dockerfile.production:109`), SQLite, daemon threads, no resume (G-04, ADR-0016 "proposed; nothing implemented"). Generated workspaces and discovery checkpoints have no retention/sweeper (`grep retention|sweep api/` -> only a VSAM comment): disk growth.

Things I looked for and did NOT find: a path where a non-VERIFIED comparison yields VERIFIED (single VERIFIED site `engine/verdict/derivation.py`, unknown comparison result -> ERROR, zero checks -> UNPROVEN, post-validation mutation -> ERROR, untrusted evidence clamp); zip-slip, absolute path, symlink-entry, duplicate/case-collision, ratio and total-size checks in `ingest_zip` all present and bounded by declared size (CPython ZipExtFile enforces file_size); runtime selection mismatch in the main path (generation, candidate adapter and revalidation all read `app.target_runtime`; no endpoint mutates it); sandbox-worker argv is rebuilt by policy (no `build/exec/cp`, labelled-container check for stop/rm).

## C. Product matrix

Labels only from the permitted set. "VERIFIED" = recorded green exact-head CI/corpus evidence (gh conclusion checked; counts quoted from docs).

| Capability | Label | Basis |
|---|---|---|
| ZIP ingestion | IMPLEMENTED_TESTED | strong hostile-archive tests; live compose E2E recorded in ledger (unit 45) but not re-run here; Windows junction untested |
| Git ingestion | PARTIAL | API + policy + tests exist; no UI path for application flow (`client.ts`); docs stale; live remote not shown |
| Checkpoints / blueprints | IMPLEMENTED_TESTED | sealed checkpoint, blueprint verify, pin; seal is hash/HMAC not signature (G-03 OWNER_DECISION_REQUIRED for signing); no blueprint UI |
| Discovery and dependency graph | IMPLEMENTED_TESTED | extensive tests; graph/KG UI present; `verified-by` not wired, duplicate parsers |
| Transformation planning | IMPLEMENTED_TESTED | planner contract tests, entrypoint rule; certified via corpus |
| Java codegen (plain Java) | VERIFIED | corpus certification success at head (45/55 per docs; 9 refused by name, 1 UNAVAILABLE) |
| Spring Boot runtime | VERIFIED | same |
| Quarkus (command mode) | VERIFIED | same; no HTTP endpoints, no native image (UNSUPPORTED beyond command mode) |
| Micronaut (command mode) | VERIFIED | same |
| Jakarta EE | PARTIAL | generation profile only, uncertified, no app server (UNSUPPORTED as runtime target) |
| Other runtimes (Liberty, WildFly, etc.) | NOT_IMPLEMENTED | not in registry |
| Compile + execute | VERIFIED (corpus) / PARTIAL (product API) | corpus yes; API path runs no-input only |
| Oracle comparison | VERIFIED for GnuCOBOL 3.1.2 subset; BLOCKED_EXTERNAL for IBM equivalence | G-07 |
| Evidence and certification | IMPLEMENTED_TESTED | fail-closed engine, independent re-check AGREE 45/45 (docs); hash seal not signed (OWNER_DECISION_REQUIRED) |
| Application decomposition | PARTIAL | read-only proposal endpoint, requires review, generates nothing; no UI; hosting OWNER_DECISION_REQUIRED (owner row 11) |
| CICS/IMS/MQ/DB2 modernization | REFUSED_BY_DESIGN (product gate) / BLOCKED_EXTERNAL (IBM) | simulators only |
| VSAM migration | PARTIAL | GnuCOBOL-verified subset; IBM VSAM, RRDS etc BLOCKED_EXTERNAL |

## D. Platform/ops matrix

| Area | Label | Basis |
|---|---|---|
| FastAPI backend | IMPLEMENTED_TESTED | 10k+ hermetic tests; defects 1, 2, 3 above |
| React frontend | IMPLEMENTED_TESTED | 226 vitest tests (docs); gaps: no UI for git-application ingest, blueprint, decomposition, validation-summary |
| AuthN | PARTIAL | static bearer tokens, constant-time compare, prod floor 32 chars; no users/OIDC/rotation/revocation (G-02 OWNER_DECISION_REQUIRED + BLOCKED_EXTERNAL IdP) |
| AuthZ | PARTIAL | 3 roles by method/path regex; defect 1; approver identity is free text |
| Sandbox worker | IMPLEMENTED_TESTED | policy-rebuilt argv, custody (G-33 closed), HMAC protocol; live compose run recorded in docs (27/27 checks, 2 runtimes E2E) but I did not re-run; unencrypted channel G-34 OWNER_DECISION_REQUIRED (PKI); worker is root-equivalent if compromised (owner row 3) |
| Persistence and job processing | PARTIAL | SQLite, single process, daemon threads, restart fails runs, no resume (G-04 OPEN; ADR-0016 NOT_IMPLEMENTED) |
| Artifact export | IMPLEMENTED_TESTED | approval-gated, seal-verified, single-read TOCTOU-safe zip, caps; defects 2 and 5 |
| Docker execution | VERIFIED (CI Docker lane, corpus) | Linux CI; Windows host has no daemon locally |
| CI/CD | VERIFIED | 4 workflows green at head; cert and full are tag/dispatch-gated; no CD (no deploy automation) |
| Monitoring | PARTIAL | structured JSON logs + `/health` + `/ready`; no metrics endpoint, no alerting (grep prometheus/metrics empty) |
| Backup / recovery | IMPLEMENTED_TESTED | online SQLite backup + volume tar + self-verify (`scripts/backup/*`, tests/test_backup_verification.py); restore drill not recorded as run; checkpoint store lives in workspace volume so it is captured; VSAM job DB defect 7 |
| Production deployment | PARTIAL | compose + nginx + scripts exist; project's own verdict "production NOT READY"; owner decisions pending (IdP, signing, daemon isolation, hosting) |
