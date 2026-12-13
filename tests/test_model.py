import dataclasses
import json

import numpy as np
import pytest

from toki.model import (
    PROOF_TELLING_PROMPTS,
    VOYAGE_MODEL,
    AdapterError,
    Change,
    Confidence,
    Config,
    ConfigError,
    Delivery,
    FileDiff,
    Finding,
    Hunk,
    JudgeRefusedError,
    Level,
    LineRange,
    MatchedRange,
    RangeSource,
    Representation,
    Scope,
    Scores,
    StageError,
    Suppression,
    Token,
    TokenKind,
    TransformKind,
    Unit,
    Verdict,
    abstract_tokens,
    callees,
    code_fingerprint,
    config_from_mapping,
    config_to_mapping,
    is_shown,
    marked_lines,
    merge_ranges,
    module_of,
    overlaps_any,
    pair_fingerprint,
    raw_fingerprint,
    tokens_fingerprint,
)
from toki.model.config import _FIELD_KINDS
from toki.model.findings import (
    ACTIONABLE_VERDICTS,
    COMPANY_SHOWN,
    JUDGE_VERDICTS,
    Company,
    CompanyBasis,
    Existing,
    Member,
    Pair,
)
from toki.model.units import UnitRef

# --- ranges ----------------------------------------------------------------------------


def test_line_range_rejects_bad_bounds() -> None:
    with pytest.raises(ValueError):
        LineRange(0, 3)
    with pytest.raises(ValueError):
        LineRange(5, 4)


def test_line_range_length_overlap_and_containment() -> None:
    r = LineRange(10, 20)
    assert len(r) == 11
    assert r.overlaps(LineRange(20, 25))
    assert not r.overlaps(LineRange(21, 25))
    assert r.contains(LineRange(12, 20))
    assert not r.contains(LineRange(9, 12))


def test_overlaps_any() -> None:
    changed = (LineRange(3, 4), LineRange(30, 31))
    assert overlaps_any(LineRange(1, 3), changed)
    assert not overlaps_any(LineRange(5, 29), changed)
    assert not overlaps_any(LineRange(1, 1), ())


def test_merge_ranges_joins_overlapping_and_touching() -> None:
    merged = merge_ranges([LineRange(9, 9), LineRange(4, 6), LineRange(1, 3), LineRange(5, 7)])
    assert merged == (LineRange(1, 7), LineRange(9, 9))
    assert merge_ranges([]) == ()


# --- fingerprints ----------------------------------------------------------------------


def test_code_fingerprint_ignores_whitespace_only() -> None:
    a = code_fingerprint("for (ID1 of ID2) {\n  ID3(ID1);\n}")
    assert a == code_fingerprint("for (ID1 of ID2) { ID3(ID1); }")
    assert a != code_fingerprint("for (ID1 of ID2) { ID4(ID1); }")


def test_token_hashes_abstract_names_or_keep_them() -> None:
    def toks(*texts: str) -> list[Token]:
        kinds = {"x": TokenKind.IDENTIFIER, "y": TokenKind.IDENTIFIER, "1": TokenKind.LITERAL}
        out, at = [], 0
        for t in texts:
            out.append(Token(t, kinds.get(t, TokenKind.OTHER), at, at + len(t), "number"))
            at += len(t) + 3  # offsets, and so layout, do not count
        return out

    a, b = toks("x", "=", "1", ";", "x"), toks("y", "=", "1", ";", "y")
    assert abstract_tokens(a) == ["ID1", "=", "NUMBER", ";", "ID1"]
    assert tokens_fingerprint(a) == tokens_fingerprint(b) == code_fingerprint("ID1 = NUMBER ; ID1")
    assert raw_fingerprint(a) != raw_fingerprint(b)
    assert raw_fingerprint(a) == raw_fingerprint(toks("x", "=", "1", ";", "x"))


