"""Seal migration: upgrade an unkeyed checkpoint to a keyed (HMAC) seal.

Why this exists
---------------

``checkpoint.json`` carries ``seal_kind`` / ``seal``: a digest over the
canonical serialisation of the whole document minus ``seal``.  With
``SYSTEMAOPS_STORE_KEY`` set the seal is HMAC-SHA256; without it, it is a plain
SHA-256 checksum that anyone who can write the store can recompute.  Production
now *requires* the key (D4), so a store that was populated before the key was
configured holds checkpoints whose unkeyed seal the product refuses once the
key is set (``seal is unkeyed but SYSTEMAOPS_STORE_KEY is configured``): every
pin, materialisation and reuse path fails verification and the operator would
have to re-ingest the applications.

What this module does
---------------------

``migrate_seal`` re-seals one checkpoint under the configured key and
``migrate_store_seals`` walks a whole store.  Both are **fail closed**:

* **No key, no migration.**  Without ``SYSTEMAOPS_STORE_KEY`` there is nothing
  to migrate to; the checkpoint is reported, never touched.
* **Unverifiable data is refused, not upgraded.**  The unkeyed seal must match
  the canonical bytes *and* the whole checkpoint must verify against its
  recorded hashes before anything is written: every recorded file re-hashed,
  the source digest, the checkpoint id, the counts, the directory list, the
  preserved original archive, and no modified, missing or extra entry.  A
  single deviation refuses the checkpoint and leaves its bytes untouched.
* **The tree is never rewritten.**  Only ``checkpoint.json`` changes, and only
  its ``seal_kind``/``seal`` (plus the provenance field
  ``seal_upgraded_from``); every other field of the existing document is
  preserved verbatim, so unknown fields of a future schema survive.
* **Atomic and reversible.**  The new document is written to a temporary file
  in the same directory and ``os.replace``d in, then re-verified under the key
  and read-only again.  If the write or the post-check fails, the original
  bytes are restored; a refusal never leaves a half-written checkpoint.
* **The checkpoint id does not change.**  The id covers kind, commit and
  source digest only, so application pins and stored artefacts keep pointing
  at the same data.

An already-keyed checkpoint is reported ``ALREADY_KEYED`` when it verifies
under the configured key and ``REFUSED`` when it does not: this module never
downgrades an HMAC seal and never rewrites a checkpoint it cannot prove.

Read-only by default: ``apply=False`` reports ``WOULD_MIGRATE`` and writes
nothing, so an operator can review the plan before ``--apply``.
"""

from __future__ import annotations

import hmac
import json
import os
import secrets
from dataclasses import dataclass
from pathlib import Path

from .checkpoint import checkpoint_dir, list_checkpoints
from .checkpoint_core import (
    CHECKPOINT_FILE,
    KEY_ENV,
    SEAL_HMAC,
    SEAL_SHA256,
    _IS_WINDOWS,
    _Meta,
    _MetadataError,
    compute_seal,
    seal_digest,
    store_key,
)
from .checkpoint_verify import _read_metadata, _verify, verify_checkpoint

__all__ = [
    "MIGRATED",
    "WOULD_MIGRATE",
    "ALREADY_KEYED",
    "REFUSED",
    "SealMigration",
    "migrate_seal",
    "migrate_store_seals",
]

#: Reported statuses (never inferred from anything but these four).
MIGRATED = "migrated"
WOULD_MIGRATE = "would-migrate"
ALREADY_KEYED = "already-keyed"
REFUSED = "refused"

#: Provenance field written into a migrated ``checkpoint.json``: the seal kind
#: the checkpoint carried before the upgrade, bound by the new seal forever.
UPGRADED_FROM_FIELD = "seal_upgraded_from"


@dataclass(frozen=True)
class SealMigration:
    """Outcome for one checkpoint directory.

    ``detail`` holds relative or process-independent text only: it is printed
    by the operator tool and asserted by the tests.  ``status`` is one of the
    four module constants; ``REFUSED`` always means "bytes untouched".
    """

    checkpoint_id: str
    status: str
    detail: str = ""

    @property
    def ok(self) -> bool:
        return self.status != REFUSED


class _WriteError(Exception):
    """``checkpoint.json`` could not be replaced (``replaced``: was it?)."""

    def __init__(self, message: str, *, replaced: bool) -> None:
        super().__init__(message)
        self.replaced = replaced


def _meta_summary(report_errors: tuple[str, ...]) -> str:
    return "; ".join(report_errors[:3]) if report_errors else ""


def _serialise(doc: dict) -> bytes:
    """The exact on-disk format: canonical, sorted, LF, ASCII, newline."""

    text = json.dumps(doc, sort_keys=True, indent=2, ensure_ascii=True)
    return (text + "\n").encode("ascii")


