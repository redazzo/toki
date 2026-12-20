"""The module map read from the target repository's declarations (ADR-0038).

Reads through the `Repo` port at the revision being checked, and never runs a file. Modules
come from the workspace manifests (`package.json` `workspaces`, else `pnpm-workspace.yaml`)
and the override file, `.toki/modules.toml`; with neither, the map is the F14 fallback.
Design: `docs/records/2026/2026-11-27-module-map/design.md`, sections 2.2 and 2.3.
No port: `pipeline.py` calls it directly and hands stage 8 the value (ADR-0033, decision 3).
"""

import json
import posixpath
import tomllib
from collections.abc import KeysView
from dataclasses import replace
from typing import Any, NoReturn

import yaml

from toki.adapters.toml_tables import TableChecks
from toki.model import (
    FALLBACK_PREFIX,
    AdapterError,
    MapSource,
    Module,
    ModuleMap,
    extend_digest,
    glob_matches,
    has_wildcard,
    is_repo_glob,
    is_source_file,
    source_file,
    text_hash,
)
from toki.ports import Repo

_NAME = "module_map"
OVERRIDE_PATH = ".toki/modules.toml"
_TOP_KEYS = frozenset({"version", "derive", "module"})
_MODULE_KEYS = frozenset({"name", "paths", "entries", "depends_on"})
_EDGE_KEYS = ("dependencies", "peerDependencies", "optionalDependencies")
_ENTRY_KEYS = ("main", "module", "types")
_BUILD_SUFFIXES = (".d.ts", ".d.mts", ".d.cts", ".js", ".mjs", ".cjs")
_EXTENDS_DEPTH = 5


class OverrideError(AdapterError):
    """The override file cannot be read or is invalid: the caller falls back whole."""

    def __init__(self, message: str) -> None:
        super().__init__(_NAME, f"{OVERRIDE_PATH}: {message}")


_checks = TableChecks(OverrideError)
_fail = _checks.fail
_no_unknown_keys = _checks.no_unknown_keys


def read_module_map(
    repo: Repo, rev: str, source_roots: tuple[str, ...], files: frozenset[str] | None = None
) -> ModuleMap:
    """The module map at `rev`: derived modules merged with the override's, or the fallback.

    `files` are the files at `rev` when the caller has listed them already; else they are
    listed here.

    A derived file that cannot be read loses only its facts, listed in `ModuleMap.unread`.
    An override that cannot be read or is invalid raises `OverrideError`: a half-applied
    override would give rules nobody wrote, so the caller falls back whole (N6).
    """
    reader = _Reader(repo, rev, files)
    override: tuple[Module, ...] | None = None
    derive = True
    if OVERRIDE_PATH in reader.files:
        try:
            text = reader.text(OVERRIDE_PATH)
        except AdapterError as e:  # its reason, without the name of the part that raised it
            raise OverrideError(f"cannot be read: {e.reason}") from e
        try:
            data = tomllib.loads(text)
        except tomllib.TOMLDecodeError as e:
            raise OverrideError(f"not valid TOML ({e})") from e
        override, derive = parse_override(data)
        override = tuple(_resolve_override(m, reader.files) for m in override)
    derived = _derive(reader) if derive else ()
    modules = _merge(derived, override)
    if not modules:
        return ModuleMap.fallback(source_roots, tuple(reader.unread))
    if override is None:
        source = MapSource.DERIVED
    else:
        source = MapSource.DERIVED_OVERRIDE if derived else MapSource.OVERRIDE
    return ModuleMap(modules, source, reader.digest(), source_roots, tuple(reader.unread))


def parse_override(data: dict[str, Any]) -> tuple[tuple[Module, ...], bool]:
    """The modules an override file's TOML declares, and its `derive`. Raises
    `OverrideError` on an unknown key, a `version` other than 1, or a bad glob or name."""
    _no_unknown_keys(data, _TOP_KEYS, "the file")
    if data.get("version") != 1:
        _fail("version must be 1")
    derive = data.get("derive", True)
    if not isinstance(derive, bool):
        _fail("derive must be true or false")
    tables = data.get("module", [])
    if not isinstance(tables, list):
        _fail("module must be an array of tables ([[module]])")
    modules = tuple(_module(t) for t in tables)
    names = [m.name for m in modules]
    if dupes := sorted({n for n in names if names.count(n) > 1}):
        _fail(f"module declared twice: {', '.join(dupes)}")
    return modules, derive


