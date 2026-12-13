"""The `Store` port: the durable state of the check (F10, F12, N4)."""

from collections.abc import Collection, Iterable, Mapping, Sequence
from typing import Protocol, runtime_checkable

from toki.model import (
    BuildKey,
    Event,
    FittedTransform,
    IndexInfo,
    Judgement,
    StatementRun,
    Suppression,
    Unit,
    Vector,
)


@runtime_checkable
class Store(Protocol):
    """The durable state. A failure of the storage raises `AdapterError`. The caller that
    opened a store calls `close` when done with it."""

    def publish_build(self, info: IndexInfo, units: Iterable[Unit]) -> None:
        """Add a finished index build: its record and its units, with their statement runs
        and hash-only units (ADR-0017), all or nothing. Earlier builds are left as they are.
        Raises `AdapterError` when `info.build` is taken, or a unit has a statement with no
        node count (`StatementNode.nodes`)."""
        ...

    def get_builds(self) -> Sequence[IndexInfo]:
        """The records of the published builds, the one published last first."""
        ...

    def remove_builds(self, builds: Collection[str]) -> None:
        """Remove these builds' records and units, all or nothing; unknown ids are ignored.
        Once it returns they stay removed, through a power loss too."""
        ...

    def use_build(self, build: str) -> None:
        """Make `get_units` read this build."""
        ...

    def get_units(self, ids: Iterable[str]) -> Mapping[str, Unit]:
        """One build's units among `ids`, so search hits can be turned back into units;
        unknown ids are left out. Their `runs` are left empty: `runs_by_fingerprint` reads
        those. Raises `AdapterError` when `use_build` chose none, or
        one that is not published, or no longer is."""
        ...

    def runs_by_fingerprint(
        self, fingerprints: Iterable[str]
    ) -> Mapping[str, Sequence[tuple[str, StatementRun]]]:
        """The chosen build's statement runs whose `fingerprint` is among `fingerprints`
        (ADR-0017), by fingerprint: each as the id of the unit it sits in and the run,
        ordered by unit id, then lines. Fingerprints no run has are left out. Raises like
        `get_units`."""
        ...

    def add_suppression(self, entry: Suppression) -> None: ...

    def get_suppression(self, pair_fingerprint: str) -> Suppression | None: ...

    def put_verdict(self, verdict_key: str, cache_version: str, judgement: Judgement) -> None:
        """Cache a verdict under `Config.verdict_key` and `Config.verdict_cache_version`, the
        config version and the judge's identity (N4)."""
        ...

    def get_verdict(self, verdict_key: str, cache_version: str) -> Judgement | None: ...

    def put_transform(self, key: BuildKey, transform: FittedTransform) -> None:
        """Keep the transform fitted for a build key, unless it already has one: it is never
        refitted (N4, ADR-0022 decision 4)."""
        ...

    def get_transform(self, key: BuildKey) -> FittedTransform | None: ...

    def put_vectors(self, identity: str, vectors: Mapping[str, Vector]) -> None:
        """Cache raw vectors by text hash, under the embedder's `Embedder.identity`."""
        ...

    def get_vectors(self, identity: str, hashes: Iterable[str]) -> Mapping[str, Vector]:
        """The vectors cached under `identity` among `hashes`; unknown hashes are left out."""
        ...

    def log_event(self, event: Event) -> None:
        """Append one structured event (F12, N6)."""
        ...

    def close(self) -> None:
        """Release the store's resources; it is not used after."""
        ...
