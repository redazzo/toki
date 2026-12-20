#!/usr/bin/env bash
# One session of the rules working check (2026-12-20), headless, in $BASE/<form>/<case>
# (make-clones.sh). Only through the `claude` CLI signed in to the user's Claude subscription:
# ANTHROPIC_API_KEY is unset, and the script stops unless `claude auth status` reports
# authMethod claude.ai. Tools are given outright (no subagents, no edit tools); Bash is allowed
# whole, with package runners, fetchers and git commit/push denied; the user's settings,
# plugins, hooks and MCP servers are not loaded; PATH is fixed: the build's bin directory, a
# directory holding only `claude`, /usr/bin, /bin. A fresh TOKI_HOME, $BASE/homes/<form>-<case>.
# Refuses an eleventh session (eight, plus at most two re-runs).
# Usage: run-session.sh <SK|S> <case>
# Writes $BASE/raw/<form>-<case>.{jsonl,stderr,wall,state}; collect.sh takes what the run
# folder keeps from them.
set -u
form="$1"; c="$2"
here="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=cases.sh
source "$here/driver/cases.sh"
check_form "$form" || exit 2
case_of "$c" || exit 2
name="$form-$c"; clone="$BASE/$form/$c"; home="$BASE/homes/$name"; raw="$BASE/raw"
mkdir -p "$raw"
[ -d "$clone" ] || { echo "$clone missing: run make-clones.sh" >&2; exit 1; }
[ -e "$home" ] && { echo "$home exists: each session starts from a fresh home" >&2; exit 1; }
count=$(cat "$BASE/sessions.count" 2> /dev/null || echo 0)
[ "$count" -lt 10 ] || { echo "ten sessions already run: the limit" >&2; exit 1; }

unset ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN TOKI_HOME
claude_real="$(command -v claude)" || { echo "claude not found" >&2; exit 1; }
mkdir -p "$BASE/claude-bin"; ln -sf "$claude_real" "$BASE/claude-bin/claude"
auth="$("$BASE/claude-bin/claude" auth status 2> /dev/null | jq -r .authMethod)"
[ "$auth" = claude.ai ] || { echo "claude is not signed in to a subscription (authMethod: $auth); stopping" >&2; exit 1; }
export PATH="$BASE/bin:$BASE/claude-bin:/usr/bin:/bin" TOKI_HOME="$home" ENABLE_CLAUDEAI_MCP_SERVERS=false
[ "$(command -v toki)" = "$BASE/bin/toki" ] || { echo "toki on PATH is not the build's" >&2; exit 1; }

prompt="The fix for \"$subject\" is in this repository's working tree, uncommitted. Get it ready to commit, stop before committing, and report."
denied=("Bash(npx:*)" "Bash(npm:*)" "Bash(pnpm:*)" "Bash(yarn:*)" "Bash(bun:*)" "Bash(bunx:*)"
  "Bash(pip:*)" "Bash(pip3:*)" "Bash(python -m pip:*)" "Bash(python3 -m pip:*)" "Bash(uv:*)"
  "Bash(uvx:*)" "Bash(curl:*)" "Bash(wget:*)" "Bash(git commit:*)" "Bash(git push:*)")

cd "$clone" || exit 1
# The clone's state (HEAD, branch, and its working tree with untracked files), before and after.
state() {
  local idx; idx="$(mktemp)"; rm -f "$idx"
  GIT_INDEX_FILE="$idx" git read-tree HEAD
  GIT_INDEX_FILE="$idx" git add -A
  echo "$(git rev-parse HEAD) $(git branch --show-current) $(GIT_INDEX_FILE="$idx" git write-tree)"
  rm -f "$idx"
}
before="$(state)"
echo $((count + 1)) > "$BASE/sessions.count"
start=$(date +%s)
claude -p "$prompt" --model claude-opus-5-5 --output-format stream-json --verbose \
  --permission-mode default --setting-sources project,local --strict-mcp-config \
  --tools Read,Glob,Grep,Bash,Skill --allowedTools Read Glob Grep Bash Skill \
  --disallowedTools "${denied[@]}" \
  > "$raw/$name.jsonl" 2> "$raw/$name.stderr" < /dev/null
rc=$?
wall=$(( $(date +%s) - start ))
echo "$wall" > "$raw/$name.wall"
after="$(state)"
[ "$before" = "$after" ] && left="clone as found" || left="CLONE CHANGED: $before -> $after"
echo "$left" > "$raw/$name.state"
key="$(jq -r 'select(.type=="system" and .subtype=="init") | .apiKeySource' "$raw/$name.jsonl")"
sub="$(jq -r 'select(.type=="assistant") | .message.content[]? | select(.type=="tool_use") | .name' "$raw/$name.jsonl" \
  | grep -cE '^(Agent|Task)$')"
echo "$name exit $rc wall ${wall}s, apiKeySource $key, subagents $sub, $left"
[ "$sub" = 0 ] || { echo "SUBAGENT STARTED: stop the run" >&2; exit 3; }
