"""The embedding instruction experiment: the wrapper (`experiments/instructed_embedder.py`) and
the scoring (`experiments/instruction_check.py`)."""

import json
import sqlite3
import subprocess
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fakes import FakeEmbedder
from fixtures import mr

from experiments import instruction_check as ic
from experiments.instructed_embedder import InstructedEmbedder, identity_suffix, instructed
from experiments.runner import Case, Region
from experiments.sweep import Units
from experiments.target import REPO_ROOT
from toki.model import Change, Config, Level, LineRange, Pair, Proof, ProofForm, Scores, Unit
from toki.ports import Embedder
from toki.stages.embed import split

# --- the wrapper ---------------------------------------------------------------------------


class Recording(FakeEmbedder):
    def __init__(self, max_tokens: int = 512) -> None:
        super().__init__(max_tokens=max_tokens)
        self.seen: list[str] = []

    def embed(self, texts: Any) -> Any:
        self.seen += list(texts)
        return super().embed(texts)


def test_the_instruction_is_put_in_front_of_every_text_in_the_model_cards_format() -> None:
    inner = Recording()
    wrapped = InstructedEmbedder(inner, "find twins")

    wrapped.embed(["a b", "c"])

    assert inner.seen == ["Instruct: find twins\nQuery:a b", "Instruct: find twins\nQuery:c"]
    assert isinstance(wrapped, Embedder)
    assert wrapped.name == inner.name  # the pipeline checks it against the config's model


def test_the_identity_differs_from_the_inner_one_and_is_stable_per_instruction() -> None:
    inner = FakeEmbedder()

    one = InstructedEmbedder(inner, "find twins").identity

    assert one != inner.identity
    assert one == InstructedEmbedder(inner, "find twins").identity
    assert one != InstructedEmbedder(inner, "find cousins").identity


def test_the_identity_hashes_the_instruction_in_its_format(monkeypatch: pytest.MonkeyPatch) -> None:
    inner = FakeEmbedder()
    one = InstructedEmbedder(inner, "find twins").identity
    monkeypatch.setattr(
        "experiments.instructed_embedder.instructed", lambda i, t: f"Instruct: {i}\nQuery: {t}"
    )

    assert InstructedEmbedder(inner, "find twins").identity != one


def test_a_text_that_fits_only_without_the_instruction_is_split_and_each_piece_instructed() -> None:
    inner = Recording(max_tokens=6)
    wrapped = InstructedEmbedder(inner, "find twins")  # 3 words of instruction
    text = "a b\nc d"  # 4 words: fits bare, not instructed (2 + 2 + 4 = 8 > 6)

    pieces = split(text, wrapped)
    wrapped.embed(pieces)

    assert pieces == ["a b\n", "c d"]
    assert inner.seen == [instructed("find twins", p) for p in pieces]
    assert all(inner.count_tokens(t) <= inner.max_tokens for t in inner.seen)


def test_embed_nodes_is_refused() -> None:
    with pytest.raises(NotImplementedError):
        InstructedEmbedder(FakeEmbedder(), "x").embed_nodes("a", [(0, 1)])


def test_an_arm_config_has_its_own_version_and_no_cut() -> None:
    config = ic.arm_config(Config(version="v3", embedding_threshold=0.65), "instructed")

    assert (config.version, config.embedding_threshold) == ("v3-e4-instructed", 0.0)


# --- a case's pairs ------------------------------------------------------------------------


def _unit(file: str, lines: tuple[int, int]) -> Unit:
    return Unit(
        file,
        f"f{lines[0]}",
        Level.FUNCTION,
        LineRange(*lines),
        "f()",
        change=Change.ADDED,
        changed_lines=(LineRange(*lines),),
    )


CASE = Case(
    "c1",
    "",
    Region("orig.ts", LineRange(10, 20)),
    Region("new.ts", LineRange(1, 5)),
    similarity=0.5,
)
NEW = _unit("new.ts", (1, 5))


def _pair(match: Unit, cosine: float, proven: bool = False) -> Pair:
    proof = Proof(ProofForm.VERBATIM, 1, mr((1, 5), (1, 5))) if proven else None
    return Pair(NEW, match, Scores(cosine, None), proof=proof)


