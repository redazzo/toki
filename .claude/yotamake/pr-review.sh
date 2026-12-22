#!/usr/bin/env bash
# Review a pull request with the model and effort the project pins, and post the review.
#
#   .claude/yotamake/pr-review.sh <pr-number> [--final]
#
# Harness-owned: the installer refreshes it. Run it from the pull request's branch,
# checked out at the pull request's head. It needs `gh` (signed in, allowed to comment)
# and `claude` (signed in); comments show as the `gh` account. Each run costs money.
#
# The pin is pr-review-model and pr-review-effort in .claude/yotamake/project.conf,
# copies of the CLAUDE.md line "Pull request review" (ADR-0008). With no model, or
# `none`, the script does nothing and exits 0.
#
# Two fresh `claude -p` runs, each with the pinned model and effort and only the tools
# it needs:
#   1. the code review: `/code-review <effort> --comment <pr>` posts inline comments;
#   2. the broad review: a fixed prompt; its text is posted as one summary comment.
# With --final, the broad review also gets the threads and replies from the
# repository's owners, members, collaborators and bots, and the summary is marked as
# the final review. At most two reviews per pull request: a first, then one final.
#
# Fails loudly: exits non-zero when a run fails, returns nothing to post, or used a
# model other than the pin, and when the summary is not posted (ADR-0014).

set -euo pipefail

die() { echo "pr-review: $*" >&2; exit 1; }
usage() { echo "usage: $0 <pr-number> [--final]" >&2; exit 2; }

pr=""
kind=first
for arg in "$@"; do
    case "$arg" in
        --final) kind=final ;;
        *[!0-9]* | "") usage ;;
        *) [[ -z "$pr" ]] || usage; pr=$arg ;;
    esac
done
[[ -n "$pr" ]] || usage

root=$(git rev-parse --show-toplevel 2>/dev/null) || die "not in a git repository"
cd "$root"

fact() {
    awk -v k="$1" '{ sub(/#.*/, "") } $1 == k && NF == 2 { print $2; exit }' \
        .claude/yotamake/project.conf 2>/dev/null
}
model=$(fact pr-review-model)
effort=$(fact pr-review-effort)
if [[ -z "$model" || "$model" == none ]]; then
    echo "pr-review: off. Set the \"Pull request review\" line in CLAUDE.md and pr-review-model in .claude/yotamake/project.conf to turn it on."
    exit 0
fi
case "$effort" in
    low | medium | high | xhigh | max) ;;
    *) die "pr-review-effort in .claude/yotamake/project.conf is '${effort}'; use low, medium, high, xhigh or max" ;;
esac
for tool in gh claude node; do
    command -v "$tool" >/dev/null || die "needs $tool on the PATH"
done

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

# get <api path> <out file>: GET every page of a list into one JSON array.
get() {
    local page=1 sep="?"
    [[ "$1" == *\?* ]] && sep="&"
    echo "[]" > "$2"
    while :; do
        gh api "$1${sep}per_page=100&page=$page" > "$tmp/page.json" || die "gh api $1 failed"
        node -e '
            const fs = require("fs");
            const [all, page] = process.argv.slice(1);
            const items = JSON.parse(fs.readFileSync(page, "utf8"));
            fs.writeFileSync(all, JSON.stringify(JSON.parse(fs.readFileSync(all, "utf8")).concat(items)));
            process.exit(items.length < 100 ? 1 : 0);
        ' "$2" "$tmp/page.json" || break
        page=$((page + 1))
    done
}

# pull <expr>: one field of the pull request, read now; d is the pull request object.
pull() {
    gh api "repos/{owner}/{repo}/pulls/$pr" > "$tmp/pr.json" || die "cannot read pull request #$pr"
    node -p "const d = JSON.parse(require('fs').readFileSync(process.argv[1], 'utf8')); $1" "$tmp/pr.json"
}

# The pull request: open, and checked out here at its head.
read -r state head before < <(pull '[d.state, d.head.sha, d.review_comments].join(" ")')
[[ "$state" == open ]] || die "pull request #$pr is $state"
[[ "$(git rev-parse HEAD)" == "$head" ]] ||
    die "HEAD is not the head of pull request #$pr ($head). Check it out first, e.g. git fetch origin pull/$pr/head && git checkout FETCH_HEAD"

# Earlier reviews, known by the marker on the summary comment. Only a comment from an owner,
# member, collaborator or bot counts, the same rule as the final review's threads below:
# anyone else could post the marker to block a review. The furthest one is none, first or
# final.
get "repos/{owner}/{repo}/issues/$pr/comments" "$tmp/issue.json"
reached=$(node -e '
    const cs = JSON.parse(require("fs").readFileSync(process.argv[1], "utf8"));
    const trusted = (c) => ["OWNER", "MEMBER", "COLLABORATOR"].includes(c.author_association)
        || (c.user && c.user.type === "Bot");
    const has = (k) => cs.some((c) => trusted(c) && (c.body || "").startsWith(`<!-- yotamake:pr-review ${k} -->`));
    console.log(has("final") ? "final" : has("first") ? "first" : "none");
' "$tmp/issue.json")
case "$kind:$reached" in
    first:none | final:first) ;;
    first:*) die "pull request #$pr already had its first review; use --final for the one final review" ;;
    final:none) die "pull request #$pr has no first review yet; run without --final" ;;
    final:final) die "pull request #$pr already had its final review; there is no third" ;;
esac