def _resolve_override(module: Module, files: frozenset[str]) -> Module:
    """`module` with each path that has no wildcard and is not a file taken as a directory
    (`src/core` is `src/core/**`), and each entry resolved to its source file
    (`source_file`). An entry that names no source file fails: an empty surface would read
    as "nothing is public"."""
    paths = tuple(p if has_wildcard(p) or p in files else f"{_normal(p)}/**" for p in module.paths)
    entries = None
    if module.entries is not None:
        entries = tuple(
            source_file(_normal(e), files) or _bad_entry(module, e) for e in module.entries
        )
    return replace(module, paths=paths, entries=entries)


def _bad_entry(module: Module, entry: str) -> NoReturn:
    _fail(f"module {module.name!r}: entry {entry!r} names no source file in the tree")


def _merge(derived: tuple[Module, ...], override: tuple[Module, ...] | None) -> tuple[Module, ...]:
    """Override modules, then the derived ones; one with a derived module's name replaces it
    whole (design 2.3). Override modules come first so they win a glob tie (decision 3). An
    override `depends_on` naming no module in the result fails."""
    if override is None:
        return derived
    replaced = {m.name for m in override}
    modules = override + tuple(m for m in derived if m.name not in replaced)
    names = {m.name for m in modules}
    for m in override:
        if unknown := sorted(m.depends_on - names):
            _fail(f"module {m.name!r} depends on unknown modules: {', '.join(unknown)}")
    return modules


# --- deriving from workspace manifests (design 2.2) -----------------------------------------


class _Reader:
    """Reads files at one revision, once each, and keeps what the digest and `unread` need."""

    def __init__(self, repo: Repo, rev: str, files: frozenset[str] | None) -> None:
        self.repo, self.rev = repo, rev
        self.files = frozenset(repo.files_at(rev)) if files is None else files
        self.read: dict[str, str] = {}
        self.unread: list[tuple[str, str]] = []
        self._parsed: dict[str, dict[str, Any] | None] = {}

    def text(self, path: str) -> str:
        if path not in self.read:
            self.read[path] = self.repo.read_file(self.rev, path)
        return self.read[path]

    def parse(self, path: str, lost: str) -> dict[str, Any] | None:
        """`path` as an object (JSON, JSONC for a tsconfig, YAML), or None, with the file
        and `lost` added to `unread`, when it cannot be read as one."""
        if path not in self._parsed:
            try:
                text = self.text(path)
                if path.endswith((".yaml", ".yml")):
                    data = yaml.safe_load(text)
                elif posixpath.basename(path) == "package.json":
                    data = json.loads(text)
                else:
                    data = json.loads(strip_jsonc(text))
                if not isinstance(data, dict):
                    raise ValueError("not an object")
            except (ValueError, yaml.YAMLError, AdapterError) as e:
                self.unread.append((path, f"{lost}: {type(e).__name__}: {e}"))
                data = None
            self._parsed[path] = data
        return self._parsed[path]

    def digest(self) -> str:
        return extend_digest("", {path: text_hash(text) for path, text in self.read.items()})


def _derive(reader: _Reader) -> tuple[Module, ...]:
    """One module per workspace package, named by its `name`, with its allowed edges and
    entry files. Never strict: a manifest says what a package imports today (decision 4)."""
    globs = _workspace_globs(reader)
    if not globs:
        return ()
    include = [g.rstrip("/") for g in globs if not g.startswith("!")]
    exclude = [g[1:].rstrip("/") for g in globs if g.startswith("!")]
    dirs = sorted(
        d
        for f in reader.files
        if posixpath.basename(f) == "package.json" and (d := posixpath.dirname(f))
        if any(glob_matches(d, g) for g in include) and not any(glob_matches(d, g) for g in exclude)
    )
    packages: dict[str, tuple[str, dict[str, Any]]] = {}  # name -> (dir, package.json)
    for d in dirs:
        manifest = reader.parse(f"{d}/package.json", "the package and its facts")
        if manifest is None:
            continue
        name = manifest.get("name")
        if not isinstance(name, str) or not name or name.startswith(FALLBACK_PREFIX):
            reader.unread.append((f"{d}/package.json", "the package: no usable name"))
        elif name in packages:
            reader.unread.append((f"{d}/package.json", f"the package: {name!r} is taken"))
        else:
            packages[name] = (d, manifest)
    owner = {d: name for name, (d, _) in packages.items()}
    modules: list[Module] = []
    for name, (d, manifest) in packages.items():
        try:
            modules.append(_package(reader, name, d, manifest, owner, packages.keys()))
        except Exception as e:  # an odd shape loses this package's facts only (decision 6)
            reader.unread.append(
                (f"{d}/package.json", f"the package's facts: {type(e).__name__}: {e}")
            )
            modules.append(Module(name, (f"{d}/**",)))
    return tuple(modules)


