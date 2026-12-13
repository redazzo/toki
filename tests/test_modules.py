"""The module map value (`model/modules.py`) and the override file reader
(`adapters/module_map.py`), ADR-0012, design 2.1 and 2.3 in
`docs/records/2026/2026-11-27-module-map/design.md`."""

import json
from typing import NoReturn

import pytest
from fakes import FakeRepo

from toki.adapters import module_map as module_map_adapter
from toki.adapters.module_map import OVERRIDE_PATH, read_module_map, strip_jsonc
from toki.model import (
    AdapterError,
    Dependency,
    FileExports,
    Level,
    LineRange,
    MapSource,
    Module,
    ModuleMap,
    ReExport,
    Unit,
    module_of,
    resolve_public,
)
from toki.model.modules import resolve_specifier

ROOTS = ("src",)


def _map(*modules: Module) -> ModuleMap:
    return ModuleMap(modules, MapSource.OVERRIDE, "d", ROOTS)


# --- module_of ---------------------------------------------------------------------------


@pytest.mark.parametrize("path", ["src/router/trie.ts", "src/index.ts", "lib/x.ts", "a.ts"])
def test_the_fallback_names_the_f14_module_with_a_prefix(path: str) -> None:
    assert ModuleMap.fallback(ROOTS).module_of(path) == "dir:" + module_of(path, ROOTS)


def test_the_most_specific_glob_wins_whatever_the_order() -> None:
    broad = Module("app", ("packages/**",))
    narrow = Module("router", ("packages/app/src/router/**",))
    for m in (_map(broad, narrow), _map(narrow, broad)):
        assert m.module_of("packages/app/src/router/trie.ts") == "router"
        assert m.module_of("packages/app/src/index.ts") == "app"


def test_a_literal_file_beats_its_directory_glob() -> None:
    m = _map(Module("router", ("src/router/**",)), Module("entry", ("src/router/index.ts",)))
    assert m.module_of("src/router/index.ts") == "entry"
    assert m.module_of("src/router/trie.ts") == "router"


def test_equal_specificity_goes_to_the_first_declared() -> None:
    m = _map(Module("a", ("src/x/**",)), Module("b", ("src/x/*.ts",)))
    assert m.module_of("src/x/y.ts") == "a"


def test_an_unclaimed_file_gets_its_fallback_module_beside_a_same_named_one() -> None:
    m = _map(Module("utils", ("packages/utils/**",)))
    assert m.module_of("src/utils/x.ts") == "dir:utils"


# --- dependency --------------------------------------------------------------------------


def test_dependency_allowed_forbidden_and_unknown() -> None:
    strict = Module("web", ("web/**",), depends_on=frozenset({"ui"}), strict=True)
    loose = Module("api", ("api/**",), depends_on=frozenset({"ui"}))
    m = _map(strict, loose, Module("ui", ("ui/**",)))
    assert m.dependency("web", "web") is Dependency.ALLOWED
    assert m.dependency("web", "ui") is Dependency.ALLOWED
    assert m.dependency("web", "api") is Dependency.FORBIDDEN
    assert m.dependency("api", "ui") is Dependency.ALLOWED
    assert m.dependency("api", "web") is Dependency.UNKNOWN
    assert m.dependency("ui", "web") is Dependency.UNKNOWN  # not transitive, no rule
    assert m.dependency("dir:x", "web") is Dependency.UNKNOWN


def test_importable_needs_every_module_allowed() -> None:
    strict = Module("web", ("web/**",), depends_on=frozenset({"ui"}), strict=True)
    loose = Module("api", ("api/**",), depends_on=frozenset({"ui"}))
    m = _map(strict, loose, Module("ui", ("ui/**",)))
    assert m.importable("ui", ("web", "api", "ui")) is Dependency.ALLOWED
    assert m.importable("api", ("web", "api")) is Dependency.FORBIDDEN
    assert m.importable("web", ("api", "web")) is Dependency.UNKNOWN
    assert m.importable("ui", ()) is Dependency.UNKNOWN  # no module says it may


