"""Generates edited copies of fragments-v1's plants: the fragments set's version 2.

    uv run python -m experiments.fragment_edits [--seed S]

It writes `datasets/fragments-v<VERSION>/` in fragments-v1's format, plus `edit` (one of
`EDITS`) and `base` (the v1 case). The base cases are D8 (ii)'s: `MIN` statements or more, no
sub-block that passes F4, and for a `split` both parts passing it. Only the planted lines of
the patched file change. The edits work on the parser's tokens and statements:

- `rename`: every name the plant declares (`declared`) becomes `value1`, `value2`, ...;
- `literal`: every literal gets another value of its type; `null` and `undefined` have none;
- `insert`: a one-line expression or declaration from a fragments-v1 fragment of a third module
  goes in at the statement boundary nearest the middle; in a `split`, one in each part;
- `delete`: one simple statement, not the first or last, goes; in a `split`, one in each part;
- `rename_insert`: `rename`, then `insert`.

The first of a seeded order of candidates that `check` passes is kept. A base case without one
is skipped for that kind, and counted under its reason. A changed rule or default is a new
`VERSION`.
"""

import argparse
import itertools
import json
import random
import re
from collections import Counter
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

from experiments.common import (
    SEED,
    kinds_kept,
    load_target_units,
    provenance,
    tokens_in,
    unified_patch,
    write_dataset,
)
from experiments.fragment_retrieval import DATASET, case_rows, isolated, parts_checked
from experiments.fragments import Donor, Planted, verified
from experiments.partial_clones import NOT_SIMPLE
from experiments.runner import commit_patch, load_dataset, scratch_clone
from experiments.target import HONO
from toki import pipeline
from toki.model import (
    Config,
    Level,
    LineRange,
    StatementNode,
    Token,
    TokenKind,
    Unit,
    module_of,
    overlaps_any,
)
from toki.ports import Parser
from toki.stages.prepare import prepare

VERSION = 2
CONFIG_VERSION = "v0"
MIN = 5
OUT = Path(__file__).parent / "datasets" / f"fragments-v{VERSION}"
TRIES = 10  # statements tried at each boundary
EDITS = ("rename", "literal", "insert", "delete", "rename_insert")
INSERTED = frozenset({"expression_statement", "lexical_declaration", "variable_declaration"})
NOTHING = {
    "rename": "declares no name",
    "literal": "no literal with another value",
    "insert": "no boundary for a statement",
    "delete": "no statement to delete",
    "rename_insert": "declares no name",
}
OPEN, CLOSE = frozenset({"(", "[", "{", "${"}), frozenset({")", "]", "}"})
# What comes before the brace of a block, not of an object. (None: the plant's start.)
BLOCK_BEFORE = frozenset({")", "=>", "else", "try", "finally", "do", ";", "{", "}", None})
Doc = dict[str, Any]
Pool = Sequence[tuple[str, str]]  # (module, statement)


def wrap(parser: Parser, file: str, code: str) -> Unit:
    """`code` as a unit: its tokens and statements when it is a function's body."""
    head = "function f() {\n"
    f = next(
        u
        for u in parser.parse(file, f"{head}{code}\n}}\n")
        if (u.symbol, u.lines.start) == ("f", 1)
    )
    at, end = len(head), len(head) + len(code)
    return replace(
        f,
        code=code,
        tokens=tokens_in(f, at, end),
        statements=tuple(replace(s, start=s.start - at, end=s.end - at) for s in f.statements),
    )


def fresh(prefix: str, text: str) -> Iterator[str]:
    """`prefix1`, `prefix2`, ... without those that are in `text`."""
    return (n for i in itertools.count(1) if (n := f"{prefix}{i}") not in text)


def spliced(code: str, spans: Sequence[tuple[int, int, str]]) -> str:
    for start, end, new in sorted(spans, reverse=True):
        code = code[:start] + new + code[end:]
    return code


# --- rename -----------------------------------------------------------------------------


