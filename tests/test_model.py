import dataclasses
import difflib
import json
import random
from dataclasses import replace

import numpy as np
import pytest

from toki.model import (
    JUDGE_KEYS,
    BasePlace,
    Change,
    Config,
    ConfigError,
    FileDiff,
    Finding,
    Hunk,
    Level,
    LineRange,
    MatchedRange,
    Representation,
    Scores,
    StageError,
    Suppression,
    ToHead,
    Token,
    TokenKind,
    TransformKind,
    Unit,
    abstract_tokens,
    callees,
    code_fingerprint,
    config_from_mapping,
    config_to_mapping,
    is_shown,
    merge_ranges,
    module_of,
    overlaps_any,
    pair_fingerprint,
    raw_fingerprint,
    resolve_config,
    tokens_fingerprint,
)
from toki.model.config import _FIELD_KINDS
from toki.model.findings import (
    COMPANY_SHOWN,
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


# --- findings ------------------------------------------------------------------------


def test_a_finding_is_shown_unless_an_old_run_set_it_aside_as_not_similar() -> None:
    assert is_shown(None)  # every finding since ADR-0027: it has no verdict
    assert not is_shown("not_similar")  # a run saved before ADR-0027
    for verdict in ("reuse_existing", "extract_shared", "consolidate_cluster", "intentional"):
        assert is_shown(verdict)


@pytest.mark.parametrize(
    ("hunks", "lines", "expected"),
    [
        ((), (5, 9), (5, 9)),
        ((Hunk(2, 0, 3, 4),), (9, 12), (5, 8)),  # 4 lines inserted above
        ((Hunk(2, 3, 1, 0),), (5, 9), (8, 12)),  # 3 lines deleted above
        ((Hunk(20, 1, 20, 5),), (5, 9), (5, 9)),  # a change below moves nothing
        ((Hunk(6, 0, 7, 2),), (5, 11), (5, 9)),  # 2 lines inserted inside
        ((Hunk(6, 2, 5, 0),), (5, 7), (5, 9)),  # 2 lines deleted inside
        ((Hunk(5, 2, 5, 1),), (5, 8), (5, 9)),  # its first line rewritten from two
        ((Hunk(8, 2, 8, 1),), (5, 8), (5, 9)),  # its last line rewritten from two
        ((Hunk(4, 0, 5, 2),), (5, 9), (5, 7)),  # its first two lines inserted
        ((Hunk(7, 0, 8, 2),), (5, 9), (5, 7)),  # its last two lines inserted
        ((Hunk(4, 0, 5, 9),), (6, 8), None),  # wholly inside an insertion
        ((Hunk(0, 0, 1, 9),), (1, 9), None),  # a new file
    ],
)
def test_a_files_diff_gives_a_ranges_lines_in_the_base(
    hunks: tuple[Hunk, ...], lines: tuple[int, int], expected: tuple[int, int] | None
) -> None:
    base = FileDiff("a.ts", "a.ts", hunks).base_lines(LineRange(*lines))
    assert base == (None if expected is None else LineRange(*expected))


def test_a_range_with_an_unchanged_line_always_has_base_lines() -> None:
    """So a `modified` unit, which holds one, never lacks its base place."""
    rng = random.Random(0)
    for _ in range(300):
        old, new = (rng.choices("abcd", k=rng.randint(0, 9)) for _ in range(2))
        ops = difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes()
        hunks = tuple(
            # git's terms: a side with no lines names the line before it
            Hunk(i1 + (i2 > i1), i2 - i1, j1 + (j2 > j1), j2 - j1)
            for tag, i1, i2, j1, j2 in ops
            if tag != "equal"
        )
        kept = {
            j1 + n + 1: i1 + n + 1
            for tag, i1, i2, j1, _ in ops
            if tag == "equal"
            for n in range(i2 - i1)
        }
        diff = FileDiff("a.ts", "a.ts", hunks)
        for start in range(1, len(new) + 1):
            for end in range(start, len(new) + 1):
                unchanged = [kept[n] for n in range(start, end + 1) if n in kept]
                if not unchanged:
                    continue
                base = diff.base_lines(LineRange(start, end))
                assert base is not None
                assert base.contains(LineRange(unchanged[0], unchanged[-1]))
                assert start not in kept or base.start == kept[start]
                assert end not in kept or base.end == kept[end]


@pytest.mark.parametrize(
    ("hunks", "lines", "expected"),
    [
        ((), (5, 9), (5, 9)),  # no change
        ((Hunk(2, 0, 3, 3),), (5, 9), (8, 12)),  # 3 lines inserted above
        ((Hunk(2, 2, 1, 0),), (5, 9), (3, 7)),  # 2 lines deleted above
        ((Hunk(12, 1, 12, 4),), (5, 9), (5, 9)),  # a change below
        ((Hunk(5, 5, 4, 0),), (5, 9), None),  # every line deleted
    ],
)
def test_a_files_diff_gives_a_base_ranges_lines_in_the_tree(
    hunks: tuple[Hunk, ...], lines: tuple[int, int], expected: tuple[int, int] | None
) -> None:
    head = FileDiff("a.ts", "a.ts", hunks).head_lines(LineRange(*lines))
    assert head == (None if expected is None else LineRange(*expected))


def test_to_head_moves_a_base_place_through_its_files_diff() -> None:
    to_head = ToHead.of(
        (
            FileDiff("a.ts", "b.ts", (Hunk(0, 0, 1, 2),)),  # renamed, 2 lines added at the top
            FileDiff("gone.ts", None, (Hunk(1, 9, 0, 0),)),  # deleted
        )
    )
    ref = UnitRef("a.ts", "f", LineRange(3, 5), Level.FUNCTION)
    assert to_head.ref(ref) == UnitRef("b.ts", "f", LineRange(5, 7), Level.FUNCTION)
    untouched = replace(ref, file="c.ts")
    assert to_head.ref(untouched) == untouched
    assert to_head.lines("gone.ts", LineRange(3, 5)) == LineRange(3, 5)  # kept: nowhere to go


def test_finding_serialises_to_the_schema() -> None:
    f = Finding(
        finding_id="f-1",
        new_unit=_unit(file="src/import/rows.ts", symbol="parseRows", lines=LineRange(40, 72)).ref,
        match_unit=_unit(file="src/import/csv.ts", symbol="readTable", lines=LineRange(12, 58)).ref,
        matched_ranges=(MatchedRange(LineRange(40, 72), LineRange(12, 58)),),
        scores=Scores(embedding_cosine=0.91),
        embedding_model="Qwen/Qwen3-Embedding-0.6B",
        new_base=BasePlace("src/import/old.ts", LineRange(31, 60), "rows"),
        match_base=None,
    )
    d = json.loads(json.dumps(f.to_dict()))
    assert d["kind"] == "cosine" and d["embedding_model"] == "Qwen/Qwen3-Embedding-0.6B"
    assert d["matched_ranges"] == [{"new": [40, 72], "match": [12, 58]}]
    assert d["scores"] == {"embedding_cosine": 0.91, "alignment": None}
    assert d["new_unit"]["lines"] == [40, 72]
    assert d["new_base"] == {"file": "src/import/old.ts", "lines": [31, 60], "symbol": "rows"}
    assert d["match_base"] is None
    assert not {"verdict", "delivery", "scope", "config_version"} & set(d)  # ADR-0035


# --- config and errors -----------------------------------------------------------------


def test_config_defaults_are_valid_and_frozen() -> None:
    c = Config(version="v0")
    assert not c.alignment_enabled
    assert (c.hash_min_nodes, c.hash_max_pairs) == (0, 3)  # hash proof off (ADR-0036)
    assert c.embedding_instruction == ""  # no instruction: v0-v3's vectors (N4)
    assert not JUDGE_KEYS & {f.name for f in dataclasses.fields(c)}  # ADR-0035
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
    ],
)
def test_config_rejects_bad_values(bad: dict[str, object]) -> None:
    kw: dict[str, object] = {"version": "v0", **bad}
    with pytest.raises(ConfigError):
        Config(**kw)  # type: ignore[arg-type]