def test_modules_open_to_both_count_each_side_and_strictness() -> None:
    web = Module("web", ("web/**",), depends_on=frozenset({"ui", "log"}), strict=True)
    api = Module("api", ("api/**",), depends_on=frozenset({"ui", "log", "web"}))
    m = _map(web, api, Module("ui", ("ui/**",)), Module("log", ("log/**",)))
    assert m.open_to_both("web", "api") == ("log", "ui", "web")  # api may depend on web
    assert m.open_to_both("api", "dir:x") == ()
    assert m.is_strict("web") and not m.is_strict("api") and not m.is_strict("dir:x")


def test_the_output_block() -> None:
    assert ModuleMap.fallback(ROOTS).to_dict() == {
        "source": "fallback",
        "digest": "",
        "modules": [],
        "unread": [],
    }


# --- the override file (A2, A3) ----------------------------------------------------------

OVERRIDE = """
version = 1

[[module]]
name = "router"
paths = ["src/router/**"]
entries = ["src/router/index.ts"]
depends_on = ["utils"]

[[module]]
name = "utils"
paths = ["src/utils/**", "src/shared/**"]
"""


def _read(text: str | None, rev: str = "h") -> ModuleMap:
    files = {"src/router/a.ts": "", "src/router/index.ts": ""}
    files |= {} if text is None else {OVERRIDE_PATH: text}
    return read_module_map(FakeRepo({rev: files}), rev, ROOTS)


def test_no_override_file_gives_the_fallback() -> None:
    assert _read(None) == ModuleMap.fallback(ROOTS)


def test_the_override_declares_modules_and_their_rules() -> None:
    m = _read(OVERRIDE)
    assert m.source is MapSource.OVERRIDE and len(m.digest) == 64
    router, utils = m.modules
    assert router == Module(
        "router", ("src/router/**",), ("src/router/index.ts",), frozenset({"utils"}), True
    )
    assert utils == Module("utils", ("src/utils/**", "src/shared/**"))
    assert m.module_of("src/shared/x.ts") == "utils"
    assert m.module_of("src/http/x.ts") == "dir:http"
    assert m.dependency("router", "dir:http") is Dependency.FORBIDDEN


def test_override_entries_resolve_to_source_files_or_fail() -> None:
    base = 'version = 1\n[[module]]\nname = "r"\npaths = ["src/router/**"]\n'
    for entry in ("./src/router/index.ts", "src/router/index.js", "src/router"):
        (m,) = _read(base + f'entries = ["{entry}"]\n').modules
        assert m.entries == ("src/router/index.ts",)
    with pytest.raises(AdapterError, match=r"entry 'src/router/indx\.ts' names no source file"):
        _read(base + 'entries = ["src/router/indx.ts"]\n')


def test_an_override_path_naming_a_directory_claims_its_files() -> None:
    text = 'version = 1\n[[module]]\nname = "r"\npaths = ["src/router", "src/lib/"]\n'
    m = _read(text)
    assert m.modules[0].paths == ("src/router/**", "src/lib/**")
    assert m.module_of("src/router/a.ts") == "r" and m.module_of("src/lib/x.ts") == "r"


def test_an_override_module_wins_a_glob_tie_with_a_derived_one() -> None:
    text = 'version = 1\n[[module]]\nname = "api-layer"\npaths = ["packages/api/**"]\n'
    m = _derive(WORKSPACE | {OVERRIDE_PATH: text})
    assert m.module_of("packages/api/src/x.ts") == "api-layer"


def test_the_digest_follows_the_file() -> None:
    assert _read(OVERRIDE).digest != _read(OVERRIDE + "\n").digest


