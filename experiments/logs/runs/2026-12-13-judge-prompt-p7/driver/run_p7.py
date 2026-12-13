"""Run every check of the p7 test, both arms, unattended.

The entry: experiments/logs/2026-12-13-judge-prompt-p7.md.

    uv run python -I experiments/logs/runs/2026-12-13-judge-prompt-p7/driver/run_p7.py
    ... run_p7.py --dry-run               # print every job's command and state; run nothing
    ... run_p7.py --only 'R1/p6/run1'     # run a subset (fnmatch patterns, repeatable)

Adapted from the p6 replay's `run_trials.py` and the trial repeat's `run_repeat.py`. Jobs:
R1 to R4, K1 and K2, three runs per arm, and each M check of `../mirrors.json` once per arm
(R3's check is not run again for M: M reads it from R3's first run). Every job is one
`uv run toki check ... --json`, run from the worktree of `main` pinned at `PINNED_COMMIT`,
with a toki home of its own under `HOMES`, so no run reuses another's verdicts. A `p7` job is
refused while `mirrors.json` is missing.

Each job writes `out/<item>/<arm>/<run>/`: `check.json` (stdout) and `check.err` (stderr),
then its exports: `run/` (a copy of the saved run, `findings.json` with the `not_similar`
findings and `run.json` among it), `events.json` (the store's outcome events, stage 8's
`dropped_by_guardrail` included) and `verdicts.json` (every judged pair's judgement).
Resumable: a job whose `check.json` has status `ok` (`not_checked`, `nothing_to_index`) is
not run again. A job whose output names a usage or rate limit, or that fails otherwise, is
retried after `WAIT` seconds, up to `TRIES` times; exit 2 with no limit named is a bad command
and is not retried. A check that fails open for another reason is retried once after every
other job, as the repeat did. Retries keep the job's home. Jobs run one at a time.
`out/status.json` holds each job's state after every job (`ok`, `failed_open`, `failed`,
`bad command`, `bad clone`, `refused`, `todo`), and `out/driver.log` the log.
"""

import argparse
import fcntl
import fnmatch
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
RUN = HERE.parent
CONFIGS = RUN / "configs"
MIRRORS = RUN / "mirrors.json"
OUT = RUN / "out"
HOMES = Path.home() / ".local/share/toki/p7-test"
PINNED = Path.home() / "Projects/toki-p7-pinned"
PINNED_COMMIT = "cfcc3ad87606bc119d8461418ff0dbdc175e4719"
TRIALS = Path.home() / "Projects/trials"
TRIALS_FR = Path.home() / "Projects/trials-fr"
# The system texts' SHA-256, as the entry's Arms table gives them.
PROMPTS = {
    "p6": "7509d50f32bf48acf271df61aac77a75e650a28fef196652eef7d34a96668ee2",
    "p7": "1fc0f3b33ad1887f6da7c12af62dc078f8330d54e639876c445d5e961a05e6ff",
}
ARMS = tuple(PROMPTS)
RUNS = 3
TRIES = 8
WAIT = 1800  # seconds between tries: a usage limit resets within hours
TIMEOUT = 3 * 3600  # one try of one check, index build included
LIMIT = re.compile(r"usage limit|rate limit|limit reached|429|overloaded", re.I)
DONE = ("ok", "not_checked", "nothing_to_index")


@dataclass(frozen=True)
class Item:
    """A case of the entry: its clone, its config's name, and the check (None: uncommitted
    work against the clone's `main`, whose diff must still be `fix`'s)."""

    name: str
    clone: Path
    config: str
    commits: tuple[str, str] | None = None
    fix: str | None = None


ITEMS = (
    Item("R1", TRIALS_FR / "E2", "redis-py", fix="7339c87e4de82d7000306eeb76a4d4d8ae8a4c1d"),
    Item(
        "R2",
        TRIALS / "hono",
        "hono",
        ("e3bf8c8913a707e49f374575bdf6c88f0ec7e3f6", "38f756dd92e95729ae9f167e5a3eec655b15ea67"),
    ),
    Item(
        "R3",
        TRIALS / "query",
        "query",
        ("3f10705579e82ad59c24b3da87c3b3094d510a97", "ed20b6d7541c908033acfcad92b0cd112930d1c3"),
    ),
    Item(
        "R4",
        TRIALS / "redis-py",
        "redis-py-v4",
        ("2a493975b05e2393c66d53bfe900bcc5e3787859", "5f4ded8294b8d8413a1479ea70012af3a5bbd149"),
    ),
    Item("K1", TRIALS_FR / "K1", "redis-py", fix="a4b71929e1d252cd0a6c736968357a6ce2392b38"),
    Item("K2", TRIALS_FR / "K2", "redis-py", fix="510586d3ab27a0877b9834da66f33203cf214e6b"),
)


