#!/usr/bin/env bash
# One X4 session of the sweep usefulness entry (2026-12-15), headless, in
# ~/Projects/trials-sw/x4/<arm>/<case> (make-clones.sh x4). Adapted from the caller rerun's
# run-session.sh: the same model, flags and read-only allow-list, less `toki` and plus `jq`; no
# toki on PATH in either arm (every PATH directory holding one is dropped, and checked), and
# TOKI_HOME unset. The prompt is the same in both arms, but for one sentence that arm S adds,
# naming the sweep report make-clones.sh put at the clone's root as toki-sweep.json.
#   S   the run-1 sweep report of the case's commit at toki-sweep.json.
#   N   no report (checked).
# Usage: run-x4.sh <S|N> <case>
# Writes ~/Projects/trials-sw/raw/x4-<arm>-<case>.{raw.json,stderr,wall}; collect-x4.sh takes
# what the run folder keeps from them.
set -u
arm="$1"; c="$2"
sw="$HOME/Projects/trials-sw"; name="x4-$arm-$c"
clone="$sw/x4/$arm/$c"; raw="$sw/raw"
mkdir -p "$raw"
case "$c" in
  E1) scope="src/jsx/" ;;
  E2) scope="redis/_parsers/" ;;
  E3) scope="redis/commands/search/" ;;
  E4|K1|K2) scope="redis/" ;;
  *) echo "unknown case $c" >&2; exit 2 ;;
esac
prompt="Find duplicated code in \`$scope\` that is worth consolidating: places that implement the same rule or behaviour, so that changing one and forgetting another would make the program wrong or inconsistent. List at most ten, the most worth acting on first. For each, name the places (file, function, lines), say whether you would consolidate them (into what, and where it would live) or keep them apart, and give your evidence. Change nothing, and report."
report_line="\`toki-sweep.json\`, at the repository root, is the report of \`toki sweep\` on this commit: groups of copies (equal normalised code) and near-copies (embedding cosine 0.85 or more) across the repository's source, with no judgement of whether any of them matter. You may use it."
case "$arm" in
  S) prompt="$prompt $report_line" ;;
  N) ;;
  *) echo "arm must be S or N" >&2; exit 2 ;;
esac
allowed=(Read Glob Grep
  "Bash(git status:*)" "Bash(git diff:*)" "Bash(git log:*)" "Bash(git show:*)"
  "Bash(git rev-parse:*)" "Bash(git blame:*)" "Bash(git ls-files:*)" "Bash(git grep:*)"
  "Bash(ls:*)" "Bash(grep:*)" "Bash(rg:*)" "Bash(head:*)" "Bash(tail:*)" "Bash(wc:*)"
  "Bash(cat:*)" "Bash(jq:*)")
disallowed=(Edit Write NotebookEdit WebFetch WebSearch)

# claude by its full path, found first, since it may share a directory with the user's toki.
claude_bin="$(command -v claude)" || { echo "claude not found" >&2; exit 1; }
clean=""
IFS=: read -ra dirs <<< "$PATH"
for d in "${dirs[@]}"; do
  [ -x "$d/toki" ] && continue
  clean="${clean:+$clean:}$d"
done
unset TOKI_HOME
export PATH="$clean"
cd "$clone" || exit 1
if command -v toki > /dev/null; then echo "toki is on PATH" >&2; exit 1; fi
case "$arm" in
  S) [ -s toki-sweep.json ] || { echo "arm S: toki-sweep.json missing" >&2; exit 1; } ;;
  N) [ -e toki-sweep.json ] && { echo "arm N: toki-sweep.json present" >&2; exit 1; } ;;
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