def test_an_empty_depends_on_is_strict() -> None:
    (m,) = _read('version = 1\n[[module]]\nname = "a"\npaths = ["a/**"]\ndepends_on = []\n').modules
    assert m.strict and m.depends_on == frozenset()


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("version = ", "not valid TOML"),
        ("", "version must be 1"),
        ("version = 2", "version must be 1"),
        ("version = 1\nderive = 'yes'", "derive"),
        ("version = 1\nextra = 1", "unknown keys in the file: extra"),
        ("version = 1\nmodule = 1", "array of tables"),
        ('version = 1\n[[module]]\npaths = ["a/**"]', "needs a name"),
        ('version = 1\n[[module]]\nname = "a"\npaths = ["a/**"]\nx = 1', "unknown keys"),
        ('version = 1\n[[module]]\nname = "dir:a"\npaths = ["a/**"]', "fallback's"),
        ('version = 1\n[[module]]\nname = "a"', "at least one path"),
        ('version = 1\n[[module]]\nname = "a"\npaths = "a/**"', "list of strings"),
        ('version = 1\n[[module]]\nname = "a"\npaths = ["/a/**"]', "bad path glob"),
        ('version = 1\n[[module]]\nname = "a"\npaths = ["a/../b"]', "bad path glob"),
        (
            'version = 1\n[[module]]\nname = "a"\npaths = ["a/**"]\ndepends_on = ["b"]',
            "unknown modules: b",
        ),
        (
            'version = 1\n[[module]]\nname = "a"\npaths = ["a/**"]\n'
            '[[module]]\nname = "a"\npaths = ["b/**"]',
            "declared twice: a",
        ),
    ],
)
def test_an_invalid_override_raises_naming_the_file(text: str, message: str) -> None:
    with pytest.raises(AdapterError, match=message) as e:
        _read(text)
    assert OVERRIDE_PATH in str(e.value)


# --- derived from workspace manifests (A3, A4) -------------------------------------------

API_TSCONFIG = """{
  // the api package
  "extends": "../../tsconfig.base",
  "compilerOptions": {"outDir": "lib", "rootDir": "src",},
  "references": [{"path": "../ui"},],
}"""
WORKSPACE = {
    "package.json": '{"private": true, "workspaces": ["packages/*", "!packages/skip"]}',
    "tsconfig.base.json": '{"compilerOptions": {"strict": true /* all */}}',
    "packages/api/package.json": """{"name": "@acme/api",
        "dependencies": {"@acme/ui": "1", "react": "1"}, "devDependencies": {"@acme/test": "1"},
        "exports": {".": {"types": "./lib/index.d.ts", "import": "./lib/index.js"},
                    "./server": "./lib/server.js", "./*": "./lib/*.js"}}""",
    "packages/api/tsconfig.json": API_TSCONFIG,
    "packages/api/src/index.ts": "",
    "packages/api/src/server/index.ts": "",
    "packages/ui/package.json": '{"name": "@acme/ui", "main": "src/index.tsx",'
    ' "peerDependencies": {"@acme/core": "1"}}',
    "packages/ui/src/index.tsx": "",
    "packages/core/package.json": '{"name": "@acme/core", "main": "dist/index.js"}',
    "packages/test/package.json": '{"name": "@acme/test"}',
    "packages/skip/package.json": '{"name": "skip"}',
}


def _derive(files: dict[str, str]) -> ModuleMap:
    return read_module_map(FakeRepo({"h": files}), "h", ROOTS)


def test_each_workspace_package_is_a_module_named_by_its_name() -> None:
    m = _derive(WORKSPACE)
    assert m.source is MapSource.DERIVED and len(m.digest) == 64
    assert m.unread == (
        ("packages/core/package.json", "the public surface: no entry file resolves"),
    )
    assert [x.name for x in m.modules] == ["@acme/api", "@acme/core", "@acme/test", "@acme/ui"]
    assert m.module_of("packages/api/src/x.ts") == "@acme/api"
    assert m.module_of("packages/skip/x.ts") == "dir:packages"