@dataclass(frozen=True)
class Job:
    key: str  # <item>/<arm>/<run>
    item: Item
    arm: str

    @property
    def out(self) -> Path:
        return OUT / self.key

    @property
    def home(self) -> Path:
        return HOMES / self.key.replace("/", "-")

    @property
    def cmd(self) -> list[str]:
        it = self.item
        cmd = ["uv", "run", "toki", "check", "-C", str(it.clone)]
        cmd += ["--config", str(CONFIGS / f"{it.config}-{self.arm}.toml"), "--home", str(self.home)]
        cmd += ["--commits", "..".join(it.commits)] if it.commits else ["--main", "main"]
        return [*cmd, "--json"]


def mirror_items() -> list[Item]:
    """M's checks: those of `mirrors.json` with a kept pair, less R3's (F7)."""
    r3 = next(i for i in ITEMS if i.name == "R3").commits
    items = []
    for c in json.loads(MIRRORS.read_text())["checks"]:
        commits = (c["base"], c["head"])
        if c["in_m"] and commits != r3:
            name = f"M-{c['project']}-{c['head'][:9]}"
            items.append(Item(name, Path(c["clone"]), c["config"], commits))
    return items


def jobs() -> list[Job]:
    """Every job, in the order run: each run of R and K with its arms side by side, then M."""
    out = [
        Job(f"{it.name}/{arm}/run{n}", it, arm)
        for n in range(1, RUNS + 1)
        for it in ITEMS
        for arm in ARMS
    ]
    if MIRRORS.exists():
        out += [Job(f"{it.name}/{arm}/run1", it, arm) for it in mirror_items() for arm in ARMS]
    return out


_LOG: Path | None = None


def log(msg: str) -> None:
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    if _LOG is not None:
        with _LOG.open("a") as f:
            f.write(line + "\n")


def git(clone: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(clone), *args], capture_output=True, text=True, check=True
    ).stdout


def state(job: Job) -> str:
    """`ok`, `failed_open` or `failed`, from the job's `check.json`."""
    try:
        status = json.loads((job.out / "check.json").read_text()).get("status")
    except (OSError, ValueError):
        return "failed"
    return "ok" if status in DONE else "failed_open" if status == "failed_open" else "failed"


def clone_problem(item: Item) -> str | None:
    """Why an uncommitted item's clone no longer holds its fix and nothing else, or None."""
    if item.fix is None:
        return None
    if git(item.clone, "ls-files", "--others", "--exclude-standard").strip():
        return "untracked files would join the check"
    fix = git(TRIALS / "redis-py", "diff", "--full-index", f"{item.fix}^", item.fix)
    if git(item.clone, "diff", "--full-index") != fix:
        return f"the working tree's diff is not {item.fix[:8]}'s"
    return None


def export(job: Job) -> None:
    """Copy the saved run, and dump the store's events and verdicts, into the job's folder."""
    doc = json.loads((job.out / "check.json").read_text())
    if doc.get("run_dir"):
        dest = job.out / "run"
        shutil.rmtree(dest, ignore_errors=True)
        shutil.copytree(doc["run_dir"], dest)
    events: list[dict[str, Any]] = []
    verdicts: list[dict[str, Any]] = []
    for store in sorted(job.home.glob("**/store.sqlite")):
        where = str(store.relative_to(job.home))
        conn = sqlite3.connect(f"{store.as_uri()}?mode=ro", uri=True)
        try:
            for seq, kind, at, data in conn.execute(
                "SELECT seq, type, logged_at, data FROM events ORDER BY seq"
            ):
                events.append(
                    {"store": where, "seq": seq, "type": kind, "at": at, "data": json.loads(data)}
                )
            for pair, version, judgement in conn.execute(
                "SELECT pair_fingerprint, config_version, judgement FROM verdicts"
            ):
                verdicts.append(
                    {
                        "store": where,
                        "pair_fingerprint": pair,
                        "config_version": version,
                        "judgement": json.loads(judgement),
                    }
                )
        finally:
            conn.close()
    (job.out / "events.json").write_text(json.dumps(events, indent=1) + "\n")
    (job.out / "verdicts.json").write_text(json.dumps(verdicts, indent=1) + "\n")


def run_job(job: Job, last_try: bool = False) -> str:
    """Run one job until ok, failed open (with no limit named), or out of tries; `last_try`
    runs it once more."""
    job.out.mkdir(parents=True, exist_ok=True)
    out, err = job.out / "check.json", job.out / "check.err"
    for attempt in range(1, (1 if last_try else TRIES) + 1):
        problem = clone_problem(job.item)
        if problem:
            log(f"{job.key}: bad clone ({problem}); not run")
            return "bad clone"
        label = "retry after failing open" if last_try else f"try {attempt}"
        log(f"run {job.key} ({label}): {' '.join(job.cmd[2:])}")
        t = time.time()
        with out.open("w") as o, err.open("w") as e:
            try:
                code = subprocess.run(
                    job.cmd, stdout=o, stderr=e, cwd=PINNED, env=pinned_env(), timeout=TIMEOUT
                )
                exit_code: int | str = code.returncode
            except subprocess.TimeoutExpired:
                exit_code = "timeout"
        got = state(job)
        text = out.read_text() + err.read_text()
        limited = bool(LIMIT.search(text))
        named = " (limit named)" if limited else ""
        log(f"  exit {exit_code} in {time.time() - t:.0f}s, {got}{named}")
        if got == "ok" or (got == "failed_open" and not limited):
            export(job)
            return got
        if exit_code == 2 and not limited:
            return "bad command"  # a missing commit or bad config: retrying will not help
        if attempt < (1 if last_try else TRIES):
            log(f"  waiting {WAIT}s ({'limit' if limited else 'failure'})")
            time.sleep(WAIT)
    if (job.out / "check.json").exists() and state(job) == "failed_open":
        export(job)
        return "failed_open"
    return "failed"


