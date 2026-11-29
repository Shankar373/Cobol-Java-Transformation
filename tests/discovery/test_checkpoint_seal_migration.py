"""Seal migration: an unkeyed checkpoint becomes keyed, or is refused untouched.

The scenario: a store written before ``SYSTEMAOPS_STORE_KEY`` existed.  With
the key configured (required in production) the product refuses every one of
those checkpoints, so an operator migrates them.  These tests pin the contract:

* verified content is upgraded **and still proves the same data** (same id,
  same bytes, same reuse path);
* anything unverifiable (modified file, broken seal, wrong key, missing
  metadata, a failed write) is **refused with the bytes untouched** — never
  "upgraded anyway";
* the default run writes nothing;
* a failed write or failed post-check restores the original bytes.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from tests.discovery.helpers import expect_refusal, write_enterprise_app  # noqa: F401

from enterprise.discovery import checkpoint_migrate as cm  # noqa: E402
from enterprise.discovery.checkpoint import (  # noqa: E402
    create_checkpoint,
    load_checkpoint,
    verify_checkpoint,
)
from enterprise.discovery.checkpoint_core import SEAL_HMAC, SEAL_SHA256, store_key  # noqa: E402
from enterprise.discovery.checkpoint_migrate import (  # noqa: E402
    ALREADY_KEYED,
    MIGRATED,
    REFUSED,
    WOULD_MIGRATE,
    migrate_seal,
    migrate_store_seals,
)
from enterprise.discovery.errors import IngestionError  # noqa: E402
from enterprise.discovery.model import ingest_directory, rmtree_force  # noqa: E402

KEY = "operator-secret-key-0123456789"


@pytest.fixture(autouse=True)
def _no_store_key(monkeypatch):
    monkeypatch.delenv("SYSTEMAOPS_STORE_KEY", raising=False)


@pytest.fixture()
def store(tmp_path: Path):
    path = tmp_path / "store"
    yield path
    rmtree_force(path)


@pytest.fixture()
def staged(tmp_path: Path) -> Path:
    return write_enterprise_app(tmp_path / "staging")


@pytest.fixture()
def unkeyed(staged: Path, store: Path):
    """An existing checkpoint sealed without a key, plus its ingestion."""

    ingestion = ingest_directory(staged, origin="fx")
    info = create_checkpoint(ingestion, store, origin_label="fx")
    assert info.seal_kind == SEAL_SHA256
    return info, ingestion


def _key(monkeypatch, value: str = KEY) -> None:
    monkeypatch.setenv("SYSTEMAOPS_STORE_KEY", value)


def _unlock(path: Path) -> None:
    os.chmod(path, 0o666)


def _unlock_dirs(root: Path) -> None:
    """POSIX checkpoint directories are 0o555; a tamper simulation needs to add or replace entries."""
    if os.name == "nt":
        return
    for dirpath, dirnames, _ in os.walk(root):
        os.chmod(dirpath, 0o755)
        for name in dirnames:
            os.chmod(os.path.join(dirpath, name), 0o755)


def _document(info) -> dict:
    return json.loads((info.path / "checkpoint.json").read_text(encoding="utf-8"))


def _bytes(info) -> bytes:
    return (info.path / "checkpoint.json").read_bytes()


def _source_bytes(info) -> dict[str, bytes]:
    return {
        p.relative_to(info.source_root).as_posix(): p.read_bytes()
        for p in info.source_root.rglob("*")
        if p.is_file()
    }


# --- the happy path -----------------------------------------------------------


def test_dry_run_reports_the_upgrade_and_writes_nothing(unkeyed, monkeypatch) -> None:
    info, _ = unkeyed
    _key(monkeypatch)
    before = _bytes(info)

    result = migrate_seal(info.path)

    assert (result.status, result.checkpoint_id) == (WOULD_MIGRATE, info.checkpoint_id)
    assert "not written" in result.detail
    assert _bytes(info) == before
    assert _document(info)["seal_kind"] == SEAL_SHA256


def test_apply_seals_an_unkeyed_checkpoint_and_keeps_the_data(unkeyed, monkeypatch) -> None:
    info, ingestion = unkeyed
    before = _bytes(info)
    source = _source_bytes(info)
    _key(monkeypatch)

    result = migrate_seal(info.path, apply=True)

    assert result.status == MIGRATED and result.ok
    doc = _document(info)
    assert doc["seal_kind"] == SEAL_HMAC and doc["seal"] != json.loads(before)["seal"]
    assert doc["seal_upgraded_from"] == SEAL_SHA256
    assert doc["checkpoint_id"] == info.checkpoint_id
    assert doc["source_digest"] == info.source_digest
    assert doc["files"] == json.loads(before)["files"]
    assert _source_bytes(info) == source  # the preserved tree is untouched
    assert verify_checkpoint(info.path).ok  # verifies under the key now
    assert store_key() is not None


def test_a_migrated_checkpoint_still_verifies_and_reuses(unkeyed, monkeypatch) -> None:
    info, ingestion = unkeyed
    _key(monkeypatch)
    # before: the product refuses it (the whole reason migration exists)
    assert expect_refusal(load_checkpoint, info.path) == "CHECKPOINT_TAMPERED"

    migrate_seal(info.path, apply=True)

    loaded = load_checkpoint(info.path)
    assert loaded.source_digest == info.source_digest
    assert loaded.seal_kind == SEAL_HMAC
    reused = create_checkpoint(ingestion, store=info.path.parents[1], origin_label="fx")
    assert reused.reused and reused.checkpoint_id == info.checkpoint_id


def test_migration_is_idempotent(unkeyed, monkeypatch) -> None:
    info, _ = unkeyed
    _key(monkeypatch)
    migrate_seal(info.path, apply=True)
    after = _bytes(info)

    second = migrate_seal(info.path, apply=True)

    assert second.status == ALREADY_KEYED and second.ok
    assert _bytes(info) == after
    assert migrate_seal(info.path).status == ALREADY_KEYED


def test_read_only_modes_are_restored(unkeyed, monkeypatch) -> None:
    info, _ = unkeyed
    _key(monkeypatch)
    dir_mode = info.path.stat().st_mode & 0o777

    migrate_seal(info.path, apply=True)

    assert (info.path / "checkpoint.json").stat().st_mode & 0o222 == 0
    if os.name != "nt":
        assert info.path.stat().st_mode & 0o777 == dir_mode == 0o555
    assert list(info.path.glob(".checkpoint.json.tmp-*")) == []


# --- refusals: nothing is written --------------------------------------------


def test_without_a_key_there_is_no_migration(unkeyed, monkeypatch) -> None:
    info, _ = unkeyed
    monkeypatch.delenv("SYSTEMAOPS_STORE_KEY", raising=False)

    result = migrate_seal(info.path, apply=True)

    assert result.status == REFUSED and not result.ok
    assert "SYSTEMAOPS_STORE_KEY" in result.detail


def test_a_modified_source_file_is_refused_untouched(unkeyed, monkeypatch) -> None:
    info, _ = unkeyed
    victim = sorted(p for p in info.source_root.rglob("*") if p.is_file())[0]
    _unlock(victim)
    victim.write_bytes(victim.read_bytes() + b"// injected")
    before = _bytes(info)
    _key(monkeypatch)

    result = migrate_seal(info.path, apply=True)

    assert result.status == REFUSED and "modified" in result.detail
    assert _bytes(info) == before
    assert _document(info)["seal_kind"] == SEAL_SHA256


def test_a_rewritten_checkpoint_json_is_refused(unkeyed, monkeypatch) -> None:
    info, _ = unkeyed
    target = info.path / "checkpoint.json"
    _unlock(target)
    doc = _document(info)
    doc["source"]["origin"] = "attacker"  # a coherent rewrite the unkeyed seal must catch
    target.write_text(json.dumps(doc, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    before = _bytes(info)
    _key(monkeypatch)

    result = migrate_seal(info.path, apply=True)

    assert result.status == REFUSED and "seal" in result.detail
    assert _bytes(info) == before


def test_an_extra_file_in_the_checkpoint_is_refused(unkeyed, monkeypatch) -> None:
    info, _ = unkeyed
    _unlock_dirs(info.path)
    (info.path / "source" / "injected.cbl").write_text("INJECTED.\n", encoding="utf-8")
    before = _bytes(info)
    _key(monkeypatch)

    result = migrate_seal(info.path, apply=True)

    assert result.status == REFUSED and "extra" in result.detail
    assert _bytes(info) == before


def test_a_checkpoint_keyed_under_another_key_is_refused(staged: Path, store: Path, monkeypatch) -> None:
    _key(monkeypatch, "the-production-key-0123456789abcdef")
    info = create_checkpoint(ingest_directory(staged, origin="fx"), store, origin_label="fx")
    assert info.seal_kind == SEAL_HMAC
    before = _bytes(info)
    _key(monkeypatch, "a-different-key-0123456789abcdef0")

    result = migrate_seal(info.path, apply=True)

    assert result.status == REFUSED and "keyed seal" in result.detail
    assert _bytes(info) == before  # never downgraded, never rewritten


def test_a_directory_that_is_not_a_checkpoint_is_refused(tmp_path: Path, monkeypatch) -> None:
    junk = tmp_path / "CP-0123456789abcdef0123456789abcdef"
    junk.mkdir()
    _key(monkeypatch)

    result = migrate_seal(junk, apply=True)

    assert result.status == REFUSED and "checkpoint.json" in result.detail


def test_a_missing_checkpoint_json_is_refused(tmp_path: Path, monkeypatch) -> None:
    _key(monkeypatch)
    result = migrate_seal(tmp_path / "CP-0123456789abcdef0123456789abcdef", apply=True)
    assert result.status == REFUSED


# --- failure of the write itself ---------------------------------------------


def test_a_failed_replace_leaves_the_original_bytes(unkeyed, monkeypatch) -> None:
    info, _ = unkeyed
    _key(monkeypatch)
    before = _bytes(info)
    real_replace = os.replace
    calls = {"n": 0}

    def flaky(src, dst, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise OSError(28, "no space left on device")
        return real_replace(src, dst, **kwargs)

    monkeypatch.setattr(cm.os, "replace", flaky)

    result = migrate_seal(info.path, apply=True)

    assert result.status == REFUSED and "could not replace" in result.detail
    assert _bytes(info) == before
    assert list(info.path.glob(".checkpoint.json.tmp-*")) == []
    monkeypatch.setattr(cm.os, "replace", real_replace)  # the failure was transient
    # the store is exactly as it was: unkeyed, so with the key set the product still refuses it
    assert verify_checkpoint(info.path).ok is False
    monkeypatch.delenv("SYSTEMAOPS_STORE_KEY")
    assert verify_checkpoint(info.path).ok is True


def test_a_failed_post_check_restores_the_original_bytes(unkeyed, monkeypatch) -> None:
    info, _ = unkeyed
    _key(monkeypatch)
    before = _bytes(info)
    from enterprise.discovery.checkpoint_core import VerificationReport

    monkeypatch.setattr(
        cm, "verify_checkpoint", lambda path: VerificationReport(False, False, errors=("forced",))
    )

    result = migrate_seal(info.path, apply=True)

    assert result.status == REFUSED and "did not verify" in result.detail
    assert "COULD NOT BE RESTORED" not in result.detail
    assert _bytes(info) == before
    assert _document(info)["seal_kind"] == SEAL_SHA256


# --- the whole store ----------------------------------------------------------


def test_store_walk_covers_every_checkpoint_and_keeps_the_refusals(unkeyed, store: Path, monkeypatch) -> None:
    info, _ = unkeyed
    broken = store / "checkpoints" / "CP-ffffffffffffffffffffffffffffffff"
    broken.mkdir()
    (broken / "checkpoint.json").write_text("{}", encoding="utf-8")
    _key(monkeypatch)

    planned = migrate_store_seals(store)
    assert {r.status for r in planned} == {WOULD_MIGRATE, REFUSED}
    assert [r.checkpoint_id for r in planned if r.status != REFUSED] == [info.checkpoint_id]
    assert _document(info)["seal_kind"] == SEAL_SHA256  # dry run wrote nothing

    applied = migrate_store_seals(store, apply=True)
    assert sum(1 for r in applied if r.status == MIGRATED) == 1
    assert [r for r in applied if r.status == REFUSED][0].checkpoint_id == broken.name
    assert verify_checkpoint(info.path).ok
    assert (broken / "checkpoint.json").read_text(encoding="utf-8") == "{}"  # refused = untouched


def test_a_non_store_directory_is_reported_not_silently_skipped(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        migrate_store_seals(tmp_path / "nowhere", apply=True)


# --- the operator tool (scripts/migrate_checkpoint_seals.py) -----------------


def _cli_main():
    """The script's ``main`` as the operator runs it (exit codes included)."""

    import importlib.util

    script = Path(__file__).resolve().parents[2] / "scripts" / "migrate_checkpoint_seals.py"
    spec = importlib.util.spec_from_file_location("migrate_checkpoint_seals_under_test", script)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module.main