def _workspace_globs(reader: _Reader) -> list[str]:
    """The root `package.json` `workspaces` (an array, or `{packages: [...]}`), else the
    `pnpm-workspace.yaml` `packages`; empty when neither declares any."""
    globs: object = None
    if "package.json" in reader.files:
        root = reader.parse("package.json", "the workspace modules")
        if root is None:
            return []
        globs = root.get("workspaces")
        if isinstance(globs, dict):
            globs = globs.get("packages")
    if globs is None and "pnpm-workspace.yaml" in reader.files:
        pnpm = reader.parse("pnpm-workspace.yaml", "the workspace modules")
        globs = None if pnpm is None else pnpm.get("packages")
    if not isinstance(globs, list):
        return []
    return [_normal(g) for g in globs if isinstance(g, str) and _normal(g)]


def _package(
    reader: _Reader,
    name: str,
    d: str,
    manifest: dict[str, Any],
    owner: dict[str, str],
    names: KeysView[str],
) -> Module:
    edges = {
        dep
        for key in _EDGE_KEYS
        if isinstance(manifest.get(key), dict)
        for dep in manifest[key]
        if dep in names and dep != name
    }
    tsconfig_path = f"{d}/tsconfig.json"
    tsconfig = _tsconfig(reader, tsconfig_path) if tsconfig_path in reader.files else {}
    references = (tsconfig or {}).get("references") or []
    for ref in references if isinstance(references, list) else []:
        target = ref.get("path") if isinstance(ref, dict) else None
        other = _owner_of(_join(d, target), owner) if isinstance(target, str) else None
        if other not in (None, name):
            edges.add(other)
    entries, partial = _entries(reader, d, manifest, tsconfig)
    return Module(name, (f"{d}/**",), entries, frozenset(edges), False, partial=partial)


def _tsconfig(reader: _Reader, path: str, depth: int = 0) -> dict[str, Any] | None:
    """A tsconfig with its relative `extends` merged in (a string or, as in TypeScript 5.0,
    an array, later parents over earlier ones; child keys over the parents',
    `compilerOptions` key by key), `outDir`, `rootDir` and `include` made repo-relative;
    None when any file it extends cannot be read. An `extends` naming a package is skipped.
    `references` is the file's own: tsc does not inherit it."""
    data = reader.parse(path, f"the tsconfig facts of {posixpath.dirname(path) or 'the root'}")
    if data is None:
        return None
    here = posixpath.dirname(path)
    parents = data.get("extends")
    parents = [parents] if isinstance(parents, str) else parents
    merged: dict[str, Any] = {"compilerOptions": {}}
    for parent in parents if isinstance(parents, list) and depth < _EXTENDS_DEPTH else []:
        if not isinstance(parent, str) or not parent.startswith("."):
            continue
        parent_path = _join(here, parent)
        if parent_path not in reader.files and not parent_path.endswith(".json"):
            parent_path += ".json"
        if parent_path not in reader.files:
            continue
        inherited = _tsconfig(reader, parent_path, depth + 1)
        if inherited is None:
            return None
        options = {**merged["compilerOptions"], **inherited.pop("compilerOptions")}
        merged.update(inherited, compilerOptions=options)
    own = data.get("compilerOptions")
    options = dict(merged["compilerOptions"])
    for key, value in (own if isinstance(own, dict) else {}).items():
        is_dir = key in ("outDir", "rootDir") and isinstance(value, str)
        options[key] = _join(here, value) if is_dir else value
    merged.update({k: v for k, v in data.items() if k not in ("compilerOptions", "extends")})
    merged["compilerOptions"] = options
    if isinstance(data.get("include"), list):
        merged["include"] = [_join(here, i) for i in data["include"] if isinstance(i, str)]
    merged["references"] = data.get("references")
    return merged


def _root_dir(tsconfig: dict[str, Any], d: str, out_dir: str, files: frozenset[str]) -> str:
    """Where an `outDir` path maps back to: the `rootDir` when set; else, as tsc infers it,
    the common directory of the package's input files (its source files matched by
    `include`, all of them without one, outside `outDir`), or `d` when it has none."""
    root_dir = tsconfig.get("compilerOptions", {}).get("rootDir")
    if isinstance(root_dir, str):
        return root_dir
    include = tsconfig.get("include")
    globs = [i for i in include if isinstance(i, str)] if isinstance(include, list) else None
    dirs = {
        posixpath.dirname(f)
        for f in files
        if f.startswith(d + "/")
        and is_source_file(f)
        and not (f + "/").startswith(out_dir + "/")
        and "/node_modules/" not in f
        and (globs is None or any(glob_matches(f, g) or glob_matches(f, f"{g}/**") for g in globs))
    }
    return posixpath.commonpath(sorted(dirs)) if dirs else d


