"""Worker + shim over real HTTP with a fake ``docker``: auth, policy, limits, fail-closed."""

from __future__ import annotations

import base64
import http.client
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from engine.sandbox import policy, protocol, worker

HERE = Path(__file__).parent
SHIM = HERE.parent.parent / "engine" / "sandbox" / "shim.py"
SECRET = b"s" * 40
OTHER = b"o" * 40
IMAGE = "gnucobol-ocesql:latest"


@pytest.fixture
def fake(tmp_path, monkeypatch):
    log = tmp_path / "docker.log"
    log.write_text("")
    monkeypatch.setenv("FAKE_DOCKER_LOG", str(log))
    return log


@pytest.fixture
def secret_file(tmp_path):
    path = tmp_path / "secret"
    path.write_bytes(SECRET)
    return path


def start(tmp_path, secrets=(SECRET,), **overrides):
    cfg = worker.WorkerConfig(
        secrets=tuple(secrets),
        policy=policy.PolicyConfig(staging_root=str(tmp_path / "staging").replace("\\", "/")),
        docker_cmd=(sys.executable, str(HERE / "fake_docker.py")),
        queue_wait_seconds=overrides.pop("queue_wait_seconds", 5.0),
        max_concurrent=overrides.pop("max_concurrent", 4),
        max_run_seconds=overrides.pop("max_run_seconds", 30),
        custody_root=str(tmp_path / "custody"),
    )
    (tmp_path / "custody").mkdir(exist_ok=True)
    executor = worker.Executor(cfg)
    server = worker.ThreadingHTTPServer(("127.0.0.1", 0), worker.make_handler(executor, worker.NonceCache()))
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, executor


def post(server, body: bytes, *, secret=SECRET, stamp=None, nonce=None, sign=True, headers=None):
    stamp = int(time.time()) if stamp is None else stamp
    nonce = nonce or protocol.new_nonce()
    hdrs = {"Content-Type": "application/json", **(headers or {})}
    if sign:
        hdrs.update({
            protocol.HEADER_TIMESTAMP: str(stamp), protocol.HEADER_NONCE: nonce,
            protocol.HEADER_SIGNATURE: protocol.sign_request(secret, "POST", protocol.EXEC_PATH, stamp, nonce, body)})
    conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=20)
    conn.request("POST", protocol.EXEC_PATH, body=body, headers=hdrs)
    resp = conn.getresponse()
    data = resp.read()
    return resp.status, data, resp.getheader(protocol.HEADER_SIGNATURE, ""), nonce


def call(server, argv, stdin=b"", timeout=20, **kw):
    body = json.dumps({"argv": argv, "stdin_b64": base64.b64encode(stdin).decode(), "timeout": timeout}).encode()
    status, data, sig, nonce = post(server, body, **kw)
    return status, (json.loads(data) if status == 200 else {}), sig, nonce, data


def docker_calls(log: Path):
    return [json.loads(line) for line in log.read_text().splitlines() if line]


def test_allowed_run_executes_the_rebuilt_argv_and_returns_a_signed_result(tmp_path, fake):
    server, _ = start(tmp_path)
    status, result, sig, nonce, raw = call(
        server, ["run", "--rm", "-i", "--network", "none", IMAGE, "echo-stdin"], stdin=b"hello")
    assert status == 200 and result["returncode"] == 0
    assert base64.b64decode(result["stdout_b64"]) == b"hello"
    assert protocol.verify_response(SECRET, nonce, sig, raw)
    argv = [c for c in docker_calls(fake) if c[:1] == ["run"]][0]
    assert argv[:3] == ["run", "--pull", "never"] and "--cap-drop" in argv and "ALL" in argv


def test_program_exit_status_and_stderr_pass_through(tmp_path, fake):
    server, _ = start(tmp_path)
    _, result, *_ = call(server, ["run", "--network", "none", IMAGE, "exit7"])
    assert result["returncode"] == 7 and base64.b64decode(result["stderr_b64"]) == b"boom\n"


