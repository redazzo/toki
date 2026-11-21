"""The `Store` port: the durable state of the check (F10, F12, N4)."""

from collections.abc import Iterable, Mapping
from typing import Protocol, runtime_checkable

from yotadiff.model import (
    FailureEvent,
    FittedTransform,
    IndexInfo,
    Judgement,
    OutcomeEvent,
    Suppression,
    Unit,
)


@runtime_checkable
class Store(Protocol):
    """The durable state. A failure of the storage raises `AdapterError`. The caller that
    opened a store calls `close` when done with it."""

    def put_units(self, units: Iterable[Unit]) -> None:
        """Keep the indexed units, so search hits can be turned back into units."""
        ...

    def get_units(self, ids: Iterable[str]) -> Mapping[str, Unit]:
        """The stored units among `ids`; unknown ids are left out."""
        ...

    def add_suppression(self, entry: Suppression) -> None: ...

    def get_suppression(self, pair_fingerprint: str) -> Suppression | None: ...

    def put_verdict(self, pair_fingerprint: str, config_version: str, judgement: Judgement) -> None:
        """Cache a verdict under the pair fingerprint and config version (N4)."""
        ...

    def get_verdict(self, pair_fingerprint: str, config_version: str) -> Judgement | None: ...

    def put_transform(self, config_version: str, transform: FittedTransform) -> None:
        """Keep the transform fitted for a config version; it is never refitted (N4)."""
        ...

    def get_transform(self, config_version: str) -> FittedTransform | None: ...

    def put_index_info(self, info: IndexInfo) -> None:
        """Record what the last index build read; replaces the previous record."""
        ...

    def clear_index_info(self) -> None:
        """Forget the index record, so no check loads an index while a build replaces it."""
        ...

    def get_index_info(self) -> IndexInfo | None: ...

    def log_event(self, event: OutcomeEvent | FailureEvent) -> None:
        """Append one structured event (F12, N6)."""
        ...

    def close(self) -> None:
        """Release the store's resources; it is not used after."""
        ...
