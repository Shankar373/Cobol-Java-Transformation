# SystemaOps

**A deterministic, evidence-based platform for modernizing legacy mainframe estates to Java.**

SystemaOps does not use an LLM anywhere in analysis, transformation or verification. Every transformation is
rule-based and reproducible; every claim of behavioural equivalence is backed by a recorded comparison against a
reference run (the GnuCOBOL oracle); everything it cannot prove fails closed and is reported by name.

> **Current state (2026-12-04): engineering handover baseline, controlled pilot only, NOT production ready.** Canonical status, verified
> matrix, known defects and owner decisions: [docs/BASELINE_STATUS.md](docs/BASELINE_STATUS.md). How to run and hand over: [docs/HANDOVER.md](docs/HANDOVER.md).
> Everything verified is GnuCOBOL 3.1.2 evidence, never IBM. Other status documents are dated or historical.

## At a glance

**What it does.** You upload a COBOL (and JCL) project as a ZIP. SystemaOps analyses it, converts it to Java with fixed
rules, runs the original under GnuCOBOL and the generated Java in Docker on the same input, compares stdout, stderr, exit
status and output files, and gives a verdict with the evidence behind it. Anything it cannot convert or prove is refused
or flagged by name; a failed build or an unavailable reference is never counted as a pass.

**What you can rely on today.**

| | |
|---|---|
| Certified subset | COBOL batch programs, sequential/indexed/relative files, copybooks, static CALL, a bounded EXEC SQL subset |
| Evidence | 45 of 55 fixture applications VERIFIED on each of four Java runtimes (`plain_java`, `spring_boot`, `quarkus` and `micronaut` in command mode); 9 refused by name; 1 UNAVAILABLE (GnuCOBOL rejects the source); every VERIFIED result independently re-checked (45/45 agree) |
| Per-run report | `GET /runs/{id}/validation-summary`: conversion, compilation (JDK recorded), runtime, business equivalence, unsupported constructs, warnings |
| Runs on | FastAPI backend + React UI, GnuCOBOL 3.1.2 oracle and Java 21 in Docker; tested on Linux and Windows |

