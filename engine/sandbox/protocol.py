"""Signed request/response protocol between the API shim and the sandbox worker.

Stdlib only and import-light: the ``docker`` shim loads this file by path in
every sandbox call.

Authentication is HMAC-SHA256 over the method/path, a timestamp, a single-use
nonce and the SHA-256 of the body.  The response is signed too (bound to the
request nonce), so a network peer cannot forge an oracle or build result.
The shared secret is held by both sides, so this authenticates the *channel*
(no other container on the network can call the worker); it does not limit
what a compromised API may ask -- the worker policy does.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import time
from collections.abc import Iterable

EXEC_PATH = "/v1/exec"
MIN_SECRET_BYTES = 32
MAX_CLOCK_SKEW_SECONDS = 30

HEADER_TIMESTAMP = "X-Sandbox-Timestamp"
HEADER_NONCE = "X-Sandbox-Nonce"
HEADER_SIGNATURE = "X-Sandbox-Signature"


class SecretError(Exception):
    """The shared secret is missing, unreadable or too short."""


def load_secret(path: str) -> bytes:
    """Read a secret file; refuse a missing, unreadable or short secret."""
    if not path:
        raise SecretError("no secret file configured")
    try:
        with open(path, "rb") as handle:
            value = handle.read().strip()
    except OSError as exc:
        raise SecretError(f"secret file {path} cannot be read: {exc}") from exc
    if len(value) < MIN_SECRET_BYTES:
        raise SecretError(f"secret in {path} is shorter than {MIN_SECRET_BYTES} bytes")
    return value


def new_nonce() -> str:
    return secrets.token_hex(16)


def _mac(secret: bytes, parts: Iterable[str]) -> str:
    return hmac.new(secret, "\n".join(parts).encode("utf-8"), hashlib.sha256).hexdigest()


def body_digest(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def sign_request(secret: bytes, method: str, path: str, timestamp: int, nonce: str, body: bytes) -> str:
    return _mac(secret, ("REQ", method, path, str(timestamp), nonce, body_digest(body)))


def verify_request(
    secrets_: Iterable[bytes], method: str, path: str, timestamp: str, nonce: str, signature: str,
    body: bytes, *, now: float | None = None,
) -> bytes | None:
    """Return the secret that signed the request, or ``None`` (reject).

    The clock-skew window and signature are both checked; replay protection
    (one use per nonce) belongs to the caller, which owns the nonce cache.
    """
    try:
        ts = int(timestamp)
    except (TypeError, ValueError):
        return None
    if abs((time.time() if now is None else now) - ts) > MAX_CLOCK_SKEW_SECONDS:
        return None
    if not nonce or len(nonce) > 64 or not signature:
        return None
    for secret in secrets_:
        if hmac.compare_digest(sign_request(secret, method, path, ts, nonce, body), signature):
            return secret
    return None


def sign_response(secret: bytes, nonce: str, body: bytes) -> str:
    return _mac(secret, ("RESP", nonce, body_digest(body)))


def verify_response(secret: bytes, nonce: str, signature: str, body: bytes) -> bool:
    return bool(signature) and hmac.compare_digest(sign_response(secret, nonce, body), signature)


def secret_files_from_env(env: dict[str, str] | None = None) -> list[str]:
    """Current secret file first, then the optional previous one (rotation)."""
    source = os.environ if env is None else env
    return [p for p in (source.get("SANDBOX_WORKER_SECRET_FILE", ""),
                        source.get("SANDBOX_WORKER_SECRET_FILE_PREVIOUS", "")) if p]