def test_pair_fingerprint_is_order_free() -> None:
    a, b = code_fingerprint("x"), code_fingerprint("y")
    assert pair_fingerprint(a, b) == pair_fingerprint(b, a)
    assert pair_fingerprint(a, b) != pair_fingerprint(a, a)


# --- units and diffs -------------------------------------------------------------------


def _unit(**kw: object) -> Unit:
    base: dict[str, object] = {
        "file": "src/a.ts",
        "symbol": "f",
        "level": Level.FUNCTION,
        "lines": LineRange(1, 5),
        "code": "function f() {}",
    }
    base.update(kw)
    return Unit(**base)  # type: ignore[arg-type]


def test_unit_id_and_ref() -> None:
    u = _unit()
    assert u.id == "src/a.ts:f:function:1-5"
    assert u.ref.to_dict() == {
        "file": "src/a.ts",
        "symbol": "f",
        "lines": [1, 5],
        "level": "function",
    }


def test_unit_is_frozen_and_enriched_by_replace() -> None:
    u = _unit()
    with pytest.raises(dataclasses.FrozenInstanceError):
        u.code = "x"  # type: ignore[misc]
    v = dataclasses.replace(u, change=Change.MODIFIED, changed_lines=(LineRange(2, 2),))
    assert v.id == u.id
    assert v.change is Change.MODIFIED


def test_hunk_line_ranges() -> None:
    h = Hunk(old_start=10, old_count=0, new_start=11, new_count=3)
    assert h.old_lines is None
    assert h.new_lines == LineRange(11, 13)


def test_file_diff_kinds() -> None:
    assert FileDiff("a.ts", None).is_deleted
    assert FileDiff("a.ts", "b.ts").is_rename
    assert not FileDiff("a.ts", "a.ts").is_rename
    assert not FileDiff(None, "a.ts").is_rename


@pytest.mark.parametrize(
    ("path", "module"),
    [
        ("src/router/trie.ts", "router"),
        ("src/router/deep/x.ts", "router"),
        ("src/index.ts", ""),
        ("index.ts", ""),
        ("lib/x.ts", "lib"),
    ],
)
def test_module_of_fallback(path: str, module: str) -> None:
    assert module_of(path) == module


@pytest.mark.parametrize(
    ("path", "roots", "module"),
    [
        # a root of several segments, matched from the top
        ("src/toki/model/units.py", ("src/toki",), "model"),
        ("src/toki/cli.py", ("src/toki",), ""),
        ("src/other/x.py", ("src/toki",), "src"),
        ("lib/src/toki/a/x.py", ("src/toki",), "lib"),
        ("src/toki", ("src/toki",), "src"),
        ("src/toki/x.py", ("/src/toki/",), ""),
        # overlapping roots: the longest that matches is skipped, in any order
        ("src/toki/model/units.py", ("src", "src/toki"), "model"),
        ("src/toki/model/units.py", ("src/toki", "src"), "model"),
        ("src/other/x.py", ("src", "src/toki"), "other"),
        ("src/toki/x.py", ("src", "src/toki"), ""),
        # a root never matches the file name itself
        ("src/toki.py", ("src/toki.py", "src"), ""),
        ("src/toki.py", ("src/toki.py",), "src"),
        # single-segment roots as before
        ("packages/api/x.ts", ("src", "packages"), "api"),
        ("src", ("src",), ""),
    ],
)
def test_module_of_roots(path: str, roots: tuple[str, ...], module: str) -> None:
    assert module_of(path, roots) == module


# --- verdicts and findings -------------------------------------------------------------


def test_every_verdict_but_not_similar_is_shown() -> None:
    assert [v for v in Verdict if not is_shown(v)] == [Verdict.NOT_SIMILAR]
    assert not is_shown("not_similar")
    assert is_shown("intentional")
    assert is_shown(None)  # a saved finding without a verdict is printed, as before


