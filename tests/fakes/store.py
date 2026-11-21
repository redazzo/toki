from collections.abc import Iterable, Mapping

from yotadiff.model import (
    FailureEvent,
    FittedTransform,
    IndexInfo,
    Judgement,
    OutcomeEvent,
    Suppression,
    Unit,
)


class FakeStore:
    """Dicts in memory; `events` lists what was logged, in order."""

    def __init__(self) -> None:
        self.units: dict[str, Unit] = {}
        self.suppressions: dict[str, Suppression] = {}
        self.verdicts: dict[tuple[str, str], Judgement] = {}
        self.transforms: dict[str, FittedTransform] = {}
        self.events: list[OutcomeEvent | FailureEvent] = []
        self.index_info: IndexInfo | None = None

    def put_units(self, units: Iterable[Unit]) -> None:
        self.units.update((u.id, u) for u in units)

    def get_units(self, ids: Iterable[str]) -> Mapping[str, Unit]:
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
        self.transforms[config_version] = transform

    def get_transform(self, config_version: str) -> FittedTransform | None:
        return self.transforms.get(config_version)

    def put_index_info(self, info: IndexInfo) -> None:
        self.index_info = info

    def clear_index_info(self) -> None:
        self.index_info = None

    def get_index_info(self) -> IndexInfo | None:
        return self.index_info

    def log_event(self, event: OutcomeEvent | FailureEvent) -> None:
        self.events.append(event)

    def close(self) -> None:
        pass