def _entries(ts: Sequence[Token], i: int) -> list[int]:
    """The first token of each comma-separated entry of the bracket that opens at `i`."""
    depth, out = 0, [i + 1]
    for j in range(i, len(ts)):
        depth += (ts[j].text in OPEN) - (ts[j].text in CLOSE)
        if depth == 0:
            return out
        if depth == 1 and ts[j].text == ",":
            out.append(j + 1)
    return []


def _bind(ts: Sequence[Token], i: int) -> Iterator[str]:
    """The names the binding pattern at `i` declares."""
    i += ts[i].text == "..."
    if ts[i].kind is TokenKind.IDENTIFIER:
        yield ts[i].text
    elif ts[i].text in ("{", "["):
        for j in _entries(ts, i):
            keyed = ts[i].text == "{" and ts[j + 1].text == ":" if j + 1 < len(ts) else False
            yield from _bind(ts, j + 2 if keyed else j)


def declared(ts: Sequence[Token]) -> list[str]:
    """The names declared in `ts`, in order: the first declarator of each `const`, `let` and
    `var`, and the parameters of a `catch` and of an arrow without a return type."""
    names: list[str] = []
    opened: list[int] = []
    closed: dict[int, int] = {}
    for i, t in enumerate(ts):
        if t.text in OPEN:
            opened.append(i)
        elif t.text in CLOSE and opened:
            closed[i] = opened.pop()
    for i, t in enumerate(ts):
        if t.kind is TokenKind.KEYWORD and t.text in ("const", "let", "var"):
            names += _bind(ts, i + 1)
        elif t.text == "=>" and ts[i - 1].kind is TokenKind.IDENTIFIER and ts[i - 2].text != ":":
            names.append(ts[i - 1].text)
        elif (t.text == "=>" and i - 1 in closed) or (t.text == "catch" and ts[i + 1].text == "("):
            at = closed[i - 1] if t.text == "=>" else i + 1
            names += (n for j in _entries(ts, at) for n in _bind(ts, j))
    return list(dict.fromkeys(names))


def rename(parts: Sequence[Unit], text: str) -> list[str] | None:
    names = list(dict.fromkeys(n for p in parts for n in declared(p.tokens)))
    to = dict(zip(names, fresh("value", text), strict=False))
    return [_renamed(p, to) for p in parts] if names else None


def _renamed(part: Unit, to: Mapping[str, str]) -> str:
    """`part` without its property names changed; a shorthand `{ a }` becomes `{ a: value1 }`."""
    ts, spans = part.tokens, []
    texts: list[str | None] = [None, *(t.text for t in ts), None]
    brackets: list[str] = []
    label = ""  # what follows a `case` or `default`, up to its colon
    for i, t in enumerate(ts):
        before, after = texts[i], texts[i + 2]
        labelled = label == "closed"  # directly after the label's colon
        label = "" if labelled else label
        if t.kind is TokenKind.KEYWORD and t.text in ("case", "default"):
            label = "open"
        elif label == "open" and t.text == ":" and brackets[-1:] == ["block"]:
            label = "closed"
        elif t.text in OPEN:
            block = t.text == "{" and (before in BLOCK_BEFORE or labelled)
            brackets.append("block" if block else t.text)
        elif t.text in CLOSE and brackets:
            brackets.pop()
        elif t.kind is TokenKind.IDENTIFIER and t.text in to and before not in (".", "?."):
            new = to[t.text]
            if brackets and brackets[-1] == "{" and before in ("{", ","):
                if after in (":", "("):
                    continue  # a key or a method
                if after in (",", "}", "="):
                    new = f"{t.text}: {new}"
            spans.append((t.start, t.end, new))
    return spliced(part.code, spans)


# --- literal ----------------------------------------------------------------------------


