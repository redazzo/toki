"""The sweep's report filter: judged groups into `GroupReport`s, in the order given (ADR-0015,
decisions 2-4; spec A1, A8).

Each group's pairs take their judged form from `judged`, keyed by `Pair.label`; a pair not
there (its group was not reached, its judge call failed, or a guardrail dropped its answer)
stays unjudged. `GroupReport.status` then says the group's section. Every group logs one
outcome event under its `group_id`, left-out groups included, so the log counts what the
report leaves out.
"""

from collections.abc import Mapping, Sequence

from yotadiff.model import (
    CandidateGroup,
    Config,
    GroupReport,
    GroupStatus,
    Outcome,
    OutcomeEvent,
    Pair,
)
from yotadiff.ports import Store

_OUTCOMES = {
    GroupStatus.DELIVERED: Outcome.DELIVERED,
    GroupStatus.INTENTIONAL: Outcome.LOGGED,
    GroupStatus.UNJUDGED: Outcome.UNRESOLVED,
    GroupStatus.LEFT_OUT: Outcome.LOGGED,
}


def emit_groups(
    groups: Sequence[CandidateGroup], judged: Mapping[str, Pair], store: Store, config: Config
) -> tuple[GroupReport, ...]:
    """One `GroupReport` per group, in the order given (the sweep's judging order), each
    logged as an `OutcomeEvent` (`finding_id` the group id; `detail` `"sweep <status>:
    <layer> <level>, <n> members, centre <id>"`).

    Raises `StageError` when a member has no fingerprint (`CandidateGroup.group_id`).
    """
    reports: list[GroupReport] = []
    for g in groups:
        report = GroupReport(g, tuple(judged.get(p.label, p) for p in g.pairs))
        status = report.status
        detail = (
            f"sweep {status.value}: {g.layer.value} {g.level.value}, "
            f"{len(g.members)} members, centre {g.centre.id}"
        )
        store.log_event(OutcomeEvent(g.group_id, _OUTCOMES[status], config.version, detail))
        reports.append(report)
    return tuple(reports)
