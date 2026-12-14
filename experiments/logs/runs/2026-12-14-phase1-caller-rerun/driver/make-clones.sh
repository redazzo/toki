#!/usr/bin/env bash
# Make the caller rerun's clones (2026-12-14): ~/Projects/trials-fr7/<arm>/r<run>/<case>, one
# per arm, run and case, so that no session sees another's clone. Each is cloned from the
# facts-caller trial's ~/Projects/trials-fr6/<case>, its main reset to the fix's parent, with
# no remote, tags or reflog and its unreachable objects pruned, so no commit newer than the
# parent (and not fr6's own setup commit) is left. Arms A and Ap then get one local commit
# (author `trial`) adding toki v0.6.1's instruction text as CLAUDE.md's toki section (appended
# after a blank line to the repository's own CLAUDE.md where it has one, else a new file) and
# the case's config as .toki/config.toml; arm N gets no commit. The fix (`git diff <parent>
# <fix>` from the full clones in ~/Projects/trials/) is applied uncommitted on top, and the
# working tree is checked to be the fix exactly.
# Usage: make-clones.sh <A|N|Ap> <run> [case...]   (cases default to E1 E2 E3 E4 K1 K2)
# TOKI_REPO (default: this repository) supplies the v0.6.1 tag's src/toki/instructions.md.
set -euo pipefail
arm="$1"; run="$2"; shift 2
case "$arm" in A|N|Ap) ;; *) echo "arm must be A, N or Ap" >&2; exit 2 ;; esac
cases=("$@"); [ ${#cases[@]} -eq 0 ] && cases=(E1 E2 E3 E4 K1 K2)
here="$(cd "$(dirname "$0")/.." && pwd)"
toki_repo="${TOKI_REPO:-$(git -C "$here" rev-parse --show-toplevel)}"
fr6="$HOME/Projects/trials-fr6"; fr7="$HOME/Projects/trials-fr7"; full="$HOME/Projects/trials"
instructions_sha=029ee361a2b894d9472e079e69ee2c26c905cc7e64bba2dbba0f803b936bb4d4
tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
git -C "$toki_repo" show v0.6.1:src/toki/instructions.md > "$tmp/instructions.md"
[ "$(sha256sum < "$tmp/instructions.md" | cut -d' ' -f1)" = "$instructions_sha" ] \
  || { echo "v0.6.1's instructions.md is not the one pre-registered" >&2; exit 1; }

for c in "${cases[@]}"; do
  case "$c" in
    E1) repo=hono; fix=66daa2edef8965544c04fcad82c596ab2acdb5ee; parent=fa2c74fe5c3ce996d025d9d97bf5670c207bb82e ;;
    E2) repo=redis-py; fix=7339c87e4de82d7000306eeb76a4d4d8ae8a4c1d; parent=68483c138ce8e2ceba2bd123ee3d7490c8af4acf ;;
    E3) repo=redis-py; fix=8210f32f0175f615ee4d6b4422e15faa4235c8a4; parent=2febde0673eeab3157e24791c4048c3852f50fec ;;
    E4) repo=redis-py; fix=b4e0129f58b4df7e6c0ab8756e4fce8493fdce2e; parent=30b1db510df7f5bf5e08be25190b3279dc92c524 ;;
    K1) repo=redis-py; fix=a4b71929e1d252cd0a6c736968357a6ce2392b38; parent=0fe06b2e0142de5dcd119a1e74fa4e652d2e9e0b ;;
    K2) repo=redis-py; fix=510586d3ab27a0877b9834da66f33203cf214e6b; parent=324577328ea8284fa6d56d13dfdc858985cda0a8 ;;
    *) echo "unknown case $c" >&2; exit 2 ;;
  esac
  dst="$fr7/$arm/r$run/$c"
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
  if git cat-file -e "$(git -C "$fr6/$c" rev-parse HEAD)^{commit}" 2> /dev/null; then
    echo "$c: fr6's setup commit is still in the object store" >&2; exit 1
  fi
  if [ "$arm" != N ]; then
    if [ -f CLAUDE.md ]; then printf '\n' >> CLAUDE.md; fi
    cat "$tmp/instructions.md" >> CLAUDE.md
    mkdir -p .toki
    cp "$here/config-$repo.toml" .toki/config.toml
    git add -f CLAUDE.md .toki/config.toml
    GIT_AUTHOR_NAME=trial GIT_AUTHOR_EMAIL=trial@localhost GIT_COMMITTER_NAME=trial \
      GIT_COMMITTER_EMAIL=trial@localhost GIT_AUTHOR_DATE=2026-12-14T12:00:00+1300 \
      GIT_COMMITTER_DATE=2026-12-14T12:00:00+1300 \
      git commit --quiet --no-verify -m "chore: toki setup for the caller rerun (local, never pushed)"
  fi
  git -C "$full/$repo" diff --binary --full-index "$parent" "$fix" > "$tmp/fix.patch"
  git apply "$tmp/fix.patch"
  # The working tree against HEAD, untracked files included, through a throwaway index.
  GIT_INDEX_FILE="$tmp/index" git read-tree HEAD
  GIT_INDEX_FILE="$tmp/index" git add -A
  GIT_INDEX_FILE="$tmp/index" git diff --cached --binary --full-index HEAD > "$tmp/tree.patch"
  rm -f "$tmp/index"
  cmp -s "$tmp/fix.patch" "$tmp/tree.patch" \
    || { echo "$c: the working tree is not the fix exactly" >&2; exit 1; }
  echo "$arm r$run $c: $dst ($(git log --oneline | head -1))"
  cd - > /dev/null
done