**What it is not.** A prototype for a controlled pilot, **not production-ready** (shared bearer tokens, SQLite, in-process
jobs; the Docker socket is held by a separate sandbox worker, not the API container, and that topology passed live compose validation 27/27 at `bb6e493` and CI at `0c4f38f`; see docs/BASELINE_STATUS.md). No IBM runtime evidence, so no IBM equivalence claim; no universal
COBOL support. CICS, IMS and MQ exist only as simulators and are blocked in the product. Decomposed or
PostgreSQL-target output is not implemented. VSAM is a certified **subset of dataset migration verified against GnuCOBOL**
(KSDS verified against GnuCOBOL; RRDS migration BLOCKED and ESDS RBA refused per G-28; not IBM VSAM; see `docs/execution/MASTER_EXECUTION_FINAL_REPORT.md`). GitHub ingestion exists as a tested
library core (`enterprise/ingest/`) but is not wired into the product API or UI; COBOL estate discovery (`enterprise/discovery/`, immutable commit-pinned
checkpoints, full inventory, dependency graph, completeness gate) is wired into the API and UI and does not start any Java transformation
([`docs/discovery/DISCOVERY.md`](docs/discovery/DISCOVERY.md)). The current verified state is in
[`docs/baseline/FEATURE_STATUS.md`](docs/baseline/FEATURE_STATUS.md). Jakarta EE is not certified, and Quarkus and Micronaut are
command mode only. Full list: [Validation summary and what is not proven](#validation-summary-and-what-is-not-proven).

**Where to read next.**

| If you want | Read |
|---|---|
| The current state, exact verified commit, CI links, limits and owner decisions | [`docs/PROTOTYPE_HANDOFF.md`](docs/PROTOTYPE_HANDOFF.md) |
| What is proven, partial or unsupported, per construct | [`docs/CAPABILITY_MATRIX.md`](docs/CAPABILITY_MATRIX.md), [`docs/SEMANTIC_PROOF_MATRIX.md`](docs/SEMANTIC_PROOF_MATRIX.md) |
| Open gaps and blockers, ranked | [`docs/FINAL_GAP_REGISTER.md`](docs/FINAL_GAP_REGISTER.md) |
| The independent audit of the whole repository | [`docs/FINAL_MASTER_AUDIT_REPORT.md`](docs/FINAL_MASTER_AUDIT_REPORT.md) |
| What a real enterprise modernization needs, and the staged plan (VSAM, JCL + Db2, CICS/IMS/MQ, mainframe exit) | [`docs/research/REAL_ENTERPRISE_COBOL_TO_JAVA_REQUIREMENTS.md`](docs/research/REAL_ENTERPRISE_COBOL_TO_JAVA_REQUIREMENTS.md), [`docs/roadmap/ENTERPRISE_MODERNIZATION_GAP_MATRIX.md`](docs/roadmap/ENTERPRISE_MODERNIZATION_GAP_MATRIX.md) |
| The machine-checked certification numbers behind the counts above | [`docs/reports/evidence/certification/certification_summary.json`](docs/reports/evidence/certification/certification_summary.json) |
| Which documents are current and which are history | [`docs/README.md`](docs/README.md) |
| To run it | [Quick start](#quick-start) |

Branch note: work happens on `impl/enterprise-platform`; `main` is an earlier baseline (44 of 54 applications, commit
`b0c1f6b`) and is not changed without the owner's approval. Older dated reports under `docs/` (names starting `PHASE*`) are
historical snapshots, not the current status.

## What SystemaOps is

The long-term scope is **enterprise-wide legacy modernization**, not a COBOL-to-Java converter alone:
COBOL, JCL, CICS, DB2, VSAM, IMS, MQ, copybooks, data flows, integrations, batch processing and operational
dependencies, modelled as one dependency graph with a proof state on every edge.

The target architecture is a **hybrid Java architecture**: tightly coupled business workflows stay together;
capabilities that decompose cleanly become independently deployable services. Data targets are pluggable:
**DB2/IMS coexistence** and **selective migration to PostgreSQL or other databases**.

## What it is today (and what it is not)

| Area | Status | What that means |
|---|---|---|
| COBOL batch programs | **Certified subset** | Deterministic lowering to Java on 4 runtimes; compared with GnuCOBOL on stdout, stderr, exit status and files |
| Sequential, indexed, relative files | **Proven, narrow** | Emulated side files with FILE STATUS; not real VSAM |
| Static CALL, copybooks, multi-program | **Certified subset** | In-process calls inside one generated application |
| JCL | **Partial** | Parsed, linked to programs and datasets; a bounded job runner executes the step programs and its verification lane compares them with GnuCOBOL (step programs only; JCL itself has no IBM reference) |
| DB2 / EXEC SQL | **Certified bounded subset, not DB2** | A documented EXEC SQL subset lowers to JDBC and is compared against OCESQL + PostgreSQL 14; DB2 behaviour is unverified and anything outside the subset is blocked by name |
| CICS, IMS, MQ | **Simulator only, blocked in the product** | Python/Java simulator libraries exist (SIMULATOR_VERIFIED against their own specs); `EXEC CICS`, DL/I and MQI programs are classified UNSUPPORTED and no transformation or runtime is wired in |
| VSAM utilities (IDCAMS), GDG | **Not supported** | Classified UNSUPPORTED |
| Hybrid / decomposed output, PostgreSQL targets | **Roadmap** | Not implemented; no claim is made |
| Application servers (Jakarta EE server, WildFly, Liberty ...) | **Not supported** | `jakarta_ee` produces a plain jar and is outside the certified four |
| Control plane | **Pilot-grade** | One shared API token, in-process jobs, single node; **not certified for production** (see [`docs/reports/PHASE5_RELEASE_READINESS.md`](docs/reports/PHASE5_RELEASE_READINESS.md)) |

This is a certified *subset*, not universal COBOL compatibility. Unsupported, partial and unproven constructs
are identified explicitly (see [`docs/CAPABILITY_MATRIX.md`](docs/CAPABILITY_MATRIX.md) and
[`docs/SEMANTIC_PROOF_MATRIX.md`](docs/SEMANTIC_PROOF_MATRIX.md)).

## How it works

```
COBOL/JCL ZIP -> secure ingestion -> discovery & dependency graph -> semantic IR -> capability analysis
 -> transformation plan -> deterministic lowering -> Java generation (per runtime)
 -> Docker candidate execution + GnuCOBOL oracle execution -> comparison -> evidence integrity
 -> deterministic verdict -> FastAPI control plane -> React UI
```

Two stages share one control plane: **generation** (`engine/modernization/pipeline.py`) and **validation**
(`engine/pipeline.py`); `api/service.py` runs them as background jobs.

Verdicts are `VERIFIED` only when every declared observable matches, `UNAVAILABLE` when the reference cannot run,
and otherwise fail closed. A build or infrastructure failure is never evidence.

## Enterprise roadmap: what exists and what does not

The 20-unit plan is in [`docs/audits/ENTERPRISE_ALIGNMENT_AUDIT.md`](docs/audits/ENTERPRISE_ALIGNMENT_AUDIT.md);
the per-unit result, with the CI, supply-chain and four-runtime certification run that gated each commit, is in
[`docs/audits/EXECUTION_LEDGER.md`](docs/audits/EXECUTION_LEDGER.md) (a unit is "done" there only when its own
gates passed). Capability claims live in [`docs/CAPABILITY_MATRIX.md`](docs/CAPABILITY_MATRIX.md).

| Area | State |
|---|---|
| JCL | Preprocessor (PROC/symbolics/SET), DD binding and dataset catalogue, a Java job launcher with COND, dispositions, GDGs, inline data and native IEFBR14/IEBGENER/IDCAMS. Utility and GDG behaviour is from documented semantics, **not** an IBM/JES oracle |
| COBOL | ASSIGN ddnames, keyed `ACCESS MODE RANDOM`, `INSPECT` (literal subset), file-to-file `SORT`/`MERGE`, linear `SEARCH` and `SEARCH ALL`, `GO TO`, reference modification, qualified names, `**`, a few intrinsic functions, numeric-edited PICTURE, VSAM-style keyed files with alternate keys and packed/binary record bytes - GnuCOBOL-proven. **Narrow shapes only**: alternate-key browsing (`START` / `READ NEXT`: ACCESS DYNAMIC, two alternate keys, one duplicate and one unique, `PIC X(2)` fields, FILE STATUS only), `NEXT SENTENCE` (last statement of a branch of a single `IF ... ELSE` sentence), `MOVE` / `ADD` / `SUBTRACT CORRESPONDING` (single-line statement between two groups). Not done: `SORT` INPUT/OUTPUT PROCEDURE with `RELEASE`/`RETURN`, `OCCURS DEPENDING ON`, EBCDIC data, `INSPECT` with data-name operands, VSAM ESDS/RRDS |
| DB2 / SQL | `EXEC SQL` kept as IR; a pluggable `DatabaseDialect` (DB2, PostgreSQL); JDBC generation for a certified subset, equal to an OCESQL + PostgreSQL 14 reference; fixed-width record migration with reconciliation. **Not DB2-verified**; indicators, WHENEVER and dynamic SQL are refused |
| MQ / IMS / CICS | Versioned simulators SIMMQ-1, SIMDLI-1, SIMCICS-1 with Java twins and conformance suites, label `SIMULATOR_VERIFIED`. **Not wired** into generated code: `EXEC CICS`, `EXEC DLI` and MQ calls stay unsupported |
| Estate | Dependency graph with a proof state on every edge, read-only API and UI, a decomposition *proposal* for review (no multi-artifact or container generation) |
| Quality gates | Capability gate, hermetic backend and frontend on Linux **and Windows**, a mypy ratchet (new code type-clean) and a coverage floor (88%, 90% measured); evidence classes per capability in [`docs/audits/CAPABILITY_STATUS.md`](docs/audits/CAPABILITY_STATUS.md) |
| Control plane | One shared bearer token by default; optional role tokens (`viewer` / `operator` / `approver`, `CONTROL_PLANE_ROLE_TOKENS`). The approver name on an approval is caller-supplied text, not a verified identity. OIDC, signing keys and Docker socket isolation need the owner: see [`docs/audits/OWNER_DECISIONS.md`](docs/audits/OWNER_DECISIONS.md) |

Verdict labels never overstate: `VERIFIED` (GnuCOBOL oracle), `SIMULATOR_VERIFIED` (equal to an in-repo
specification), and nothing here can produce an IBM-verified verdict.

## Quick start

**Prerequisites:** Python 3.11 (`python`), Node 22 + npm (`.nvmrc`), Docker.

```bash
# 1. Backend (FastAPI control plane, port 8000). Auth is OFF by default; set CONTROL_PLANE_API_TOKEN to require a
#    bearer token on every route except /health and /ready. CONTROL_PLANE_ENV=production fails closed without a
#    token of at least 32 characters and without SYSTEMAOPS_ORACLE_DIGEST (see docs/deployment/PRODUCTION.md).
python -m pip install --require-hashes -r requirements-dev.lock
python -m uvicorn api.app:app --port 8000
curl http://localhost:8000/health        # {"status":"ok"}
curl http://localhost:8000/ready         # 200 when database/workspace/staging are usable, else 503

# 2. Frontend (Vite dev server on 5173, proxies the API on 8000)
cd frontend && npm ci && npm run dev     # open http://localhost:5173/app/
```

**Choosing a runtime.** There is no default: `POST /applications` requires `target_runtime` (`plain_java`, `spring_boot`,
`quarkus` or `micronaut`), the UI starts on "Select a runtime" and Start stays disabled until one is chosen, and the chosen
runtime is the one generated and executed (`tests/test_runtime_selection.py`).

**Tests** (verified commands): backend hermetic `python -m pytest -q` (Docker suites skip without `RUN_DOCKER_TESTS=1`);
frontend `cd frontend && npm test && npm run lint && npm run build`; lint `ruff check .`; types `python tools/mypy_gate.py`.

**Docker execution lanes** (needed for real end-to-end runs; the same commands CI uses):

```bash
docker build --pull -f Dockerfile.gnucobol -t gnucobol-ocesql:latest .
docker build --pull -f Dockerfile.maven-offline -t maven-offline-springboot:latest .
python scripts/record_docker_image_provenance.py     # required whenever the Maven image is rebuilt
RUN_DOCKER_TESTS=1 python -m pytest -q tests/test_e2e.py
```

A localhost-only staging deployment (TLS, secrets, restart, backup / restore, rollback, an end-to-end check over HTTPS) is
documented in [`docs/deployment/PRODUCTION.md`](docs/deployment/PRODUCTION.md) and was executed; results are in the handoff.

The full command reference, troubleshooting and the exact pinned image digests are archived with the previous
README in [`docs/archive/README_2026-11-03.md`](docs/archive/README_2026-11-03.md) and maintained in
[`CONTRIBUTING.md`](CONTRIBUTING.md) and [`docs/deployment/`](docs/deployment/).

## Validation summary and what is not proven

`GET /runs/{id}/validation-summary` (JSON, or `?format=markdown`) returns a deterministic per-run summary: Conversion
(SUCCESS/FAIL), Compilation (PASS/FAIL, with the JDK recorded in the evidence; the build and run image uses JDK 21 and the
generated projects target Java 21, above the required 17), Runtime (PASS/FAIL), Business equivalence
(PASS/WARNING/FAIL/NOT_EVALUATED, from the comparator results only), the named unsupported constructs and the warnings.
Every field is derived from stored evidence; a field with no evidence is `NOT_RUN` or `NOT_EVALUATED`, never PASS, and a
build failure is Compilation FAIL, not a verdict. A run whose build could not even start (for example a local Maven image
that does not match the pinned image identity, see `docs/PROTOTYPE_HANDOFF.md`) also shows Compilation FAIL.

**Not proven:** equivalence holds only for the recorded comparison input, against GnuCOBOL 3.1.2 - there is **no IBM runtime
evidence** and no universal COBOL compatibility claim. **Jakarta EE is not certified** (a generation profile only).
**Quarkus and Micronaut are certified in command mode only** (no HTTP, no native image). **REST/HTTP behaviour of a
generated application is not verified.** The product is a prototype; production readiness is NOT READY.

## Verification and CI

- **CI fast checks** (`.github/workflows/ci.yml`, every push): lint, type check, capability-truth gate, dependency map,
  generation hashes, focused backend suites, frontend. **Not** full validation and **not** certification.
- **Full integration validation** (`.github/workflows/ci-full.yml`; nightly, `main`/`release/**`/tags, `[full]`, manual):
  the whole backend suite on Linux and Windows, the coverage floor, and the sharded Docker/GnuCOBOL-oracle lane with
  the VSAM / PostgreSQL / s390x proofs. See [`docs/operations/CI_LEVELS.md`](docs/operations/CI_LEVELS.md).
- The supply-chain workflow (gating Python/npm audits on every push; report-only Trivy scan weekly and on tags).
- **Corpus certification** (`.github/workflows/certification.yml`): runs every fixture application through the API
  on each runtime, re-checks every VERIFIED application with an independent verifier, and fails unless every verdict
  equals the accepted evidence. It runs for commits tagged `[certify]` and on manual dispatch.
- Test counts and run ids change on every commit; they are recorded per commit in
  [`docs/audits/CHANGE_LEDGER.md`](docs/audits/CHANGE_LEDGER.md) and
  [`docs/audits/EXECUTION_LEDGER.md`](docs/audits/EXECUTION_LEDGER.md), not here.

## Documentation

[`docs/README.md`](docs/README.md) is the index. Start with the [capability matrix](docs/CAPABILITY_MATRIX.md),
[runtime adapters](docs/RUNTIME_ADAPTERS.md), [known issues](docs/KNOWN_ISSUES.md), the
[full audit](docs/audits/FULL_AUDIT_2026-11-03.md) and [production deployment](docs/deployment/PRODUCTION.md).
Historical material (dated snapshots, earlier READMEs, the original master specification) is kept under
[`docs/archive/`](docs/archive/) and is not current.

Licensed under the Apache License 2.0 ([LICENSE](LICENSE), [NOTICE](NOTICE)).
