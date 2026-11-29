"""Worker-controlled staging: race-free bind sources (G-33).

A sandbox container must never be started from a path the API can still change.  Checking that a source has no
symbolic link and *then* letting the daemon open it leaves a window in which a compromised API swaps a directory for
a link.  Instead the worker takes custody:

1. every mount source is opened component by component from the staging root with ``O_NOFOLLOW`` file descriptors,
   so a link at any level is refused, and the tree is copied (links preserved as links, never followed, special files
   refused, size and file-count budgets) into a directory under the worker-only custody root;
2. the container is started on the copy, whose path the API cannot reach (the custody root is mounted in the worker
   only);
3. after the container has exited, the results of writable mounts are copied back into the original directories
   through descriptors opened the same way, creating files by rename so an existing link is replaced, never written
   through, and files the program deleted are deleted.  Sandbox-created links are not restored.

Linux only (``dir_fd`` support); the worker runs on Linux.  Everything here is stdlib.
"""

from __future__ import annotations

import os
import shutil
import stat
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_MAX_BYTES = 2 * 1024**3
DEFAULT_MAX_FILES = 100_000
_COPY_CHUNK = 1024 * 1024


class CustodyError(Exception):
    """A mount source could not be taken into custody safely; the run is refused."""


def _flags_dir() -> int:
    return os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC


def open_dir_nofollow(root: str, relative: str) -> int:
    """Open ``root/relative`` with no symbolic link at any component (a link is a refusal)."""
    fd = os.open(root, _flags_dir())
    try:
        for part in [p for p in relative.split("/") if p]:
            if part in (".", ".."):
                raise CustodyError("path is not normalised")
            try:
                nxt = os.open(part, _flags_dir(), dir_fd=fd)
            except OSError as exc:
                raise CustodyError(f"{part!r} is not a plain directory ({exc.strerror})") from exc
            os.close(fd)
            fd = nxt
        return fd
    except BaseException:
        os.close(fd)
        raise


@dataclass
class _Budget:
    max_bytes: int
    max_files: int
    bytes_used: int = 0
    files_used: int = 0

    def file(self, size: int) -> None:
        self.files_used += 1
        self.bytes_used += size
        if self.files_used > self.max_files or self.bytes_used > self.max_bytes:
            raise CustodyError("mount source exceeds the custody size budget")


def _copy_in(src_fd: int, dst: str, budget: _Budget, rel: str, seen: set[str]) -> None:
    with os.scandir(src_fd) as entries:
        for entry in entries:
            st = entry.stat(follow_symlinks=False)
            path = os.path.join(dst, entry.name)
            relative = f"{rel}/{entry.name}" if rel else entry.name
            if stat.S_ISDIR(st.st_mode):
                os.mkdir(path, 0o700)
                child = os.open(entry.name, _flags_dir(), dir_fd=src_fd)
                try:
                    _copy_in(child, path, budget, relative, seen)
                finally:
                    os.close(child)
                os.chmod(path, (st.st_mode & 0o777) | 0o700)
            elif stat.S_ISREG(st.st_mode):
                fd = os.open(entry.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=src_fd)
                try:
                    fst = os.fstat(fd)
                    if not stat.S_ISREG(fst.st_mode):
                        raise CustodyError(f"{relative} changed type while being copied")
                    budget.file(fst.st_size)
                    with open(path, "xb") as out, os.fdopen(fd, "rb", closefd=False) as source:
                        shutil.copyfileobj(source, out, _COPY_CHUNK)
                finally:
                    os.close(fd)
                os.chmod(path, (st.st_mode & 0o777) | 0o600)
            elif stat.S_ISLNK(st.st_mode):
                os.symlink(os.readlink(entry.name, dir_fd=src_fd), path)  # kept inert, never followed
            else:
                raise CustodyError(f"{relative} is a special file")
            seen.add(relative)