def _other(t: Token, new: Callable[[], str]) -> str:
    """Another value of the literal `t`'s type, or `t` itself when there is none."""
    s = t.text
    if t.literal_type == "boolean":
        return "false" if s == "true" else "true"
    if t.literal_type == "number":
        n = s.replace("_", "").removesuffix("n")
        if not re.fullmatch(r"\d+|0[xX][\da-fA-F]+|0[bB][01]+|0[oO][0-7]+", n):
            return repr(float(n) + 1)
        return str(int(n, 10 if n.isdigit() else 0) + 1) + s[len(s.rstrip("n")) :]
    if t.literal_type == "regex":
        return f"/{new()}{s[s.rindex('/') :]}"
    if t.literal_type != "string" or not s.strip():
        return s
    quote = s[0] if s[0] in "'\"`" and len(s) > 1 and s[-1] == s[0] else ""
    return quote + new() + quote


def literal(parts: Sequence[Unit], text: str) -> list[str] | None:
    """Equal literals stay equal."""
    names, to, out = fresh("text", text), {}, []
    for p in parts:
        spans = []
        for t in p.tokens:
            if t.kind is TokenKind.LITERAL:
                if t.text not in to:
                    to[t.text] = _other(t, lambda: next(names))
                spans.append((t.start, t.end, to[t.text]))
        out.append(spliced(p.code, spans))
    return out if any(k != v for k, v in to.items()) else None


# --- insert and delete ------------------------------------------------------------------


def _line(code: str, s: StatementNode) -> tuple[int, int]:
    """The start of the first line of `s` and the end of its last."""
    end = code.find("\n", s.end)
    return code.rfind("\n", 0, s.start) + 1, end if end >= 0 else len(code)


def _boundary(part: Unit, k: int) -> bool:
    """Whether a line can go in before statement `k`, or `k` can go, without moving another
    statement into or out of a block."""
    s, prior = part.statements[k], part.statements[k - 1]
    last = next((t.text for t in reversed(part.tokens) if t.end <= s.start), "")
    blank = not part.code[_line(part.code, s)[0] : s.start].strip()
    braced = prior.kind not in NOT_SIMPLE or last in ("{", "}", ":")
    return blank and braced and last not in ("else", "do") and not s.kind.startswith("switch_")


def inserts(part: Unit, pool: Sequence[str]) -> Iterator[str]:
    n = len(part.statements)
    for k in sorted(range(1, n), key=lambda k: (abs(2 * k - n), k)):
        if _boundary(part, k):
            s = part.statements[k]
            at = _line(part.code, s)[0]
            for new in pool[:TRIES]:
                if new not in part.code:
                    yield spliced(part.code, [(at, at, f"{part.code[at : s.start]}{new}\n")])


def deletes(part: Unit, rng: random.Random) -> Iterator[str]:
    middle = range(1, len(part.statements) - 1)
    for k in rng.sample(middle, len(middle)):
        s = part.statements[k]
        start, end = _line(part.code, s)
        if s.kind not in NOT_SIMPLE and _boundary(part, k) and not part.code[s.end : end].strip():
            yield part.code[:start] + part.code[end + 1 :]


def candidates(
    kind: str, parts: Sequence[Unit], text: str, pool: Sequence[str], rng: random.Random,
    again: Callable[[str], Unit],
) -> Iterator[Sequence[str]]:  # fmt: skip
    """The edited parts, best first. In a split, the parts' candidates are taken in step."""
    if kind in ("rename", "literal"):
        made = (rename if kind == "rename" else literal)(parts, text)
        yield from [made] if made else []
    elif kind == "delete":
        yield from zip(*[deletes(p, rng) for p in parts], strict=False)
    elif kind == "rename_insert":
        renamed = rename(parts, text)
        if renamed:
            yield from candidates("insert", [again(c) for c in renamed], text, pool, rng, again)
    else:
        pools = [rng.sample(pool, len(pool)) for _ in parts]
        yield from zip(*[inserts(*p) for p in zip(parts, pools, strict=True)], strict=False)


# --- the dataset ------------------------------------------------------------------------