def test_a_case_record_keeps_every_pair_as_cosine_proven_and_right() -> None:
    right, wrong = _unit("orig.ts", (12, 18)), _unit("other.ts", (1, 9))

    rec = ic.case_record(CASE, [_pair(wrong, 0.9), _pair(right, 0.7), _pair(right, 0.6)])

    assert rec == {
        "id": "c1",
        "band": "<0.6",
        "pairs": [[0.9, False, False], [0.7, False, True], [0.6, False, True]],
    }
    assert not ic.proof_hit(rec)
    assert ic.hit_cosine(rec) == pytest.approx(0.7)
    assert not ic.top_right(rec)  # the wrong pair ranks first


def test_a_proven_right_pair_ranks_first_and_is_a_hit_at_any_cut() -> None:
    right, wrong = _unit("orig.ts", (12, 18)), _unit("other.ts", (1, 9))

    rec = ic.case_record(CASE, [_pair(wrong, 0.9), _pair(right, 0.2, proven=True)])

    assert ic.proof_hit(rec)
    assert ic.hit_cosine(rec) is None
    assert ic.top_right(rec)
    assert ic.hit_at(rec, 1.0)


def test_a_case_with_no_pairs_is_no_hit() -> None:
    rec = ic.case_record(CASE, [])

    assert (ic.proof_hit(rec), ic.hit_cosine(rec), ic.top_right(rec)) == (False, None, False)
    assert not ic.hit_at(rec, 0.0)


# --- cuts and the rule ---------------------------------------------------------------------


def _case(cid: str, pairs: list[list[Any]], band: str | None = None) -> dict:
    return {"id": cid, "band": band, "pairs": pairs}


def test_a_cut_leaves_pairs_at_or_above_it_and_every_proven_one() -> None:
    cases = [_case("a", [[0.8, False, True], [0.4, False, False], [0.1, True, False]])]

    assert ic.left_at(cases, 0.5) == 2
    assert ic.left_at(cases, 0.0) == 3


def test_the_keeps_all_cut_is_the_highest_grid_cut_at_or_under_the_lowest_hit() -> None:
    assert ic.highest_cut([0.734, 0.9], 1.0) == 0.73
    assert ic.highest_cut([0.73, 0.9], 1.0) == 0.73
    assert ic.highest_cut([], 1.0) == 1.0


def test_the_near_all_cut_may_drop_the_lowest_hits() -> None:
    hits = [0.3] + [0.8] * 19  # dropping the one at 0.3 keeps 95%

    assert ic.highest_cut(hits, 0.95) == 0.8


def test_only_cosine_route_cases_set_the_cut() -> None:
    cases = [
        _case("a", [[0.2, True, True], [0.5, False, True]]),  # a proof hit
        _case("b", [[0.6, False, True]]),
        _case("c", [[0.9, False, False]]),  # no hit
    ]

    assert [h for _, h in ic.cosine_route_hits(cases)] == [0.6]


def _arms(inst_v1_pairs: int, inst_hit: float = 0.8) -> dict[str, dict[str, list[dict]]]:
    """Both arms on the rule datasets: plain leaves 10 pairs on each at its cut (0.5);
    instructed leaves `inst_v1_pairs` on reimpl-v1 and 10 elsewhere at its cut (0.7)."""

    def ds(n_above: int, hit: float) -> list[dict]:
        pairs = [[hit, False, True]] + [[0.95, False, False]] * (n_above - 1)
        return [_case("x", [*pairs, [0.1, False, False]])]

    plain = {n: ds(10, 0.5) for n in ic.RULE_DATASETS}
    inst = {n: ds(10, inst_hit) for n in ic.RULE_DATASETS}
    inst["reimpl-v1"] = ds(inst_v1_pairs, inst_hit)
    return {"plain": plain, "instructed": inst}


