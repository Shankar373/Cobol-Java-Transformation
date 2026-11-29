#!/usr/bin/env bash
# Post-deploy verification: containers healthy, TLS serves, /health OK,
# sandbox isolation flags intact. Non-zero exit = deployment FAILED.
# Usage: ./scripts/deploy/verify-production.sh [.env.production]
set -euo pipefail
cd "$(dirname "$0")/../.."

ENV_FILE="${1:-.env.production}"
if [ -f "$ENV_FILE" ]; then
  set -a; source "$ENV_FILE"; set +a
fi
PORT="${HTTPS_PORT:-443}"
FAIL=0

check() { # check <label> <command...>
  local label="$1"; shift
  if "$@" >/dev/null 2>&1; then echo "PASS: $label"; else echo "FAIL: $label"; FAIL=1; fi
}

# shellcheck source=scripts/deploy/lib-docker-gid.sh
source ./scripts/deploy/lib-docker-gid.sh
resolve_docker_gid "$ENV_FILE"
# Standalone runs (not exec'd by start-production.sh) must resolve the oracle pin the same way, or compose cannot render.
if [ -z "${SYSTEMAOPS_ORACLE_DIGEST:-}" ]; then
  SYSTEMAOPS_ORACLE_DIGEST="$(python3 -c 'from engine.oracle.docker_adapter import oracle_image_digest; print(oracle_image_digest())' 2>/dev/null || true)"
fi
export SYSTEMAOPS_ORACLE_DIGEST
check "compose config renders" docker compose -f docker-compose.production.yml --env-file "$ENV_FILE" config
# Derive the api container from compose instead of hardcoding the
# project-name-dependent id (systemaops-production-api-1): a renamed
# project, a custom compose project name, or a version-dependent naming
# scheme silently turned these into permanent FAILs — or checked the wrong
# container. Empty id = the stack is not running, which is a FAIL anyway.
API_CONTAINER="$(docker compose -f docker-compose.production.yml --env-file "$ENV_FILE" ps -q --all api 2>/dev/null | head -n 1 || true)"
# NOTE: not via check()|grep — the label text would satisfy the grep.
if [ -n "$API_CONTAINER" ] && [ "$(docker inspect --format='{{.State.Health.Status}}' "$API_CONTAINER" 2>/dev/null)" = "healthy" ]; then
  echo "PASS: api container healthy"
else
  echo "FAIL: api container healthy (api container id: ${API_CONTAINER:-not-found})"; FAIL=1
fi
check "TLS /health via nginx" curl -fsS --max-time 10 "https://127.0.0.1:${PORT}/health"
# Readiness, not liveness: 503 here means the control plane cannot persist
# writes (SQLite/workspace/staging) even though the process is up.
check "TLS /ready via nginx (readiness)" curl -fsS --max-time 10 "https://127.0.0.1:${PORT}/ready"
check "image provenance record mounted in the api container"   bash -c "test -n '${API_CONTAINER}' && docker exec '${API_CONTAINER}' test -s /app/test-artifacts/docker-image-provenance.json"
check "candidate adapter AVAILABLE (build and runtime identities verified)"   bash -c "test -n '${API_CONTAINER}' && docker exec -w /app -e PYTHONPATH=/app '${API_CONTAINER}' python -c 'from engine.candidate.factory import candidate_adapter_for_target as f; import sys; sys.exit(0 if f(\"spring_boot\").available else 1)'"
check "sandbox image gnucobol present" docker image inspect gnucobol-ocesql:latest
check "sandbox image maven present" docker image inspect maven-offline-springboot:latest
check "sandbox image java runtime present" docker image inspect eclipse-temurin:21-jdk
check "sandbox runs with --network none" docker run --rm --network none gnucobol-ocesql:latest cobc --version
# BL-145/L.3.4: `! curl -fsS` passed on ANY curl failure — a down backend
# (connection refused), a 500, or a 403 all satisfied it, so this gate could
# declare "auth enforced" while the API was broken or wide open. Assert the
# response is exactly 401 Unauthorized, not merely "some error".
API_CODE="$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 "https://127.0.0.1:${PORT}/applications" || true)"
if [ "$API_CODE" = "401" ]; then
  echo "PASS: api auth enforced (401 without token)"
else
  echo "FAIL: api auth enforced (expected HTTP 401 without token, got ${API_CODE:-no-response})"; FAIL=1
fi

