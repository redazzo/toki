"""The sweep's container prompt (`experiments/sweep_prompt.py`): verdicts, request, schema.
No model."""

import pytest

from experiments import sweep_prompt as sp

A = sp.Outline("src/a.ts", ("export function getUser(id: string): User", "function parse(b)"))
B = sp.Outline("src/b.ts", ())


def test_worth_acting_are_the_verdicts_with_an_action() -> None:
    assert {"duplicated_abstraction", "parallel_family"} == sp.WORTH_ACTING
    assert set(sp.VERDICTS) == set(sp.SCHEMA["properties"]["verdict"]["enum"])  # type: ignore[index]
    assert "not_similar" in sp.VERDICTS


def test_request_lists_outlines_and_matches_best_first() -> None:
    matches = [sp.Match("parse", "read", 0.61), sp.Match("getUser", "getPost", 0.8)]
    text = sp.request_text(A, B, matches)
    assert "File A: src/a.ts\n  export function getUser(id: string): User\n" in text
    assert "File B: src/b.ts\n  (no signatures)" in text
    assert text.index("| getUser | getPost | 0.80 |") < text.index("| parse | read | 0.61 |")
    assert "Matched function pairs (2):" in text


def test_verdict_of_checks_the_verdict() -> None:
    assert sp.verdict_of({"verdict": "mirror", "reason": "", "shared_steps": []}) == "mirror"
    with pytest.raises(ValueError):
        sp.verdict_of({"verdict": "extract_shared"})


def test_prompt_hash_is_a_sha256() -> None:
    assert len(sp.prompt_sha256()) == 64
    assert sp.prompt_sha256() == sp.prompt_sha256()