def test_verdict_sets() -> None:
    assert Verdict.REUSE_EXISTING.actionable
    assert not Verdict.INTENTIONAL.actionable
    assert Verdict.CONSOLIDATE_CLUSTER in ACTIONABLE_VERDICTS
    assert Verdict.CONSOLIDATE_CLUSTER not in JUDGE_VERDICTS
    assert len(JUDGE_VERDICTS) == 4


def test_finding_serialises_to_the_schema() -> None:
    f = Finding(
        finding_id="f-1",
        new_unit=_unit(file="src/import/rows.ts", symbol="parseRows", lines=LineRange(40, 72)).ref,
        match_unit=_unit(file="src/import/csv.ts", symbol="readTable", lines=LineRange(12, 58)).ref,
        matched_ranges=(MatchedRange(LineRange(44, 61), LineRange(18, 35)),),
        matched_ranges_source=RangeSource.JUDGE,
        scores=Scores(embedding_cosine=0.91),
        verdict=Verdict.EXTRACT_SHARED,
        confidence=Confidence.MEDIUM,
        proposed_change="Extract the loop.",
        reasoning="Same field-splitting loop.",
        scope=Scope.SAME_MODULE,
        public_api=False,
        delivery=Delivery.LOG,
        config_version="v0",
    )
    d = json.loads(json.dumps(f.to_dict()))
    assert d["matched_ranges"] == [{"new": [44, 61], "match": [18, 35]}]
    assert d["scores"] == {"embedding_cosine": 0.91, "alignment": None}
    assert d["matched_ranges_source"] == "judge"
    assert d["verdict"] == "extract_shared"
    assert d["new_unit"]["lines"] == [40, 72]


# --- config and errors -----------------------------------------------------------------


def test_config_defaults_are_valid_and_frozen() -> None:
    c = Config(version="v0")
    assert not c.alignment_enabled
    assert c.enabled_verdicts == frozenset()
    assert (c.hash_min_nodes, c.hash_max_pairs) == (0, 3)  # hash proof off (ADR-0017)
    assert c.embedding_instruction == ""  # no instruction: v0-v3's vectors (N4)
    assert (c.judge_model, c.prompt_version, c.judge_effort) == (
        "claude-sonnet-5-5",
        "p1",
        "medium",
    )
    with pytest.raises(dataclasses.FrozenInstanceError):
        c.top_k = 3  # type: ignore[misc]


@pytest.mark.parametrize(
    "bad",
    [
        {"version": " "},
        {"min_statements": 0},
        {"top_k": 0},
        {"alignment_tau": 1.5},
        {"gap_open": -1.0},
        {"drift_threshold": 3.0},
        {"time_budget_s": 0.0},
        {"hash_min_nodes": -1},
        {"hash_max_pairs": 0},
        {"judge_effort": "extreme"},
        {"enabled_verdicts": frozenset({Verdict.INTENTIONAL})},
    ],
)
def test_config_rejects_bad_values(bad: dict[str, object]) -> None:
    kw: dict[str, object] = {"version": "v0", **bad}
    with pytest.raises(ConfigError):
        Config(**kw)  # type: ignore[arg-type]


def test_marked_lines_count_a_modified_units_changed_lines_from_its_first() -> None:
    unit = Unit("a.ts", "f", Level.FUNCTION, LineRange(10, 14), "a\nb\nc\nd\ne")
    modified = dataclasses.replace(
        unit, change=Change.MODIFIED, changed_lines=(LineRange(11, 12), LineRange(14, 14))
    )
    assert marked_lines(modified) == (1, 2, 4)
    assert marked_lines(dataclasses.replace(modified, change=Change.ADDED)) == ()
    assert marked_lines(unit) == ()  # an index unit


