"""E2: each arm's verdict on every pair search handed the judge, and why arm (b) lost hits.

    uv run python -m experiments.e2_verdicts OUT_DIR [--sample 30] [--seed 20261121]

For the sampled cases of reimpl-v1, reimpl-v2 and partial-v1, a retrieval run of arm (a)'s
config (`FlagAllJudge`, wrapped to keep the pairs it is handed) lists every pair search
hands the judge. Stage 6 does not change that list, so it is the same for both arms. Each
pair's cached verdict is then read from both arms' stores (`verdict_key`), and so is what
stage 8 logged for it in arm (b) (its `finding_id`). It needs the embedding model and the
two arms' data directories under `.cache/experiments/`, which are not committed.

Two files go to OUT_DIR:

- `verdicts.json`: per dataset, one row per pair: `case`, `right` (`runner.is_right`),
  `new`, `match`, `level` (the new unit's), `cosine`, and per arm the cached `verdict`
  and `confidence` (`a`, `a_conf`, `b`, `b_conf`; null when that arm has no verdict for
  the pair). `a_ranges` says whether arm (a)'s judge gave matched ranges.
- `cases.json`: per dataset and case: whether each arm hit, how many right pairs each
  arm's judge called actionable, and for a case only arm (a) hit, where arm (b) lost it
  (`lost_at`; its docstring names the four places).
"""

import argparse
import json
from collections.abc import Iterator, Mapping, Sequence
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Any

from experiments.align_grid import captured_run
from experiments.common import config_arg
from experiments.runner import (
    data_dir,
    is_right,
    load_dataset,
    retrieval_config,
    sample,
    scratch_clone,
)
from yotadiff import pipeline
from yotadiff.adapters.sqlite_store import SqliteStore
from yotadiff.model import Judgement, Outcome, OutcomeEvent, Verdict
from yotadiff.stages.merge_emit import finding_id

DATASETS = ("reimpl-v1", "reimpl-v2", "partial-v1")
A_CONFIG = Path("experiments/configs/e1-original-none.toml")
B_CONFIG = Path("experiments/configs/e2-aligned.toml")
A_RUNS = {
    "reimpl-v1": "runs/2026-11-22-e1-representation/original-none-judged-reimpl-v1.json",
    "reimpl-v2": "runs/2026-11-22-e1-representation/original-none-judged-reimpl-v2.json",
    "partial-v1": "runs/2026-11-23-e2-alignment-value/original-none-partial-v1.json",
}
B_RUN = "runs/2026-11-23-e2-alignment-value/aligned-{}.json"
LOGS = Path("experiments/logs")
ACTIONABLE = frozenset(v.value for v in Verdict if v.actionable)


@contextmanager
def existing_store(data: Path) -> Iterator[SqliteStore]:
    """The store in `data`, which must exist (opening a missing one would make it empty)."""
    path = data / "store.sqlite"
    if not path.is_file():
        raise FileNotFoundError(f"no store in {data}; run the arm first")
    with closing(SqliteStore(path)) as store:
        yield store


def outcomes_by_key(store: SqliteStore) -> dict[str, list[Outcome]]:
    """The store's outcome events, by finding id (or a dropped pair's key, which
    `finding_id` also gives: `merge_emit` logs one event per finding and per dropped pair)."""
    out: dict[str, list[Outcome]] = {}
    for e in store.events:
        if isinstance(e, OutcomeEvent):
            out.setdefault(e.finding_id, []).append(e.outcome)
    return out


def lost_at(right_actionable_b: Sequence[Sequence[Outcome]]) -> str:
    """Where arm (b) lost a case only arm (a) hit, from the outcomes stage 8 logged for each
    right pair arm (b)'s judge called actionable (an empty list: no event of its own).

    `judge`: arm (b)'s judge called no right pair actionable. `range_check`: every such
    pair was dropped by a range check (`dropped_by_guardrail`). `merge`: some such pair was
    merged away (F9), so the widest pair of its group gave the finding, and that finding
    was no right flag. `delivery`: none of these (not seen in E2).
    """
    if not right_actionable_b:
        return "judge"
    if all(Outcome.DROPPED_BY_GUARDRAIL in evs for evs in right_actionable_b):
        return "range_check"
    if any(not evs for evs in right_actionable_b):
        return "merge"
    return "delivery"


