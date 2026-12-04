# ADR-0016: Durable main-run lifecycle - audit and idempotent stage boundaries (G-04)

Status: **proposed; nothing implemented.** Date 2026-11-29. This ADR defines the stage boundaries and the evidence needed *before*
durable PostgreSQL-backed jobs are built, as the owner's brief requires. It does not reuse `VsamJobService` wholesale and it does not
authorise automatic retry of any stage that has not been shown idempotent by a failure-injection test.

## Audit of the current lifecycle (read from the code)

* A run is a SQLite row (`api/store.py`, stage in `RunStage`). `Service._launch` starts a daemon thread (`api/service.py:543`);
  `_modernize_background` (`:1103`) runs the whole pipeline in it. `mark_interrupted_runs` (`api/store.py:1029`) fails every
  non-terminal run at startup with "Interrupted by process restart"; nothing resumes.
* Fencing already exists: `runs.validation_generation` is a compare-and-set token. `set_run_generated`, the seal writers and
  `_persist_final` take `expected_generation`; `begin_revalidation` bumps it and clears evidence/verdict/error in one transaction, so a
  stale worker can no longer write. This is the natural fencing token for a lease.
* Stages and their side effects:

| Boundary | Work | External side effects | Idempotent today? |
|---|---|---|---|
| S0 admission | readiness gate (`_require_ready`), re-checked in the worker | none (read) | yes |
| S1 discovery snapshot | `discover_application` then `set_run_discovery` | one column, overwrite | yes (best effort) |
| S2 generation | `_generate_application` into `new_workspace(prefix="pipeline-output-<run>-")`, then `set_run_generated(expected_generation)` | a new workspace directory per attempt (orphan on crash), one CAS write | by determinism: the 110 generation hashes show same input gives same bytes; a retry writes a new directory and the CAS write replaces the pointer. Orphan directories need garbage collection. **Not yet proven by a crash test** |
| S3 validation | oracle, build, execute, compare, evidence (`_run_validation`); the progress hook persists the stage; seal/proof writers persist with `expected_generation` | ephemeral sandbox containers with per-attempt staging and unique names; no shared mutable state | only through `begin_revalidation`, which clears partial evidence and bumps the generation so nothing from the dead attempt can land. **Not yet proven by a crash test** |
| S4 terminal | `_persist_final` (3 attempts) | one row update | yes under the CAS |
| approval / export / download | API actions, not job stages | binds the sealed bundle, counters | **never retried by a queue** |

* The earlier decision (`OWNER_DECISIONS.md`: re-queueing rejected because stages are not idempotent) still stands today. It was true of
  the thread model, where a restarted run would reuse a half-written row. The generation fence changes the analysis for S2 and S3, but
  it is a hypothesis until the failure-injection tests below pass; this ADR enables no retry.

## Proposed design (to be built in its own unit)

1. **Queue and lease on PostgreSQL, owned by the control plane, not by `VsamJobService`.** Reuse the mechanism already proven in
   `enterprise/db.py` and `enterprise/vsam/jobs.py` (conditional-UPDATE claim, `lease_expires_at`, heartbeat, attempt counter, bounded
   retries) as a small shared lease module (not yet written; the existing lease schema is `enterprise/migrations/0002_job_leases`). The VSAM service migrates onto it only after the main-run use passes its own tests,
   so certified VSAM behaviour is not touched.
2. **The run row stays the source of truth.** Add `lease_owner`, `lease_expires_at`, `attempt`, `max_attempts` in a backward-compatible
   migration with a `.down.sql`; defaults leave existing rows unclaimable. SQLite stays supported for development.
3. **A stage is a resume boundary.** A claimed run resumes at the first boundary whose output is not durably recorded: no
   `generated_app_path` resumes at S2; generated but no final verdict resumes at S3 through `begin_revalidation` (new generation);
   terminal runs are left alone.
4. **Retry policy.** Automatic retry only for a lease lost before S4 and only at S2/S3, at most `max_attempts` (default 2), never after
   approval, never for a run that failed with a recorded verdict or refusal (a product reason is final). Exhausting attempts ends the run
   `FAILED` with `RETRIES_EXHAUSTED`, as the VSAM service does.
5. **Fencing.** Every worker write carries `expected_generation`; a worker that sees its lease lapse stops at the next boundary and
   publishes nothing.
6. **Orphan cleanup.** Workspaces of superseded attempts are removed by a sweeper keyed on run id and generation.

## Evidence required before enabling any retry (none written yet)

Kill the worker (a) before S2 writes, (b) between generation and `set_run_generated`, (c) mid-sandbox with a container running,
(d) between the last evidence write and `_persist_final`. For each: the run is resumed or failed exactly once, the final verdict and bundle
hash equal an uninterrupted run, no second approvable bundle exists, no stale write lands, and the 110 generation hashes and customer
rows are unchanged. Also: a two-worker race for one lease, a clock-skewed heartbeat, a lost lease mid-S3, and the rollback migration.

## Status

G-04 stays **OPEN**. This ADR changes no code. The next unit is a shared lease module, the migration and the failure-injection suite;
four-runtime certification must be re-run on that head because the product path changes.
