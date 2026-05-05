#!/bin/bash
set -Eeuo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
RUN_DIR="${NEBULA_DEV_RUN_DIR:?NEBULA_DEV_RUN_DIR is required}"
ROLE="${1:?Usage: dev-pane.sh backend|frontend}"
PID_FILE="$RUN_DIR/$ROLE.pid"

CHILD_PID=""

stop_process_tree() {
  local pid="${1:-}"

  if [[ -z "$pid" ]] || ! kill -0 "$pid" 2>/dev/null; then
    return 0
  fi

  local children
  children="$(pgrep -P "$pid" 2>/dev/null || true)"
  local child
  for child in $children; do
    stop_process_tree "$child"
  done

  kill -TERM "$pid" 2>/dev/null || true
}

cleanup() {
  local status=$?

  trap - EXIT INT TERM HUP
  rm -f "$PID_FILE"

  if [[ -n "$CHILD_PID" ]]; then
    stop_process_tree "$CHILD_PID"
    wait "$CHILD_PID" 2>/dev/null || true
  fi

  exit "$status"
}

trap cleanup EXIT INT TERM HUP

mkdir -p "$RUN_DIR"
printf '%s\n' "$$" >"$PID_FILE"

case "$ROLE" in
  backend)
    (cd "$PROJECT_ROOT" && make bdev) &
    ;;
  frontend)
    (cd "$PROJECT_ROOT" && make fdev) &
    ;;
  *)
    printf 'Unknown dev pane role: %s\n' "$ROLE" >&2
    exit 2
    ;;
esac

CHILD_PID=$!
wait "$CHILD_PID"