def pinned_env() -> dict[str, str]:
    """This environment less the virtual environment the driver may run in, so `uv run`
    uses the pinned worktree's own."""
    return {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}


def preflight() -> str | None:
    """Why the pinned worktree is not the code the entry runs, or None."""
    if not PINNED.is_dir():
        return f"no worktree at {PINNED}"
    if git(PINNED, "rev-parse", "HEAD").strip() != PINNED_COMMIT:
        return f"{PINNED} is not at {PINNED_COMMIT}"
    if git(PINNED, "status", "--porcelain", "--untracked-files=no").strip():
        return f"{PINNED} has changes"
    code = "from toki.adapters.claude_judge import system_prompt as s;import hashlib,json;"
    code += f"print(json.dumps({{p: hashlib.sha256(s(p).encode()).hexdigest() for p in {ARMS}}}))"
    got = subprocess.run(
        ["uv", "run", "python", "-c", code],
        capture_output=True,
        text=True,
        cwd=PINNED,
        env=pinned_env(),
    )
    if got.returncode or json.loads(got.stdout) != PROMPTS:
        return f"the pinned prompts' SHA-256 are not the entry's: {got.stdout or got.stderr}"
    return None


def main() -> int:
    global _LOG, OUT, HOMES
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--dry-run", action="store_true", help="print each job; run nothing")
    ap.add_argument("--only", action="append", default=[], help="fnmatch pattern on job keys")
    ap.add_argument("--out", type=Path, help="write outputs here instead (a smoke test)")
    ap.add_argument("--homes", type=Path, help="make the toki homes here instead (a smoke test)")
    args = ap.parse_args()
    OUT = args.out.resolve() if args.out else OUT
    HOMES = args.homes.resolve() if args.homes else HOMES
    todo = jobs()
    if args.only:
        todo = [j for j in todo if any(fnmatch.fnmatch(j.key, p) for p in args.only)]
        if not todo:
            print(f"no job matches {args.only}", file=sys.stderr)
            return 1
    if args.dry_run:
        print(f"mirrors.json: {'present' if MIRRORS.exists() else 'MISSING: p7 jobs refused'}")
        print(f"pinned worktree: {preflight() or 'ok'}")
        for it in ITEMS:
            print(f"clone of {it.name}: {clone_problem(it) or 'ok'}")
        for j in todo:
            got = state(j) if (j.out / "check.json").exists() else "todo"
            print(f"{j.key}  [{got}]  (cd {PINNED} && {' '.join(j.cmd)})")
        print(f"{len(todo)} jobs; out {OUT}; homes {HOMES}")
        return 0
    OUT.mkdir(parents=True, exist_ok=True)
    lock = (OUT / "driver.lock").open("w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print(f"another driver is running on {OUT}", file=sys.stderr)
        return 1
    _LOG = OUT / "driver.log"
    problem = preflight()
    if problem:
        log(f"stopped: {problem}")
        return 1
    (OUT / "jobs.json").write_text(
        json.dumps(
            [
                {"key": j.key, "arm": j.arm, "pinned": PINNED_COMMIT, "cmd": j.cmd} | asdict(j.item)
                for j in todo
            ],
            indent=1,
            default=str,
        )
        + "\n"
    )
    status_file = OUT / "status.json"
    status: dict[str, str] = {j.key: "todo" for j in todo}
    if status_file.exists():
        status.update(json.loads(status_file.read_text())["jobs"])

    def save(finished: bool = False) -> None:
        status_file.write_text(
            json.dumps(
                {"finished": finished, "updated": f"{datetime.now():%F %T}", "jobs": status},
                indent=1,
            )
            + "\n"
        )

    mirrors = hashlib.sha256(MIRRORS.read_bytes()).hexdigest() if MIRRORS.exists() else None
    log(f"{len(todo)} jobs; pinned {PINNED_COMMIT[:9]}; homes {HOMES}; mirrors.json {mirrors}")
    for job in todo:
        if state(job) == "ok":
            if not (job.out / "verdicts.json").exists():
                export(job)
            status[job.key] = "ok"
        elif job.arm == "p7" and mirrors is None:
            log(f"{job.key}: refused, mirrors.json is missing")
            status[job.key] = "refused"
        else:
            status[job.key] = run_job(job)
        save()
    for job in todo:
        if status[job.key] == "failed_open":
            status[job.key] = run_job(job, last_try=True)
            save()
    save(finished=True)
    counts = {v: list(status.values()).count(v) for v in sorted(set(status.values()))}
    log("all jobs finished: " + json.dumps(counts))
    return 0


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUNBUFFERED", "1")
    sys.exit(main())