def test_declared_dependencies_are_allowed_and_nothing_is_forbidden() -> None:
    m = _derive(WORKSPACE)
    assert m.dependency("@acme/api", "@acme/ui") is Dependency.ALLOWED
    assert m.dependency("@acme/ui", "@acme/core") is Dependency.ALLOWED  # peer
    assert m.dependency("@acme/api", "@acme/test") is Dependency.UNKNOWN  # dev
    assert m.dependency("@acme/api", "@acme/core") is Dependency.UNKNOWN  # not transitive
    assert not any(x.strict for x in m.modules)


def test_tsconfig_references_are_edges() -> None:
    files = WORKSPACE | {"packages/api/package.json": '{"name": "@acme/api"}'}
    (api,) = [x for x in _derive(files).modules if x.name == "@acme/api"]
    assert api.depends_on == frozenset({"@acme/ui"})


def test_entries_map_build_outputs_back_to_source() -> None:
    entries = {x.name: x.entries for x in _derive(WORKSPACE).modules}
    assert entries["@acme/api"] == ("packages/api/src/index.ts", "packages/api/src/server/index.ts")
    assert entries["@acme/ui"] == ("packages/ui/src/index.tsx",)
    assert entries["@acme/core"] is None  # dist/ with no tsconfig to map it back
    assert entries["@acme/test"] is None


def test_pnpm_workspace_yaml_declares_the_packages() -> None:
    files = {
        "pnpm-workspace.yaml": "packages:\n  - 'libs/*'\n",
        "libs/a/package.json": '{"name": "a"}',
    }
    m = _derive(files)
    assert [x.name for x in m.modules] == ["a"] and m.module_of("libs/a/x.ts") == "a"


def test_no_workspace_manifest_gives_the_fallback() -> None:
    assert _derive({"package.json": '{"name": "hono"}'}) == ModuleMap.fallback(ROOTS)


def test_a_broken_tsconfig_loses_only_its_facts() -> None:
    m = _derive(WORKSPACE | {"tsconfig.base.json": "{"})
    (api,) = [x for x in m.modules if x.name == "@acme/api"]
    assert api.depends_on == frozenset({"@acme/ui"}) and api.entries is None
    assert [f for f, _ in m.unread] == ["tsconfig.base.json", "packages/core/package.json"]


@pytest.mark.parametrize(
    "tsconfig",
    [
        '{"references": 5}',
        '{"compilerOptions": {"outDir": 5}}',
        '{"compilerOptions": {"rootDir": 5, "outDir": "lib"}}',
        '{"references": [5, {"path": 5}]}',
    ],
)
def test_an_odd_shaped_tsconfig_keeps_the_map(tsconfig: str) -> None:
    m = _derive(WORKSPACE | {"packages/api/tsconfig.json": tsconfig})
    assert "@acme/api" in [x.name for x in m.modules]
    assert m.module_of("packages/api/src/x.ts") == "@acme/api"


def test_a_package_that_raises_keeps_its_module_without_facts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def odd(*args: object) -> NoReturn:
        raise TypeError("odd shape")

    monkeypatch.setattr(module_map_adapter, "_entries", odd)
    m = _derive(WORKSPACE)
    assert m.module_of("packages/api/src/x.ts") == "@acme/api"
    assert all(x.entries is None for x in m.modules)
    assert ("packages/api/package.json", "the package's facts: TypeError: odd shape") in m.unread


def test_references_are_not_inherited_through_extends() -> None:
    files = WORKSPACE | {
        "packages/api/package.json": '{"name": "@acme/api"}',
        "packages/base/tsconfig.json": '{"references": [{"path": "../ui"}]}',
        "packages/api/tsconfig.json": '{"extends": "../base/tsconfig.json"}',
    }
    (api,) = [x for x in _derive(files).modules if x.name == "@acme/api"]
    assert api.depends_on == frozenset()


