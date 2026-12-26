"""The sweep's report filter: every group left after deliberate copies and the suppression
list goes into the report, in the order given (ADR-0037, decision 2; ADR-0044, decision 7).

No group is judged, so none is held back: each logs one `delivered` outcome event under its
`group_id`, so the log counts what the report lists (F12).
"""

from collections.abc import Sequence

from toki.model import CandidateGroup, Config, Outcome, OutcomeEvent
from toki.ports import Store


def emit_groups(
    groups: Sequence[CandidateGroup], store: Store, config: Config
) -> tuple[CandidateGroup, ...]:
    """The groups, in the order given (the sweep's queue order), each logged as an
    `OutcomeEvent` (`finding_id` the group id; `detail` `"sweep: <layer> <level>, <n>
    members, centre <id>"`).

    Raises `StageError` when a member has no fingerprint (`CandidateGroup.group_id`).
    """
    for g in groups:
        detail = (
            f"sweep: {g.layer.value} {g.level.value}, "
            f"{len(g.members)} members, centre {g.centre.id}"
        )
        store.log_event(OutcomeEvent(g.group_id, Outcome.DELIVERED, config.version, detail))
    return tuple(groups)