def test_hash_proof_needs_a_prompt_that_tells_the_proof() -> None:
    """ADR-0017, decision 11: no config version has hash pairs judged by an untold prompt."""
    assert {"p4", "p5", "p6", "p7"} == PROOF_TELLING_PROMPTS  # the pin: a new prompt changes it
    for untold in ("p1", "p2", "p3", "fake-p1"):
        with pytest.raises(ConfigError, match="needs prompt_version p4, p5, p6, p7"):
            Config("t", hash_min_nodes=30, prompt_version=untold)
        assert Config("t", prompt_version=untold).hash_min_nodes == 0  # off: any prompt
    for told in sorted(PROOF_TELLING_PROMPTS):
        assert Config("t", hash_min_nodes=30, prompt_version=told).hash_min_nodes == 30


def test_an_instruction_is_refused_with_alignment_or_the_voyage_model() -> None:
    """Node vectors are made from the bare text, and no instruction is built for Voyage: each
    refusal names both keys."""
    task = "Find code that does the same."
    with pytest.raises(ConfigError, match=r"embedding_instruction.*alignment_enabled"):
        Config("t", embedding_instruction=task, alignment_enabled=True)
    with pytest.raises(ConfigError, match=r"embedding_instruction.*embedding_model voyage-code-3"):
        Config("t", embedding_instruction=task, embedding_model=VOYAGE_MODEL)
    with pytest.raises(ConfigError, match="embedding_instruction must not be only whitespace"):
        Config("t", embedding_instruction=" \n ")
    assert Config("t", alignment_enabled=True).embedding_instruction == ""
    assert Config("t", embedding_model=VOYAGE_MODEL).embedding_instruction == ""


def test_a_retired_window_key_is_an_unknown_key() -> None:
    """ADR-0016 removed statement windows: a config that still sets them is refused, not
    quietly read without them."""
    for key, value in (("windows_enabled", True), ("window_threshold", 0.75)):
        with pytest.raises(ConfigError, match=f"unknown config keys: {key}"):
            config_from_mapping({"version": "t", key: value})


def test_config_from_mapping_reads_toml_values() -> None:
    c = config_from_mapping(
        {
            "version": "v9",
            "exclude_globs": ["**/gen/**"],
            "representation": "normalised",
            "transform": "none",
            "gap_open": 2,
            "enabled_verdicts": ["reuse_existing"],
            "alignment_enabled": True,
        }
    )
    assert c.exclude_globs == ("**/gen/**",)
    assert c.representation is Representation.NORMALISED
    assert c.transform is TransformKind.NONE
    assert c.gap_open == 2.0 and isinstance(c.gap_open, float)
    assert c.enabled_verdicts == frozenset({Verdict.REUSE_EXISTING})
    assert config_from_mapping({"version": "v0"}) == Config(version="v0")


def test_config_to_mapping_round_trips_through_json() -> None:
    c = Config(
        "v9",
        exclude_globs=("**/gen/**",),
        representation=Representation.NORMALISED,
        transform=TransformKind.NONE,
        enabled_verdicts=frozenset(ACTIONABLE_VERDICTS),
        embedding_instruction="Find code that does the same.\nTwo lines.",
    )
    data = config_to_mapping(c)
    assert data["representation"] == "normalised" and data["exclude_globs"] == ["**/gen/**"]
    assert data["enabled_verdicts"] == sorted(v.value for v in ACTIONABLE_VERDICTS)
    assert config_from_mapping(json.loads(json.dumps(data))) == c


def test_config_from_mapping_knows_every_field() -> None:
    assert set(_FIELD_KINDS) == {f.name for f in dataclasses.fields(Config)}


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ({}, "version is required"),
        ({"version": "v", "colour": 1}, "unknown config keys: colour"),
        ({"version": "v", "top_k": "10"}, "top_k: expected int"),
        ({"version": "v", "top_k": True}, "top_k: expected an integer"),
        ({"version": "v", "gap_open": "1"}, "gap_open: expected a number"),
        ({"version": "v", "exclude_globs": "a"}, "exclude_globs: expected a list"),
        (
            {"version": "v", "transform": "pca"},
            "transform: 'pca' is not one of none, mean_centre, whiten",
        ),
        ({"version": "v", "enabled_verdicts": ["intentional"]}, "only actionable"),
    ],
)
def test_config_from_mapping_rejects_bad_values(data: dict[str, object], message: str) -> None:
    with pytest.raises(ConfigError, match=message):
        config_from_mapping(data)