def test_the_instruction_loses_when_one_reimpl_set_is_cut_by_less_than_a_fifth() -> None:
    out = ic.rule(_arms(inst_v1_pairs=8), {"plain": 0.5, "instructed": 0.7})

    assert out["checks"]["pairs_reimpl-v1"] == {"plain": 10, "instructed": 8, "passes": True}
    assert out["checks"]["pairs_reimpl-v2"]["passes"] is False  # 10 of 10
    assert out["checks"]["pairs_partial-toki-v1"]["passes"] is True  # no more
    assert out["instructed_wins"] is False


def test_the_rule_counts_a_hit_plain_has_at_cut_zero_that_the_instruction_loses() -> None:
    arms = _arms(inst_v1_pairs=8, inst_hit=0.6)

    out = ic.rule(arms, {"plain": 0.5, "instructed": 0.7})

    assert out["checks"]["no_hit_lost"]["lost"] == [f"{n}/x" for n in ic.RULE_DATASETS]


def test_the_instruction_wins_when_every_check_passes() -> None:
    arms = _arms(inst_v1_pairs=8)
    arms["instructed"]["reimpl-v2"] = arms["instructed"]["reimpl-v1"]

    out = ic.rule(arms, {"plain": 0.5, "instructed": 0.7})

    assert out["instructed_wins"] is True


def _embedder_id(arm: str) -> str:
    i = ic.arm_instruction(arm)
    return "hf:m" + ("" if i is None else identity_suffix(i))


def _captures(arms: dict[str, dict[str, list[dict]]]) -> list[dict]:
    """The captures as `capture` names their datasets: `dataset.json`'s name and version."""
    return [
        {
            "arm": a,
            "instruction": ic.arm_instruction(a),
            "embedder": _embedder_id(a),
            "dataset": {"name": name, "version": int(v), "commit": "c0"},
            "cases": cs,
        }
        for a, by in arms.items()
        for n, cs in by.items()
        for name, v in [n.rsplit("-v", 1)]
    ]


def test_score_sets_each_arms_cut_from_its_own_hits() -> None:
    out = ic.score(_captures(_arms(8)))

    assert out["cuts"]["plain"]["keeps_all"] == 0.5
    assert out["cuts"]["instructed"]["keeps_all"] == 0.8
    assert out["datasets"]["plain"]["reimpl-v1"]["at"]["keeps_all"]["pairs"] == 10
    assert "private" not in out


def _private(arm: str, commit: str = "c1", grid: tuple[float, ...] = ic.GRID) -> dict:
    return {
        "arm": arm,
        "instruction": ic.arm_instruction(arm),
        "embedder": _embedder_id(arm),
        "commit": commit,
        "labelled": {"all": {"auc": 0.7}},
        "grid": [{"cut": t, "total": int(t * 100)} for t in grid],
    }


def test_the_private_side_is_read_at_each_arms_cut() -> None:
    side = ic.private_side(
        ic.score(_captures(_arms(8))), [_private("plain"), _private("instructed")]
    )

    assert side["plain"]["cut"] == 0.5
    assert side["plain"]["pairs"]["total"] == 50
    assert side["instructed"]["pairs"]["total"] == 80


