from collections.abc import Collection, Iterable, Mapping, Sequence

from yotadiff.model import (
    AdapterError,
    FailureEvent,
    FittedTransform,
    IndexInfo,
    Judgement,
    OutcomeEvent,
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
        self.events: list[OutcomeEvent | FailureEvent] = []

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
        self.builds[info.build] = (info, {u.id: u for u in units})

    def use_build(self, build: str) -> None:
        self._build = build

    def get_units(self, ids: Iterable[str]) -> Mapping[str, Unit]:
        if self._build is None and self.builds:
            raise AdapterError("fake_store", "no index build chosen")
        if self._build is not None and self._build not in self.builds:
            raise AdapterError("fake_store", f"index build {self._build} is not in the store")
        return {i: self.units[i] for i in ids if i in self.units}

    def add_suppression(self, entry: Suppression) -> None:
        self.suppressions[entry.pair_fingerprint] = entry

    def get_suppression(self, pair_fingerprint: str) -> Suppression | None:
        return self.suppressions.get(pair_fingerprint)

    def put_verdict(self, pair_fingerprint: str, config_version: str, judgement: Judgement) -> None:
        self.verdicts[(pair_fingerprint, config_version)] = judgement

    def get_verdict(self, pair_fingerprint: str, config_version: str) -> Judgement | None:
        return self.verdicts.get((pair_fingerprint, config_version))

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

    def log_event(self, event: OutcomeEvent | FailureEvent) -> None:
        self.events.append(event)

    def close(self) -> None:
        pass