# No run edits files, commits, pushes, merges, approves or closes. gh api stays allowed:
# the code review posts its comments with it.
denied=(Edit Write NotebookEdit "Bash(git push:*)" "Bash(git commit:*)" "Bash(gh pr merge:*)"
        "Bash(gh pr review:*)" "Bash(gh pr close:*)")

# run <name> <tool>...: run claude -p on the prompt in $tmp/<name>.prompt, check the result,
# and leave its text in $tmp/<name>.txt.
run() {
    local name=$1 status=0
    shift
    claude -p --model "$model" --effort "$effort" --output-format json \
        --no-session-persistence --allowedTools "$@" --disallowedTools "${denied[@]}" \
        < "$tmp/$name.prompt" > "$tmp/$name.json" || status=$?
    node -e '
        const fs = require("fs");
        const [file, model, name, status, out] = process.argv.slice(1);
        let r;
        try { r = JSON.parse(fs.readFileSync(file, "utf8")); }
        catch { console.error(`pr-review: the ${name} run gave no result (exit ${status})`); process.exit(1); }
        if (r.is_error || r.subtype !== "success" || status !== "0") {
            console.error(`pr-review: the ${name} run failed (exit ${status}, ${r.subtype}): ${String(r.result || "").slice(0, 500)}`);
            process.exit(1);
        }
        const models = Object.keys(r.modelUsage || {});
        if (!models.length || models.some((m) => m !== model)) {
            console.error(`pr-review: the ${name} run used ${models.join(", ") || "no model it reported"}, not only the pin ${model}. Pin the full model ID, as these names show it, not an alias.`);
            process.exit(1);
        }
        fs.writeFileSync(out, String(r.result || "").trim());
        const cost = typeof r.total_cost_usd === "number" ? `$${r.total_cost_usd.toFixed(2)}` : "cost unknown";
        console.log(`pr-review: ${name} run done, ${model}, ${cost}`);
    ' "$tmp/$name.json" "$model" "$name" "$status" "$tmp/$name.txt" || exit 1
}

# 1. The code review posts its findings as inline comments.
printf '/code-review %s --comment %s\n' "$effort" "$pr" > "$tmp/code.prompt"
run code "Bash(gh:*)" "Bash(git:*)" Read Grep Glob Agent Skill
inline=$(( $(pull d.review_comments) - before ))

# 2. The broad review returns text; this script posts it.
cat > "$tmp/broad.prompt" <<EOF
You are reviewing pull request #$pr in this repository. Read the change with \`gh pr diff $pr\`
and \`gh api repos/{owner}/{repo}/pulls/$pr\`, and read any files you need. A separate review
already posts line-level bug findings, so do not repeat them line by line. Look at the change
as a whole: does it do what its description says, does it fit the design and the rules in
CLAUDE.md (if there is one), are tests and docs updated where they should be, and is anything
missing. Do not post anything to GitHub, edit files, push, approve or merge. Reply with only
the review text in Markdown, ready to post as one pull request comment: a one-line verdict
first, then the points, most important first. If you find nothing, say so in one line.
EOF
if [[ "$kind" == final ]]; then
    # Only trusted voices reach the run: owners, members, collaborators and bots.
    get "repos/{owner}/{repo}/pulls/$pr/comments" "$tmp/inline.json"
    node -e '
        const fs = require("fs");
        const [inline, issue] = process.argv.slice(1).map((f) => JSON.parse(fs.readFileSync(f, "utf8")));
        const trusted = (c) => ["OWNER", "MEMBER", "COLLABORATOR"].includes(c.author_association)
            || (c.user && c.user.type === "Bot");
        const who = (c) => `${c.user ? c.user.login : "?"} (${c.author_association})`;
        const out = ["", "This is the final review. The author has answered the first review.",
            "Check that each answer holds and that the fixes are sound; do not raise again what",
            "was answered well. Below are the threads and comments so far, from trusted people only.", ""];
        const roots = inline.filter((c) => !c.in_reply_to_id);
        for (const root of roots.filter(trusted)) {
            out.push(`### ${root.path}:${root.line || root.original_line || "?"}, ${who(root)}`, root.body.trim());
            for (const reply of inline.filter((c) => c.in_reply_to_id === root.id && trusted(c))) {
                out.push(`> Reply from ${who(reply)}:`, reply.body.trim());
            }
            out.push("");
        }
        for (const c of issue.filter(trusted)) out.push(`### Comment, ${who(c)}`, c.body.trim(), "");
        process.stdout.write(out.join("\n"));
    ' "$tmp/inline.json" "$tmp/issue.json" >> "$tmp/broad.prompt"
fi
run broad "Bash(gh:*)" "Bash(git:*)" Read Grep Glob
[[ -s "$tmp/broad.txt" ]] || die "the broad review returned no text; nothing posted"

# The summary comment, marked so the next run knows this review happened.
{
    printf '<!-- yotamake:pr-review %s -->\n' "$kind"
    if [[ "$kind" == final ]]; then
        printf '**Final review** (%s, effort %s). No further review runs on this pull request.\n\n' "$model" "$effort"
    else
        printf '**Pull request review** (%s, effort %s)\n\n' "$model" "$effort"
    fi
    cat "$tmp/broad.txt"
    printf '\n\n---\nLine comments from the code review: %s. Posted by `.claude/yotamake/pr-review.sh`.\n' "$inline"
} > "$tmp/summary.md"
url=$(gh api "repos/{owner}/{repo}/issues/$pr/comments" -F "body=@$tmp/summary.md" --jq .html_url) ||
    die "posting the summary failed"
[[ -n "$url" ]] || die "posting the summary returned no comment"
echo "pr-review: $kind review posted: $url ($inline line comments)"