def test_hash_proof_needs_no_prompt() -> None:
    """ADR-0035: a proven pair is shown without a judge, so hash proof needs no prompt."""
    assert Config("t", hash_min_nodes=30).hash_min_nodes == 30


def test_judge_keys_are_dropped_from_any_config() -> None:
    """ADR-0035, decision 11 (A6): a config that sets a judge key still loads, and the key
    changes nothing."""
    old = {k: "x" for k in JUDGE_KEYS}
    assert config_from_mapping({"version": "t", **old}) == Config("t")
    shipped = {"t": Config("t")}
    assert resolve_config({"version": "t", "judge_backend": "api"}, shipped) == (Config("t"), {})
    extended = resolve_config({"extends": "t", "prompt_version": "p7"}, shipped)
    assert extended == (Config("t"), {})


def test_an_instruction_is_refused_with_alignment_or_a_hosted_model() -> None:
    """Node vectors are made from the bare text, and no instruction is built for a hosted
    model: each refusal names both keys."""
    hosted = "https://api.example.com/v1/embeddings"
    task = "Find code that does the same."
    with pytest.raises(ConfigError, match=r"embedding_instruction.*alignment_enabled"):
        Config("t", embedding_instruction=task, alignment_enabled=True)
    with pytest.raises(ConfigError, match=r"embedding_instruction.*embedding_model embed-1"):
        Config("t", embedding_instruction=task, embedding_model="embed-1", embedding_url=hosted)
    with pytest.raises(ConfigError, match="embedding_instruction must not be only whitespace"):
        Config("t", embedding_instruction=" \n ")
    assert Config("t", alignment_enabled=True).embedding_instruction == ""
    assert Config("t", embedding_model="embed-1", embedding_url=hosted).embedding_instruction == ""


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
            "alignment_enabled": True,
        }
    )
    assert c.exclude_globs == ("**/gen/**",)
    assert c.representation is Representation.NORMALISED
    assert c.transform is TransformKind.NONE
    assert c.gap_open == 2.0 and isinstance(c.gap_open, float)
    assert config_from_mapping({"version": "v0"}) == Config(version="v0")


