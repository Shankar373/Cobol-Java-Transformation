"""Sandbox worker: authenticated, policy-bound access to the Docker daemon.

Run as ``python -m engine.sandbox.worker`` in its own container, the only one
that mounts the daemon socket.  It listens on an internal network, accepts
signed ``POST /v1/exec`` requests, evaluates each against
:mod:`engine.sandbox.policy` and executes only the argv the policy rebuilt.

Fail closed: no secret, no staging root or no allowlist means it does not
start; a bad signature, a stale timestamp, a replayed nonce, an oversized
body, a policy refusal or a saturated queue means the daemon is never
reached.  Every decision is logged as one JSON line.
"""

from __future__ import annotations

import base64
import json
import logging
import os
import shlex
import subprocess
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Sequence

from engine.sandbox import custody, policy, protocol

LOG = logging.getLogger("systemaops.sandbox.worker")

MAX_BODY_BYTES = 64 * 1024 * 1024
MAX_STDIN_BYTES = 32 * 1024 * 1024
MAX_OUTPUT_BYTES = 64 * 1024 * 1024
NONCE_CACHE_SIZE = 100_000
DENIED_RETURNCODE = 125
TIMEOUT_RETURNCODE = 124
PROBE_SECONDS = 20
PROBE_CACHE_SECONDS = 5.0
HOUSEKEEPING_SECONDS = 30


@dataclass(frozen=True)
class WorkerConfig:
    secrets: tuple[bytes, ...]
    policy: policy.PolicyConfig
    docker_cmd: tuple[str, ...] = ("docker",)
    max_concurrent: int = 8
    queue_wait_seconds: float = 60.0
    max_run_seconds: int = 900
    #: Worker-only directory for custody copies (G-33). Empty: mounts are refused, never passed through.
    custody_root: str = ""


class NonceCache:
    """Single-use nonces inside the clock-skew window (bounded, thread-safe)."""

    def __init__(self, size: int = NONCE_CACHE_SIZE) -> None:
        self._seen: OrderedDict[str, float] = OrderedDict()
        self._size = size
        self._lock = threading.Lock()

    def first_use(self, nonce: str, now: float | None = None) -> bool:
        now = time.time() if now is None else now
        horizon = now - 2 * protocol.MAX_CLOCK_SKEW_SECONDS
        with self._lock:
            while self._seen and (len(self._seen) >= self._size or next(iter(self._seen.values())) < horizon):
                self._seen.popitem(last=False)
            if nonce in self._seen:
                return False
            self._seen[nonce] = now
            return True


def _docker(cfg: WorkerConfig, argv: Sequence[str], *, timeout: float, stdin: bytes = b"") -> subprocess.CompletedProcess[bytes]:
    return subprocess.run([*cfg.docker_cmd, *argv[1:]], input=stdin, capture_output=True, timeout=timeout, check=False)


def _image_repos(cfg: WorkerConfig, ref: str) -> list[str]:
    """Repository names an image id is known by (empty on any daemon failure: fail closed)."""
    try:
        done = _docker(cfg, ("docker", "image", "inspect", "--format",
                             "{{json .RepoTags}} {{json .RepoDigests}}", ref), timeout=PROBE_SECONDS)
    except (OSError, subprocess.SubprocessError):
        return []
    if done.returncode != 0:
        return []
    names: list[str] = []
    for chunk in done.stdout.decode("utf-8", "replace").split(" "):
        try:
            values = json.loads(chunk) or []
        except ValueError:
            continue
        for value in values:
            repo = value.split("@")[0]
            if "@" not in value and ":" in repo.rsplit("/", 1)[-1]:
                repo = repo.rsplit(":", 1)[0]
            names.append(repo)
    return names


def _has_sandbox_label(cfg: WorkerConfig, name: str) -> bool | None:
    """True/False when the container exists, ``None`` when it does not."""
    try:
        done = _docker(cfg, ("docker", "inspect", "--type", "container", "--format",
                             f'{{{{index .Config.Labels "{policy.SANDBOX_LABEL}"}}}}', name), timeout=PROBE_SECONDS)
    except (OSError, subprocess.SubprocessError):
        return False
    if done.returncode != 0:
        return None
    return done.stdout.decode("utf-8", "replace").strip() == "1"