def _replace_metadata(path: Path, payload: bytes) -> None:
    """Atomically replace ``checkpoint.json`` and put the read-only modes back.

    The document is written to a sibling temporary file (named like the other
    build leftovers, so a crash between write and replace is swept at the next
    startup), fsynced, then ``os.replace``d in.  Raises :class:`_WriteError`
    with ``replaced`` telling whether the target already holds *payload*.
    """

    target = path / CHECKPOINT_FILE
    temporary = path / f".{CHECKPOINT_FILE}.tmp-{secrets.token_hex(8)}"
    directory_mode: int | None = None
    replaced = False
    try:
        directory_mode = path.stat().st_mode & 0o777
        if not _IS_WINDOWS and not os.access(path, os.W_OK):
            os.chmod(path, directory_mode | 0o700)
        with open(temporary, "xb") as sink:
            sink.write(payload)
            sink.flush()
            os.fsync(sink.fileno())
        if target.exists():
            # Windows refuses to replace a read-only destination; POSIX ignores it.
            os.chmod(target, 0o666)
        os.replace(temporary, target)
        replaced = True
        os.chmod(target, 0o444)
        if not _IS_WINDOWS:
            try:
                fd = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
            except OSError:
                pass  # durability is best effort; the rename itself is atomic
    except OSError as exc:
        raise _WriteError(
            f"could not replace {CHECKPOINT_FILE} ({type(exc).__name__}, errno={exc.errno})",
            replaced=replaced,
        ) from None
    finally:
        if temporary.exists():
            try:
                temporary.unlink()
            except OSError:
                pass
        if not _IS_WINDOWS and directory_mode is not None:
            try:
                os.chmod(path, directory_mode)
            except OSError:
                pass


def _restore(path: Path, original: bytes) -> bool:
    """Put the original bytes back after a failed upgrade; False when that failed."""

    try:
        _replace_metadata(path, original)
    except _WriteError:
        return False
    return True


def _resealed_document(meta: _Meta, key: bytes) -> bytes:
    """The existing document re-sealed under *key*, every unknown field kept."""

    doc = json.loads(meta.canonical.decode("ascii"))
    if not isinstance(doc, dict):  # unreachable: _parse_metadata validated it
        raise _MetadataError("checkpoint.json is not an object")
    doc["seal_kind"] = SEAL_HMAC
    doc[UPGRADED_FROM_FIELD] = SEAL_SHA256
    doc["seal"] = compute_seal(doc, key)
    return _serialise(doc)


def migrate_seal(path: Path, *, apply: bool = False) -> SealMigration:
    """Upgrade the unkeyed seal of one checkpoint directory to HMAC-SHA256.

    ``apply=False`` (the default) verifies and reports without writing.
    Never raises on a broken checkpoint: every failure is ``REFUSED`` with the
    bytes untouched.
    """

    path = Path(path)
    cid = path.name
    key = store_key()
    if key is None:
        return SealMigration(cid, REFUSED, f"{KEY_ENV} is not set; there is no key to migrate to")
    try:
        meta = _read_metadata(path)
    except _MetadataError as exc:
        return SealMigration(cid, REFUSED, str(exc))
    except OSError:
        return SealMigration(cid, REFUSED, "checkpoint.json is unreadable")

    if meta.seal_kind == SEAL_HMAC:
        report = verify_checkpoint(path)
        if report.ok:
            return SealMigration(cid, ALREADY_KEYED, "sealed with an HMAC that verifies under the configured key")
        return SealMigration(
            cid, REFUSED, "keyed seal does not verify under the configured key: " + _meta_summary(report.errors)
        )

    # Unkeyed: the seal itself, then the whole tree against the recorded hashes.
    if not hmac.compare_digest(seal_digest(meta.canonical, None), meta.seal):
        return SealMigration(cid, REFUSED, "the unkeyed seal does not match checkpoint.json")
    # seal_errors=[]: the unkeyed seal was checked above, so what follows is
    # purely the content verification (hashes, counts, extras, the original).
    report = _verify(path, meta, seal_errors=[])
    if not report.ok:
        return SealMigration(
            cid,
            REFUSED,
            "checkpoint content does not verify: "
            f"{len(report.modified)} modified, {len(report.missing)} missing, "
            f"{len(report.extra)} extra" + (f"; {_meta_summary(report.errors)}" if report.errors else ""),
        )
    if not apply:
        return SealMigration(cid, WOULD_MIGRATE, "content verified against the recorded hashes; not written (dry run)")

    try:
        original = (path / CHECKPOINT_FILE).read_bytes()
    except OSError:
        return SealMigration(cid, REFUSED, "checkpoint.json is unreadable")
    try:
        payload = _resealed_document(meta, key)
    except (ValueError, UnicodeDecodeError, _MetadataError):
        return SealMigration(cid, REFUSED, "checkpoint.json could not be re-serialised")
    try:
        _replace_metadata(path, payload)
    except _WriteError as exc:
        if not exc.replaced:
            return SealMigration(cid, REFUSED, str(exc))
        restored = _restore(path, original)
        return SealMigration(
            cid, REFUSED,
            str(exc) + ("; the original seal was restored" if restored else
                        "; THE ORIGINAL SEAL COULD NOT BE RESTORED, re-ingest this checkpoint"),
        )
    post = verify_checkpoint(path)
    if not post.ok:
        restored = _restore(path, original)
        return SealMigration(
            cid, REFUSED,
            "the re-sealed checkpoint did not verify (" + _meta_summary(post.errors) + ")"
            + ("; the original seal was restored" if restored else
               "; THE ORIGINAL SEAL COULD NOT BE RESTORED, re-ingest this checkpoint"),
        )
    return SealMigration(cid, MIGRATED, "sealed with HMAC-SHA256 under the configured key")


def migrate_store_seals(store: Path, *, apply: bool = False) -> list[SealMigration]:
    """Migrate (or, by default, plan) every published checkpoint in *store*.

    *store* is the directory holding ``checkpoints/`` (the service's
    ``<root>/store``).  A directory that is not a store is refused by name
    rather than silently reported as "nothing to do".
    """

    root = Path(store) / "checkpoints"
    if not root.is_dir():
        raise FileNotFoundError(f"{store} has no checkpoints/ directory; not a checkpoint store")
    return [migrate_seal(checkpoint_dir(store, cid), apply=apply) for cid in list_checkpoints(store)]
