"""The module map: which module a file is in, and which modules may depend on which (ADR-0012).

A pure value. `adapters/module_map.py` builds it from the repository's declarations;
`ModuleMap.fallback` builds today's F14 rule (`module_of`). `pipeline.py` adds each module's
public surface with `resolve_public`. Stage 8 reads the map for scope, `public_api` and the
`dependency` a finding needs.
The design is in `docs/records/2026/2026-11-27-module-map/design.md`, section 2.
"""

import hashlib
import posixpath
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum

from toki.model.paths import glob_matches, has_wildcard
from toki.model.units import Level, Unit, module_of

# The prefix of a module the F14 fallback gives a file no declared module claims.
FALLBACK_PREFIX = "dir:"


class MapSource(StrEnum):
    """Where a `ModuleMap`'s modules came from."""

    FALLBACK = "fallback"
    DERIVED = "derived"
    OVERRIDE = "override"
    DERIVED_OVERRIDE = "derived+override"


class Dependency(StrEnum):
    """Whether one module may depend on another. Only an override module that lists
    `depends_on` makes anything `forbidden` (ADR-0012, decision 4)."""

    ALLOWED = "allowed"
    FORBIDDEN = "forbidden"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class Module:
    """One declared module: the path globs it owns and the modules it may depend on."""

    name: str
    paths: tuple[str, ...]  # globs, e.g. ("packages/api/**",)
    entries: tuple[str, ...] | None = None  # its entry files; None = surface unknown
    depends_on: frozenset[str] = frozenset()
    strict: bool = False  # True only when the override lists depends_on
    # (file, top-level symbol) its entry files export, re-exports followed; None = unknown
    public: frozenset[tuple[str, str]] | None = None
    # True when `public` may miss names (a re-export or entry not followed): a name not in
    # it is then of unknown publicness, not "not public"
    partial: bool = False


@dataclass(frozen=True, slots=True)
class ModuleMap:
    """The declared modules, and the F14 fallback for any file none of them claims."""

    modules: tuple[Module, ...]
    source: MapSource
    digest: str  # sha256 of the files read; "" for the fallback
    source_roots: tuple[str, ...] = ("src",)  # for the fallback's modules
    unread: tuple[tuple[str, str], ...] = ()  # (file, facts lost and why) not read
    _by_name: dict[str, Module] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "_by_name", {m.name: m for m in self.modules})

    @classmethod
    def fallback(
        cls, source_roots: tuple[str, ...], unread: tuple[tuple[str, str], ...] = ()
    ) -> "ModuleMap":
        """Today's rule: no declared module, so every file is in its F14 fallback module."""
        return cls((), MapSource.FALLBACK, "", source_roots, unread)

    def module_of(self, path: str) -> str:
        """The module of `path`: the declared module with the most specific matching glob
        (most literal segments before the first wildcard; ties go to the first declared,
        and the read map lists override modules first), else `dir:` and its F14 fallback
        module."""
        declared = self.declared_module(path)
        if declared is not None:
            return declared.name
        return FALLBACK_PREFIX + module_of(path, self.source_roots)

    def declared_module(self, path: str) -> Module | None:
        """The declared module `module_of` gives `path`, or None when none claims it."""
        best: tuple[int, int] | None = None
        found = None
        for i, module in enumerate(self.modules):
            for glob in module.paths:
                if glob_matches(path, glob):
                    rank = (glob_specificity(glob), -i)
                    if best is None or rank > best:
                        best, found = rank, module
        return found

    def is_public(self, unit: Unit) -> bool | None:
        """True when `unit` is part of its module's public surface: an exported function whose
        top-level symbol (`C` for `C.m`) an entry file exports. None when that is unknown: no
        declared module claims the file, the module has no `public` set, or the surface is
        `partial` and does not hold the unit. A missed name must not read as "not public",
        or removing a public function would look safe (design 2.4)."""
        module = self.declared_module(unit.file)
        if module is None or module.public is None:
            return None
        if unit.level is not Level.FUNCTION or not unit.exported:
            return False
        if (unit.file, unit.symbol.split(".", 1)[0]) in module.public:
            return True
        return None if module.partial else False

    def dependency(self, from_: str, to: str) -> Dependency:
        """`allowed` when `from_` is `to` or lists it in `depends_on`; `forbidden` when
        `from_` is strict and does not; else `unknown`. Not transitive."""
        if from_ == to:
            return Dependency.ALLOWED
        module = self._by_name.get(from_)
        if module is None:
            return Dependency.UNKNOWN
        if to in module.depends_on:
            return Dependency.ALLOWED
        return Dependency.FORBIDDEN if module.strict else Dependency.UNKNOWN

    def importable(self, to: str, from_: Iterable[str]) -> Dependency:
        """Whether every module of `from_` may depend on `to`: `forbidden` when any one may
        not (`dependency`), `allowed` when each may (as each may when it is `to`), else
        `unknown`. A pair's `existing` candidate (stage 8) and a family's members (the
        families stage) are importable by this rule."""
        found = {self.dependency(s, to) for s in from_}
        if Dependency.FORBIDDEN in found:
            return Dependency.FORBIDDEN
        return Dependency.ALLOWED if found <= {Dependency.ALLOWED} else Dependency.UNKNOWN

    def is_strict(self, name: str) -> bool:
        """True when `name` is a declared module whose override lists `depends_on`."""
        module = self._by_name.get(name)
        return module is not None and module.strict

    def open_to_both(self, a: str, b: str) -> tuple[str, ...]:
        """The modules both `a` and `b` may depend on, sorted: where a helper shared by the
        two could live. `a` itself counts when `b` may depend on it, and the other way."""
        candidates = self._by_name.keys() | {a, b}
        return tuple(
            sorted(
                name
                for name in candidates
                if self.dependency(a, name) is Dependency.ALLOWED
                and self.dependency(b, name) is Dependency.ALLOWED
            )
        )

    def to_dict(self) -> dict[str, object]:
        """The `module_map` block of the findings document."""
        return {
            "source": self.source.value,
            "digest": self.digest,
            "modules": [m.name for m in self.modules],
            "unread": [file for file, _ in self.unread],
        }