def test_stage_error_names_its_stage() -> None:
    e = StageError("embed", "model failed")
    assert e.stage == "embed"
    assert str(e) == "embed: model failed"


def test_a_judge_refusal_is_an_adapter_error() -> None:
    e = JudgeRefusedError("claude_judge", "model refused")
    assert isinstance(e, AdapterError)
    assert e.adapter == "claude_judge"


def test_a_suppression_entry_has_both_vectors_or_neither() -> None:
    v = np.ones(2, np.float32)
    with pytest.raises(ValueError, match="both vectors or neither"):
        Suppression("a", "b", v, None, "intentional", "v1")
    entry = Suppression("a", "b", None, None, "intentional", "v1")  # a proven pair's (ADR-0017)
    assert entry.vectors_for("b", "a") is None
    with pytest.raises(ValueError, match="do not belong"):
        entry.vectors_for("a", "c")


def _ref(file: str) -> UnitRef:
    return UnitRef(file, "f", LineRange(1, 9), Level.FUNCTION)


def test_a_companys_json_lists_the_first_members_and_counts_them_all() -> None:
    members = tuple(Member(_ref(f"src/m{i % 3}.ts"), f"m{i % 2}", False) for i in range(10))
    d = Company(
        CompanyBasis.RUN, members, run=MatchedRange(LineRange(1, 4), LineRange(5, 8))
    ).to_dict()
    assert len(d["members"]) == COMPANY_SHOWN  # type: ignore[arg-type]
    assert (d["count"], d["more"], d["files"], d["modules"]) == (10, 2, 3, 2)
    assert d["run"] == {"new": [1, 4], "match": [5, 8]}


def test_a_reversed_company_swaps_the_match_for_the_new_unit() -> None:
    match, other = Member(_ref("src/b.ts"), "b", True), Member(_ref("src/c.ts"), "c", False)
    new = Member(_ref("src/a.ts"), "a", True)
    run = MatchedRange(LineRange(1, 4), LineRange(5, 8))
    company = Company(CompanyBasis.RUN, (other, match), run=run, new=new)
    turned = company.reversed(match.unit)
    assert (turned.members, turned.new) == ((other, new), match)
    assert turned.run == run.reversed()
    with pytest.raises(ValueError, match="new unit"):
        dataclasses.replace(company, new=None).reversed(match.unit)


def _tokens(*texts: str) -> tuple[Token, ...]:
    """Tokens by text: a word is an identifier, anything else other; offsets do not matter."""
    kind = {True: TokenKind.IDENTIFIER, False: TokenKind.OTHER}
    return tuple(Token(t, kind[t.replace(".", "").isidentifier()], 0, 0) for t in texts)


def test_callees_are_the_names_before_a_call_less_the_units_own() -> None:
    # `def m(self): return self.foo.bar(x) + baz(1) + qux + Mod.f(2) + m(3)`
    code = _tokens(
        "m", "(", "self", ")", ":", "self", ".", "foo", ".", "bar", "(", "x", ")", "+", "baz",
        "(", "1", ")", "+", "qux", "+", "Mod.f", "(", "2", ")", "+", "m", "(", "3", ")",
    )  # fmt: skip
    unit = _unit(symbol="C.m", tokens=code)
    assert callees(unit) == {"bar", "baz", "f"}
    assert callees(_unit()) == frozenset()


def test_existing_and_a_pairs_candidates_start_unset() -> None:
    """`merge_emit` fills `importable`; `search` sets a pair's candidates."""
    found = Existing(_ref("src/h.ts"), 0.9, 0.8, in_company=False)
    assert found.importable is None
    assert Pair(_unit(), _unit(file="src/b.ts"), Scores(0.9)).existing is None
