#!/usr/bin/env bash
# The push guard: decides whether a `git push` by Claude needs the user's yes, when the project's
# Autonomy line says one approval reaches a pull request (ADR-0022, items 5 to 9).
#
#   .claude/yotamake/push-guard.sh approve <branch>    record the user's approval of a branch
#   .claude/yotamake/push-guard.sh revoke [<branch>]   remove it, or every one
#   .claude/yotamake/push-guard.sh show                print the approvals
#   .claude/yotamake/push-guard.sh                     the PreToolUse hook for Bash: reads the call
#                                                      on stdin
#
# Harness-owned: the installer refreshes it. It needs only bash, git and Node, not the plugin.
#
# The approvals are in yotamake-approval in the worktree's git directory, a line for each branch:
# the branch, a tab, and the time. approve refuses (exit 1) when autonomy in
# .claude/yotamake/project.conf is not pr, for a branch that does not exist, and for the main
# branch. Wrong usage exits 2.
#
# As a hook it never refuses. It exits 0 and prints nothing, or one JSON object that says "ask"
# or "allow". With autonomy pr, a plain push of an approved branch goes ahead, and any other push,
# and `gh pr merge`, asks. Otherwise it asks about a push only when .claude/settings.json has no
# rule for one. When in doubt, it asks. The hook's command in .claude/settings.json asks by
# itself when this script is missing or fails.
#
# It guards against mistakes, not bad faith: an alias, a script that pushes and GitHub's API get
# past it.
set -uo pipefail