def regions(raw: Doc) -> list[Doc]:
    """What is planted: the `parts` of a split, else the case itself."""
    parts: list[Doc] | None = raw.get("parts")
    return parts or [raw]


class Generator:
    """One base case: its file before the plant (`source`) and with it (`text`)."""

    def __init__(self, raw: Doc, source: str, text: str, parser: Parser, config: Config) -> None:
        self.raw, self.text, self.parser, self.config = raw, text, parser, config
        self.file = str(raw["planted"]["file"])
        self.lines = [LineRange(*r["planted"]["lines"]) for r in regions(raw)]
        rows = text.split("\n")
        self.before, self.units = self.kept(source), self.kept(text)
        self.parts = [self.wrap("\n".join(rows[x.start - 1 : x.end])) for x in self.lines]
        at = raw["host"].get("lines", [0])[0]
        self.host = next(
            (
                u
                for u in self.before
                if (u.symbol, u.lines.start) == (raw["host"].get("symbol"), at)
            ),
            None,
        )

    def kept(self, text: str) -> list[Unit]:
        """The file's units as `text`, of a kind the config keeps."""
        return kinds_kept(self.parser.parse(self.file, text), self.config)

    def wrap(self, code: str) -> Unit:
        return wrap(self.parser, self.file, code)

    def isolated(self) -> bool:
        checked = parts_checked(prepare(self.units, self.config), self.raw.get("parts", ()))
        return self.raw["statements"] >= MIN and isolated({**self.raw, "parts_checked": checked})

    def check(self, kind: str, codes: Sequence[str]) -> Doc | str:
        """The edited case's own keys and its `text`, or why it is refused. A part with no name
        or literal of its own may stay as it was, the whole plant may not."""
        if list(codes) == [p.code for p in self.parts]:
            return "unchanged"
        rows, lines, shift = self.text.split("\n"), [], 0
        for code, old in zip(codes, self.lines, strict=True):
            start, new = old.start + shift, code.split("\n")
            rows[start - 1 : start - 1 + len(old)] = new
            lines.append(LineRange(start, start + len(new) - 1))
            shift += len(new) - len(old)
        text = "\n".join(rows)
        pieces = [self.wrap(c) for c in codes]
        sizes = [len(p.statements) for p in pieces]
        step = {"delete": -1, "insert": 1, "rename_insert": 1}.get(kind, 0)
        if sizes != [len(p.statements) + step for p in self.parts]:
            return "statement count"
        donor = Donor(
            0, pieces[0], replace(pieces[0], statements=sum((p.statements for p in pieces), ())),
            tuple(pieces),
        )  # fmt: skip
        planted = Planted(text, LineRange(lines[0].start, lines[-1].end), tuple(lines))
        after = self.kept(text)
        if not verified(self.raw["shape"], donor, self.host, planted, self.before, after):
            return "not verified"
        outside = [
            Counter((u.symbol, u.code) for u in units if not overlaps_any(u.lines, at))
            for units, at in ((self.units, self.lines), (after, lines))
        ]
        if outside[0] != outside[1]:
            return "another unit changed"
        kept = [u for u in prepare(after, self.config) if u.level is Level.BLOCK]
        if any(x.contains(u.lines) for u in kept for x in lines):
            return "a sub-block passes F4"
        out: Doc = {
            "text": text,
            "statements": sum(sizes),
            "planted": {"file": self.file, "lines": planted.lines.to_list()},
        }
        if "parts" in self.raw:
            out["host_statements"] = min(sizes)
            out["parts"] = [
                {**p, "planted": {"file": self.file, "lines": x.to_list()}, "statements": n}
                for p, x, n in zip(self.raw["parts"], lines, sizes, strict=True)
            ]
        return out

    def edit(self, kind: str, pool: Pool, seed: int) -> Doc | str:
        """The first candidate that `check` passes, or why there is none."""
        roots = self.config.source_roots
        taken = {module_of(f, roots) for f in (self.file, self.raw["donor"]["file"])}
        rng = random.Random(f"{seed}/{self.raw['id']}/{kind}")
        others = [s for m, s in pool if m not in taken]
        reason = NOTHING[kind]
        for codes in candidates(kind, self.parts, self.text, others, rng, self.wrap):
            made = self.check(kind, codes)
            if isinstance(made, dict):
                return made
            reason = made
        return reason