def test_config_to_mapping_round_trips_through_json() -> None:
    c = Config(
        "v9",
        exclude_globs=("**/gen/**",),
        representation=Representation.NORMALISED,
        transform=TransformKind.NONE,
        embedding_instruction="Find code that does the same.\nTwo lines.",
    )
    data = config_to_mapping(c)
    assert data["representation"] == "normalised" and data["exclude_globs"] == ["**/gen/**"]
    assert config_from_mapping(json.loads(json.dumps(data))) == c


def test_config_from_mapping_knows_every_field() -> None:
    assert set(_FIELD_KINDS) == {f.name for f in dataclasses.fields(Config)}


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ({}, "version is missing: set extends to the shipped config"),
        ({"version": "v", "colour": 1}, "unknown config keys: colour"),
        ({"version": "v", "top_k": "10"}, 'top_k: expected a whole number, got the text "10"'),
        ({"version": "v", "top_k": True}, "top_k: expected a whole number, got true"),
        ({"version": "v", "gap_open": "1"}, 'gap_open: expected a number, got the text "1"'),
        (
            {"version": "v", "exclude_globs": "a"},
            'exclude_globs: expected a list of text, got the text "a"',
        ),
        (
            {"version": "v", "transform": "pca"},
            "transform: 'pca' is not one of none, mean_centre, whiten",
        ),
    ],
)
def test_config_from_mapping_rejects_bad_values(data: dict[str, object], message: str) -> None:
    with pytest.raises(ConfigError, match=message):
        config_from_mapping(data)


def test_stage_error_names_its_stage() -> None:
    e = StageError("embed", "model failed")
    assert e.stage == "embed"
    assert str(e) == "embed: model failed"


def test_a_suppression_entry_has_both_vectors_or_neither() -> None:
    v = np.ones(2, np.float32)
    with pytest.raises(ValueError, match="both vectors or neither"):
        Suppression("a", "b", v, None, "intentional", "v1")
    entry = Suppression("a", "b", None, None, "intentional", "v1")  # a proven pair's (ADR-0036)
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
