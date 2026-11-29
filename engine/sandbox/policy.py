"""Closed policy for the sandbox worker: what a ``docker`` request may do.

The worker never executes the client's argv.  :func:`evaluate` parses the
arguments that follow ``docker``, rejects anything outside a small allowlist
and returns a *rebuilt* argv in which every security control is set by this
module: ``--pull never``, ``--network none``, ``--cap-drop ALL``,
``no-new-privileges``, the non-root user, a label that marks the container as
ours, and memory/CPU/pid/file-size/tmpfs ceilings.  A request that asks for a
weaker value (a root user, a host network, a bigger limit) is refused rather
than silently corrected, so a drift in a caller is visible.

Allowed requests: ``run`` of an allowlisted image, ``info``/``ps`` probes,
``image inspect`` / ``inspect --format`` of an allowlisted image, and
``stop``/``rm -f``/``inspect`` of a container this worker labelled.  Nothing
else (``build``, ``pull``, ``exec``, ``cp``, ``commit``, ``network``,
``volume``, ``system``...) is reachable.

Pure: the filesystem and the daemon are injected so the policy is unit
tested without either.
"""

from __future__ import annotations

import posixpath
import re
import uuid
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field

DOCKER = "docker"
SANDBOX_LABEL = "systemaops.sandbox"
CONTAINER_USER = "10001:10001"

DEFAULT_ALLOWED_IMAGE_REPOS = frozenset({
    "gnucobol-ocesql",
    "maven-offline-springboot",
    "eclipse-temurin",
    "ocesql-pg",
    "opensourcecobol/opensourcecobol4j",
})

MAX_ARG_BYTES = 512 * 1024
CONTAINER_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
_IMAGE_REF = re.compile(
    r"^(?P<repo>[a-z0-9][a-z0-9._/-]{0,200})(?::(?P<tag>[A-Za-z0-9_][A-Za-z0-9._-]{0,127}))?"
    r"(?:@sha256:[0-9a-f]{64})?$")
_IMAGE_ID = re.compile(r"^sha256:[0-9a-f]{64}$")
_SIZE = re.compile(r"^(\d+)([kKmMgG]?)$")
_ENV_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")
_FORBIDDEN_ENV = re.compile(r"^(LD_.*|DOCKER_.*|BASH_ENV|ENV|JAVA_TOOL_OPTIONS|_JAVA_OPTIONS|JDK_JAVA_OPTIONS)$")
_FORBIDDEN_DEST = ("/proc", "/sys", "/dev", "/var/run", "/run")
_TMPFS_OPTS = re.compile(r"^(rw|ro|exec|noexec|nosuid|nodev|size=\d+[kKmMgG]?|mode=[0-7]{3,4})$")
_INSPECT_FORMATS = frozenset({"{{index .RepoDigests 0}}", "{{.Id}}"})
_UNITS = {"": 1, "k": 1024, "m": 1024**2, "g": 1024**3}


@dataclass(frozen=True)
class PolicyConfig:
    """Operator-set ceilings and allowlists.  Fail closed: no image, no run."""

    staging_root: str
    allowed_image_repos: frozenset[str] = DEFAULT_ALLOWED_IMAGE_REPOS
    max_memory_bytes: int = 4 * 1024**3
    max_cpus: float = 4.0
    max_pids: int = 1024
    max_fsize_bytes: int = 128 * 1024 * 1024
    max_tmpfs_bytes: int = 1024**3
    max_mounts: int = 8
    default_memory: str = "1g"
    default_cpus: str = "2"
    default_pids: str = "256"


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str
    kind: str = ""
    argv: tuple[str, ...] = ()
    container_name: str | None = None
    #: Containers the worker must verify carry the sandbox label first.
    needs_label_check: bool = False
    #: Image reference the worker must resolve (id form) before running.
    image_to_resolve: str | None = None
    #: ``(argv index of the -v spec, source, destination, "ro"|"rw")`` for every bind mount of a run.
    mounts: tuple[tuple[int, str, str, str], ...] = ()
    summary: dict[str, object] = field(default_factory=dict)


def _deny(reason: str) -> Decision:
    return Decision(False, reason)


def parse_size(text: str) -> int | None:
    match = _SIZE.match(text)
    return int(match.group(1)) * _UNITS[match.group(2).lower()] if match else None