def _remove(cfg: WorkerConfig, name: str) -> None:
    try:
        _docker(cfg, ("docker", "rm", "-f", name), timeout=PROBE_SECONDS)
    except (OSError, subprocess.SubprocessError):
        LOG.warning(json.dumps({"event": "cleanup_failed", "container": name}))


def _run_bounded(cfg: WorkerConfig, argv: Sequence[str], stdin: bytes, timeout: int, name: str | None):
    """Run with a wall-clock limit and a cap on captured output.

    Returns ``(returncode, stdout, stderr, note)``; ``note`` is ``""`` on a
    normal end, else ``timeout`` or ``output_limit`` (the container is then
    force-removed so nothing is left running).
    """
    proc = subprocess.Popen([*cfg.docker_cmd, *argv[1:]], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    buffers: dict[str, bytearray] = {"out": bytearray(), "err": bytearray()}
    overflow = threading.Event()
    lock = threading.Lock()

    def pump(stream, key: str) -> None:
        while chunk := stream.read(65536):
            with lock:
                buffers[key] += chunk
                if len(buffers["out"]) + len(buffers["err"]) > MAX_OUTPUT_BYTES:
                    overflow.set()
                    return

    readers = [threading.Thread(target=pump, args=(proc.stdout, "out"), daemon=True),
               threading.Thread(target=pump, args=(proc.stderr, "err"), daemon=True)]
    for reader in readers:
        reader.start()

    def feed() -> None:
        assert proc.stdin is not None  # stdin=PIPE above
        try:
            proc.stdin.write(stdin)
            proc.stdin.close()
        except OSError:
            pass

    threading.Thread(target=feed, daemon=True).start()
    deadline = time.monotonic() + timeout
    note = ""
    while proc.poll() is None:
        if overflow.is_set():
            note = "output_limit"
        elif time.monotonic() > deadline:
            note = "timeout"
        if note:
            if name:
                _remove(cfg, name)
            proc.kill()
            break
        time.sleep(0.05)
    proc.wait()
    for reader in readers:
        reader.join(timeout=5)
    code = TIMEOUT_RETURNCODE if note == "timeout" else DENIED_RETURNCODE if note else proc.returncode
    return code, bytes(buffers["out"]), bytes(buffers["err"]), note


class Executor:
    """Evaluates and runs one request; holds the concurrency gate."""

    def __init__(self, cfg: WorkerConfig) -> None:
        self.cfg = cfg
        self._gate = threading.BoundedSemaphore(cfg.max_concurrent)
        self._probe_cache: dict[tuple[str, ...], tuple[float, dict[str, object]]] = {}

    def execute(self, argv: list[str], stdin: bytes, timeout: float) -> dict[str, object]:
        cfg = self.cfg
        if len(stdin) > MAX_STDIN_BYTES:
            return _refusal("stdin exceeds the limit")
        decision = policy.evaluate(
            argv, cfg.policy,
            repos_of_id=lambda ref: _image_repos(cfg, ref),
            realpath=os.path.realpath, exists=os.path.exists)
        if not decision.allowed:
            self._audit("denied", argv, decision)
            return _refusal(decision.reason)
        if decision.needs_label_check and decision.container_name:
            labelled = _has_sandbox_label(cfg, decision.container_name)
            if labelled is False:
                self._audit("denied", argv, policy.Decision(False, "container is not a sandbox container"))
                return _refusal("container is not a sandbox container")
        if decision.kind == "probe":
            hit = self._probe_cache.get(decision.argv)
            if hit and time.monotonic() - hit[0] < PROBE_CACHE_SECONDS:
                return hit[1]
        if not self._gate.acquire(timeout=cfg.queue_wait_seconds):
            self._audit("busy", argv, decision)
            return _refusal("sandbox worker is busy")
        try:
            result = self._run(decision, stdin, timeout)
        finally:
            self._gate.release()
        if decision.kind == "probe" and result["returncode"] == 0:
            self._probe_cache[decision.argv] = (time.monotonic(), result)  # only a healthy answer is reused
        return result

    def _run(self, decision: policy.Decision, stdin: bytes, timeout: float) -> dict[str, object]:
        limit = int(min(max(timeout, 1), self.cfg.max_run_seconds))
        started = time.monotonic()
        name = decision.container_name if decision.kind == "run" else None
        try:
            if decision.mounts:
                code, out, err, note = self._run_in_custody(decision, stdin, limit, name)
            else:
                code, out, err, note = _run_bounded(self.cfg, decision.argv, stdin, limit, name)
        except custody.CustodyError as exc:
            self._audit("denied", decision.argv, policy.Decision(False, f"custody: {exc}", decision.kind))
            return _refusal(f"mount source could not be taken into custody: {exc}")
        except OSError as exc:
            return _refusal(f"docker could not be started: {exc.__class__.__name__}")
        if decision.kind == "probe":
            out = b""  # callers use only the status; do not disclose host details
        self._audit("allowed", decision.argv, decision,
                    exit=code, note=note, seconds=round(time.monotonic() - started, 2))
        if note:
            err += f"docker: sandbox run ended: {note}".encode()
        return _result(code, out, err)

    def _run_in_custody(self, decision: policy.Decision, stdin: bytes, limit: int, name: str | None):
        """Run on worker-owned copies of the mount sources and bring writable results home (G-33)."""
        cfg = self.cfg
        if not cfg.custody_root:
            raise custody.CustodyError("no custody root is configured")
        taken = custody.Custody(cfg.policy.staging_root, cfg.custody_root)
        mounts = [custody.Mount(src, dest, mode) for _i, src, dest, mode in decision.mounts]
        with taken.session(mounts) as specs:
            argv = list(decision.argv)
            for (index, *_rest), spec in zip(decision.mounts, specs):
                argv[index] = spec
            return _run_bounded(cfg, argv, stdin, limit, name)

    @staticmethod
    def _audit(event: str, argv: Sequence[str], decision: policy.Decision, **extra: object) -> None:
        LOG.info(json.dumps({"event": event, "kind": decision.kind, "reason": decision.reason,
                             "container": decision.container_name,
                             "request": " ".join(argv)[:200], **decision.summary, **extra}))

    def housekeeping(self) -> int:
        """Remove sandbox containers older than the run ceiling (leaked by a crash)."""
        cfg = self.cfg
        try:
            listing = _docker(cfg, ("docker", "ps", "-a", "--filter", f"label={policy.SANDBOX_LABEL}=1",
                                    "--format", "{{.Names}} {{.RunningFor}}"), timeout=PROBE_SECONDS)
        except (OSError, subprocess.SubprocessError):
            return 0
        removed = 0
        for line in listing.stdout.decode("utf-8", "replace").splitlines():
            name, _, age = line.partition(" ")
            if name and ("hour" in age or "day" in age) and policy.CONTAINER_NAME.match(name):
                _remove(cfg, name)
                removed += 1
        return removed


def _result(code: int | None, out: bytes, err: bytes, *, denied: bool = False, reason: str = "") -> dict[str, object]:
    return {"returncode": DENIED_RETURNCODE if code is None else code,
            "stdout_b64": base64.b64encode(out).decode("ascii"),
            "stderr_b64": base64.b64encode(err).decode("ascii"),
            "denied": denied, "reason": reason}


def _refusal(reason: str) -> dict[str, object]:
    return _result(DENIED_RETURNCODE, b"", f"docker: sandbox policy refused: {reason}".encode(),
                   denied=True, reason=reason)


def make_handler(executor: Executor, nonces: NonceCache) -> type[BaseHTTPRequestHandler]:
    cfg = executor.cfg

    class Handler(BaseHTTPRequestHandler):
        server_version = "systemaops-sandbox"
        sys_version = ""

        def log_message(self, fmt: str, *args: object) -> None:  # route through logging, not stderr
            LOG.debug(fmt, *args)

        def _send(self, status: int, payload: bytes, headers: dict[str, str] | None = None) -> None:
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            for key, value in (headers or {}).items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self) -> None:  # noqa: N802
            if self.path != "/healthz":
                return self._send(404, b'{"error":"not found"}')
            try:
                ok = _docker(cfg, ("docker", "info"), timeout=PROBE_SECONDS).returncode == 0
            except (OSError, subprocess.SubprocessError):
                ok = False
            self._send(200 if ok else 503, b'{"status":"ok"}' if ok else b'{"status":"docker unavailable"}')

        def do_POST(self) -> None:  # noqa: N802
            if self.path != protocol.EXEC_PATH:
                return self._send(404, b'{"error":"not found"}')
            try:
                length = int(self.headers.get("Content-Length", ""))
            except ValueError:
                return self._send(411, b'{"error":"length required"}')
            if length < 0 or length > MAX_BODY_BYTES:
                return self._send(413, b'{"error":"body too large"}')
            body = self.rfile.read(length)
            nonce = self.headers.get(protocol.HEADER_NONCE, "")
            secret = protocol.verify_request(
                cfg.secrets, "POST", protocol.EXEC_PATH, self.headers.get(protocol.HEADER_TIMESTAMP, ""),
                nonce, self.headers.get(protocol.HEADER_SIGNATURE, ""), body)
            if secret is None or not nonces.first_use(nonce):
                LOG.warning(json.dumps({"event": "auth_failed", "peer": self.client_address[0]}))
                return self._send(401, b'{"error":"unauthorized"}')
            try:
                request = json.loads(body)
                argv = request["argv"]
                stdin = base64.b64decode(request.get("stdin_b64", ""), validate=True)
                timeout = float(request.get("timeout", cfg.max_run_seconds))
            except (ValueError, KeyError, TypeError):
                return self._send(400, b'{"error":"malformed request"}')
            if not isinstance(argv, list):
                return self._send(400, b'{"error":"malformed request"}')
            payload = json.dumps(executor.execute(argv, stdin, timeout)).encode("utf-8")
            self._send(200, payload, {protocol.HEADER_SIGNATURE: protocol.sign_response(secret, nonce, payload)})

    return Handler


