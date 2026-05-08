#!/bin/bash
set -Eeuo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
RUN_DIR="${NEBULA_DEV_RUN_DIR:?NEBULA_DEV_RUN_DIR is required}"
APP_NAME="${ITERM_APP_NAME:-iTerm2}"

escape_applescript_string() {
  local value="$1"
  value="${value//\\/\\\\}"
  value="${value//\"/\\\"}"
  printf '%s' "$value"
}

BACKEND_COMMAND="cd \"$PROJECT_ROOT\" && NEBULA_DEV_RUN_DIR=\"$RUN_DIR\" \"$SCRIPT_DIR/dev-pane.sh\" backend; exit"
FRONTEND_COMMAND="cd \"$PROJECT_ROOT\" && NEBULA_DEV_RUN_DIR=\"$RUN_DIR\" \"$SCRIPT_DIR/dev-pane.sh\" frontend; exit"

APP_NAME_ESCAPED="$(escape_applescript_string "$APP_NAME")"
BACKEND_COMMAND_ESCAPED="$(escape_applescript_string "$BACKEND_COMMAND")"
FRONTEND_COMMAND_ESCAPED="$(escape_applescript_string "$FRONTEND_COMMAND")"

osascript <<EOF
tell application "$APP_NAME_ESCAPED"
  activate

  set devWindow to (create window with default profile)
  set devTab to current tab of devWindow
  tell current session of devTab
    set backendSession to it
    set frontendSession to (split vertically with default profile)
  end tell

  tell backendSession
    set name to "Nebula backend"
    write text "$BACKEND_COMMAND_ESCAPED"
  end tell

  tell frontendSession
    set name to "Nebula frontend"
    write text "$FRONTEND_COMMAND_ESCAPED"
  end tell
end tell
EOF