def _split_flags(args: Sequence[str]) -> tuple[list[tuple[str, str | None]], list[str]] | str:
    """Split ``args`` into ``(flag, value)`` pairs up to the image, plus the rest.

    Returns an error string when a flag is unknown or lacks its value.
    """
    value_flags = {
        "--name", "--network", "--memory", "--cpus", "--pids-limit", "--security-opt", "--cap-drop",
        "--ulimit", "--user", "--workdir", "-w", "-v", "--tmpfs", "-e", "--pull", "--label",
    }
    bool_flags = {"--rm", "--init", "-i"}
    pairs: list[tuple[str, str | None]] = []
    index = 0
    while index < len(args):
        arg = args[index]
        if not arg.startswith("-"):
            return pairs, list(args[index:])
        flag, eq, inline = arg.partition("=")
        if flag in bool_flags and not eq:
            pairs.append((flag, None))
            index += 1
        elif flag in value_flags:
            if eq:
                pairs.append((flag, inline))
                index += 1
            elif index + 1 < len(args):
                pairs.append((flag, args[index + 1]))
                index += 2
            else:
                return f"flag {flag} has no value"
        else:
            return f"flag {flag} is not allowed"
    return pairs, []


def image_allowed(ref: str, cfg: PolicyConfig, repos_of_id: Callable[[str], Iterable[str]]) -> str | None:
    """``None`` when ``ref`` may run, else the refusal reason."""
    if _IMAGE_ID.match(ref):
        known = {r for r in repos_of_id(ref) if r}
        if known & cfg.allowed_image_repos:
            return None
        return "image id is not an allowlisted sandbox image"
    match = _IMAGE_REF.match(ref)
    if not match or ref.startswith("-"):
        return "image reference is malformed"
    if match.group("repo") not in cfg.allowed_image_repos:
        return f"image {match.group('repo')} is not allowlisted"
    return None


def _check_mount(spec: str, cfg: PolicyConfig, realpath: Callable[[str], str],
                 exists: Callable[[str], bool]) -> str | None:
    parts = spec.split(":")
    if len(parts) not in (2, 3) or (len(parts) == 3 and parts[2] not in ("ro", "rw")):
        return "mount must be <host-path>:<container-path>[:ro|:rw]"
    source, dest = parts[0], parts[1]
    if "\x00" in spec or not source.startswith("/") or not dest.startswith("/"):
        return "mount paths must be absolute"
    if source != posixpath.normpath(source) or dest != posixpath.normpath(dest):
        return "mount paths must be normalised (no '..', '//' or trailing '/')"
    root = posixpath.normpath(cfg.staging_root)
    if not source.startswith(root + "/"):
        return "mount source is outside the sandbox staging root"
    if any(dest == p or dest.startswith(p + "/") for p in _FORBIDDEN_DEST):
        return "mount destination is reserved"
    if realpath(source) != source:
        return "mount source passes through a symbolic link"
    if not exists(source):
        return "mount source does not exist"
    return None


def _check_tmpfs(spec: str, cfg: PolicyConfig) -> str | None:
    path, _, opts = spec.partition(":")
    if not path.startswith("/") or path != posixpath.normpath(path) or any(
            path == p or path.startswith(p + "/") for p in _FORBIDDEN_DEST):
        return "tmpfs destination is invalid or reserved"
    for opt in filter(None, opts.split(",")):
        if not _TMPFS_OPTS.match(opt):
            return f"tmpfs option {opt} is not allowed"
        if opt.startswith("size=") and (parse_size(opt[5:]) or 0) > cfg.max_tmpfs_bytes:
            return "tmpfs size exceeds the ceiling"
    return None


def _limit(pairs: dict[str, list[str]], flag: str, default: str,
           ok: Callable[[str], bool], what: str) -> tuple[str, str | None]:
    values = pairs.get(flag, [])
    if len(values) > 1:
        return default, f"{flag} given more than once"
    value = values[0] if values else default
    return value, None if ok(value) else f"{what} exceeds the ceiling or is malformed"


def _floatable(text: str) -> float | None:
    try:
        return float(text)
    except ValueError:
        return None