def test_policy_refusal_never_reaches_docker(tmp_path, fake):
    server, _ = start(tmp_path)
    for argv in (["run", "--privileged", IMAGE], ["run", "--network", "host", IMAGE], ["build", "."],
                 ["run", "-v", "/:/h", IMAGE], ["run", "alpine"]):
        status, result, *_ = call(server, argv)
        assert status == 200 and result["denied"] and result["returncode"] == 125
        assert base64.b64decode(result["stderr_b64"]).startswith(b"docker:")
    assert docker_calls(fake) == []


def test_bad_authentication_never_reaches_docker(tmp_path, fake):
    server, _ = start(tmp_path)
    good = json.dumps({"argv": ["info"]}).encode()
    assert post(server, good, sign=False)[0] == 401
    assert post(server, good, secret=OTHER)[0] == 401
    assert post(server, good, stamp=int(time.time()) - 3600)[0] == 401
    assert post(server, good, headers={protocol.HEADER_SIGNATURE: "00"}, sign=False)[0] == 401
    # A signature made over another body does not authorise this one.
    stamp, nonce = int(time.time()), protocol.new_nonce()
    sig = protocol.sign_request(SECRET, "POST", protocol.EXEC_PATH, stamp, nonce, b"{}")
    status, *_ = post(server, good, sign=False, headers={
        protocol.HEADER_TIMESTAMP: str(stamp), protocol.HEADER_NONCE: nonce, protocol.HEADER_SIGNATURE: sig})
    assert status == 401
    assert docker_calls(fake) == []


def test_replayed_request_is_rejected(tmp_path, fake):
    server, _ = start(tmp_path)
    body = json.dumps({"argv": ["info"]}).encode()
    nonce, stamp = protocol.new_nonce(), int(time.time())
    assert post(server, body, nonce=nonce, stamp=stamp)[0] == 200
    assert post(server, body, nonce=nonce, stamp=stamp)[0] == 401


def test_previous_secret_is_accepted_during_rotation_and_signs_the_reply(tmp_path, fake):
    server, _ = start(tmp_path, secrets=(SECRET, OTHER))
    status, _, sig, nonce, raw = call(server, ["info"], secret=OTHER)
    assert status == 200 and protocol.verify_response(OTHER, nonce, sig, raw)


def test_malformed_and_oversized_bodies_are_rejected(tmp_path, fake):
    server, _ = start(tmp_path)
    assert post(server, b"not json")[0] == 400
    assert post(server, json.dumps({"argv": "info"}).encode())[0] == 400
    assert post(server, json.dumps({"argv": ["info"], "stdin_b64": "!!"}).encode())[0] == 400
    conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=10)
    conn.putrequest("POST", protocol.EXEC_PATH)
    conn.putheader("Content-Length", str(worker.MAX_BODY_BYTES + 1))
    conn.endheaders()
    assert conn.getresponse().status == 413
    assert docker_calls(fake) == []


def test_probe_does_not_disclose_daemon_output(tmp_path, fake):
    server, _ = start(tmp_path)
    _, result, *_ = call(server, ["ps"])
    assert result["returncode"] == 0 and base64.b64decode(result["stdout_b64"]) == b""


def test_stop_and_rm_only_touch_labelled_containers(tmp_path, fake, monkeypatch):
    monkeypatch.setenv("FAKE_DOCKER_LABELLED", "ours")
    monkeypatch.setenv("FAKE_DOCKER_FOREIGN", "theirs")
    server, _ = start(tmp_path)
    _, ok, *_ = call(server, ["rm", "-f", "ours"])
    assert not ok["denied"]
    _, foreign, *_ = call(server, ["rm", "-f", "theirs"])
    assert foreign["denied"] and foreign["reason"] == "container is not a sandbox container"
    _, stop, *_ = call(server, ["stop", "--time", "5", "theirs"])
    assert stop["denied"]
    seen = docker_calls(fake)
    assert ["rm", "-f", "theirs"] not in seen and ["stop", "--time", "5", "theirs"] not in seen
    _, gone, *_ = call(server, ["inspect", "vanished"])  # absent container: docker's own answer, not a refusal
    assert not gone["denied"] and gone["returncode"] == 1