def _entries(
    reader: _Reader, d: str, manifest: dict[str, Any], tsconfig: dict[str, Any] | None
) -> tuple[tuple[str, ...] | None, bool]:
    """The package's entry files as source files, and whether some were left out: every
    string leaf of `exports`, else `main`, `module` and `types`; a path under `outDir` mapped
    back to the root (`_root_dir`), then to its source file (`source_file`). None when none
    resolves (logged in `unread` when the package declared any), or when a build output
    needed a tsconfig that could not be read. A wildcard leaf or a leaf that resolves to no
    source file makes the surface partial."""
    exports = manifest.get("exports")
    raw = _leaves(exports if exports is not None else [manifest.get(k) for k in _ENTRY_KEYS])
    options = (tsconfig or {}).get("compilerOptions", {})
    out_dir = options.get("outDir")
    out_dir = out_dir if isinstance(out_dir, str) else None
    found: list[str] = []
    partial = False
    for leaf in raw:
        if "*" in leaf:
            partial = True
            continue
        path = _join(d, leaf)
        if path.endswith(_BUILD_SUFFIXES) and tsconfig is None:
            return None, False
        if out_dir and (path + "/").startswith(out_dir + "/"):
            root = _root_dir(tsconfig or {}, d, out_dir, reader.files)
            path = _join(root, posixpath.relpath(path, out_dir))
        hit = source_file(path, reader.files)
        if hit is None:
            partial = True
        elif hit not in found:
            found.append(hit)
    if not found and raw:
        reader.unread.append((f"{d}/package.json", "the public surface: no entry file resolves"))
    return tuple(found) or None, partial


def _leaves(value: object) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, list):
        return [leaf for v in value for leaf in _leaves(v)]
    return []


def _owner_of(path: str, owner: dict[str, str]) -> str | None:
    """The package whose directory holds `path` (a directory or a tsconfig file in it)."""
    while path:
        if path in owner:
            return owner[path]
        path = posixpath.dirname(path)
    return None


def _join(d: str, rel: str) -> str:
    return _normal(posixpath.join(d, rel))


def _normal(path: str) -> str:
    """`path` repo-relative and normalised; "" for the root or a path outside the repo."""
    path = posixpath.normpath(path.removeprefix("./"))
    return "" if path == "." or path.startswith(("..", "/")) else path


def strip_jsonc(text: str) -> str:
    """JSONC as JSON: `//` and `/* */` comments and trailing commas removed, strings kept."""
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == '"':
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            out.append(text[i : j + 1])
            i = j + 1
        elif text.startswith("//", i):
            j = text.find("\n", i)
            i = n if j < 0 else j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            i = n if j < 0 else j + 2
        else:
            if c in "}]":
                k = len(out) - 1
                while k >= 0 and out[k].isspace():
                    k -= 1
                if k >= 0 and out[k] == ",":
                    del out[k]
            out.append(c)
            i += 1
    return "".join(out)


# --- the override file (design 2.3) ---------------------------------------------------------


def _module(table: object) -> Module:
    if not isinstance(table, dict):
        _fail("each [[module]] must be a table")
    name = table.get("name")
    if not isinstance(name, str) or not name.strip():
        _fail("each [[module]] needs a name")
    _no_unknown_keys(table, _MODULE_KEYS, f"module {name!r}")
    if name.startswith(FALLBACK_PREFIX):
        _fail(f"module {name!r}: names starting {FALLBACK_PREFIX!r} are the fallback's")
    paths = _strings(table, "paths", name)
    if not paths:
        _fail(f"module {name!r} needs at least one path")
    for glob in paths:
        if not is_repo_glob(glob):
            _fail(f"module {name!r}: bad path glob {glob!r} (repo-relative, no '..')")
    entries = _strings(table, "entries", name) if "entries" in table else None
    strict = "depends_on" in table
    depends_on = frozenset(_strings(table, "depends_on", name)) if strict else frozenset()
    return Module(name, paths, entries, depends_on, strict)


def _strings(table: dict[str, Any], key: str, module: str) -> tuple[str, ...]:
    value = table.get(key, [])
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        _fail(f"module {module!r}: {key} must be a list of strings")
    return tuple(value)
