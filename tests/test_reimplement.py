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
    dropped = (
        "ANTHROPIC_API_KEY",
        "CLAUDE_API_KEY",
        "ANTHROPIC_AUTH_TOKEN",
        "ANTHROPIC_BASE_URL",
        "CLAUDE_CODE_USE_BEDROCK",
        "CLAUDE_CODE_USE_VERTEX",
    )
    for name in dropped:
        monkeypatch.setenv(name, "x")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "subscription")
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
    assert not set(dropped) & set(seen["env"])
    assert seen["env"]["CLAUDE_CODE_OAUTH_TOKEN"] == "subscription"


def test_a_result_without_structured_output_raises() -> None:
    with pytest.raises(llm.LlmError):
        llm.parse_cli(json.dumps({"is_error": True, "result": "rate limited"}))
    with pytest.raises(llm.LlmError):
        llm.parse_cli("not json")
    with pytest.raises(llm.LlmError, match="not a JSON object"):
        llm.parse_cli("[1]")


def test_the_cli_answer_names_the_model_that_wrote_most_of_it() -> None:
    usage = {"claude-small": {"outputTokens": 5}, "claude-big": {"outputTokens": 900}}
    out = {"structured_output": {}, "modelUsage": usage}
    assert llm.parse_cli(json.dumps(out)).model == "claude-big"
    assert llm.parse_cli(json.dumps({"structured_output": {}})).model == "unknown"


def test_a_missing_cli_raises_llm_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def run(cmd: list[str], **kw: Any) -> subprocess.CompletedProcess[str]:
        raise FileNotFoundError("claude")

    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(llm.LlmError, match="could not run the CLI"):
        llm.cli_ask("sys", "p", {"type": "object"}, "sonnet")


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
    found = reimplement.planted_unit(TypeScriptParser(), NEIGHBOUR, text, lines, "addUp")
    assert found is not None and found.level is Level.FUNCTION and found.symbol == "addUp"


def planted(code: str, name: str) -> str | None:
    text, lines = reimplement.append(FORMAT_NAME, [], code)
    found = reimplement.planted_unit(TypeScriptParser(), NEIGHBOUR, text, lines, name)
    return None if found is None else found.symbol


HELPER = "function helper(x: number): number {\n  return x * 2\n}\n"


def test_the_planted_unit_is_the_answers_function_never_a_helper() -> None:
    assert planted(HELPER + REWRITE, "addUp") == "addUp"  # a helper first: still the named one
    assert planted(REWRITE, "sumAll") == "addUp"  # one function, misnamed in the answer
    assert planted(HELPER + REWRITE, "sumAll") is None  # several, none named: no guess
    iife = "export const addUp = (() => {\n  " + HELPER + "  return (n: number) => helper(n)\n})()"
    assert planted(iife, "addUp") is None  # only the helper is a unit; it must not stand in


def test_append_leaves_the_source_as_it_is() -> None:
    source = "a\r\nb\n'\u2028'\fc\n"  # mixed endings, U+2028 and a form feed
    text, lines = reimplement.append(source, [], "f()")
    assert text == source + "\r\nf()\r\n" and lines == LineRange(5, 5)
    text, lines = reimplement.append("a", [], "f()")  # no final line ending
    assert text == "a\n\nf()\n" and lines == LineRange(3, 3)


def test_an_unreadable_cache_file_is_a_miss_and_is_written_again(tmp_path: Path) -> None:
    cache = reimplement.Cache(tmp_path)
    cache.get_or("s", "step", "p", lambda: {"v": 1})
    (stored,) = tmp_path.glob("*-step.json")
    stored.write_text('{"v": ')  # a run stopped mid-write
    assert cache.get_or("s", "step", "p", lambda: {"v": 2})["v"] == 2
    assert json.loads(stored.read_text())["v"] == 2
    assert cache.get_or("s", "step", "another prompt", lambda: {"v": 3})["v"] == 3
    assert list(tmp_path.glob("*.tmp")) == []


def test_a_cached_answer_written_from_another_description_is_made_again(tmp_path: Path) -> None:
    cache = reimplement.Cache(tmp_path)
    args = ([seed()], parsed(), FILES.__getitem__)
    reimplement.generate(*args, Model(), TypeScriptParser(), CONFIG, cache=cache)
    (described,) = tmp_path.glob("*-describe.json")
    described.write_text(described.read_text().replace("Totals prices", "Sums prices"))
    again = Model()
    reimplement.generate(*args, again, TypeScriptParser(), CONFIG, cache=cache)
    ((_, prompt),) = again.prompts  # only the re-implementer is asked again
    assert "Sums prices plus tax." in prompt


def test_a_failed_model_call_fails_the_run_instead_of_shrinking_the_dataset() -> None:
    def down(system: str, prompt: str, schema: Mapping[str, object]) -> llm.Answer:
        raise llm.LlmError("timed out")

    with pytest.raises(llm.LlmError, match="1 model call"):
        reimplement.generate([seed()], parsed(), FILES.__getitem__, down, TypeScriptParser(),
                             CONFIG)  # fmt: skip


def test_a_trial_run_needs_its_own_output_directory(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sys.argv", ["reimplement", "--limit", "3"])
    with pytest.raises(SystemExit) as stopped:
        reimplement.main()
    assert stopped.value.code == 2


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