def _rebuild_run(pairs: list[tuple[str, str | None]], rest: list[str], cfg: PolicyConfig,
                 realpath: Callable[[str], str], exists: Callable[[str], bool],
                 repos_of_id: Callable[[str], Iterable[str]]) -> Decision:
    if not rest:
        return _deny("run has no image")
    image, command = rest[0], rest[1:]
    reason = image_allowed(image, cfg, repos_of_id)
    if reason:
        return _deny(reason)
    by_flag: dict[str, list[str]] = {}
    for flag, value in pairs:
        by_flag.setdefault({"-w": "--workdir"}.get(flag, flag), []).append(value or "")
    flags = {f for f, _ in pairs}
    if by_flag.get("--network") not in (None, ["none"]):
        return _deny("only --network none is allowed")
    if by_flag.get("--pull") not in (None, ["never"]):
        return _deny("only --pull never is allowed")
    if by_flag.get("--user") not in (None, [CONTAINER_USER]):
        return _deny(f"only --user {CONTAINER_USER} is allowed")
    if by_flag.get("--cap-drop") not in (None, ["ALL"]):
        return _deny("only --cap-drop ALL is allowed")
    if by_flag.get("--security-opt") not in (None, ["no-new-privileges=true"]):
        return _deny("only --security-opt no-new-privileges=true is allowed")
    if "--label" in by_flag:
        return _deny("--label is not allowed: the worker labels its containers")
    memory, err = _limit(by_flag, "--memory", cfg.default_memory,
                         lambda v: 0 < (parse_size(v) or 0) <= cfg.max_memory_bytes, "memory")
    cpus, err2 = _limit(by_flag, "--cpus", cfg.default_cpus,
                        lambda v: 0 < (_floatable(v) or 0) <= cfg.max_cpus, "cpus")
    pids, err3 = _limit(by_flag, "--pids-limit", cfg.default_pids,
                        lambda v: v.isdigit() and 0 < int(v) <= cfg.max_pids, "pids-limit")
    fsize = str(cfg.max_fsize_bytes)
    ulimits = by_flag.get("--ulimit", [])
    if len(ulimits) > 1:
        return _deny("--ulimit given more than once")
    if ulimits:
        match = re.fullmatch(r"fsize=(\d+)(?::(\d+))?", ulimits[0])
        if not match or max(int(g) for g in match.groups() if g) > cfg.max_fsize_bytes:
            return _deny("only --ulimit fsize within the ceiling is allowed")
        fsize = match.group(1)
    for failure in (err, err2, err3):
        if failure:
            return _deny(failure)
    name_values = by_flag.get("--name", [])
    if len(name_values) > 1 or (name_values and not CONTAINER_NAME.match(name_values[0])):
        return _deny("--name is malformed")
    name = name_values[0] if name_values else f"sbx-{uuid.uuid4().hex[:16]}"
    workdirs = by_flag.get("--workdir", [])
    if len(workdirs) > 1 or (workdirs and not (workdirs[0].startswith("/") and "\x00" not in workdirs[0])):
        return _deny("--workdir must be one absolute container path")
    mounts = by_flag.get("-v", [])
    if len(mounts) > cfg.max_mounts:
        return _deny("too many mounts")
    for spec in mounts:
        reason = _check_mount(spec, cfg, realpath, exists)
        if reason:
            return _deny(reason)
    for spec in by_flag.get("--tmpfs", []):
        reason = _check_tmpfs(spec, cfg)
        if reason:
            return _deny(reason)
    for env in by_flag.get("-e", []):
        key, eq, value = env.partition("=")
        if not eq or not _ENV_NAME.match(key) or _FORBIDDEN_ENV.match(key) or len(value) > 4096 or "\x00" in value:
            return _deny("environment variable is not allowed")
    if sum(len(a) for a in command) > MAX_ARG_BYTES or any("\x00" in a for a in command):
        return _deny("command is too large or contains NUL")
    # This module *is* the hardening authority for the worker (it cannot import the engine helper: the
    # worker image ships only engine/sandbox); tests/sandbox/test_policy.py pins every control below.
    argv = [DOCKER, "run", "--pull", "never", "--rm", "--name", name,
            "--label", f"{SANDBOX_LABEL}=1", "--network", "none",
            "--security-opt", "no-new-privileges=true", "--cap-drop", "ALL", "--user", CONTAINER_USER,
            "--ulimit", f"fsize={fsize}", "--memory", memory, "--cpus", cpus, "--pids-limit", pids]
    if "--init" in flags:
        argv.append("--init")
    if "-i" in flags:
        argv.append("-i")
    if workdirs:
        argv += ["--workdir", workdirs[0]]
    mount_records = []
    for spec in mounts:
        argv += ["-v", spec]
        src, dest, *mode = spec.split(":")
        mount_records.append((len(argv) - 1, src, dest, mode[0] if mode else "rw"))
    for spec in by_flag.get("--tmpfs", []):
        argv += ["--tmpfs", spec]
    for env in by_flag.get("-e", []):
        argv += ["-e", env]
    argv += [image, *command]
    return Decision(True, "ok", "run", tuple(argv), name,
                    image_to_resolve=image if _IMAGE_ID.match(image) else None,
                    mounts=tuple(mount_records),
                    summary={"image": image, "mounts": len(mounts), "memory": memory,
                             "cpus": cpus, "pids": pids})


