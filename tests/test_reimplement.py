"""The blind re-implementation generator (A9, D6) and its CLI call (D14), with a scripted
model in place of `claude`. No model, no network."""

import json
import subprocess
from collections.abc import Mapping
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from fixtures import GitFixture
from test_pipeline import FORMAT_NAME, SUM_PRICES

from experiments import llm, reimplement, runner
from experiments.select_seeds import Seed
from yotadiff.adapters.git_repo import GitRepo
from yotadiff.adapters.ts_parser import TypeScriptParser
from yotadiff.model import Config, Level, LineRange

NEIGHBOUR = "src/cart/format.ts"
FILES = {"src/cart/total.ts": SUM_PRICES, NEIGHBOUR: FORMAT_NAME, "src/view/x.ts": FORMAT_NAME}
CONFIG = Config("v0")
REWRITE = """export function addUp(rows: { price: number }[]): number {
  let sum = 0
  for (const row of rows) sum += row.price
  return sum * 1.2
}"""


class Model:
    """Answers the describer and the re-implementer, and keeps every prompt it was sent."""

    def __init__(self, code: str = REWRITE) -> None:
        self.code = code
        self.prompts: list[tuple[str, str]] = []

    def __call__(self, system: str, prompt: str, schema: Mapping[str, object]) -> llm.Answer:
        self.prompts.append((system, prompt))
        if system == reimplement.PROMPTS[2].describe_system:
            data: dict[str, Any] = {"purpose": "Totals prices plus tax.", "parameters": "rows",
                                    "returns": "number",
                                    "edge_cases": []}  # fmt: skip
        else:
            data = {"name": "addUp", "imports": ["import { x } from './y'"], "code": self.code}
        return llm.Answer(data, "fake-model")


def seed() -> Seed:
    unit = next(u for u in parsed() if u.symbol == "sumPrices")
    return Seed(unit.id, unit.file, "cart", "small", "loop", exported=True)


def parsed() -> list[Any]:
    parser = TypeScriptParser()
    return [u for path, text in FILES.items() for u in parser.parse(path, text)]


def test_the_reimplementer_never_sees_the_seed_and_its_function_lands_in_a_neighbour(
    tmp_path: Path,
) -> None:
    fx = GitFixture(tmp_path / "repo")
    for path, text in FILES.items():
        fx.write(path, text)
    base = fx.commit("base")
    model = Model()

    doc, patches = reimplement.generate(
        [seed()], parsed(), FILES.__getitem__, model, TypeScriptParser(), CONFIG
    )

    assert doc["count"] == 1 and doc["failed"] == [] and doc["models"] == ["fake-model"]
    (case,) = cast(list[dict[str, Any]], doc["cases"])
    (_, described), (_, reimplemented) = model.prompts
    assert SUM_PRICES.removeprefix("export ").strip() in described
    assert "sumPrices" not in reimplemented and "total.ts" not in reimplemented
    assert "Totals prices plus tax." in reimplemented and "Export it." in reimplemented
    assert case["original"] == {"file": "src/cart/total.ts", "lines": [1, 10]}
    assert case["planted"]["file"] == NEIGHBOUR  # same module, not src/view
    head = runner.commit_patch(fx.root, base, patches[case["patch"]], case["id"])
    new = GitRepo(fx.root).read_file(head, NEIGHBOUR)
    assert new.startswith(FORMAT_NAME)  # appended; the neighbour's code is untouched
    lo, hi = case["planted"]["lines"]
    assert "\n".join(new.splitlines()[lo - 1 : hi]) == REWRITE
    assert "import { x } from './y'" in new
    assert 0 < case["similarity"] < 1


def test_an_answer_with_no_function_is_listed_as_failed() -> None:
    doc, patches = reimplement.generate(
        [seed()], parsed(), FILES.__getitem__, Model("const x = 1"), TypeScriptParser(), CONFIG
    )
    assert doc["count"] == 0 and patches == {}
    (failed,) = cast(list[dict[str, str]], doc["failed"])
    assert failed["error"].startswith("ValueError")


def test_answers_are_cached_so_a_rerun_makes_no_call(tmp_path: Path) -> None:
    cache = reimplement.Cache(tmp_path)
    first, second = Model(), Model()
    args = ([seed()], parsed(), FILES.__getitem__)
    a = reimplement.generate(*args, first, TypeScriptParser(), CONFIG, cache=cache)
    b = reimplement.generate(*args, second, TypeScriptParser(), CONFIG, cache=cache)
    assert len(first.prompts) == 2 and second.prompts == [] and a == b


def test_neighbour_keeps_module_and_extension_prefers_short_files_and_is_repeatable() -> None:
    s = Seed("id", "src/m/a.ts", "m", "small", "loop", exported=False)
    files = {"m": ["src/m/a.ts", "src/m/b.ts", "src/m/c.tsx", "src/m/d.ts", "src/m/e.ts"]}
    sizes = {"src/m/b.ts": 900, "src/m/d.ts": 50, "src/m/e.ts": 40}
    picks = {reimplement.neighbour(s, files, sizes.__getitem__, n) for n in range(20)}
    assert picks == {"src/m/d.ts", "src/m/e.ts"}  # never itself, the .tsx, nor the long b.ts
    assert reimplement.neighbour(s, files, sizes.__getitem__, 7) == reimplement.neighbour(
        s, files, sizes.__getitem__, 7
    )
    assert reimplement.neighbour(s, {"m": ["src/m/a.ts", "src/m/b.ts"]}, sizes.__getitem__, 1) == (
        "src/m/b.ts"  # only long files: the shortest
    )
    assert reimplement.neighbour(s, {"m": ["src/m/a.ts"]}, sizes.__getitem__, 1) is None


