"""G-33: bind sources are copied into worker-only custody with no-follow descriptors; results come home safely."""

from __future__ import annotations

import os
import sys

import pytest

from engine.sandbox.custody import Custody, CustodyError, Mount, sweep

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="dir_fd / O_NOFOLLOW: the worker runs on Linux")


@pytest.fixture
def roots(tmp_path):
    staging, vault = tmp_path / "staging", tmp_path / "custody"
    staging.mkdir()
    vault.mkdir()
    return staging, vault


def make(roots, **kw):
    return Custody(str(roots[0]), str(roots[1]), **kw)


def test_roundtrip_copies_in_and_brings_results_home(roots):
    staging, vault = roots
    ws = staging / "run1" / "ws"
    ws.mkdir(parents=True)
    (ws / "in.txt").write_text("input")
    (ws / "old.txt").write_text("to be deleted by the program")
    (ws / "sub").mkdir()
    (ws / "sub" / "keep.txt").write_text("k")
    with make(roots).session([Mount(str(ws), "/workspace", "rw")]) as (spec,):
        copy = spec.split(":")[0]
        assert copy.startswith(str(vault)) and not copy.startswith(str(staging))
        assert (os.path.exists(f"{copy}/in.txt"))
        (vault / "x").mkdir(exist_ok=True)
        open(f"{copy}/out.txt", "w").write("result")           # the program writes
        open(f"{copy}/sub/new.txt", "w").write("n")
        os.mkdir(f"{copy}/made")
        os.unlink(f"{copy}/old.txt")                           # and deletes
    assert (ws / "out.txt").read_text() == "result" and (ws / "sub" / "new.txt").exists() and (ws / "made").is_dir()
    assert not (ws / "old.txt").exists() and (ws / "in.txt").read_text() == "input"
    assert list(p.name for p in vault.iterdir() if p.name.startswith("s-")) == []   # custody cleaned up


def test_read_only_mounts_are_never_written_back(roots):
    staging, _ = roots
    src = staging / "r" / "src"
    src.mkdir(parents=True)
    (src / "a.cob").write_text("x")
    with make(roots).session([Mount(str(src), "/src", "ro")]) as (spec,):
        assert spec.endswith(":/src:ro")
        open(spec.split(":")[0] + "/evil.txt", "w").write("e")
    assert not (src / "evil.txt").exists()


@pytest.mark.parametrize("how", ["leaf_link", "parent_link", "missing", "outside"])
def test_symlinked_or_foreign_source_is_refused(roots, tmp_path, how):
    staging, _ = roots
    secret = tmp_path / "secret"
    secret.mkdir()
    (secret / "k").write_text("host secret")
    (staging / "r").mkdir()
    if how == "leaf_link":
        (staging / "r" / "ws").symlink_to(secret)
        source = staging / "r" / "ws"
    elif how == "parent_link":
        (staging / "r2").symlink_to(secret)
        source = staging / "r2"
    elif how == "missing":
        source = staging / "r" / "nope"
    else:
        source = secret
    with pytest.raises(CustodyError):
        with make(roots).session([Mount(str(source), "/w", "rw")]):
            pytest.fail("must not run")


def test_links_inside_the_tree_stay_inert_and_are_not_restored(roots, tmp_path):
    staging, _ = roots
    ws = staging / "r" / "ws"
    ws.mkdir(parents=True)
    (ws / "link").symlink_to("/etc/passwd")
    with make(roots).session([Mount(str(ws), "/w", "rw")]) as (spec,):
        copy = spec.split(":")[0]
        assert os.path.islink(f"{copy}/link")                 # preserved, not followed or copied
        os.symlink("/etc", f"{copy}/made-by-program")
    assert not (ws / "made-by-program").exists() and not os.path.islink(ws / "made-by-program")


def test_special_files_are_refused(roots):
    staging, _ = roots
    ws = staging / "r" / "ws"
    ws.mkdir(parents=True)
    os.mkfifo(ws / "pipe")
    with pytest.raises(CustodyError, match="special"):
        with make(roots).session([Mount(str(ws), "/w", "rw")]):
            pass


def test_size_budget_is_enforced(roots):
    staging, _ = roots
    ws = staging / "r" / "ws"
    ws.mkdir(parents=True)
    (ws / "big").write_bytes(b"x" * 5000)
    with pytest.raises(CustodyError, match="budget"):
        with make(roots, max_bytes=1000).session([Mount(str(ws), "/w", "rw")]):
            pass
    for i in range(5):
        (ws / f"f{i}").write_text("x")
    with pytest.raises(CustodyError, match="budget"):
        with make(roots, max_files=3).session([Mount(str(ws), "/w", "rw")]):
            pass


def test_swapping_the_source_during_the_run_changes_nothing_the_container_sees(roots, tmp_path):
    """The G-33 race: after the copy, the API replaces the directory with a link to the host. The container's
    bind source is the custody copy, and restore refuses to write through the link."""
    staging, _ = roots
    outside = tmp_path / "outside"
    outside.mkdir()
    ws = staging / "r" / "ws"
    ws.mkdir(parents=True)
    (ws / "in.txt").write_text("input")
    with pytest.raises(CustodyError):
        with make(roots).session([Mount(str(ws), "/w", "rw")]) as (spec,):
            copy = spec.split(":")[0]
            assert open(f"{copy}/in.txt").read() == "input"      # the container's view is the copy
            os.rename(ws, staging / "r" / "moved")
            ws.symlink_to(outside)                               # the swap
            open(f"{copy}/out.txt", "w").write("result")
    assert list(outside.iterdir()) == []                         # nothing was written through the link


def test_a_link_replacing_an_existing_result_is_replaced_not_followed(roots, tmp_path):
    staging, _ = roots
    victim = tmp_path / "victim.txt"
    victim.write_text("untouched")
    ws = staging / "r" / "ws"
    ws.mkdir(parents=True)
    with make(roots).session([Mount(str(ws), "/w", "rw")]) as (spec,):
        (ws / "out.txt").symlink_to(victim)                      # the API plants a link where the result will go
        open(spec.split(":")[0] + "/out.txt", "w").write("result")
    assert victim.read_text() == "untouched"
    assert not (ws / "out.txt").is_symlink() and (ws / "out.txt").read_text() == "result"


def test_sweep_removes_leftover_sessions(roots):
    _, vault = roots
    (vault / "s-old").mkdir()
    (vault / "s-old" / "f").write_text("x")
    assert sweep(str(vault)) == 1 and list(vault.iterdir()) == []


def test_unconfigured_custody_root_is_a_refusal(tmp_path):
    with pytest.raises(CustodyError):
        with Custody(str(tmp_path), str(tmp_path / "missing")).session([]):
            pass