def evaluate(
    args: Sequence[str],
    cfg: PolicyConfig,
    *,
    repos_of_id: Callable[[str], Iterable[str]] = lambda _ref: (),
    realpath: Callable[[str], str] = posixpath.realpath,
    exists: Callable[[str], bool] = lambda _p: True,
) -> Decision:
    """Decide a request's fate; ``args`` are the arguments after ``docker``."""
    if not args or not all(isinstance(a, str) for a in args):
        return _deny("empty or non-text request")
    if sum(len(a) for a in args) > MAX_ARG_BYTES + 4096:
        return _deny("request arguments are too large")
    verb, tail = args[0], list(args[1:])
    if verb == "run":
        parsed = _split_flags(tail)
        if isinstance(parsed, str):
            return _deny(parsed)
        return _rebuild_run(parsed[0], parsed[1], cfg, realpath, exists, repos_of_id)
    if verb in ("info", "ps") and not tail:
        return Decision(True, "ok", "probe", ("docker", verb))
    if verb == "image" and tail[:1] == ["inspect"]:
        return _image_inspect(tail[1:], cfg, repos_of_id)
    if verb == "inspect":
        if "--format" in tail:
            return _image_inspect(tail, cfg, repos_of_id)
        return _container_verb("inspect", tail, ["--type", "container"])
    if verb == "stop":
        if len(tail) == 3 and tail[0] == "--time" and tail[1].isdigit() and int(tail[1]) <= 30:
            return _container_verb("stop", tail[2:], ["--time", tail[1]])
        return _deny("stop accepts only --time <seconds> <name>")
    if verb == "rm":
        if len(tail) == 2 and tail[0] == "-f":
            return _container_verb("rm", tail[1:], ["-f"])
        return _deny("rm accepts only -f <name>")
    return _deny(f"docker {verb} is not allowed")


def _image_inspect(tail: list[str], cfg: PolicyConfig, repos_of_id: Callable[[str], Iterable[str]]) -> Decision:
    """``[--format F] <ref>`` or ``<ref> --format F`` or ``<ref>`` of an allowlisted image."""
    if len(tail) == 3 and tail[0] == "--format":
        fmt, ref = tail[1], tail[2]
    elif len(tail) == 3 and tail[1] == "--format":
        ref, fmt = tail[0], tail[2]
    elif len(tail) == 1:
        ref, fmt = tail[0], ""
    else:
        return _deny("inspect takes one image and an optional --format")
    if fmt and fmt not in _INSPECT_FORMATS:
        return _deny("inspect format is not allowed")
    reason = image_allowed(ref, cfg, repos_of_id)
    if reason:
        return _deny(reason)
    return Decision(True, "ok", "image-inspect",
                    ("docker", "image", "inspect", *(["--format", fmt] if fmt else []), ref),
                    image_to_resolve=ref if _IMAGE_ID.match(ref) else None)


def _container_verb(verb: str, names: list[str], flags: list[str]) -> Decision:
    if len(names) != 1 or not CONTAINER_NAME.match(names[0]):
        return _deny(f"{verb} takes exactly one container name")
    return Decision(True, "ok", f"container-{verb}", ("docker", verb, *flags, names[0]),
                    container_name=names[0], needs_label_check=True)
