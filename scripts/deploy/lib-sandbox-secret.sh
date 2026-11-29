#!/usr/bin/env bash
# Provision the shared secret that signs API <-> sandbox-worker traffic (ADR-0015).
#
# The key lives in deployment/secrets/ (never committed), is generated once from
# the OS CSPRNG and is readable only by group SANDBOX_LINK_GID (default 10003),
# which both the api and sandbox-worker containers join. Rotation: see
# docs/operations/SANDBOX_WORKER.md (a previous key stays accepted by the worker
# for one rollover).
#
# Usage: ensure_sandbox_secret   (exports SANDBOX_WORKER_SECRET_PATH, SANDBOX_LINK_GID)

ensure_sandbox_secret() {
  SANDBOX_LINK_GID="${SANDBOX_LINK_GID:-10003}"
  SANDBOX_WORKER_SECRET_PATH="${SANDBOX_WORKER_SECRET_PATH:-./deployment/secrets/sandbox-worker.key}"
  export SANDBOX_LINK_GID SANDBOX_WORKER_SECRET_PATH
  local dir; dir="$(dirname "$SANDBOX_WORKER_SECRET_PATH")"
  if [ ! -s "$SANDBOX_WORKER_SECRET_PATH" ]; then
    mkdir -p "$dir"
    ( umask 077; head -c 48 /dev/urandom | base64 | tr -d '\n=' > "$SANDBOX_WORKER_SECRET_PATH" )
    echo "Generated sandbox worker key at $SANDBOX_WORKER_SECRET_PATH"
  fi
  if [ "$(stat -c %s "$SANDBOX_WORKER_SECRET_PATH")" -lt 32 ]; then
    echo "FATAL: $SANDBOX_WORKER_SECRET_PATH holds fewer than 32 bytes - delete it to regenerate." >&2
    return 1
  fi
  # Group-readable by the link group only; never world-readable.
  if chgrp "$SANDBOX_LINK_GID" "$SANDBOX_WORKER_SECRET_PATH" 2>/dev/null && chmod 0440 "$SANDBOX_WORKER_SECRET_PATH" 2>/dev/null; then
    return 0
  fi
  if [ "$(stat -c '%a %g' "$SANDBOX_WORKER_SECRET_PATH")" = "440 ${SANDBOX_LINK_GID}" ]; then
    return 0
  fi
  echo "FATAL: could not give $SANDBOX_WORKER_SECRET_PATH group ${SANDBOX_LINK_GID} with mode 0440." >&2
  echo "FATAL: run once as root:  chgrp ${SANDBOX_LINK_GID} '$SANDBOX_WORKER_SECRET_PATH' && chmod 0440 '$SANDBOX_WORKER_SECRET_PATH'" >&2
  return 1
}
