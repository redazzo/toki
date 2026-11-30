"""The container prompt of the full-repo sweep, step 1 (`docs/backlog/sweep-design.md`): one
model call that classifies two files whose functions pair off, from their outlines and the
table of matched function pairs, into a container verdict.

It goes through `llm.make_ask` (the Judge port takes unit pairs only), so it sends code (the
signature lines) to a model: on a public target under ADR-0003, on any other only once
ADR-0014 is accepted. A changed prompt, verdict or schema is a new version: `c1` is frozen
by `experiments/logs/2026-11-29-sweep-step1.md`'s Question before any run, and the run
records `prompt_sha256()` in the log's Arms.
"""

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

VERSION = "c1"

# Each container verdict and the action it calls for; None for no action.
ACTIONS: dict[str, str | None] = {
    "duplicated_abstraction": "consolidate the two files into one implementation",
    "parallel_family": "extract the steps the files share into helpers; keep the files",
    "mirror": None,
    "caller_callee": None,
    "shared_vocabulary": None,
    "not_similar": None,
}
VERDICTS = tuple(ACTIONS)
# The verdicts a person would act on: the container is delivered, and the sweep looks inside
# it for block pairs to extract.
WORTH_ACTING = frozenset(v for v, action in ACTIONS.items() if action is not None)

SYSTEM = """\
You review a codebase for duplicated abstractions larger than one function. You are shown two \
source files, A and B, as outlines (their function and method signatures, without bodies), and \
a table of function pairs, one from each file, that an embedding model matched one to one, \
with the cosine similarity of each pair. Matches at these cosines are weak one by one; the \
question is what the two files are to each other as a whole. Choose exactly one verdict:

- duplicated_abstraction: A and B implement the same abstraction twice (two wrappers of one \
service, two copies of one module), so one implementation could serve both callers.
- parallel_family: A and B are siblings that apply the same steps to different things (one \
handler per entity, one adapter per platform). Each has logic of its own, so they should not \
merge, but the steps they share could be extracted.
- mirror: A and B are two sides of one contract (a client call and the server handler for it, \
an encoder and its decoder). They correspond by design; there is nothing to merge.
- caller_callee: one file uses the other; the matches come from the call and the thing called.
- shared_vocabulary: A and B share domain words or a role that many files in the codebase \
share (all handlers look alike), but no logic worth sharing.
- not_similar: none of the above.

Prefer the verdict with no action when the outlines do not show shared logic: a wrong \
duplicated_abstraction or parallel_family costs a person's time. For parallel_family and \
duplicated_abstraction, list in `shared_steps` the matched pairs whose shared logic is worth \
extracting, by the names in the table, each with the step in a few words; otherwise leave it \
empty. Give a one- or two-sentence reason."""

SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": list(VERDICTS)},
        "reason": {"type": "string"},
        "shared_steps": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "a": {"type": "string"},
                    "b": {"type": "string"},
                    "step": {"type": "string"},
                },
                "required": ["a", "b", "step"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["verdict", "reason", "shared_steps"],
    "additionalProperties": False,
}


@dataclass(frozen=True, slots=True)
class Outline:
    """A file as the prompt shows it: its path and its signature lines, in file order."""

    path: str
    signatures: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Match:
    """One matched function pair: the symbol in file A, the symbol in file B, their cosine."""

    a: str
    b: str
    cosine: float


def request_text(a: Outline, b: Outline, matches: Sequence[Match]) -> str:
    """The user prompt for one file pair; matches are listed best cosine first, then by name."""
    ordered = sorted(matches, key=lambda m: (-m.cosine, m.a, m.b))
    rows = "\n".join(f"| {m.a} | {m.b} | {m.cosine:.2f} |" for m in ordered)
    return (
        f"File A: {a.path}\n{_outline(a)}\n\n"
        f"File B: {b.path}\n{_outline(b)}\n\n"
        f"Matched function pairs ({len(ordered)}):\n| A | B | cosine |\n|---|---|---|\n{rows}\n"
    )


def _outline(o: Outline) -> str:
    return "\n".join(f"  {s}" for s in o.signatures) or "  (no signatures)"


def verdict_of(answer: Mapping[str, object]) -> str:
    """The answer's verdict, checked against `VERDICTS`."""
    verdict = answer.get("verdict")
    if not isinstance(verdict, str) or verdict not in ACTIONS:
        raise ValueError(f"not a container verdict: {verdict!r}")
    return verdict


def prompt_sha256() -> str:
    """SHA-256 of the version, system prompt and schema: what the log's Arms records."""
    frozen = json.dumps([VERSION, SYSTEM, SCHEMA], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(frozen.encode()).hexdigest()