def _restore(snap: str, dst_fd: int, budget: _Budget, rel: str, before: set[str]) -> None:
    names = set()
    with os.scandir(snap) as entries:
        for entry in entries:
            st = entry.stat(follow_symlinks=False)
            names.add(entry.name)
            if stat.S_ISDIR(st.st_mode):
                try:
                    os.mkdir(entry.name, 0o755, dir_fd=dst_fd)
                except FileExistsError:
                    pass
                try:
                    child = os.open(entry.name, _flags_dir(), dir_fd=dst_fd)
                except OSError as exc:
                    raise CustodyError(f"cannot write results into {entry.name!r}: {exc.strerror}") from exc
                try:
                    _restore(entry.path, child, budget, f"{rel}/{entry.name}" if rel else entry.name, before)
                finally:
                    os.close(child)
            elif stat.S_ISREG(st.st_mode):
                budget.file(st.st_size)
                temp = f".custody-{uuid.uuid4().hex}"
                out = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                              (st.st_mode & 0o777) | 0o644, dir_fd=dst_fd)
                try:
                    with os.fdopen(out, "wb", closefd=False) as sink, open(entry.path, "rb") as source:
                        shutil.copyfileobj(source, sink, _COPY_CHUNK)
                    os.rename(temp, entry.name, src_dir_fd=dst_fd, dst_dir_fd=dst_fd)  # replaces a link, never follows it
                except BaseException:
                    try:
                        os.unlink(temp, dir_fd=dst_fd)
                    except OSError:
                        pass
                    raise
                finally:
                    os.close(out)
            # links and special files created by the program are not restored
    for name in os.listdir(dst_fd):
        relative = f"{rel}/{name}" if rel else name
        if name not in names and relative in before:
            try:
                os.unlink(name, dir_fd=dst_fd)  # the program deleted a file that existed before
            except (IsADirectoryError, PermissionError):
                pass


@dataclass
class Mount:
    source: str
    dest: str
    mode: str  # "ro" | "rw"


@dataclass
class Custody:
    staging_root: str
    custody_root: str
    max_bytes: int = DEFAULT_MAX_BYTES
    max_files: int = DEFAULT_MAX_FILES
    _taken: list[tuple[Mount, str, set[str]]] = field(default_factory=list)

    @contextmanager
    def session(self, mounts: list[Mount]) -> Iterator[list[str]]:
        """Copy every mount in, yield the rewritten ``src:dest[:ro]`` specs, copy writable results back."""
        root = Path(self.custody_root)
        if not root.is_dir():
            raise CustodyError("custody root is not configured")
        work = root / f"s-{uuid.uuid4().hex}"
        work.mkdir(mode=0o700)
        taken: list[tuple[Mount, str, set[str]]] = []
        try:
            budget = _Budget(self.max_bytes, self.max_files)
            specs = []
            staging = os.path.normpath(self.staging_root)
            for index, mount in enumerate(mounts):
                relative = os.path.relpath(os.path.normpath(mount.source), staging)
                if relative.startswith("..") or relative == ".":
                    raise CustodyError("mount source is outside the staging root")
                copy = str(work / str(index))
                os.mkdir(copy, 0o700)
                src_fd = open_dir_nofollow(staging, relative)
                seen: set[str] = set()
                try:
                    _copy_in(src_fd, copy, budget, "", seen)
                finally:
                    os.close(src_fd)
                taken.append((mount, copy, seen))
                specs.append(f"{copy}:{mount.dest}" + (":ro" if mount.mode == "ro" else ""))
            yield specs
            # The caller has finished: the container is gone. Bring results home.
            back = _Budget(self.max_bytes, self.max_files)
            for mount, copy, seen in taken:
                if mount.mode != "rw":
                    continue
                relative = os.path.relpath(os.path.normpath(mount.source), staging)
                fd = open_dir_nofollow(staging, relative)
                try:
                    _restore(copy, fd, back, "", seen)
                finally:
                    os.close(fd)
        finally:
            shutil.rmtree(work, ignore_errors=True)


def sweep(custody_root: str) -> int:
    """Remove every custody session (call at worker start, when none can be live)."""
    root = Path(custody_root)
    removed = 0
    if root.is_dir():
        for child in root.iterdir():
            shutil.rmtree(child, ignore_errors=True)
            removed += 1
    return removed