def test_cli_dry_run_reports_the_plan_exits_zero_and_writes_nothing(unkeyed, monkeypatch, capsys) -> None:
    info, _ = unkeyed
    _key(monkeypatch)
    before = _bytes(info)

    assert _cli_main()(["--store", str(info.path.parents[1])]) == 0

    out = capsys.readouterr().out
    assert info.checkpoint_id in out and WOULD_MIGRATE in out and "nothing written" in out
    assert _bytes(info) == before


def test_cli_apply_seals_the_store_and_exits_zero(unkeyed, monkeypatch, capsys) -> None:
    info, _ = unkeyed
    _key(monkeypatch)

    assert _cli_main()(["--store", str(info.path.parents[1]), "--apply"]) == 0

    out = capsys.readouterr().out
    assert MIGRATED in out and "1 migrated" in out and "applied" in out
    assert verify_checkpoint(info.path).ok


def test_cli_without_a_key_is_a_usage_error(unkeyed, monkeypatch, capsys) -> None:
    info, _ = unkeyed
    monkeypatch.delenv("SYSTEMAOPS_STORE_KEY", raising=False)

    assert _cli_main()(["--store", str(info.path.parents[1]), "--apply"]) == 2

    err = capsys.readouterr().err
    assert "SYSTEMAOPS_STORE_KEY" in err and "REFUSED" in err
    assert _document(info)["seal_kind"] == SEAL_SHA256


def test_cli_a_refused_checkpoint_exits_one(unkeyed, store: Path, monkeypatch, capsys) -> None:
    info, _ = unkeyed
    broken = store / "checkpoints" / "CP-ffffffffffffffffffffffffffffffff"
    broken.mkdir()
    _key(monkeypatch)

    assert _cli_main()(["--store", str(store), "--apply"]) == 1

    out = capsys.readouterr().out
    assert REFUSED in out and "refused" in out
    assert _document(info)["seal_kind"] == SEAL_HMAC  # only the verifiable one migrated
    assert not (broken / "checkpoint.json").exists()  # the broken one was never created or touched


def test_cli_a_directory_that_is_not_a_store_exits_two(tmp_path, monkeypatch, capsys) -> None:
    _key(monkeypatch)
    assert _cli_main()(["--store", str(tmp_path / "nope")]) == 2
    assert "checkpoints" in capsys.readouterr().err
