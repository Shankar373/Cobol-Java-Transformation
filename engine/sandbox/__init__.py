"""Sandbox worker: the only component that holds Docker daemon access.

The API container talks to it through a signed request protocol
(:mod:`engine.sandbox.protocol`); the worker validates every request
against a closed policy (:mod:`engine.sandbox.policy`) and rebuilds the
``docker`` command itself (:mod:`engine.sandbox.worker`).  The API image
ships a ``docker`` stand-in (:mod:`engine.sandbox.shim`) so the existing
engine adapters need no change.  See ``docs/decisions/ADR-0015_SANDBOX_WORKER.md`` and
``docs/security/SANDBOX_WORKER_THREAT_MODEL.md``.
"""
