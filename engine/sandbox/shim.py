"""``docker`` stand-in for the API container: forwards to the sandbox worker.

Installed as ``/usr/local/bin/docker`` in the production API image, in place
of the real Docker CLI, so every adapter's ``subprocess.run(["docker", ...])``
reaches the worker instead of a daemon socket.  The container no longer has
the CLI or the socket at all.

Standalone (stdlib only; ``protocol.py`` is loaded by path beside this file)
and fail closed: any configuration, transport, authentication or response
problem prints a ``docker:``-prefixed error and exits 125, the status the
engine already classifies as a Docker infrastructure failure -- never as a
program result.
"""

from __future__ import annotations

import base64
import http.client
import importlib.util
import json
import os
import sys
import time
import urllib.parse

INFRA_EXIT = 125
HTTP_SLACK_SECONDS = 60
DEFAULT_RUN_SECONDS = 900


def _load_protocol():
    path = os.path.join(os.path.dirname(os.path.realpath(__file__)), "protocol.py")
    spec = importlib.util.spec_from_file_location("sandbox_protocol", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _fail(message: str) -> int:
    sys.stderr.write(f"docker: {message}\n")
    return INFRA_EXIT


def main(args: list[str]) -> int:
    protocol = _load_protocol()
    url = os.environ.get("SANDBOX_WORKER_URL", "")
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return _fail("the sandbox worker is not configured (SANDBOX_WORKER_URL)")
    try:
        secret = protocol.load_secret(os.environ.get("SANDBOX_WORKER_SECRET_FILE", ""))
    except protocol.SecretError as exc:
        return _fail(str(exc))
    stdin = b""
    if "-i" in args and not sys.stdin.isatty():
        stdin = sys.stdin.buffer.read()
    timeout = float(os.environ.get("SANDBOX_RUN_SECONDS", DEFAULT_RUN_SECONDS))
    body = json.dumps({"argv": args, "stdin_b64": base64.b64encode(stdin).decode("ascii"),
                       "timeout": timeout}).encode("utf-8")
    nonce = protocol.new_nonce()
    stamp = int(time.time())
    headers = {
        "Content-Type": "application/json",
        protocol.HEADER_TIMESTAMP: str(stamp),
        protocol.HEADER_NONCE: nonce,
        protocol.HEADER_SIGNATURE: protocol.sign_request(secret, "POST", protocol.EXEC_PATH, stamp, nonce, body),
    }
    factory = http.client.HTTPSConnection if parsed.scheme == "https" else http.client.HTTPConnection
    try:
        conn = factory(parsed.hostname, parsed.port, timeout=timeout + HTTP_SLACK_SECONDS)
        conn.request("POST", protocol.EXEC_PATH, body=body, headers=headers)
        response = conn.getresponse()
        payload = response.read()
        signature = response.getheader(protocol.HEADER_SIGNATURE, "")
        status = response.status
        conn.close()
    except (OSError, http.client.HTTPException) as exc:
        return _fail(f"the sandbox worker is unreachable: {exc.__class__.__name__}")
    if status != 200:
        return _fail(f"the sandbox worker answered HTTP {status}")
    if not protocol.verify_response(secret, nonce, signature, payload):
        return _fail("the sandbox worker response failed authentication")
    try:
        result = json.loads(payload)
        code = int(result["returncode"])
        out = base64.b64decode(result["stdout_b64"], validate=True)
        err = base64.b64decode(result["stderr_b64"], validate=True)
    except (ValueError, KeyError, TypeError):
        return _fail("the sandbox worker response is malformed")
    sys.stdout.buffer.write(out)
    sys.stdout.buffer.flush()
    sys.stderr.buffer.write(err)
    sys.stderr.buffer.flush()
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
