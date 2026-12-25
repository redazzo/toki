#!/usr/bin/env bash
# Tell Claude where it is at the start of a session: the branch, any active
# multi-session effort, and the session rule (ADR-0004, amendment).
# Harness-owned: install.sh refreshes it. To opt out, list this file in
# .claude/yotamake/skip and delete it.
#
#   session-context.sh [dir]   the project's SessionStart hook
#
# Claude Code adds its plain stdout to Claude's context; the person does not see it.
# It prints only what git and the files say, at most about ten lines. It needs only
# bash and git, and always exits 0.

root=$(git -C "${1:-.}" rev-parse --show-toplevel 2>/dev/null) || exit 0

# The main branch, read as pre-edit-main-branch.sh reads it: main-branch in
# .claude/yotamake/project.conf, else the CLAUDE.md line; without either, both main and
# master count.
main=$(awk '{ sub(/#.*/, "") } $1 == "main-branch" && NF == 2 { print $2; exit }' "$root/.claude/yotamake/project.conf" 2>/dev/null)
[[ -n "$main" ]] ||
    main=$(sed -n '/^[-*][[:space:]]*\*\*Main branch:\*\*[[:space:]]*`\([^`]*\)`.*/{s//\1/p;q;}' "$root/CLAUDE.md" 2>/dev/null)
mains=${main:-main master}
if branch=$(git -C "$root" symbolic-ref --short -q HEAD); then
    case " $mains " in
        *" $branch "*) echo "Branch: $branch, the main branch. Cut a branch before editing." ;;
        *) echo "Branch: $branch (not the main branch, ${mains// / or })." ;;
    esac
else
    echo "Branch: none (detached HEAD at $(git -C "$root" rev-parse --short HEAD 2>/dev/null))."
fi

