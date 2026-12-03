from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import replace

from yotadiff.model import (
    AdapterError,
    Event,
    FittedTransform,
    IndexInfo,
    Judgement,
    StatementRun,
    Suppression,
    Unit,
    Vector,
)


class FakeStore:
    """Dicts in memory; `events` lists what was logged, in order."""

    def __init__(self) -> None:
        self.builds: dict[str, tuple[IndexInfo, dict[str, Unit]]] = {}
        self._loose: dict[str, Unit] = {}
        self._build: str | None = None
        self.suppressions: dict[str, Suppression] = {}
        self.verdicts: dict[tuple[str, str], Judgement] = {}
        self.transforms: dict[str, FittedTransform] = {}
        self.vectors: dict[tuple[str, str], Vector] = {}
        self.events: list[Event] = []

    @property
    def units(self) -> dict[str, Unit]:
        """Beyond the port: the chosen build's units, else the last one's."""
        build = self._build or next(reversed(self.builds), None)
        return self._loose if build is None else self.builds[build][1]

    def put_units(self, units: Iterable[Unit]) -> None:
        """Beyond the port: add units to the ones `get_units` reads, for a stage's test."""
        self.units.update((u.id, u) for u in units)

    def publish_build(self, info: IndexInfo, units: Iterable[Unit]) -> None:
        if info.build in self.builds:
            raise AdapterError("fake_store", f"build {info.build} exists")
        kept = {u.id: u for u in units}
        if any(s.nodes is None for u in kept.values() for s in u.statements):
            raise AdapterError("fake_store", "a statement has no node count")
        self.builds[info.build] = (info, kept)

    def use_build(self, build: str) -> None:
        self._build = build

    def get_units(self, ids: Iterable[str]) -> Mapping[str, Unit]:
        if self._build is None and self.builds:
            raise AdapterError("fake_store", "no index build chosen")
        if self._build is not None and self._build not in self.builds:
            raise AdapterError("fake_store", f"index build {self._build} is not in the store")
        # As `SqliteStore`: the runs are read by fingerprint, not with the units.
        found = {i: self.units[i] for i in ids if i in self.units}
        return {i: replace(u, runs=()) if u.runs else u for i, u in found.items()}

    def runs_by_fingerprint(
        self, fingerprints: Iterable[str]
    ) -> Mapping[str, Sequence[tuple[str, StatementRun]]]:
        self.get_units([])  # raises as `get_units` does
        wanted = set(fingerprints)
        found: dict[str, list[tuple[str, StatementRun]]] = {}
        for uid in sorted(self.units):
            for run in sorted(self.units[uid].runs, key=lambda r: (r.lines.start, r.lines.end)):
                if run.fingerprint in wanted:
                    found.setdefault(run.fingerprint, []).append((uid, run))
        return found

    def add_suppression(self, entry: Suppression) -> None:
        self.suppressions[entry.pair_fingerprint] = entry

    def get_suppression(self, pair_fingerprint: str) -> Suppression | None:
        return self.suppressions.get(pair_fingerprint)

    def put_verdict(self, verdict_key: str, cache_version: str, judgement: Judgement) -> None:
        self.verdicts[(verdict_key, cache_version)] = judgement

    def get_verdict(self, verdict_key: str, cache_version: str) -> Judgement | None:
        return self.verdicts.get((verdict_key, cache_version))

    def put_transform(self, config_version: str, transform: FittedTransform) -> None:
        self.transforms.setdefault(config_version, transform)

    def get_transform(self, config_version: str) -> FittedTransform | None:
        return self.transforms.get(config_version)

    def put_vectors(self, identity: str, vectors: Mapping[str, Vector]) -> None:
        self.vectors.update(((identity, h), v) for h, v in vectors.items())

    def get_vectors(self, identity: str, hashes: Iterable[str]) -> Mapping[str, Vector]:
        return {h: self.vectors[identity, h] for h in hashes if (identity, h) in self.vectors}

    def get_builds(self) -> Sequence[IndexInfo]:
        return [info for info, _ in reversed(self.builds.values())]

    def remove_builds(self, builds: Collection[str]) -> None:
        for build in builds:
            self.builds.pop(build, None)

    def log_event(self, event: Event) -> None:
        self.events.append(event)

    def close(self) -> None:
        pass