def test_run_past_its_budget_is_killed_and_the_container_removed(tmp_path, fake):
    server, _ = start(tmp_path, max_run_seconds=1)
    started = time.monotonic()
    _, result, *_ = call(server, ["run", "--name", "slow-1", "--network", "none", IMAGE, "sleep"], timeout=1)
    assert time.monotonic() - started < 10
    assert result["returncode"] == worker.TIMEOUT_RETURNCODE
    assert b"timeout" in base64.b64decode(result["stderr_b64"])
    assert ["rm", "-f", "slow-1"] in docker_calls(fake)


def test_output_beyond_the_cap_ends_the_run(tmp_path, fake, monkeypatch):
    monkeypatch.setattr(worker, "MAX_OUTPUT_BYTES", 50_000)
    server, _ = start(tmp_path)
    _, result, *_ = call(server, ["run", "--name", "loud-1", "--network", "none", IMAGE, "flood"])
    assert result["returncode"] == worker.DENIED_RETURNCODE
    assert b"output_limit" in base64.b64decode(result["stderr_b64"])
    assert ["rm", "-f", "loud-1"] in docker_calls(fake)


def test_saturated_worker_refuses_instead_of_queueing_forever(tmp_path, fake):
    server, _ = start(tmp_path, max_concurrent=1, queue_wait_seconds=0.2)
    sleeper = threading.Thread(
        target=call, args=(server, ["run", "--name", "a", "--network", "none", IMAGE, "sleep"]),
        kwargs={"timeout": 3}, daemon=True)
    sleeper.start()
    time.sleep(0.8)
    _, result, *_ = call(server, ["run", "--network", "none", IMAGE])
    assert result["denied"] and "busy" in result["reason"]
    sleeper.join(timeout=15)


def test_health_endpoint_reports_docker_reachability(tmp_path, fake):
    server, _ = start(tmp_path)
    conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=10)
    conn.request("GET", "/healthz")
    assert conn.getresponse().status == 200


# --- the shim, as the API container runs it --------------------------------------------------------

def shim(server, *args, stdin=b"", secret_file=None, url="auto"):
    env = {k: v for k, v in os.environ.items() if not k.startswith("SANDBOX_")}
    if url == "auto":
        url = f"http://127.0.0.1:{server.server_address[1]}"
    if url:
        env["SANDBOX_WORKER_URL"] = url
    if secret_file:
        env["SANDBOX_WORKER_SECRET_FILE"] = str(secret_file)
    return subprocess.run([sys.executable, "-I", str(SHIM), *args], input=stdin, capture_output=True,
                          env=env, timeout=60)


def test_shim_runs_a_sandbox_request_like_docker(tmp_path, fake, secret_file):
    server, _ = start(tmp_path)
    done = shim(server, "run", "--rm", "-i", "--network", "none", IMAGE, "echo-stdin",
                stdin=b"payload", secret_file=secret_file)
    assert done.returncode == 0 and done.stdout == b"payload"
    done = shim(server, "run", "--network", "none", IMAGE, "exit7", secret_file=secret_file)
    assert done.returncode == 7 and done.stderr == b"boom\n"


def test_shim_reports_a_policy_refusal_as_a_docker_infrastructure_error(tmp_path, fake, secret_file):
    from engine.docker_cli import is_docker_infrastructure_exit

    server, _ = start(tmp_path)
    done = shim(server, "run", "--privileged", IMAGE, secret_file=secret_file)
    assert done.returncode == 125 and is_docker_infrastructure_exit(done.returncode, done.stderr)
    assert docker_calls(fake) == []