def test_without_root_dir_the_entry_maps_through_include() -> None:
    files = WORKSPACE | {
        "packages/api/package.json": '{"name": "@acme/api", "main": "dist/index.js"}',
        "packages/api/tsconfig.json": '{"compilerOptions": {"outDir": "dist"}, "include": ["src"]}',
        "packages/api/index.ts": "",  # an unrelated file where the old default looked
    }
    (api,) = [x for x in _derive(files).modules if x.name == "@acme/api"]
    assert api.entries == ("packages/api/src/index.ts",) and not api.partial


def test_an_array_extends_is_merged_in_order() -> None:
    files = WORKSPACE | {
        "packages/api/package.json": '{"name": "@acme/api", "main": "out/index.js"}',
        "a.json": '{"compilerOptions": {"outDir": "packages/api/lib"}}',
        "b.json": '{"compilerOptions": {"outDir": "packages/api/out",'
        ' "rootDir": "packages/api/src"}}',
        "packages/api/tsconfig.json": '{"extends": ["../../a.json", "../../b.json"]}',
    }
    (api,) = [x for x in _derive(files).modules if x.name == "@acme/api"]
    assert api.entries == ("packages/api/src/index.ts",)


def test_a_wildcard_entry_makes_the_surface_partial() -> None:
    (api,) = [x for x in _derive(WORKSPACE).modules if x.name == "@acme/api"]
    assert api.partial  # "./*": "./lib/*.js" is not followed


def test_a_broken_package_json_drops_that_package() -> None:
    m = _derive(WORKSPACE | {"packages/ui/package.json": "{,}"})
    assert "@acme/ui" not in [x.name for x in m.modules]
    assert m.module_of("packages/ui/src/index.tsx") == "dir:packages"
    assert [f for f, _ in m.unread] == ["packages/ui/package.json", "packages/core/package.json"]


def test_a_broken_root_manifest_leaves_no_derived_modules() -> None:
    m = _derive(WORKSPACE | {"package.json": "["})
    assert m.modules == () and m.source is MapSource.FALLBACK
    assert [f for f, _ in m.unread] == ["package.json"]


def test_the_override_merges_with_the_derived_modules() -> None:
    text = """version = 1
[[module]]
name = "@acme/ui"
paths = ["packages/ui/**"]
depends_on = ["@acme/api"]
"""
    m = _derive(WORKSPACE | {OVERRIDE_PATH: text})
    assert m.source is MapSource.DERIVED_OVERRIDE
    (ui,) = [x for x in m.modules if x.name == "@acme/ui"]
    assert ui.entries is None and ui.strict  # replaced whole: no derived entries
    assert m.dependency("@acme/ui", "@acme/core") is Dependency.FORBIDDEN
    alone = text.replace("version = 1", "version = 1\nderive = false")
    with pytest.raises(AdapterError, match="unknown modules: @acme/api"):
        _derive(WORKSPACE | {OVERRIDE_PATH: alone})  # depends_on names a module not read
    alone = _derive(WORKSPACE | {OVERRIDE_PATH: alone.replace('depends_on = ["@acme/api"]', "")})
    assert alone.source is MapSource.OVERRIDE and [x.name for x in alone.modules] == ["@acme/ui"]


def test_strip_jsonc_keeps_strings() -> None:
    text = '{"a": "x//y,}", /* c */ "b": [1, 2,], // end\n}'
    assert json.loads(strip_jsonc(text)) == {"a": "x//y,}", "b": [1, 2]}


# --- public surface (design 2.4; A6) -------------------------------------------------------


def _resolve(entries: tuple[str, ...], exports: dict[str, FileExports]) -> set[tuple[str, str]]:
    return set(resolve_public(entries, exports.get, frozenset(exports))[0])