# --- R1: host-visible sandbox staging --------------------------------------
# The engine stages Docker bind sources under /app/sandbox-staging and the
# host daemon resolves the same directory at HOST_SANDBOX_STAGING_DIR.
STAGING="${HOST_SANDBOX_STAGING_DIR:-/opt/systemaops/sandbox-staging}"
TAG="${IMAGE_TAG:-production}"
case "$STAGING" in
  /*) echo "PASS: staging dir is absolute ($STAGING)" ;;
  *) echo "FAIL: staging dir is not absolute ($STAGING)"; FAIL=1 ;;
esac
check "staging dir exists on host" test -d "$STAGING"
check "api mounts /app/sandbox-staging" \
  bash -c "test -n '${API_CONTAINER}' && docker inspect '${API_CONTAINER}' | grep -q /app/sandbox-staging"
check "staging writable as uid 10001" \
  docker run --rm --network none --user 10001:10001 -v "${STAGING}:/probe" "systemaops-api:${TAG}" \
    sh -c 'touch /probe/.writability-probe && rm /probe/.writability-probe'
# BL-144: the probe used to end `... | grep -q probe; rm -f ...` — the
# `; rm -f` tail made `bash -c` exit with rm's status (0) even when grep
# failed, so check() recorded a false PASS.  Capture the pipe status,
# clean up unconditionally, then exit with the captured status.
check "host file visible through staging bind" \
  bash -c "echo probe > '${STAGING}/.visibility-probe' && docker run --rm --network none -v '${STAGING}:/probe' 'systemaops-api:${TAG}' cat /probe/.visibility-probe | grep -q probe; rc=\$?; rm -f '${STAGING}/.visibility-probe'; exit \$rc"

# --- G-01: the API holds no Docker daemon access; the sandbox worker is the only path -----
WORKER_CONTAINER="$(docker compose -f docker-compose.production.yml --env-file "$ENV_FILE" ps -q --all sandbox-worker 2>/dev/null | head -n 1 || true)"
check "sandbox worker healthy"   bash -c "test -n '${WORKER_CONTAINER}' && [ \"\$(docker inspect --format='{{.State.Health.Status}}' '${WORKER_CONTAINER}')\" = healthy ]"
check "api container has no docker socket mount"   bash -c "test -n '${API_CONTAINER}' && ! docker inspect '${API_CONTAINER}' | grep -q docker.sock"
check "api container has no docker daemon socket"   bash -c "test -n '${API_CONTAINER}' && ! docker exec '${API_CONTAINER}' test -S /var/run/docker.sock"
check "custody directory is not mounted in the api container" \n  bash -c "test -n '${API_CONTAINER}' && ! docker inspect --format '{{range .Mounts}}{{.Source}} {{end}}' '${API_CONTAINER}' | grep -q sandbox-custody"
check "worker refuses a privileged request from the api"   bash -c "test -n '${API_CONTAINER}' && docker exec '${API_CONTAINER}' docker run --rm --privileged gnucobol-ocesql:latest true 2>&1 | grep -q 'sandbox policy refused'"
check "worker refuses a host-root mount from the api"   bash -c "test -n '${API_CONTAINER}' && docker exec '${API_CONTAINER}' docker run --rm --network none -v /:/host gnucobol-ocesql:latest true 2>&1 | grep -q 'sandbox policy refused'"
check "worker runs a policy-conforming request from the api"   bash -c "test -n '${API_CONTAINER}' && docker exec '${API_CONTAINER}' docker run --rm --network none gnucobol-ocesql:latest cobc --version"

# --- R8: frontend production routing ----------------------------------------
check "frontend /app/ serves index" \
  bash -c "curl -fsS --max-time 10 'https://127.0.0.1:${PORT}/app/' | grep -q 'id=\"root\"'"
ASSET="$(ls frontend/dist/assets/* 2>/dev/null | head -n 1)"
if [ -n "${ASSET:-}" ]; then
  ASSET_NAME="$(basename "$ASSET")"
  check "frontend asset serves under /app/assets/" \
    bash -c "curl -fsS --max-time 10 -o /dev/null 'https://127.0.0.1:${PORT}/app/assets/${ASSET_NAME}'"
else
  echo "FAIL: no built frontend asset found in frontend/dist/assets/"; FAIL=1
fi
check "frontend SPA fallback serves index" \
  bash -c "curl -fsS --max-time 10 'https://127.0.0.1:${PORT}/app/runs/does-not-exist' | grep -q 'id=\"root\"'"
check "frontend index references /app/ assets" \
  bash -c "curl -fsS --max-time 10 'https://127.0.0.1:${PORT}/app/' | grep -q '/app/assets/'"

if [ "$FAIL" -ne 0 ]; then echo "VERIFY: FAILED"; exit 1; fi
echo "VERIFY: OK"