@dataclass(frozen=True, slots=True)
class ReExport:
    """One `export ... from "<specifier>"` statement.

    `names` holds (name in the source file, name exported here) for `export { a as b } from`;
    None for `export * from` (every name but `default`) or, with `namespace` set,
    `export * as ns from` (every name, under `ns`)."""

    specifier: str
    names: tuple[tuple[str, str], ...] | None = None
    namespace: str | None = None


@dataclass(frozen=True, slots=True)
class FileExports:
    """What one source file exports: its own names, as (exported name, local symbol), and
    its re-exports. `export default function f` is ("default", "f").

    An imported name exported again (`import { g } from "./g"; export { g }`) is one of its
    re-exports. `opaque` is True when it has an export form the walk does not model (an exported
    namespace, `export =`, `export import`)."""

    local: tuple[tuple[str, str], ...] = ()
    reexports: tuple[ReExport, ...] = ()
    opaque: bool = False


# A wanted-name marker in `resolve_public`: every name but `default` (`export *`).
_STAR = "*"


def resolve_public(
    entries: Iterable[str],
    exports_of: Callable[[str], FileExports | None],
    files: frozenset[str],
) -> tuple[frozenset[tuple[str, str]], bool]:
    """Every (file, local symbol) the entry files export, directly or through re-exports with
    relative specifiers, followed to any depth (design 2.4, in the file the module
    docstring names), and whether that set is complete.

    `exports_of` gives a file's exports, or None when it cannot say (not parsed). The set is
    not complete when the walk meets a file `exports_of` cannot read, an `opaque` file, a
    specifier that does not resolve to one of `files` (a package name, a path alias, a
    missing file); those names are left out."""
    complete = True
    public: set[tuple[str, str]] = set()
    seen: set[tuple[str, str | None]] = set()
    # (file, wanted): wanted None = every name, _STAR = every name but default, else one name
    stack: list[tuple[str, str | None]] = [(e, None) for e in entries]
    while stack:
        file, wanted = stack.pop()
        if (file, wanted) in seen or (file, None) in seen:
            continue
        seen.add((file, wanted))
        exports = exports_of(file)
        if exports is None:
            complete = False
            continue
        complete = complete and not exports.opaque
        for exported, local in exports.local:
            if _wants(wanted, exported):
                public.add((file, local))
        for re_export in exports.reexports:
            target = resolve_specifier(file, re_export.specifier, files)
            if target is None:
                complete = False
                continue
            if re_export.namespace is not None:
                if _wants(wanted, re_export.namespace):
                    stack.append((target, None))
            elif re_export.names is None:
                if wanted != "default":
                    stack.append((target, _STAR if wanted is None else wanted))
            else:
                stack.extend((target, src) for src, exp in re_export.names if _wants(wanted, exp))
    return frozenset(public), complete