def _hits(path: Path) -> set[str]:
    return {c["id"] for c in json.loads(path.read_text(encoding="utf-8"))["cases"] if c["hit"]}


def per_case(
    rows: Sequence[Mapping[str, Any]],
    outcomes: Sequence[list[Outcome]],
    hits_a: set[str],
    hits_b: set[str],
) -> dict[str, dict[str, object]]:
    """`cases.json`'s entry for one dataset; `outcomes[i]` are arm (b)'s for `rows[i]`."""
    by_case: dict[str, list[tuple[Mapping[str, Any], list[Outcome]]]] = {}
    for r, o in zip(rows, outcomes, strict=True):
        by_case.setdefault(r["case"], []).append((r, o))
    out: dict[str, dict[str, object]] = {}
    for case, mine in by_case.items():
        right_b = [o for r, o in mine if r["right"] and r["b"] in ACTIONABLE]
        entry: dict[str, object] = {
            "hit_a": case in hits_a,
            "hit_b": case in hits_b,
            "right_actionable_a": sum(r["right"] and r["a"] in ACTIONABLE for r, _ in mine),
            "right_actionable_b": len(right_b),
        }
        if case in hits_a and case not in hits_b:
            entry["lost_at"] = lost_at(right_b)
        out[case] = entry
    return out


def _verdict(j: Judgement | None) -> str | None:
    return None if j is None else j.verdict.value


def _confidence(j: Judgement | None) -> str | None:
    return None if j is None else j.confidence.value


def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("out_dir", type=Path)
    p.add_argument("--sample", type=int, default=30)
    p.add_argument("--seed", type=int, default=20261121)
    args = p.parse_args(argv)
    a, b = config_arg(A_CONFIG), config_arg(B_CONFIG)
    r = retrieval_config(a)
    embedder = pipeline.make_embedder(a)
    verdicts: dict[str, list[dict[str, Any]]] = {}
    cases: dict[str, object] = {}
    for name in DATASETS:
        full = load_dataset(Path(f"experiments/datasets/{name}/dataset.json"))
        ds = sample(full, args.sample, args.seed)
        with scratch_clone() as root:
            _, captured = captured_run(ds, r, root, embedder)
        rows, outcomes = [], []
        with existing_store(data_dir(full, a)) as sa, existing_store(data_dir(full, b)) as sb:
            ob = outcomes_by_key(sb)
            for case, pairs in zip(ds.cases, captured, strict=True):
                for pair in pairs:
                    ja = sa.get_verdict(pair.verdict_key, a.version)
                    jb = sb.get_verdict(pair.verdict_key, b.version)
                    rows.append(
                        {
                            "case": case.id,
                            "right": is_right(case, pair.new.ref, pair.match.ref),
                            "new": pair.new.symbol,
                            "match": pair.match.symbol,
                            "level": pair.new.level.value,
                            "cosine": pair.scores.embedding_cosine,
                            "a": _verdict(ja),
                            "a_conf": _confidence(ja),
                            "a_ranges": None if ja is None else bool(ja.matched_ranges),
                            "b": _verdict(jb),
                            "b_conf": _confidence(jb),
                        }
                    )
                    outcomes.append(ob.get(finding_id(pair), []))
        verdicts[name] = rows
        hits_a = _hits(LOGS / A_RUNS[name])
        hits_b = _hits(LOGS / B_RUN.format(name))
        cases[name] = per_case(rows, outcomes, hits_a, hits_b)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "verdicts.json").write_text(json.dumps(verdicts), encoding="utf-8")
    (args.out_dir / "cases.json").write_text(json.dumps(cases, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