def load_config(env: dict[str, str] | None = None) -> WorkerConfig:
    """Build the configuration from the environment; raise when it is unsafe."""
    source = dict(os.environ if env is None else env)
    files = protocol.secret_files_from_env(source)
    if not files:
        raise protocol.SecretError("SANDBOX_WORKER_SECRET_FILE is required")
    secrets_ = tuple(protocol.load_secret(path) for path in files)
    root = source.get("SANDBOX_STAGING_ROOT", "").strip()
    if not root.startswith("/") or root == "/":
        raise ValueError("SANDBOX_STAGING_ROOT must be an absolute directory other than /")
    repos_raw = source.get("SANDBOX_ALLOWED_IMAGE_REPOS", "").strip()
    repos = frozenset(r.strip() for r in repos_raw.split(",") if r.strip()) or policy.DEFAULT_ALLOWED_IMAGE_REPOS
    return WorkerConfig(
        secrets=secrets_,
        policy=policy.PolicyConfig(staging_root=root, allowed_image_repos=repos),
        docker_cmd=tuple(shlex.split(source.get("SANDBOX_DOCKER_BIN", "docker"))) or ("docker",),
        max_concurrent=int(source.get("SANDBOX_MAX_CONCURRENT", "8")),
        queue_wait_seconds=float(source.get("SANDBOX_QUEUE_WAIT_SECONDS", "60")),
        max_run_seconds=int(source.get("SANDBOX_MAX_RUN_SECONDS", "900")),
        custody_root=source.get("SANDBOX_CUSTODY_ROOT", "").strip(),
    )


def build_server(executor: Executor, host: str, port: int) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer((host, port), make_handler(executor, NonceCache()))
    server.daemon_threads = True
    return server


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    cfg = load_config()
    if cfg.custody_root:
        custody.sweep(cfg.custody_root)  # nothing can be live at start
    executor = Executor(cfg)
    server = build_server(executor, os.environ.get("SANDBOX_WORKER_BIND", "0.0.0.0"),
                          int(os.environ.get("SANDBOX_WORKER_PORT", "8765")))

    def sweep() -> None:
        while True:
            time.sleep(HOUSEKEEPING_SECONDS)
            executor.housekeeping()

    threading.Thread(target=sweep, daemon=True).start()
    LOG.info(json.dumps({"event": "started", "staging_root": cfg.policy.staging_root,
                         "images": sorted(cfg.policy.allowed_image_repos)}))
    server.serve_forever()


if __name__ == "__main__":
    main()