guard() {
    node - "$@" 3<&0 <<'EOF'
const fs = require("fs");
const path = require("path");
const { execFileSync } = require("child_process");
const [action, branchArg, ...extra] = process.argv.slice(2);

// git(dir, ...args): its output. Throws when git fails.
const git = (dir, ...args) => execFileSync("git", ["-C", dir, ...args],
    { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"], maxBuffer: 1 << 26 }).replace(/\n$/, "");
const tryGit = (...args) => { try { return git(...args); } catch { return null; } };
// readFile(file): its text, or "" when there is none. Any other failure throws.
const readFile = (file) => {
    try { return fs.readFileSync(file, "utf8"); } catch (e) { if (e.code === "ENOENT") return ""; throw e; }
};

// fact(root, key): its one-word value in project.conf, or undefined (ADR-0008).
const fact = (root, key) => readFile(path.join(root, ".claude/yotamake/project.conf")).split("\n")
    .map((l) => l.replace(/#.*/, "").trim().split(/\s+/)).find((w) => w.length === 2 && w[0] === key)?.[1];
// mainBranches(root): project.conf's main branch. Without one: main, master and CLAUDE.md's.
const mainBranches = (root) => {
    const conf = fact(root, "main-branch");
    if (conf) return [conf];
    const line = readFile(path.join(root, "CLAUDE.md")).match(/^[-*]\s*\*\*Main branch:\*\*\s*`([^`]*)`/m);
    return ["main", "master", ...(line ? [line[1]] : [])];
};
const branchExists = (root, b) => tryGit(root, "show-ref", "--verify", `refs/heads/${b}`) !== null;
const approvalFile = (root) => path.resolve(root, git(root, "rev-parse", "--git-path", "yotamake-approval"));
const approvals = (file) => readFile(file).split("\n").filter(Boolean).map((l) => l.split("\t"));

// --- The command a push may run without a question -------------------------------------------

// One word that means the same to every shell: plain characters, or a quoted string in which
// nothing is expanded.
const W = String.raw`(?:[\w./@%+:,-]+|'[^'\n]*'|"[^"$\x60\\!\n]*")`;
const S = "[ \\t]+";
const PLAIN = new RegExp(`^\\s*(?:cd${S}(${W})[ \\t]*&&[ \\t]*)?git(?:${S}-C${S}(${W}))?${S}push((?:${S}${W})*?)` +
    `(?:${S}2>&1)?(?:[ \\t]*\\|[ \\t]*(?:tail|head)${S}(?:-|-n[ \\t]*)\\d+)?\\s*$`);
const unquote = (w) => w.replace(/^(['"])(.*)\1$/, "$2");
const OPTIONS = ["-u", "--set-upstream", "-v", "--verbose", "-q", "--quiet", "--progress", "--porcelain"];

// objection(command, call, project): why this push must ask, or null when it is a plain push of
// an approved branch.
const objection = (command, call, project) => {
    const m = PLAIN.exec(command);
    if (!m) return "this is not a plain push alone in its Bash call. Push with `git push -u <remote> <branch>` and nothing else in the call";
    const odd = Object.keys(process.env).find((k) => /^GIT_(DIR|WORK_TREE|COMMON_DIR|NAMESPACE)$/.test(k));
    if (odd) return `${odd} is set, so git may push from another repository`;

    let dir = call.cwd;
    if (typeof dir !== "string" || !path.isAbsolute(dir)) return "the folder it runs in is not known";
    if (m[1]) {
        const to = unquote(m[1]);
        if (!to || to.startsWith("-") || (process.env.CDPATH && !/^[./]/.test(to))) return `it is not clear where cd ${to} goes`;
        dir = path.resolve(dir, to);
    }
    // -C is resolved by git itself, as the push will resolve it.
    const root = m[2] ? git(dir, "-C", unquote(m[2]), "rev-parse", "--show-toplevel") : git(dir, "rev-parse", "--show-toplevel");
    const common = (d) => fs.realpathSync(path.resolve(d, git(d, "rev-parse", "--git-common-dir")));
    if (common(root) !== common(git(project, "rev-parse", "--show-toplevel"))) return `${root} is not this project's repository`;
    if (fact(root, "autonomy") !== "pr") return `autonomy is not pr in ${root}`;

    const words = (m[3].match(new RegExp(W, "g")) || []).map(unquote);
    const option = words.find((w) => w.startsWith("-") && !OPTIONS.includes(w));
    if (option) return `the option ${option} needs your yes`;
    const [remote, refspec, ...more] = words.filter((w) => !w.startsWith("-"));
    if (more.length) return "it pushes more than one branch or tag";

    const head = tryGit(root, "symbolic-ref", "-q", "HEAD")?.replace(/^refs\/heads\//, "");
    const [from, to = from] = (refspec ?? "HEAD").split(/:(.*)/s);
    const branch = [undefined, "HEAD"].includes(refspec) ? head : to;
    if (!branch) return refspec ? `${refspec} is not a plain branch name` : "no branch is checked out";
    if (from === "HEAD" && head !== branch) return `HEAD is not the branch ${branch}`;
    if (from !== "HEAD" && from !== branch) return `it pushes ${from} to another branch, ${branch}`;
    if ([project, root].some((r) => mainBranches(r).includes(branch))) return `${branch} is the main branch`;
    if (!approvals(approvalFile(root)).some(([b]) => b === branch)) return `the branch ${branch} is not approved in this worktree`;
    if (branch === "HEAD" || !branchExists(root, branch)) return `there is no local branch ${branch}`;
    if (tryGit(root, "show-ref", "--verify", `refs/tags/${branch}`) !== null) return `a tag is also named ${branch}`;

    // The last value of each setting. git prints one with no "=" without a value: it means true.
    const config = new Map(git(root, "config", "--list", "-z").split("\0").filter(Boolean).map((e) => {
        const [key, value = "true"] = e.split(/\n(.*)/s);
        return [key, value];
    }));
    const set = (key) => config.get(key);
    const usual = set(`branch.${branch}.pushremote`) ?? set("remote.pushdefault") ?? set(`branch.${branch}.remote`) ?? "origin";
    if (remote !== undefined && remote !== usual) return `${remote} is not the remote git uses for ${branch}, ${usual}`;
    if (!set(`remote.${usual}.url`)) return `${usual} is not a remote of this repository`;
    const off = [undefined, "false", "no", "off", "0", ""];
    const redirects = [
        ["push.default", [undefined, "simple", "current"]],
        [`remote.${usual}.push`, [undefined]],
        [`remote.${usual}.mirror`, [undefined]],
        ["push.followtags", off],
        ["push.pushoption", [undefined]],
        ["push.recursesubmodules", [undefined, "no", "check"]],
        ["submodule.recurse", off],
    ].find(([key, fine]) => !fine.includes(set(key)));
    if (redirects) return `git's setting ${redirects[0]} changes what a push sends`;

    // The same lines as skipReasons in the plugin's steps.mjs.
    if (git(root, "rev-list", "-1", "-i", "-E", "--grep=^Review-skipped:[[:space:]]*checkpoint", `refs/heads/${branch}`, "--not", `--remotes=${usual}`)) {
        return `${branch} still holds checkpoint commits, which are never pushed. Squash and review them first`;
    }
    return null;
};

// --- Finding a push in any other command -----------------------------------------------------

// commandsIn(src): every simple command in src as a list of words, those inside $(…), backticks
// and <(…) too. A word is its text and whether the shell would fill it in. With asText, src is
// text in which only $ and backticks count, such as a heredoc. Throws when it cannot be read.
const commandsIn = (src, asText = false) => {
    const found = [];
    const heredocs = [];
    let i = 0;
    const unreadable = () => { throw new Error("unreadable"); };
    // expansion(quoted): read past what starts at src[i], a $ or a backtick.
    const expansion = (quoted) => {
        if (src[i] === "`") {
            let inner = "";
            for (i++; src[i] !== "`"; i++) {
                if (i >= src.length) unreadable();
                if (src[i] === "\\" && (/[$`\\]/.test(src[i + 1]) || (quoted && src[i + 1] === "\""))) i++;
                inner += src[i];
            }
            i++;
            found.push(...commandsIn(inner));
        } else if (src.startsWith("$((", i)) { i++; arithmetic(); }
        else if (src[i + 1] === "(") { i += 2; list(")"); }
        else if (src[i + 1] === "{") { i += 2; text("}", quoted); }
        else if (src[i + 1] === "'" && !quoted) {   // $'…', where \' does not end it
            for (i += 2; src[i] !== "'"; i += src[i] === "\\" ? 2 : 1) if (i >= src.length) unreadable();
            i++;
        } else i++;
    };
    // arithmetic(): read past the ((…)) at src[i], where << shifts and starts no heredoc.
    const arithmetic = () => {
        i += 2;
        for (let depth = 0; depth > 0 || src[i] !== ")"; ) {
            if (i >= src.length) unreadable();
            if (src[i] === "$" || src[i] === "`") { expansion(true); continue; }
            depth += { "(": 1, ")": -1 }[src[i++]] ?? 0;
        }
        if (src[i + 1] !== ")") unreadable();   // ((a); b), not arithmetic
        i += 2;
    };
    // text(stop, quoted): read to the stop character, or to the end when there is none.
    const text = (stop, quoted) => {
        for (;;) {
            if (i >= src.length) { if (stop) unreadable(); return; }
            const c = src[i];
            if (c === stop) { i++; return; }
            if (c === "\\") i += 2;
            else if (c === "$" || c === "`") expansion(quoted);
            else if (c === "\"" && stop === "}") { i++; text("\"", true); }
            else if (c === "'" && !quoted) i = src.indexOf("'", i + 1) + 1 || unreadable();
            else i++;
        }
    };
    // list(stop): read commands to the closing parenthesis, or to the end.
    const list = (stop) => {
        let words = [];
        let word = null;
        let target = null;          // the next word is a redirection's: "file" or a heredoc
        let inCase = false;
        const add = (t, dynamic = false) => { word = { t: (word?.t ?? "") + t, dynamic: dynamic || (word?.dynamic ?? false) }; };
        const endWord = () => {
            if (word && !target) words.push(word);
            else if (word) {
                if (target !== "file") heredocs.push({ ...target, end: word.t });
                target = null;
            }
            word = null;
        };
        const endCommand = () => {
            endWord();
            target = null;
            if (words[0]?.t === "case") inCase = true;
            if (words[0]?.t === "esac") inCase = false;
            if (words.length) found.push(words);
            words = [];
        };
        for (;;) {
            if (i >= src.length) { if (stop) unreadable(); endCommand(); return; }
            const c = src[i];
            const from = i;
            if (c === "\\") {
                if (src[i + 1] !== "\n") add(src[i + 1] ?? "");
                i += 2;
            } else if (c === "'") {
                i = src.indexOf("'", i + 1) + 1 || unreadable();
                add(src.slice(from + 1, i - 1));
            } else if (c === "\"") {
                i++;
                text("\"", true);
                const raw = src.slice(from + 1, i - 1);
                if (target) target.quoted = true;
                add(raw.replace(/\\\n/g, "").replace(/\\(["\\$`])/g, "$1"), /(^|[^\\])(\\\\)*[$`]/.test(raw));
            } else if (c === "$" || c === "`") {
                expansion(false);
                add(src.slice(from, i), true);
            } else if (c === "#" && word === null) {
                while (i < src.length && src[i] !== "\n") i++;
            } else if (c === "\n") {
                endCommand();
                i++;
                for (const h of heredocs.splice(0)) {
                    const body = [];
                    while (i < src.length) {
                        const eol = src.indexOf("\n", i) < 0 ? src.length : src.indexOf("\n", i);
                        const line = src.slice(i, eol);
                        i = eol + 1;
                        if ((h.tabs ? line.replace(/^\t+/, "") : line) === h.end) break;
                        body.push(line);
                    }
                    if (!h.quoted) found.push(...commandsIn(body.join("\n"), true));
                }
            } else if (/\s/.test(c)) {
                endWord();
                i++;
            } else if (/^[<>]\(/.test(src.slice(i, i + 2))) {
                i += 2;
                list(")");
                add(src.slice(from, i), true);
            } else if (/^(&>|<|>)/.test(src.slice(i, i + 2))) {
                if (word && /^(\d+|\{\w+\})$/.test(word.t)) word = null;   // the 2 of 2>&1
                endWord();
                const op = /^(&>>?|<<<|<<-?|<>|[<>]&|>>|>\||[<>])/.exec(src.slice(i))[0];
                i += op.length;
                target = op === "<<" || op === "<<-" ? { tabs: op === "<<-", quoted: /^[ \t]*[\\'"]/.test(src.slice(i)) } : "file";
            } else if (c === "(") {
                endCommand();
                if (src[i + 1] === "(") arithmetic();
                else { i++; list(")"); }
            } else if (c === ")") {
                endCommand();
                i++;
                if (stop && inCase) unreadable();   // a case pattern, not the end
                if (stop) return;
            } else {
                if (/[;&|]/.test(c)) endCommand();
                else add(c, /[*?[{]/.test(c));
                i++;
            }
        }
    };
    if (asText) text(null, true); else list(null);
    return found;
};

const assignment = /^[A-Za-z_]\w*\+?=/;
const LEAD = new Set(["{", "!", "if", "then", "elif", "else", "do", "while", "until", "time"]);
const SHELL = /^((ba|da|z|k|a)?sh|source|\.)$/;
// Commands that run a string they are given.
const RUNS_TEXT = new Set(["env", "ssh", "watch", "su", "script", "parallel", "flock", "tmux", "screen", "trap", "alias", "submodule", "rebase", "bisect"]);
const GIT_VALUE = ["-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env", "--attr-source", "--super-prefix"];

// holds(src): what a command holds: { push, merge }. A command that cannot be read holds a push
// when it has the words git and push, and a merge when it has gh and merge, in any case: $GIT too.
const holds = (src) => {
    let push = false, merge = false, unsure = false;
    const script = (s) => { for (const words of commandsIn(s)) command(words); };
    // command(words): note what a simple command runs. Any word may be the start of the command
    // that another one runs (sudo, xargs, find -exec, …), so each git, gh and shell counts.
    const command = (words, wrapper = "") => {
        while (words.length && (assignment.test(words[0].t) || LEAD.has(words[0].t))) words = words.slice(1);
        if (!words.length) return;
        const rest = words.slice(1);
        const name = words[0].t.replace(/^.*\//s, "");
        if (words[0].dynamic && !/^[[?*]+$/.test(name)) unsure = true;
        if (name === "echo" || name === "printf") return;
        if (name === "git-push") push = true;
        if (name === "git") {
            let k = 0;
            for (; rest[k]?.t.startsWith("-"); k++) if (GIT_VALUE.includes(rest[k].t)) k++;
            if (rest.slice(0, k).some((w) => /alias\..*push/s.test(w.t))) push = true;
            const sub = rest[k];
            if (sub ? sub.dynamic : /^(xargs|parallel)$/.test(wrapper)) unsure = true;
            if (sub?.t === "push") push = true;
            if (/^(subtree|lfs|for-each-repo)$/.test(sub?.t) && rest.slice(k + 1).some((w) => w.t === "push")) push = true;
            if (RUNS_TEXT.has(sub?.t)) command(rest.slice(k));
            return;
        }
        if (name === "gh") {
            const own = rest.filter((w, k) => !w.t.startsWith("-") && !/^(-R|--repo)$/.test(rest[k - 1]?.t));
            if (own[0]?.t === "pr" && own[1]?.t === "merge") merge = true;
            if (own[0]?.dynamic || own[1]?.dynamic) unsure = true;
            return;
        }
        if (name === "eval") return script(rest.map((w) => w.t).join(" "));
        if (SHELL.test(name)) {
            const c = rest.findIndex((w) => /^-[A-Za-z]*c[A-Za-z]*$/.test(w.t));
            if (c >= 0) return script(rest.slice(c + 1).find((w) => !w.t.startsWith("-"))?.t ?? "");
            // No script file: it reads its commands from stdin, which is not followed.
            const file = rest.find((w, k) => !/^[-+]/.test(w.t) && !/^[-+][oO]$/.test(rest[k - 1]?.t));
            if (!file || file.dynamic || file.t.startsWith("/dev/") || rest.some((w) => w.t === "-s")) unsure = true;
            return;
        }
        if (RUNS_TEXT.has(name)) for (const w of rest) if (/\s/.test(w.t)) script(w.t.replace(/^[\w.-]+=/, ""));
        rest.forEach((w, k) => { if (/(^|\/)(git|git-push|gh|eval|(ba|da|z|k|a)?sh)$/.test(w.t)) command(rest.slice(k), name); });
    };
    try { script(src); } catch { unsure = true; }
    const has = (...names) => names.every((n) => new RegExp(`(^|\\W)${n}(\\W|$)`, "i").test(src));
    return { push: push || (unsure && has("git", "push")), merge: merge || (unsure && has("gh", "merge")) };
};

// --- The hook --------------------------------------------------------------------------------

const answer = (call) => {
    const command = call?.tool_input?.command;
    if (typeof command !== "string") return null;
    const { push, merge } = holds(command);
    if (!push && !merge) return null;
    const project = process.env.CLAUDE_PROJECT_DIR || call.cwd;
    let why;
    try {
        if (fact(project, "autonomy") !== "pr") {
            if (!push) return null;
            const rules = JSON.parse(readFile(path.join(project, ".claude/settings.json")) || "{}").permissions || {};
            if ([rules.ask, rules.deny].some((r) => Array.isArray(r) && r.includes("Bash(git push:*)"))) return null;
            return ["ask", "Autonomy is ask, but .claude/settings.json has no rule that asks about git push. Re-run the harness installer to put it back"];
        }
        if (merge) return ["ask", "merging a pull request is the user's decision"];
        why = objection(command, call, project);
    } catch { why = "a file or a git call it needs could not be read"; }
    if (why) return ["ask", why];
    // In auto mode Claude Code's classifier still reads what the push holds. In plan mode, or one
    // this does not know, Claude Code decides.
    return ["default", "acceptEdits", "dontAsk", "bypassPermissions"].includes(call.permission_mode)
        ? ["allow", "a plain push of an approved branch"] : null;
};

// --- The commands ----------------------------------------------------------------------------

const refuse = (why, code = 1) => { console.error(`push-guard: ${why}`); process.exit(code); };
const manage = () => {
    const fits = (action === "approve" && branchArg) || (action === "revoke" && branchArg !== "") ||
        (action === "show" && branchArg === undefined);
    if (!fits || extra.length) refuse("usage: push-guard.sh approve <branch> | revoke [<branch>] | show", 2);
    const root = tryGit(".", "rev-parse", "--show-toplevel");
    if (!root) refuse("not in a git repository");
    const file = approvalFile(root);
    if (action === "show") return process.stdout.write(readFile(file));
    let lines = approvals(file).filter(([b]) => branchArg !== undefined && b !== branchArg);
    if (action === "approve") {
        if (fact(root, "autonomy") !== "pr") refuse("autonomy in .claude/yotamake/project.conf is not pr, so an approval does not reach a push");
        if (!branchExists(root, branchArg)) refuse(`there is no local branch ${branchArg}`);
        if (mainBranches(root).includes(branchArg)) refuse(`${branchArg} is the main branch, which no approval covers`);
        lines = [...lines.filter(([b]) => branchExists(root, b)), [branchArg, new Date().toISOString()]];
    }
    fs.writeFileSync(`${file}.new`, lines.map((l) => `${l.join("\t")}\n`).join(""));
    fs.renameSync(`${file}.new`, file);
    console.log(`push-guard: ${action === "approve" ? "approved" : "revoked"} ${branchArg ?? "every branch"}`);
};

if (action !== undefined) manage();
else {
    const said = answer(JSON.parse(fs.readFileSync(3, "utf8")));
    if (said) {
        process.stdout.write(JSON.stringify({ hookSpecificOutput: { hookEventName: "PreToolUse",
            permissionDecision: said[0], permissionDecisionReason: `Push guard: ${said[1]}.` } }));
    }
}
EOF
}

if [[ $# -gt 0 ]]; then
    guard "$@"
    exit
fi

input=$(cat)
if out=$(printf '%s' "$input" | guard 2>/dev/null); then
    printf '%s' "$out"
    exit 0
fi
# No Node, or input it cannot read. At pr: ask about anything that may be a push or a merge.
# Otherwise ask about a push, unless the settings have the rule for it, under ask or deny.
here=${CLAUDE_PROJECT_DIR:-.}/.claude
autonomy=$(awk '{ sub(/#.*/, "") } $1 == "autonomy" && NF == 2 { print $2; exit }' "$here/yotamake/project.conf" 2>/dev/null)
push_rule() {
    tr -d '[:space:]' < "$here/settings.json" | grep -E '"(ask|deny)":\[[^]]*"Bash\(gitpush:\*\)"' >/dev/null
}
case "$(printf '%s' "$input" | tr '[:upper:]' '[:lower:]')" in
    *git*push*) if [[ "$autonomy" != pr ]] && push_rule 2>/dev/null; then exit 0; fi ;;
    *gh*merge*) [[ "$autonomy" == pr ]] || exit 0 ;;
    *) exit 0 ;;
esac
printf '%s' '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"ask","permissionDecisionReason":"Push guard: it could not read this call. It needs Node."}}'
exit 0
