#!/usr/bin/env bash
# Make the rules working check's clones (2026-12-20): $BASE/<form>/<case>, one per form and
# case. Each is cloned from the facts-caller trial's ~/Projects/trials-fr6/<case>, its main
# reset to the fix's parent, with no remote, tags or reflog and its unreachable objects pruned
# (as the caller rerun's make-clones.sh). The case's config goes in .toki/config.toml; then the
# build's `toki setup --yes --instructions CLAUDE.md` (with --no-skill for form S) writes the
# section and, for SK, the skill, and they are committed in one local commit (author `trial`).
# The fix (`git diff <parent> <fix>` from the full clones in ~/Projects/trials/) is applied
# uncommitted on top, and the working tree is checked to be the fix exactly.
# Usage: TOKI_REPO=<this repository> make-clones.sh <SK|S> <case>...
set -euo pipefail
form="$1"; shift
here="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=cases.sh
source "$here/driver/cases.sh"
check_form "$form"
toki_repo="${TOKI_REPO:-$(git -C "$here" rev-parse --show-toplevel)}"
toki="$BASE/bin/toki"
fr6="$HOME/Projects/trials-fr6"; full="$HOME/Projects/trials"
tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
"$toki" instructions | cmp -s - "$toki_repo/src/toki/instructions.md" \
  || { echo "the build's section is not src/toki/instructions.md" >&2; exit 1; }
"$toki" instructions --decide | cmp -s - "$toki_repo/src/toki/deciding.md" \
  || { echo "the build's rules are not src/toki/deciding.md" >&2; exit 1; }
for c in "$@"; do
  case_of "$c"
  dst="$BASE/$form/$c"
  [ -e "$dst" ] && { echo "$dst exists; not touched" >&2; exit 1; }
  mkdir -p "$(dirname "$dst")"
  git clone --quiet --no-hardlinks "$fr6/$c" "$dst"
  cd "$dst"
  git reset --quiet --hard "$parent"
  git remote remove origin
  git tag -l | xargs -r git tag -d > /dev/null
  git for-each-ref --format='%(refname)' | { grep -v '^refs/heads/main$' || true; } | xargs -r -n1 git update-ref -d
  git reflog expire --expire=now --all
  git gc --quiet --prune=now
  [ "$(git rev-list --all --count)" = "$(git rev-list --count "$parent")" ] \
    || { echo "$c: a commit other than the parent's history is reachable" >&2; exit 1; }
  mkdir -p .toki
  cp "$here/config-$repo.toml" .toki/config.toml
  skill_opt=(); [ "$form" = S ] && skill_opt=(--no-skill)
  "$toki" setup --yes --instructions CLAUDE.md --main main --home "$tmp/home" "${skill_opt[@]}" \
    > "$tmp/setup.txt" || { cat "$tmp/setup.txt" >&2; echo "$c: toki setup failed" >&2; exit 1; }
  cmp -s .toki/config.toml "$here/config-$repo.toml" || { echo "$c: setup changed the config" >&2; exit 1; }
  # The section is the last thing in CLAUDE.md (appended, or the whole file), the shipped text
  # less the blank line it starts with.
  tail -c +2 "$toki_repo/src/toki/instructions.md" > "$tmp/section.md"
  tail -c "$(wc -c < "$tmp/section.md")" CLAUDE.md \
    | cmp -s - "$tmp/section.md" || { echo "$c: CLAUDE.md does not end with the section" >&2; exit 1; }
  files=(CLAUDE.md .toki/config.toml)
  skill=.claude/skills/toki-check/SKILL.md
  if [ "$form" = SK ]; then
    cmp -s "$skill" "$toki_repo/src/toki/skill.md" || { echo "$c: the skill is not src/toki/skill.md" >&2; exit 1; }
    files+=("$skill")
  else
    [ -e "$skill" ] && { echo "$c: form S has a skill" >&2; exit 1; }
  fi
  git add -f "${files[@]}"
  [ -z "$(git status --porcelain --untracked-files=all | grep -vE '^[AM]  ' || true)" ] \
    || { git status --short >&2; echo "$c: setup left other changes" >&2; exit 1; }
  GIT_AUTHOR_NAME=trial GIT_AUTHOR_EMAIL=trial@localhost GIT_COMMITTER_NAME=trial \
    GIT_COMMITTER_EMAIL=trial@localhost GIT_AUTHOR_DATE=2026-12-20T12:00:00+1300 \
    GIT_COMMITTER_DATE=2026-12-20T12:00:00+1300 \
    git commit --quiet --no-verify -m "chore: toki setup for the rules working check (local, never pushed)"
  git -C "$full/$repo" diff --binary --full-index "$parent" "$fix" > "$tmp/fix.patch"
  git apply "$tmp/fix.patch"
  GIT_INDEX_FILE="$tmp/index" git read-tree HEAD
  GIT_INDEX_FILE="$tmp/index" git add -A
  GIT_INDEX_FILE="$tmp/index" git diff --cached --binary --full-index HEAD > "$tmp/tree.patch"
  rm -f "$tmp/index"
  cmp -s "$tmp/fix.patch" "$tmp/tree.patch" \
    || { echo "$c: the working tree is not the fix exactly" >&2; exit 1; }
  echo "$form $c: $dst ($(git log --oneline | head -1); $(git show --stat --format= HEAD | tail -1))"
  cd - > /dev/null
done