def test_the_surface_follows_named_star_and_namespace_re_exports() -> None:
    exports = {
        "p/index.ts": FileExports(
            (("main", "main"),),
            (
                ReExport("./a", (("helper", "aid"),)),
                ReExport("./b"),
                ReExport("./c", None, "ns"),
                ReExport("lodash"),
            ),
        ),
        "p/a.ts": FileExports((("helper", "helper"), ("other", "other"))),
        "p/b/index.ts": FileExports((("b1", "b1"), ("default", "bDefault"))),
        "p/c.ts": FileExports((("c1", "c1"), ("default", "cDefault"))),
    }
    assert _resolve(("p/index.ts",), exports) == {
        ("p/index.ts", "main"),
        ("p/a.ts", "helper"),
        ("p/b/index.ts", "b1"),  # `export *` leaves out default
        ("p/c.ts", "c1"),
        ("p/c.ts", "cDefault"),  # a namespace takes every name
    }


def test_a_re_export_chain_renames_and_cycles_end() -> None:
    exports = {
        "index.ts": FileExports((), (ReExport("./mid.js", (("b", "c"),)),)),
        "mid.ts": FileExports((("b", "a"),), (ReExport("./index"),)),
    }
    assert _resolve(("index.ts",), exports) == {("mid.ts", "a")}


def test_a_file_that_cannot_be_read_or_resolved_adds_nothing() -> None:
    exports = {"index.ts": FileExports((), (ReExport("./gone"), ReExport("./x")))}
    assert resolve_public(
        ("index.ts",), lambda p: exports.get(p), frozenset({"index.ts", "x.ts"})
    ) == (frozenset(), False)


def test_an_opaque_file_or_an_unresolved_specifier_makes_the_surface_partial() -> None:
    files = frozenset({"index.ts"})
    opaque = {"index.ts": FileExports((("main", "main"),), opaque=True)}
    assert resolve_public(("index.ts",), opaque.get, files)[1] is False
    alias = {"index.ts": FileExports((), (ReExport("@/helper"),))}
    assert resolve_public(("index.ts",), alias.get, files)[1] is False
    plain = {"index.ts": FileExports((("main", "main"),))}
    assert resolve_public(("index.ts",), plain.get, files) == ({("index.ts", "main")}, True)


@pytest.mark.parametrize(
    ("specifier", "expected"),
    [("./x", "a/x.ts"), ("./x.js", "a/x.ts"), ("../b", "b/index.tsx"), ("x", None), ("./y", None)],
)
def test_specifiers_resolve_to_source_files(specifier: str, expected: str | None) -> None:
    files = frozenset({"a/x.ts", "b/index.tsx"})
    assert resolve_specifier("a/i.ts", specifier, files) == expected


def _fn(file: str, symbol: str, exported: bool = True, level: Level = Level.FUNCTION) -> Unit:
    return Unit(file, symbol, level, LineRange(1, 2), "", exported=exported)


def test_is_public_reads_the_surface_and_is_unknown_without_one() -> None:
    surface = frozenset({("p/a.ts", "helper"), ("p/a.ts", "Cls")})
    m = _map(Module("p", ("p/**",), ("p/index.ts",), public=surface), Module("q", ("q/**",)))
    assert m.is_public(_fn("p/a.ts", "helper")) is True
    assert m.is_public(_fn("p/a.ts", "Cls.run")) is True
    assert m.is_public(_fn("p/a.ts", "Cls.secret", exported=False)) is False
    assert m.is_public(_fn("p/a.ts", "other")) is False
    assert m.is_public(_fn("p/a.ts", "helper.for@1", level=Level.BLOCK)) is False
    assert m.is_public(_fn("q/a.ts", "helper")) is None
    assert m.is_public(_fn("src/a.ts", "helper")) is None


def test_a_partial_surface_does_not_say_a_missed_name_is_not_public() -> None:
    surface = frozenset({("p/a.ts", "helper")})
    m = _map(Module("p", ("p/**",), ("p/index.ts",), public=surface, partial=True))
    assert m.is_public(_fn("p/a.ts", "helper")) is True
    assert m.is_public(_fn("p/a.ts", "other")) is None  # maybe re-exported where we lost track
    assert m.is_public(_fn("p/a.ts", "local", exported=False)) is False