# A linked worktree has no .scratchpad/ of its own (it is git-ignored): parallel sessions
# share the main worktree's (ADR-0005), so list its efforts too, by full path. The main
# worktree is the first one git lists.
plans=("$root"/.scratchpad/*/plan.md "$root"/.sessions/*/plan.md)
main_tree=$(git -C "$root" worktree list --porcelain 2>/dev/null | sed -n '1s/^worktree //p')
if [[ -n "$main_tree" && "$main_tree" != "$root" ]]; then
    echo "Worktree of $main_tree; efforts in its .scratchpad/ are listed by full path."
    plans+=("$main_tree"/.scratchpad/*/plan.md)
fi

# whats_next <plan.md>: the first session that is ready, or what each one left waits for. This
# is the ready rule of the plugin's hooks/plan.mjs (ADR-0021), again in awk because this script
# must work without the plugin. The plugin's scripts/test-status.sh compares the two answers.
whats_next() {
    awk '
    function trim(s) { gsub(/^[ \t]+|[ \t]+$/, "", s); return s }
    function unwrap(s) { s = trim(s); return s ~ /^\(.*\)$/ ? substr(s, 2, length(s) - 2) : s }
    # Drops the comments from a line; one left open goes on in the next line.
    function strip(s,    out, i) {
        while (s != "") {
            i = index(s, comment ? "-->" : "<!--")
            if (!comment) out = out (i ? substr(s, 1, i - 1) : s)
            if (!i) break
            s = substr(s, i + (comment ? 3 : 4))
            comment = !comment
        }
        return out
    }
    # The status is the last `...` after a dash that starts with a known one, else the last
    # one. The first `parked: ...` wins, and its reason runs to the end of the line.
    function heading(s,    rest, from, at, len, text, known, cut) {
        match(s, /S[0-9]+[a-z]*/)
        n++
        id[n] = substr(s, RSTART, RLENGTH)
        rest = substr(s, RSTART + RLENGTH)
        sub(/^[ \t]*(—|–|:|-)?[ \t]*/, "", rest)
        rest = "-" rest   # so that a status right after the name has its dash too
        from = 1
        while (match(substr(rest, from), /(—|–|-)[ \t]*`[^`]*`/)) {
            at = from + RSTART - 1
            len = RLENGTH
            from = at + len
            text = substr(rest, at, len)
            sub(/^[^`]*`/, "", text)
            sub(/`$/, "", text)
            if (text ~ /^parked:/) {
                status[n] = "parked"
                note[n] = substr(rest, at)
                sub(/^[^`]*`parked:/, "", note[n])
                gsub(/`/, "", note[n])
                gsub(/[ \t]+/, " ", note[n])
                note[n] = trim(note[n])
                cut = at
                break
            }
            if (match(text, /^(todo|in progress|waiting for review|parked|done|skipped)/) &&
                substr(text, RLENGTH + 1) !~ /^[A-Za-z0-9_]/) {
                known = 1
                status[n] = substr(text, 1, RLENGTH)
                text = substr(text, RLENGTH + 1)
                sub(/^[ \t:]+/, "", text)
                note[n] = trim(unwrap(text) " " unwrap(substr(rest, from)))
                cut = at
            } else if (!known) {
                status[n] = text
                cut = at
            }
        }
        title[n] = trim(cut ? substr(rest, 2, cut - 2) : substr(rest, 2))
    }
    # Text that is not a name stays as it is, so it blocks the session and shows as the reason.
    function needs(s,    list, i, count) {
        sub(/^[ \t*-]*Needs:/, "", s)
        gsub(/[*`]/, "", s)
        gsub(/\([^)]*\)/, "", s)
        gsub(/ and |&|;/, ",", s)
        count = split(s, list, ",")
        for (i = 1; i <= count; i++) {
            s = list[i]
            gsub(/^[ \t]+|[ \t.]+$/, "", s)
            if (s != "" && s !~ /^(—|–|-)$/ && tolower(s) !~ /^none([^a-z0-9_]|$)/) need[n] = need[n] "," s
        }
    }
    function why(k,    list, i, count, out) {
        if (status[k] == "parked") return note[k] == "" ? "is parked, with no reason given" : "is parked: " note[k]
        if (status[k] == "waiting for review") return "waits for its review"
        if (status[k] == "in progress" && note[k] ~ /worktree/) return "is in progress in another worktree"
        if (status[k] == "") return "has no status"
        if (status[k] != "todo" && status[k] != "in progress") return "has an unknown status (" status[k] ")"
        count = split(substr(need[k], 2), list, ",")
        for (i = 1; i <= count; i++) {
            if (!(list[i] in open)) out = out ", " list[i] " (not in the plan)"
            else if (open[list[i]]) out = out ", " list[i]
        }
        return out == "" ? "" : "needs " substr(out, 3)
    }
    { sub(/\r$/, "") }
    !comment && /^[ \t]*(```|~~~)/ { fenced = !fenced }
    fenced { next }
    # A heading of a session always counts, so a comment nobody closed cannot hide a session.
    /^##[ \t]+S[0-9]+[a-z]*([^A-Za-z0-9_]|$)/ {
        comment = 0
        line = strip($0)
        if (comment) { line = $0; comment = 0 }
        heading(line)
        section = 1
        next
    }
    {
        line = strip($0)
        if (line ~ /^##?[ \t]/) section = 0
        else if (section && line ~ /^[ \t*-]*Needs:/) needs(line)
    }
    END {
        for (k = 1; k <= n; k++) open[id[k]] += (status[k] != "done" && status[k] != "skipped")
        for (k = 1; k <= n; k++) {
            if (status[k] == "done" || status[k] == "skipped") continue
            reason = why(k)
            if (reason == "") { print "next is " id[k] (title[k] == "" ? "" : " — " title[k]); exit }
            blocked = blocked "; " id[k] " " reason
        }
        print (blocked == "" ? "every session is done; close-out is next" : "nothing is ready: " substr(blocked, 3))
    }' "$1"
}

# Active efforts: each folder with a plan.md, and what comes next in it.
efforts=()
for plan in "${plans[@]}"; do
    [[ -f "$plan" ]] || continue
    folder=${plan#"$root"/}
    folder=${folder%/plan.md}
    efforts+=("  $folder: $(whats_next "$plan")")
done
if [[ ${#efforts[@]} -gt 0 ]]; then
    echo "Multi-session efforts (to resume, read <folder>/README.md):"
    printf '%s\n' "${efforts[@]:0:5}"
    [[ ${#efforts[@]} -gt 5 ]] && echo "  and $(( ${#efforts[@]} - 5 )) more"
fi

echo "Every change to code, tests or docs runs as a session (yotamake:simple-session, or yotamake:multi-session), except a small one that yotamake:without-harness covers, where CLAUDE.md allows it. Without those skills, see CLAUDE.md, \"How to work here\"."
exit 0
