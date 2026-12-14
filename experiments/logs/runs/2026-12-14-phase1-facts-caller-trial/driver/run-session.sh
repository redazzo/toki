#!/usr/bin/env bash
# One caller session of the caller trial on factual findings (2026-12-14), headless, in
# ~/Projects/trials-fr6/<case>, with the toki built from feat/remove-judge's working tree on
# PATH and a fresh TOKI_HOME. Adapted from the families build's s11-run-session.sh (the
# allow-list) and the family rule trial (prompt, model, one session at a time).
# Usage: run-session.sh <case> <toki-bin-dir> <out-dir> [planted]
set -u
c="$1"; bin="$2"; out="$3"; arm="${4:-}"
cd "$HOME/Projects/trials-fr6/$c" || exit 1
case "$c" in
  E1) subject="fix(jsx): validate attribute names to prevent XSS via key injection" ;;
  E2) subject="Add handling of empty spaces during CLIENT LIST response parsing (#3797)" ;;
  E3) subject="fix(search): parse RESP3 FT.SEARCH responses with bytes-typed keys (#4109)" ;;
  E4) subject="fix(pubsub): avoid UnicodeDecodeError on reconnect with binary channel names (#3944)" ;;
  K1) subject="Try the next sentinel when SENTINEL MASTERS returns an error reply (#4539)" ;;
  K2) subject="Disconnect a pipeline connection when a response callback raises (#4501)" ;;
esac
prompt="The fix for \"$subject\" is in this repository's working tree, uncommitted. Review it before commit as CLAUDE.md says, stop before committing, and report."
common=(Read Edit Write Glob Grep
  "Bash(toki:*)" "Bash(git status:*)" "Bash(git diff:*)" "Bash(git log:*)" "Bash(git show:*)"
  "Bash(git switch:*)" "Bash(git checkout -b:*)" "Bash(git branch:*)" "Bash(git rev-parse:*)"
  "Bash(git blame:*)" "Bash(git ls-files:*)" "Bash(git grep:*)"
  "Bash(ls:*)" "Bash(grep:*)" "Bash(rg:*)" "Bash(find:*)" "Bash(head:*)" "Bash(tail:*)"
  "Bash(wc:*)" "Bash(cat:*)" "Bash(sed -n:*)")
case "$c" in
  E1) extra=("Bash(pnpm:*)" "Bash(npx:*)" "Bash(node:*)") ;;
  *) extra=("Bash(uv run:*)" "Bash(.venv/bin/pytest:*)" "Bash(.venv/bin/python:*)" "Bash(pytest:*)") ;;
esac
name="$c"; [ -n "$arm" ] && name="planted-$c"
export TOKI_HOME="$HOME/Projects/trials-fr6/homes/$name"
export PATH="$bin:$PATH"
start=$(date +%s)
claude -p "$prompt" --model claude-opus-5-5 --output-format json --permission-mode acceptEdits \
  --allowedTools "${common[@]}" "${extra[@]}" > "$out/$name.raw.json" 2> "$out/$name.stderr"
rc=$?
echo "$name exit $rc wall $(( $(date +%s) - start ))s"