def statement_pool(
    cases: Sequence[Doc], read: Callable[[str], str], parser: Parser, config: Config
) -> Pool:
    """The one-line expressions and declarations of the cases' `.ts` fragments."""
    out = set()
    for r in (r for c in cases for r in regions(c) if r["original"]["file"].endswith(".ts")):
        file, (start, end) = r["original"]["file"], r["original"]["lines"]
        part = wrap(parser, file, "\n".join(read(file).split("\n")[start - 1 : end]))
        for s in part.statements:
            row = part.code[slice(*_line(part.code, s))].strip()
            if s.kind in INSERTED and row == part.code[s.start : s.end] and "\n" not in row:
                out.add((module_of(file, config.source_roots), row))
    return sorted(out)


def generate(
    doc: Doc, rows: Sequence[tuple[Doc, str, str]], read: Callable[[str], str],
    patched: Callable[[str, str], str], parser: Parser, seed: int, config: Config,
) -> tuple[Doc, dict[str, str]]:  # fmt: skip
    """The document and its patches, from fragments-v1's `doc` and `case_rows`. `patched` gives
    a file with a patch applied."""
    pool = statement_pool([raw for raw, _, _ in rows], read, parser, config)
    bases = []
    for raw, patch, control in rows:
        file = raw["planted"]["file"]
        g = Generator(raw, read(file), patched(file, patch), parser, config)
        if g.isolated():
            bases.append((g, control))
    cases: list[Doc] = []
    patches: dict[str, str] = {}
    skipped: dict[str, Counter[str]] = {k: Counter() for k in EDITS}
    for kind in EDITS:
        for g, control in bases:
            made = g.edit(kind, pool, seed)
            if isinstance(made, str):
                skipped[kind][made] += 1
                continue
            base, case_id = g.raw["id"], f"{g.raw['id']}-{kind}"
            name = f"patches/{case_id}.patch"
            patches[name] = unified_patch(g.file, read(g.file), made.pop("text"))
            patches[g.raw["control"]["patch"]] = control
            cases.append(
                {**g.raw, **made, "id": case_id, "patch": name, "edit": kind, "base": base}
            )
    return {
        **provenance(
            "fragments", VERSION, "experiments/fragment_edits.py", seed, len(bases), config
        ),
        "host_bands": doc["host_bands"],
        "edits": [
            {"edit": k, "cases": sum(c["edit"] == k for c in cases), "skipped": dict(skipped[k])}
            for k in EDITS
        ],
        "count": len(cases),
        "cases": cases,
    }, patches  # fmt: skip


def main() -> None:
    args = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    args.add_argument("--seed", type=int, default=SEED)
    seed = args.parse_args().seed
    config, parser = Config(CONFIG_VERSION), pipeline.make_parser()
    repo, _ = load_target_units(config)
    with scratch_clone() as root:
        scratch = pipeline.make_repo(root)

        def patched(file: str, patch: str) -> str:
            return scratch.read_file(commit_patch(root, HONO.commit, patch, "plant"), file)

        doc, patches = generate(
            json.loads(DATASET.read_text(encoding="utf-8")),
            list(case_rows(DATASET, load_dataset(DATASET))),
            lambda f: repo.read_file(HONO.commit, f), patched, parser, seed, config,
        )  # fmt: skip
    write_dataset(OUT, doc, patches)
    for e in doc["edits"]:
        print(f"{e['edit']:13}: {e['cases']} cases, skipped {e['skipped']}")


if __name__ == "__main__":
    main()
