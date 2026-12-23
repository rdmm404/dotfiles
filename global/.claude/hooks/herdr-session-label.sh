#!/bin/sh
# Stamps the active Claude Code session_id onto the Herdr core terminal so
# herdr-handoff (and other mods) know which session is open in this pane.
set -eu

[ -n "${HC_TERMINAL_ID:-}" ] || exit 0
command -v hc >/dev/null 2>&1 || exit 0
command -v python3 >/dev/null 2>&1 || exit 0

session_id="$(python3 -c '
import json, sys
try:
    data = json.load(sys.stdin)
except Exception:
    sys.exit(0)
if data.get("agent_id"):
    sys.exit(0)
sid = data.get("session_id")
if isinstance(sid, str) and sid.strip():
    print(sid.strip())
' 2>/dev/null || true)"

[ -n "$session_id" ] || exit 0
exec hc label "$HC_TERMINAL_ID" "session_id.claude=$session_id" >/dev/null 2>&1 || true