def _wants(wanted: str | None, name: str) -> bool:
    if wanted is None:
        return True
    if wanted == _STAR:
        return name != "default"
    return wanted == name


_SOURCE_SUFFIXES = (".ts", ".tsx", ".mts", ".cts")
# The sources a build output or emitted name may come from: `x.js` from `x.ts` (tsc), `x.mjs`
# from `x.mts` (tsc) or `x.ts` (a bundler), `x.d.ts` from `x.ts`. A TypeScript import may name
# the emitted file: `./x.js` means `./x.ts`.
_EMITTED = {
    ".js": (".ts", ".tsx"),
    ".jsx": (".tsx",),
    ".mjs": (".mts", ".ts", ".tsx"),
    ".cjs": (".cts", ".ts", ".tsx"),
    ".d.ts": (".ts", ".tsx"),
    ".d.mts": (".mts", ".ts", ".tsx"),
    ".d.cts": (".cts", ".ts", ".tsx"),
}
_DECLARATIONS = (".d.ts", ".d.mts", ".d.cts")


def is_source_file(path: str) -> bool:
    """True for a TypeScript source file (`.ts`, `.tsx`, `.mts`, `.cts`), not a `.d.*`
    declaration file."""
    return path.endswith(_SOURCE_SUFFIXES) and not path.endswith(_DECLARATIONS)


def source_file(path: str, files: frozenset[str]) -> str | None:
    """The source file in `files` that the repo-relative `path` names, or None: the path itself
    when it is a source file (not a declaration file), the source of an emitted or declaration
    name (`_EMITTED`: `.js` to `.ts`, `.d.ts` to `.ts`, ...) and the `index.ts` or `index.tsx`
    of a directory with its name (`lib/x.js` from `x/index.ts`), then `path` with `.ts`,
    `.tsx`, `/index.ts` or `/index.tsx` added."""
    decl = next((d for d in _DECLARATIONS if path.endswith(d)), None)
    stem, ext = (path[: -len(decl)], decl) if decl else posixpath.splitext(path)
    candidates = [path] if ext in _SOURCE_SUFFIXES else []
    if ext in _EMITTED:
        candidates += [stem + s for s in (*_EMITTED[ext], "/index.ts", "/index.tsx")]
    candidates += [path + s for s in (".ts", ".tsx", "/index.ts", "/index.tsx")]
    return next((c for c in candidates if c in files), None)


def resolve_specifier(importer: str, specifier: str, files: frozenset[str]) -> str | None:
    """The file in `files` a relative `specifier` in `importer` names (`source_file`), or
    None. A bare specifier (a package) is None."""
    if not specifier.startswith(("./", "../")):
        return None
    return source_file(
        posixpath.normpath(posixpath.join(posixpath.dirname(importer), specifier)), files
    )


def text_hash(text: str) -> str:
    """The SHA-256 of one file's text, as `extend_digest` takes it."""
    return hashlib.sha256(text.encode()).hexdigest()


def extend_digest(digest: str, hashes: Mapping[str, str]) -> str:
    """`digest` extended with each file read, as (path, `text_hash`), in path order: what
    `ModuleMap.digest` holds, so it changes when any file a delivery decision read does."""
    h = hashlib.sha256(digest.encode())
    for path in sorted(hashes):
        h.update(f"{path}\0{hashes[path]}\0".encode())
    return h.hexdigest()


def glob_specificity(glob: str) -> int:
    """How many whole literal path segments `glob` has before its first wildcard."""
    count = 0
    for segment in glob.split("/"):
        if has_wildcard(segment):
            break
        count += 1
    return count
