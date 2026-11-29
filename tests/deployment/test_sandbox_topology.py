"""G-01: the API container holds no Docker daemon access; the sandbox worker is the only path.

Source-level pins (stdlib + PyYAML, no Docker needed), in the style of test_production_topology.py.
"""

from __future__ import annotations

from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parent.parent.parent
COMPOSE = yaml.safe_load((REPO / "docker-compose.production.yml").read_text(encoding="utf-8"))
SERVICES = COMPOSE["services"]
SOCKET = "/var/run/docker.sock"


def _mounts(service: dict) -> list[str]:
    return [str(v) for v in service.get("volumes", [])]


def test_only_the_sandbox_worker_mounts_the_docker_socket():
    holders = [name for name, svc in SERVICES.items() if any(SOCKET in m for m in _mounts(svc))]
    assert holders == ["sandbox-worker"]


def test_api_has_no_docker_socket_group_or_cli():
    api = SERVICES["api"]
    assert not any("docker.sock" in m for m in _mounts(api))
    assert all("DOCKER_GID" not in str(g) for g in api.get("group_add", []))
    dockerfile = (REPO / "Dockerfile.production").read_text(encoding="utf-8")
    assert "download.docker.com" not in dockerfile
    assert "engine/sandbox/shim.py" in dockerfile  # `docker` in the API image is the shim


def test_api_reaches_the_worker_with_a_key_and_waits_for_it():
    api = SERVICES["api"]
    assert api["environment"]["SANDBOX_WORKER_URL"] == "http://sandbox-worker:8765"
    assert api["environment"]["SANDBOX_WORKER_SECRET_FILE"] == "/run/secrets/sandbox_worker_key"
    assert "sandbox_worker_key" in api["secrets"]
    assert api["depends_on"]["sandbox-worker"]["condition"] == "service_healthy"


def test_worker_is_isolated_and_least_privilege():
    worker = SERVICES["sandbox-worker"]
    assert worker["networks"] == ["sandbox-calls"]
    assert "ports" not in worker and worker["expose"] == ["8765"]
    assert worker["cap_drop"] == ["ALL"] and "cap_add" not in worker
    assert worker["read_only"] is True
    assert "no-new-privileges:true" in worker["security_opt"]
    assert not worker.get("privileged") and "network_mode" not in worker
    for limit in ("mem_limit", "cpus", "pids_limit"):
        assert limit in worker
    assert any(str(g).startswith("${DOCKER_GID:?") for g in worker["group_add"])  # no root-group default


def test_worker_sees_staging_and_a_worker_only_custody_dir_and_nothing_else_of_the_host():
    mounts = _mounts(SERVICES["sandbox-worker"])
    assert len(mounts) == 3
    custody = [m for m in mounts if "CUSTODY" in m]
    assert len(custody) == 1
    assert not any("CUSTODY" in m for name, svc in SERVICES.items() if name != "sandbox-worker" for m in _mounts(svc))
    assert SERVICES["sandbox-worker"]["user"] == "10001:10001"
    assert SERVICES["sandbox-worker"]["environment"]["SANDBOX_CUSTODY_ROOT"].startswith("${HOST_SANDBOX_CUSTODY_DIR")


def test_link_network_is_internal():
    assert COMPOSE["networks"]["sandbox-calls"]["internal"] is True
    assert SERVICES["nginx"]["networks"] == {"edge": SERVICES["nginx"]["networks"]["edge"]}
    assert "sandbox-calls" not in SERVICES["nginx"]["networks"]


def test_key_is_a_file_secret_outside_version_control():
    assert "sandbox_worker_key" in COMPOSE["secrets"]
    assert "deployment/secrets/" in (REPO / ".gitignore").read_text(encoding="utf-8")


def test_worker_image_ships_only_the_worker_package():
    text = (REPO / "Dockerfile.sandbox-worker").read_text(encoding="utf-8")
    assert "COPY engine/sandbox/" in text and "COPY engine/ " not in text and "COPY api/" not in text
    assert "USER 10001:10001" in text and "pip install" not in text


def test_deploy_scripts_provision_and_verify_the_link():
    start = (REPO / "scripts/deploy/start-production.sh").read_text(encoding="utf-8")
    assert "ensure_sandbox_secret" in start
    verify = (REPO / "scripts/deploy/verify-production.sh").read_text(encoding="utf-8")
    for needle in ("no docker socket mount", "refuses a privileged request", "refuses a host-root mount"):
        assert needle in verify