@pytest.mark.parametrize(
    ("privates", "message"),
    [
        ([_private("plain")], "one private output per arm"),
        ([_private("plain"), _private("plain")], "one private output per arm"),
        ([_private("plain"), _private("instructed", commit="c2")], "different commits"),
        ([_private("plain"), {**_private("instructed"), "instruction": None}], "instruction"),
        ([_private("plain"), _private("instructed", grid=(0.0, 0.5))], r"no count at cut 0\.8"),
    ],
)
def test_the_private_side_refuses_outputs_that_are_not_one_per_arm_of_one_commit(
    privates: list[dict], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        ic.private_side(ic.score(_captures(_arms(8))), privates)


def test_score_refuses_a_capture_of_another_instruction() -> None:
    caps = _captures(_arms(8))
    caps[-1] = {**caps[-1], "instruction": "find twins"}

    with pytest.raises(ValueError, match="not the instructed arm's"):
        ic.score(caps)


def test_score_refuses_a_capture_of_another_instruction_format() -> None:
    caps = _captures(_arms(8))
    caps[-1] = {**caps[-1], "embedder": "hf:m+instruct-9bfb938fb71fabf5"}

    with pytest.raises(ValueError, match="not the instructed arm's"):
        ic.score(caps)


def test_score_refuses_arms_captured_at_different_commits() -> None:
    caps = _captures(_arms(8))
    caps[-1] = {**caps[-1], "dataset": {**caps[-1]["dataset"], "commit": "c9"}}

    with pytest.raises(ValueError, match="different dataset snapshots"):
        ic.score(caps)


def test_score_names_a_file_that_is_not_a_capture(tmp_path: Path) -> None:
    other = tmp_path / "other.json"
    other.write_text(json.dumps({"cuts": {}}))

    with pytest.raises(SystemExit, match=r"other\.json: not a capture"):
        ic.main(["score", *_write_captures(tmp_path), str(other)])


def test_score_writes_nothing_when_the_private_side_is_refused(tmp_path: Path) -> None:
    private = tmp_path / "private.json"
    private.write_text(json.dumps(_private("plain")))
    subprocess.run(["git", "init", "-q", str(tmp_path / "repo")], check=True)
    out, side = tmp_path / "s.json", tmp_path / "side.json"

    with pytest.raises(SystemExit, match="one private output per arm"):
        ic.main(
            [
                *["score", *_write_captures(tmp_path), "--out", str(out)],
                *["--private", str(private), "--repo", str(tmp_path / "repo")],
                *["--private-out", str(side)],
            ]
        )
    assert not out.exists() and not side.exists()


def _write_captures(tmp_path: Path) -> list[str]:
    files = []
    for i, cap in enumerate(_captures(_arms(8))):
        f = tmp_path / f"cap{i}.json"
        f.write_text(json.dumps(cap))
        files.append(str(f))
    return files


def test_score_refuses_to_write_the_private_side_inside_this_repository(tmp_path: Path) -> None:
    private = tmp_path / "private.json"
    private.write_text(json.dumps({"arm": "plain", "labelled": {}, "grid": []}))
    inside = REPO_ROOT / ".cache" / "side.json"
    subprocess.run(["git", "init", "-q", str(tmp_path / "repo")], check=True)

    with pytest.raises(SystemExit, match="inside"):
        ic.main(
            [
                *["score", *_write_captures(tmp_path)],
                "--out",
                str(tmp_path / "s.json"),
                "--private",
                str(private),
                "--repo",
                str(tmp_path / "repo"),
                "--private-out",
                str(inside),
            ]
        )
    assert not inside.exists()


def test_score_needs_the_repository_to_read_a_private_output(tmp_path: Path) -> None:
    private = tmp_path / "private.json"
    private.write_text("{}")

    with pytest.raises(SystemExit, match="--repo"):
        ic.main(
            [
                "score",
                *_write_captures(tmp_path),
                "--out",
                str(tmp_path / "s.json"),
                "--private",
                str(private),
            ]
        )


def test_score_refuses_a_missing_capture() -> None:
    caps = [c for c in _captures(_arms(8)) if ic.dataset_key(c) != "partial-v1"]

    with pytest.raises(ValueError, match="partial-v1"):
        ic.score(caps)


def test_dataset_metrics_count_hits_recall_at_1_in_the_low_band_and_auc() -> None:
    cases = [
        _case("a", [[0.7, False, True], [0.5, False, False]], band="<0.6"),
        _case("b", [[0.9, True, True], [0.8, False, False]]),
    ]

    out = ic.dataset_metrics(cases, {"keeps_all": 0.75})

    assert out["proof_hits"] == 1
    assert out["at"]["0"] == {"cut": 0.0, "pairs": 4, "hits": 2}
    assert out["at"]["keeps_all"] == {"cut": 0.75, "pairs": 2, "hits": 1}
    assert out["recall_at_1_low_band"] == {"n": 1, "right": 1}
    assert out["auc"] == pytest.approx(0.5)  # 0.7 against 0.5 and 0.8


# --- the private side reading --------------------------------------------------------------


def test_labelled_pairs_join_labels_with_keys_and_leave_out_file_pairs(tmp_path: Path) -> None:
    labels = {
        "copies": {"copies-01": {"worth": True, "reason": "r"}},
        "containers": {"containers-01": {"worth": False, "reason": "r"}},
    }
    keys = {
        "copies": {"copies-01": {"read": ["u1", "u2"]}},
        "containers": {"containers-01": {"read": ["f1", "f2"]}},
    }
    (tmp_path / "labels.json").write_text(json.dumps(labels))
    (tmp_path / "keys.json").write_text(json.dumps(keys))

    assert ic.labelled_pairs(tmp_path) == ([ic.Labelled("copies", "u1", "u2", True)], 0)


def test_labelled_auc_reports_counts_and_auc_per_layer() -> None:
    p, n, gone = (
        ic.Labelled("copies", "a", "b", True),
        ic.Labelled("copies", "c", "d", False),
        ic.Labelled("grey_band", "e", "f", False),
    )

    out = ic.labelled_auc([p, n, gone], {p: 0.9, n: 0.4})

    assert out["copies"] == {"pairs": 2, "scored": 2, "worth": 1, "auc": 1.0}
    assert out["grey_band"] == {"pairs": 1, "scored": 0, "worth": 0, "auc": None}
    assert out["all"]["pairs"] == 3


def test_old_code_reads_each_ids_code_read_only(tmp_path: Path) -> None:
    db = tmp_path / "store.sqlite"
    with sqlite3.connect(db) as c:
        c.execute("CREATE TABLE units (build TEXT, id TEXT, data TEXT)")
        c.execute("INSERT INTO units VALUES ('b', 'u1', ?)", (json.dumps({"code": "x()"}),))
        c.execute("INSERT INTO units VALUES ('b2', 'u1', ?)", (json.dumps({"code": "x()"}),))
        c.execute("INSERT INTO units VALUES ('b', 'u3', ?)", (json.dumps({"code": "y()"}),))

    assert ic.old_code(db, {"u1", "u2"}) == {"u1": "x()"}


def test_old_code_refuses_an_id_with_two_codes(tmp_path: Path) -> None:
    db = tmp_path / "store.sqlite"
    with sqlite3.connect(db) as c:
        c.execute("CREATE TABLE units (build TEXT, id TEXT, data TEXT)")
        c.execute("INSERT INTO units VALUES ('b', 'u1', ?)", (json.dumps({"code": "x()"}),))
        c.execute("INSERT INTO units VALUES ('b2', 'u1', ?)", (json.dumps({"code": "z()"}),))

    with pytest.raises(ValueError, match="two different codes"):
        ic.old_code(db, {"u1"})


def test_embed_codes_gives_each_code_the_mean_of_its_pieces_in_one_call() -> None:
    inner = Recording(max_tokens=2)

    out = ic.embed_codes({"u1": "a b\nc d", "u2": "e"}, inner)

    assert inner.seen == ["a b\n", "c d", "e"]
    np.testing.assert_allclose(out["u1"], inner.embed(["a b\n", "c d"]).mean(axis=0))
    assert set(out) == {"u1", "u2"}
    assert ic.embed_codes({}, inner) == {}


def test_the_grid_counts_the_pairs_the_sweeps_rule_would_judge_at_each_cut() -> None:
    units = [_unit(f"f{i}.ts", (1, 5)) for i in range(3)]
    vectors = {units[0].id: [1.0, 0.0], units[1].id: [0.8, 0.6], units[2].id: [0.0, 1.0]}

    grid = ic.judged_on_grid({Level.FUNCTION: Units.of(units, vectors)})

    by_cut = {g["cut"]: g for g in grid}
    assert by_cut[0.0]["total"] == 3  # 0.8, 0.6 and 0.0
    assert by_cut[0.6] == {"cut": 0.6, "function": 2, "total": 2}
    assert by_cut[0.81]["total"] == 0


# --- the review of PR 58 -------------------------------------------------------------------


def test_a_proven_pair_of_a_hash_only_unit_is_kept_with_no_cosine_and_ranks_by_its_proof() -> None:
    right, wrong = _unit("orig.ts", (12, 18)), _unit("other.ts", (1, 9))
    hash_only = Pair(NEW, right, Scores(None, None), proof=_pair(right, 0.0, True).proof)

    rec = ic.case_record(CASE, [_pair(wrong, 0.9), hash_only])

    assert rec["pairs"] == [[0.9, False, False], [None, True, True]]
    assert ic.proof_hit(rec) and ic.top_right(rec) and ic.hit_at(rec, 1.0)
    assert ic.left_at([rec], 0.95) == 1
    assert ic.dataset_metrics([rec], {"keeps_all": 0.5})["auc"] is None  # no unproven right


def test_two_proven_pairs_one_with_no_cosine_order_without_error() -> None:
    rec = _case("a", [[None, True, False], [0.4, True, True]])

    assert ic.top_right(rec)


def test_the_cosine_is_written_unrounded_as_stage_4_compares_it() -> None:
    right = _unit("orig.ts", (12, 18))

    rec = ic.case_record(CASE, [_pair(right, 0.7299996)])

    assert ic.highest_cut([h for _, h in ic.cosine_route_hits([rec])], 1.0) == 0.72


def test_score_refuses_two_captures_of_one_arm_and_dataset() -> None:
    caps = _captures(_arms(8))

    with pytest.raises(ValueError, match="two captures of plain/reimpl-v1"):
        ic.score([*caps, caps[0]])


def test_score_names_the_case_that_sets_each_arms_cut() -> None:
    out = ic.score(_captures(_arms(8)))

    assert out["keeps_all_set_by"] == {"plain": "reimpl-v1/x", "instructed": "reimpl-v1/x"}


def test_score_with_a_private_output_but_no_repository_writes_no_score(tmp_path: Path) -> None:
    private = tmp_path / "private.json"
    private.write_text("{}")
    out = tmp_path / "s.json"

    with pytest.raises(SystemExit, match="--repo"):
        ic.main(["score", *_write_captures(tmp_path), "--out", str(out), "--private", str(private)])
    assert not out.exists()


def test_labelled_pairs_leave_out_and_count_groups_of_three_units_or_more(tmp_path: Path) -> None:
    labels = {"copies": {"g1": {"worth": True}, "p1": {"worth": False}}}
    keys = {"copies": {"g1": {"read": ["u1", "u2", "u3"]}, "p1": {"read": ["u4", "u5"]}}}
    (tmp_path / "labels.json").write_text(json.dumps(labels))
    (tmp_path / "keys.json").write_text(json.dumps(keys))

    assert ic.labelled_pairs(tmp_path) == ([ic.Labelled("copies", "u4", "u5", False)], 1)


def test_a_label_missing_from_the_keys_is_named(tmp_path: Path) -> None:
    (tmp_path / "labels.json").write_text(json.dumps({"copies": {"p9": {"worth": True}}}))
    (tmp_path / "keys.json").write_text(json.dumps({"copies": {}}))

    with pytest.raises(ValueError, match="copies/p9"):
        ic.labelled_pairs(tmp_path)


def test_a_dataset_whose_target_has_no_base_config_is_refused() -> None:
    with pytest.raises(ValueError, match="no base config for target 'typeorm'"):
        ic.base_of("typeorm")


def test_a_misspelt_dataset_ends_in_a_message_not_a_traceback() -> None:
    with pytest.raises(SystemExit, match="instruction_check: "):
        ic.main(["capture", "no-such-dataset", "--arm", "plain"])


def _at(region: Region) -> Unit:
    return _unit(region.file, (region.lines.start, region.lines.end))


def test_score_reads_the_captures_capture_writes_from_the_real_datasets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Every case of the four rule datasets gets a right pair at cosine 0.8 and a wrong one at
    0.3; on partial-toki-v1 the right pair is a proven one of a hash-only unit."""

    def captured_on(ds: Any, config: Config, embedder: Any) -> list[tuple[Case, Pair]]:
        out = []
        for case in ds.cases:
            new = NEW if case.planted is None else _at(case.planted)
            right = _at(case.original)
            proof = Proof(ProofForm.VERBATIM, 1, mr((1, 2), (1, 2)))
            if ds.name == "partial-toki":
                out.append((case, Pair(new, right, Scores(None, None), proof=proof)))
            else:
                out.append((case, Pair(new, right, Scores(0.8, None))))
            out.append((case, Pair(new, _unit("elsewhere.ts", (1, 3)), Scores(0.3, None))))
        return out

    monkeypatch.setattr(ic, "captured_on", captured_on)
    monkeypatch.setattr(ic.pipeline, "make_embedder", lambda config: FakeEmbedder())

    caps = [json.loads(json.dumps(ic.capture(n, a))) for a in ic.ARMS for n in ic.RULE_DATASETS]
    out = ic.score(caps)

    assert {ic.dataset_key(c) for c in caps} == set(ic.RULE_DATASETS)
    assert caps[0]["config"]["version"] == "v3-e4-plain-retrieval"  # the config that ran
    assert out["cuts"]["plain"]["keeps_all"] == 0.8
    assert out["datasets"]["plain"]["partial-toki-v1"]["proof_hits"] == 100
    assert out["rule"]["checks"]["no_hit_lost"]["passes"] is True


TOTAL = """export function sumPrices(items) {
  let total = 0
  let count = 0
  const seen = new Set()
  for (const item of items) {
    total += item.price
    count += 1
    seen.add(item.id)
  }
  const tax = total * 0.2
  return total + tax
}
"""
NAME = """export function formatName(person) {
  const first = person.first.trim()
  const last = person.last.trim()
  const middle = person.middle ?? ""
  const title = person.title ?? ""
  const parts = [title, first, middle, last]
  return parts.filter(Boolean).join(" ")
}
"""


def test_private_reading_scores_labels_from_the_rebuild_and_the_old_store(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fixtures import GitFixture

    from experiments import common
    from toki import pipeline

    fx = GitFixture(tmp_path / "repo")
    fx.write("src/cart/total.ts", TOTAL)
    fx.write("src/orders/sum.ts", TOTAL.replace("sumPrices", "orderTotal"))
    fx.write("src/util/format.ts", NAME)
    fx.commit("base")
    home = tmp_path / "home"
    monkeypatch.setattr(ic, "private_home", lambda root: home)
    monkeypatch.setattr(pipeline, "make_embedder", lambda config, **_: FakeEmbedder())
    monkeypatch.setattr(
        ic,
        "config_arg",
        lambda path: replace(common.config_arg(path), embedding_model="fake-bag-of-tokens"),
    )

    def fn(file: str, symbol: str, end: int) -> str:
        return Unit(file, symbol, Level.FUNCTION, LineRange(1, end), "").id

    a, b = fn("src/cart/total.ts", "sumPrices", 12), fn("src/orders/sum.ts", "orderTotal", 12)
    c = fn("src/util/format.ts", "formatName", 8)
    labels = {
        "copies": {"c1": {"worth": True}},
        "grey_band": {"g1": {"worth": False}, "g2": {"worth": False}},
        "near_copies": {"n1": {"worth": True}},
    }
    keys = {
        "copies": {"c1": {"read": [a, b]}},
        "grey_band": {"g1": {"read": [a, c]}, "g2": {"read": ["old1", "old2"]}},
        "near_copies": {"n1": {"read": [a, b, c]}},
    }
    (home / "judged").mkdir(parents=True)
    (home / "judged" / "labels.json").write_text(json.dumps(labels))
    (home / "judged" / "keys.json").write_text(json.dumps(keys))
    (home / "sweep-data").mkdir()
    with closing(sqlite3.connect(home / "sweep-data" / "store.sqlite")) as db, db:
        db.execute("CREATE TABLE units (build TEXT, id TEXT, data TEXT)")
        for uid, code in (("old1", "x y z"), ("old2", "x y w")):
            db.execute("INSERT INTO units VALUES ('b', ?, ?)", (uid, json.dumps({"code": code})))

    doc = ic.private_reading(fx.root, "HEAD", "plain", tmp_path / "data")

    lab = doc["labelled"]
    assert (lab["units"], lab["from_rebuild"], lab["from_old_store"]) == (5, 3, 2)
    assert (lab["unscored_pairs"], lab["groups_left_out"]) == (0, 1)
    assert lab["all"]["auc"] == 1.0  # the copy above both look-alikes
    assert doc["target"] == {"name": "repo", "private": True}
    assert len(doc["grid"]) == len(ic.GRID)
