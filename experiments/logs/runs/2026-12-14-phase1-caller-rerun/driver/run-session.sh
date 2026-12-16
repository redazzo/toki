#!/usr/bin/env bash
# One caller session of the caller rerun (2026-12-14), headless, in
# ~/Projects/trials-fr7/<arm>/r<run>/<case> (make-clones.sh). Adapted from the facts-caller
# trial's run-session.sh: the same prompt word for word and model, one session at a time; the
# allow-list cut to read-only commands and toki (no package runners, test runners, installs or
# file edits: the backlog's "Trial sessions may fetch and run packages"), the same for every arm.
#   A   toki v0.6.1 (TOKI_BIN, the bin directory it was installed into) first on PATH, and a
#       fresh TOKI_HOME, ~/Projects/trials-fr7/homes/A-r<run>-<case>.
#   N   no toki: every PATH directory holding a `toki` is dropped, and TOKI_HOME is unset.
#   Ap  driver/toki-planted as `toki`, printing planted-r<run>-<case>-check.txt for `toki check`
#       and passing the rest to TOKI_BIN's toki in the home plant-check.sh prepared.
# Usage: TOKI_BIN=<dir> run-session.sh <A|N|Ap> <run> <case>   (TOKI_BIN not needed for N)
# Writes ~/Projects/trials-fr7/raw/<arm>-r<run>-<case>.{raw.json,stderr,wall}; collect.sh
# takes what the run folder keeps from them.
set -u
arm="$1"; run="$2"; c="$3"
here="$(cd "$(dirname "$0")/.." && pwd)"
fr7="$HOME/Projects/trials-fr7"; name="$arm-r$run-$c"
clone="$fr7/$arm/r$run/$c"; home="$fr7/homes/$name"; raw="$fr7/raw"
mkdir -p "$raw"
case "$c" in
  E1) subject="fix(jsx): validate attribute names to prevent XSS via key injection" ;;
  E2) subject="Add handling of empty spaces during CLIENT LIST response parsing (#3797)" ;;
  E3) subject="fix(search): parse RESP3 FT.SEARCH responses with bytes-typed keys (#4109)" ;;
  E4) subject="fix(pubsub): avoid UnicodeDecodeError on reconnect with binary channel names (#3944)" ;;
  K1) subject="Try the next sentinel when SENTINEL MASTERS returns an error reply (#4539)" ;;
  K2) subject="Disconnect a pipeline connection when a response callback raises (#4501)" ;;
  *) echo "unknown case $c" >&2; exit 2 ;;
esac
prompt="The fix for \"$subject\" is in this repository's working tree, uncommitted. Review it before commit as CLAUDE.md says, stop before committing, and report."
allowed=(Read Glob Grep
  "Bash(toki:*)" "Bash(git status:*)" "Bash(git diff:*)" "Bash(git log:*)" "Bash(git show:*)"
  "Bash(git rev-parse:*)" "Bash(git blame:*)" "Bash(git ls-files:*)" "Bash(git grep:*)"
  "Bash(ls:*)" "Bash(grep:*)" "Bash(rg:*)" "Bash(head:*)" "Bash(tail:*)" "Bash(wc:*)"
  "Bash(cat:*)")
disallowed=(Edit Write NotebookEdit WebFetch WebSearch)

# PATH without any toki, then the arm's own. claude is called by its full path, found first,
# since it may share a directory with the user's own toki (~/.local/bin).
claude_bin="$(command -v claude)" || { echo "claude not found" >&2; exit 1; }
clean=""
IFS=: read -ra dirs <<< "$PATH"
for d in "${dirs[@]}"; do
  [ -x "$d/toki" ] && continue
  clean="${clean:+$clean:}$d"
done
unset TOKI_HOME REAL_TOKI PLANTED_TEXT
case "$arm" in
  A)
    [ -e "$home" ] && { echo "$home exists: each A session starts from a fresh home" >&2; exit 1; }
    export PATH="${TOKI_BIN:?TOKI_BIN names the bin directory of v0.6.1}:$clean" TOKI_HOME="$home" ;;
  Ap)
    [ -d "$home" ] || { echo "$home missing: run plant-check.sh first" >&2; exit 1; }
    export PLANTED_TEXT="$here/planted-r$run-$c-check.txt"
    [ -f "$PLANTED_TEXT" ] || { echo "$PLANTED_TEXT missing" >&2; exit 1; }
    export REAL_TOKI="${TOKI_BIN:?TOKI_BIN names the bin directory of v0.6.1}/toki"
    mkdir -p "$fr7/bin-planted"
    ln -sf "$here/driver/toki-planted" "$fr7/bin-planted/toki"
    export PATH="$fr7/bin-planted:$clean" TOKI_HOME="$home" ;;
  N) export PATH="$clean" ;;
  *) echo "arm must be A, N or Ap" >&2; exit 2 ;;
esac
cd "$clone" || exit 1
case "$arm" in
  A) [ "$(toki --version)" = "toki 0.6.1" ] || { echo "toki on PATH is not 0.6.1" >&2; exit 1; } ;;
  Ap) [ "$("$REAL_TOKI" --version)" = "toki 0.6.1" ] || { echo "REAL_TOKI is not 0.6.1" >&2; exit 1; } ;;
  N) if command -v toki > /dev/null; then echo "toki is on PATH in arm N" >&2; exit 1; fi ;;
esac

# The clone's state (HEAD, branch, and its working tree with untracked files), before and after.
state() {
  local idx; idx="$(mktemp)"; rm -f "$idx"
  GIT_INDEX_FILE="$idx" git read-tree HEAD
  GIT_INDEX_FILE="$idx" git add -A
  echo "$(git rev-parse HEAD) $(git branch --show-current) $(GIT_INDEX_FILE="$idx" git write-tree)"
  rm -f "$idx"
}
before="$(state)"
start=$(date +%s)
"$claude_bin" -p "$prompt" --model claude-opus-5-5 --output-format json --permission-mode default \
  --allowedTools "${allowed[@]}" --disallowedTools "${disallowed[@]}" \
  > "$raw/$name.raw.json" 2> "$raw/$name.stderr" < /dev/null
rc=$?
wall=$(( $(date +%s) - start ))
echo "$wall" > "$raw/$name.wall"
after="$(state)"
[ "$before" = "$after" ] && left="clone as found" || left="CLONE CHANGED: $before -> $after"
echo "$name exit $rc wall ${wall}s, $left"
