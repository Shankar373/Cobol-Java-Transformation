# Engineering handover

Read `docs/BASELINE_STATUS.md` first: it is the canonical statement of what works, what is partial and what is blocked.
This file is the how-to. Commands are taken from `README.md`, `docs/deployment/PRODUCTION.md` and `.github/workflows/*.yml`;
if they disagree with a workflow, the workflow wins.

## 1. What it does

Ingests COBOL (ZIP; Git via the Discovery path), analyses and transforms it to Java for `plain_java`, `spring_boot`, `quarkus` or
`micronaut`, compiles and runs the candidate and the original COBOL (GnuCOBOL 3.1.2 oracle), compares stdout, stderr, exit status
and output files, seals the evidence, and derives a verdict. Approval and download require a VERIFIED verdict.
**GnuCOBOL evidence is not IBM evidence.**

## 2. Architecture

| Layer | Where |
|---|---|
| HTTP API (FastAPI), RBAC, run lifecycle, approval | `api/` (`app.py`, `service.py`, `rbac.py`, `artifact_seal.py`, `vsam_routes.py`) |
| Parsing, IR, capability analysis, Java generation | `engine/transformation/` (`cobol_parser.py`, `cobol_to_java_mapping.py`, `semantic_capability.py`) |
| Verdict and evidence | `engine/verdict/derivation.py`, `engine/modernization/integrated_proof.py` |
| Sandbox worker (holds the Docker socket) | `engine/sandbox/` (`worker.py`, `custody.py`); image `Dockerfile.sandbox-worker` |
| Discovery, dependency graph, Git ingest | `enterprise/discovery/`, `enterprise/` |
| VSAM migration | `engine/vsam/`, `enterprise/vsam/` |
| Frontend (React/Vite) | `frontend/` |
| Fixtures, oracle references, mutation tests | `fixtures/`, `tests/` |
| Decisions and gaps | `docs/decisions/`, `docs/FINAL_GAP_REGISTER.md`, `docs/audits/OWNER_DECISIONS.md` |

## 3. Set up and run

Needs Python 3.11, Node 22, JDK 21, Maven, Docker.

```bash
python -m pip install --require-hashes -r requirements-dev.lock
python -m uvicorn api.app:app --port 8000
cd frontend && npm ci && npm run dev        # http://localhost:5173/app/
```

Oracle and Maven images (needed for any real modernization run and the Docker-gated tests):

```bash
docker build --pull -f Dockerfile.gnucobol -t gnucobol-ocesql:latest .
docker build --pull -f Dockerfile.maven-offline -t maven-offline-springboot:latest .
```

Do not bump the Maven/JDK base images casually: image and JDK identities are pinned on purpose (OWNER_DECISIONS #8; PR #31 shows the failure mode).

## 4. Tests and gates

Exact commands are in the workflows. Local equivalents:

| Gate | Command |
|---|---|
| Lint | `ruff check .` |
| Types | `python tools/mypy_gate.py --check` |
| Hermetic backend | `python -m pytest -q -W error::pytest.PytestWarning tests` |
| Capability truth | the file list in `tests/capability_truth.txt` (see `ci.yml`) |
| Dependency map | `python tools/dependency_map.py --check` |
| Generation hashes | `python tools/generation_hashes.py --check docs/audits/generation_hashes.json` (**clean checkout only**) |
| Coverage floor | `coverage run -m pytest -q tests && coverage report --fail-under=88` |
| Frontend | `cd frontend && npm ci && npm test && npm run build` |
| Docker/oracle tests | `RUN_DOCKER_TESTS=1 pytest ...` sharded by `tools/ci_shards.py` (full 6-shard proof is CI-only) |
| Four-runtime certification | `scripts/e2e/run_fixture_apps.py`, `verify_independent.py`, `certify_corpus.py` (exact-SHA record is CI-only) |

Triggers: `ci.yml` runs on every push and on PRs to `main`; `ci-full.yml` runs on pushes to `release/**`, on `[full]` in the head commit,
nightly and on dispatch; `certification.yml` runs only on dispatch or `[certify]` in the **head** commit of a push.
**Windows note:** `core.autocrlf=true` makes most tracked files show as modified. Check real changes with
`git diff --ignore-cr-at-eol`. Run generation-hash checks from a clean checkout. Docker-gated tests skip when Docker is absent;
a skip is not a pass.

## 5. Running a modernization and reading the result

1. Create an application and ingest a ZIP through the UI or the API.
2. Run modernization and pick a runtime.
3. Read the verdict and evidence on the run page, or `GET /runs/{id}/report`, `/proof`, `/integrated-proof`, `/validation-summary`.
4. **Check the validation scope.** ZIP/Git runs execute once on empty stdin/inputs (A3 in BASELINE_STATUS); VERIFIED means "identical on that execution", not "equivalent in general".
5. Approve (approver role), then download. Today approval does not consult `central_status` (A2): for sources with DB2, JCL or CICS dependencies, read `/integrated-proof` before trusting the download.

## 6. Limitations to understand before relying on it

See BASELINE_STATUS sections 3 and 4. In short: bounded COBOL subsets, GnuCOBOL only, CICS/IMS/MQ unsupported, DB2 checked against
PostgreSQL, RRDS blocked, jobs not durable, static tokens, root-equivalent sandbox daemon.

## 7. Controlled-pilot deployment

Follow `docs/deployment/PRODUCTION.md` and `docs/deployment/ENVIRONMENT.md`: build `frontend/dist`, supply an env file with role tokens of at
least 32 characters, then `docker compose -f docker-compose.production.yml --env-file "$ENV_FILE" up`, and run `verify-production.sh`.
The stack passed live compose validation (27/27 at `bb6e493`). A pilot means: trusted users, non-sensitive or synthetic COBOL,
a single host, a human reviewing every verdict, no internet exposure without the owner-supplied TLS and identity layer.

## 8. Before production

Owner-blocked: identity provider (G-02), artifact signing (G-03), daemon isolation (G-01), worker channel PKI (G-34). Engineering:
durable run queue (G-04), approval gate on integrated proof (A2), backups with restore drills, metrics and alerting, load and DR
tests. External: real IBM runtime evidence and a customer estate with trusted reference outputs.