@pytest.mark.parametrize("case", ["no_url", "no_secret", "short_secret", "unreachable", "wrong_secret", "bad_scheme"])
def test_shim_fails_closed(tmp_path, fake, secret_file, case):
    server, _ = start(tmp_path)
    kwargs = {"secret_file": secret_file}
    if case == "no_url":
        kwargs["url"] = ""
    if case == "no_secret":
        kwargs["secret_file"] = None
    if case == "short_secret":
        short = tmp_path / "short"
        short.write_bytes(b"tiny")
        kwargs["secret_file"] = short
    if case == "unreachable":
        kwargs["url"] = "http://127.0.0.1:9"
    if case == "wrong_secret":
        wrong = tmp_path / "wrong"
        wrong.write_bytes(OTHER)
        kwargs["secret_file"] = wrong
    if case == "bad_scheme":
        kwargs["url"] = "file:///etc/passwd"
    done = shim(server, "info", **kwargs)
    assert done.returncode == 125 and done.stderr.startswith(b"docker:")
    assert docker_calls(fake) == []


def test_config_refuses_an_unsafe_environment(tmp_path):
    path = tmp_path / "secret"
    path.write_bytes(SECRET)
    good = {"SANDBOX_WORKER_SECRET_FILE": str(path), "SANDBOX_STAGING_ROOT": "/opt/staging"}
    assert worker.load_config(good).policy.allowed_image_repos == policy.DEFAULT_ALLOWED_IMAGE_REPOS
    for bad in ({"SANDBOX_WORKER_SECRET_FILE": ""}, {"SANDBOX_STAGING_ROOT": ""}, {"SANDBOX_STAGING_ROOT": "/"},
                {"SANDBOX_STAGING_ROOT": "relative"}, {"SANDBOX_WORKER_SECRET_FILE": str(tmp_path / "missing")}):
        with pytest.raises((protocol.SecretError, ValueError)):
            worker.load_config({**good, **bad})


def test_nonce_cache_is_bounded_and_single_use():
    cache = worker.NonceCache(size=3)
    assert cache.first_use("a", now=1000.0) and not cache.first_use("a", now=1001.0)
    for i in range(10):
        cache.first_use(f"n{i}", now=1002.0 + i)
    assert len(cache._seen) <= 3


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX paths and symlinks (the worker runs on Linux)")
def test_the_daemon_only_ever_sees_a_custody_copy_and_results_come_home(tmp_path, fake):
    server, _ = start(tmp_path)
    staging = tmp_path / "staging"
    (staging / "run1").mkdir(parents=True)
    (staging / "run1" / "in.txt").write_text("input")
    (staging / "escape").symlink_to("/etc")
    (staging / "nested").mkdir()
    (staging / "nested" / "link").symlink_to(staging / "run1")
    ok = call(server, ["run", "--network", "none", "-v", f"{staging}/run1:/w", IMAGE, "write-result"])[1]
    assert not ok["denied"] and ok["returncode"] == 0
    spec = [a for a in [c for c in docker_calls(fake) if c[:1] == ["run"]][0] if a.endswith(":/w")][0]
    assert spec.startswith(str(tmp_path / "custody")) and str(staging) not in spec   # never the API-controlled path
    assert (staging / "run1" / "result.txt").read_text() == "from the sandbox"
    for source in (f"{staging}/escape", f"{staging}/nested/link", f"{staging}/missing", "/etc", str(staging)):
        refused = call(server, ["run", "--network", "none", "-v", f"{source}:/w", IMAGE])[1]
        assert refused["denied"], source
    assert len([c for c in docker_calls(fake) if c[:1] == ["run"]]) == 1
    assert list((tmp_path / "custody").iterdir()) == []


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX paths")
def test_mounts_are_refused_when_no_custody_root_is_configured(tmp_path, fake):
    server, executor = start(tmp_path)
    executor.cfg = worker.WorkerConfig(**{**executor.cfg.__dict__, "custody_root": ""})
    staging = tmp_path / "staging" / "run1"
    staging.mkdir(parents=True)
    refused = call(server, ["run", "--network", "none", "-v", f"{staging}:/w", IMAGE])[1]
    assert refused["denied"] and "custody" in refused["reason"]
    assert docker_calls(fake) == []
