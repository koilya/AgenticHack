#!/bin/sh
# PostToolUse hook: format a Python file with ruff right after Claude edits it.
# Never blocks: any failure is ignored so a turn can't fail on formatting.
cd "$CLAUDE_PROJECT_DIR" || exit 0
file=$(uv run --no-sync python -c 'import json,sys; print(json.load(sys.stdin).get("tool_input",{}).get("file_path",""))' 2>/dev/null)
case "$file" in
  *.py) uv run --no-sync ruff format --quiet "$file" >/dev/null 2>&1 ;;
esac
exit 0
