#!/bin/bash
set -Eeuo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
COMPOSE_FILE="$PROJECT_ROOT/backend/docker-compose.yml"
RUN_DIR="$(mktemp -d "${TMPDIR:-/tmp}/nebula-dev.XXXXXX")"

PHOENIX_PID=""
TMUX_SESSION=""
CLEANED_UP=0

log() {
  printf '%s\n' "$*"
}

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

stop_pane() {
  local pid_file="$1"
  local pid=""

  if [[ -f "$pid_file" ]]; then
    pid="$(cat "$pid_file" 2>/dev/null || true)"
  fi

  stop_process_tree "$pid"
}

cleanup() {
  local status=$?

  if [[ "$CLEANED_UP" -eq 1 ]]; then
    exit "$status"
  fi

  CLEANED_UP=1
  trap - EXIT INT TERM HUP

  log ""
  log "Stopping Nebula dev stack..."

  stop_pane "$RUN_DIR/backend.pid"
  stop_pane "$RUN_DIR/frontend.pid"

  if [[ -n "$TMUX_SESSION" ]]; then
    tmux kill-session -t "$TMUX_SESSION" >/dev/null 2>&1 || true
  fi

  stop_process_tree "$PHOENIX_PID"

  docker compose -f "$COMPOSE_FILE" down >/dev/null 2>&1 || true
  rm -rf "$RUN_DIR"

  log "Nebula dev stack stopped."
  exit "$status"
}

trap cleanup EXIT INT TERM HUP

start_postgres() {
  log "Starting PostgreSQL..."

  if ! (cd "$PROJECT_ROOT" && make backend-up) >"$RUN_DIR/postgres.log" 2>&1; then
    cat "$RUN_DIR/postgres.log"
    exit 1
  fi

  log "Waiting for PostgreSQL to accept connections..."

  local attempt
  for attempt in {1..30}; do
    if docker compose -f "$COMPOSE_FILE" exec -T postgres pg_isready -U postgres >/dev/null 2>&1; then
      return 0
    fi

    sleep 1
  done

  log "PostgreSQL did not become ready within 30 seconds."
  exit 1
}

start_phoenix() {
  log "Starting Phoenix observability..."

  (cd "$PROJECT_ROOT/backend" && make phoenix) >"$RUN_DIR/phoenix.log" 2>&1 &
  PHOENIX_PID=$!

  sleep 2

  if ! kill -0 "$PHOENIX_PID" 2>/dev/null; then
    log "Phoenix failed to start. Last log lines:"
    tail -40 "$RUN_DIR/phoenix.log" || true
    exit 1
  fi

  log "Phoenix log: $RUN_DIR/phoenix.log"
}

detect_iterm_app() {
  if [[ "${OSTYPE:-}" != darwin* ]] || ! command -v osascript >/dev/null 2>&1; then
    return 1
  fi

  if osascript -e 'id of application "iTerm2"' >/dev/null 2>&1; then
    printf '%s\n' "iTerm2"
    return 0
  fi

  if osascript -e 'id of application "iTerm"' >/dev/null 2>&1; then
    printf '%s\n' "iTerm"
    return 0
  fi

  return 1
}

wait_for_pane_pids() {
  local deadline=$((SECONDS + 30))

  while [[ ! -f "$RUN_DIR/backend.pid" || ! -f "$RUN_DIR/frontend.pid" ]]; do
    if (( SECONDS >= deadline )); then
      log "Timed out waiting for frontend/backend panes to start."
      exit 1
    fi

    sleep 0.5
  done
}

pid_is_alive() {
  local pid_file="$1"
  local pid=""

  if [[ -f "$pid_file" ]]; then
    pid="$(cat "$pid_file" 2>/dev/null || true)"
  fi

  [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null
}

monitor_iterm_panes() {
  wait_for_pane_pids

  log ""
  log "Backend and frontend are running in a split iTerm window."
  log "Close that window, close either pane, or press Ctrl+C here to stop everything."

  while pid_is_alive "$RUN_DIR/backend.pid" && pid_is_alive "$RUN_DIR/frontend.pid"; do
    sleep 1
  done
}

open_iterm_panes() {
  local app_name="$1"

  log "Opening backend/frontend split panes in iTerm..."
  ITERM_APP_NAME="$app_name" NEBULA_DEV_RUN_DIR="$RUN_DIR" "$SCRIPT_DIR/dev-iterm.sh"
  monitor_iterm_panes
}

open_tmux_panes() {
  if ! command -v tmux >/dev/null 2>&1; then
    log "Error: iTerm2 is unavailable and tmux is not installed."
    log "Install tmux with: brew install tmux"
    exit 1
  fi

  TMUX_SESSION="nebula-dev-$$"

  log "Opening backend/frontend split panes in tmux..."
  tmux new-session -d -s "$TMUX_SESSION" "cd '$PROJECT_ROOT' && NEBULA_DEV_RUN_DIR='$RUN_DIR' '$SCRIPT_DIR/dev-pane.sh' backend"
  tmux split-window -h -t "$TMUX_SESSION:0" "cd '$PROJECT_ROOT' && NEBULA_DEV_RUN_DIR='$RUN_DIR' '$SCRIPT_DIR/dev-pane.sh' frontend"
  tmux select-layout -t "$TMUX_SESSION:0" even-horizontal >/dev/null
  tmux attach-session -t "$TMUX_SESSION"
}

log "Starting Nebula dev stack..."
log "Runtime state: $RUN_DIR"
log ""

start_postgres
start_phoenix

if ITERM_APP="$(detect_iterm_app)"; then
  open_iterm_panes "$ITERM_APP"
else
  open_tmux_panes
fi