def test_append_keeps_crlf_and_reports_the_code_lines() -> None:
    text, lines = reimplement.append("a\r\nb\r\n", ["import x"], "f()\ng()")
    assert text == "a\r\nb\r\n\r\nimport x\r\n\r\nf()\r\ng()\r\n"
    assert lines == LineRange(6, 7)
    text, lines = reimplement.append("a\n", ["import {\n  x,\n} from 'y'"], "f()")
    assert text == "a\n\nimport {\n  x,\n} from 'y'\n\nf()\n" and lines == LineRange(7, 7)


def test_the_cli_call_is_blind_and_off_the_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k1")
    monkeypatch.setenv("CLAUDE_API_KEY", "k2")
    seen: dict[str, Any] = {}

    def run(cmd: list[str], **kw: Any) -> subprocess.CompletedProcess[str]:
        seen.update(cmd=cmd, **kw)
        assert list(Path(kw["cwd"]).iterdir()) == []  # an empty directory
        out = {"structured_output": {"a": 1}, "modelUsage": {"claude-x": {}}}
        return subprocess.CompletedProcess(cmd, 0, json.dumps(out), "")

    monkeypatch.setattr(subprocess, "run", run)
    ask, _ = llm.make_ask("cli", "claude-x")
    answer = ask("sys", "the prompt", {"type": "object"})

    assert answer == llm.Answer({"a": 1}, "claude-x")
    cmd = seen["cmd"]
    assert cmd[cmd.index("--tools") + 1] == "" and "--strict-mcp-config" in cmd
    assert cmd[cmd.index("--setting-sources") + 1] == "" and "--bare" not in cmd
    assert seen["input"] == "the prompt"
    assert "ANTHROPIC_API_KEY" not in seen["env"] and "CLAUDE_API_KEY" not in seen["env"]


def test_a_result_without_structured_output_raises() -> None:
    with pytest.raises(llm.LlmError):
        llm.parse_cli(json.dumps({"is_error": True, "result": "rate limited"}))
    with pytest.raises(llm.LlmError):
        llm.parse_cli("not json")


class FakeMessages:
    def __init__(self, response: Any) -> None:
        self.response = response
        self.kwargs: dict[str, Any] = {}

    def create(self, **kwargs: Any) -> Any:
        self.kwargs = kwargs
        return self.response


def api_response(stop: str, text: str) -> Any:
    block = SimpleNamespace(type="text", text=text)
    return SimpleNamespace(stop_reason=stop, content=[block], model="claude-y")


def test_the_api_backend_asks_for_schema_output_and_parses_it() -> None:
    messages = FakeMessages(api_response("end_turn", '{"a": 1}'))
    client = SimpleNamespace(messages=messages)
    answer = llm.api_ask("sys", "the prompt", {"type": "object"}, "claude-y", client)
    assert answer == llm.Answer({"a": 1}, "claude-y")
    assert messages.kwargs["system"] == "sys" and messages.kwargs["model"] == "claude-y"
    assert messages.kwargs["output_config"]["format"]["type"] == "json_schema"
    assert "tools" not in messages.kwargs
    with pytest.raises(llm.LlmError, match="refused"):
        llm.parse_api(api_response("refusal", ""))
    with pytest.raises(llm.LlmError):
        llm.parse_api(api_response("max_tokens", '{"a": '))


def test_make_ask_picks_the_backend_and_its_default_model() -> None:
    assert llm.make_ask("cli")[1] == "sonnet"
    assert llm.make_ask("api")[1] == "claude-sonnet-5-5"
    assert llm.make_ask("api", "claude-z")[1] == "claude-z"
    with pytest.raises(ValueError, match="unknown backend"):
        llm.make_ask("mcp")


def test_only_function_units_count_as_planted() -> None:
    text, lines = reimplement.append(FORMAT_NAME, [], REWRITE)
    found = reimplement.planted_unit(TypeScriptParser(), NEIGHBOUR, text, lines)
    assert found is not None and found.level is Level.FUNCTION and found.symbol == "addUp"


def test_a_cached_answer_for_another_neighbour_is_not_reused(tmp_path: Path) -> None:
    cache = reimplement.Cache(tmp_path)
    args = ([seed()], parsed(), FILES.__getitem__)
    reimplement.generate(*args, Model(), TypeScriptParser(), CONFIG, cache=cache)
    (stored,) = tmp_path.glob("*-reimplement.json")
    stored.write_text(stored.read_text().replace(NEIGHBOUR, "src/cart/other.ts"))
    doc, _ = reimplement.generate(*args, Model(), TypeScriptParser(), CONFIG, cache=cache)
    (failed,) = cast(list[dict[str, str]], doc["failed"])
    assert "cached answer was written for src/cart/other.ts" in failed["error"]


def test_v2_drops_the_steps_and_the_name_of_the_codebase_and_v1_keeps_them() -> None:
    v1, v2 = reimplement.PROMPTS[1], reimplement.PROMPTS[2]
    assert "steps" in cast(list[str], v1.description_schema["required"])
    assert "steps" not in cast(list[str], v2.description_schema["required"])
    assert "hono" in v1.reimplement_system and "hono" not in v2.reimplement_system.lower()
    d = {"purpose": "p", "parameters": "x", "returns": "r", "edge_cases": []}
    assert "Steps:" not in reimplement.render_description(d)
    assert "1. a" in reimplement.render_description({**d, "steps": ["a"]})
