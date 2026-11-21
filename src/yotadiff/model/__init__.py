"""The shared format between stages: Unit, Pair, Verdict, Finding, Config.

Pure frozen dataclasses, plus the pure helpers several stages need (line ranges, the
normalised-code fingerprint, the F14 module fallback). Imports nothing else in the package
(ADR-0001), and no I/O module (the `boundaries` check).
"""

from yotadiff.model.config import (
    DEFAULT_EXCLUDE_GLOBS,
    JUDGE_EFFORTS,
    Config,
    Representation,
    config_from_mapping,
)
from yotadiff.model.errors import (
    AdapterError,
    ConfigError,
    JudgeRefusedError,
    StageError,
    YotadiffError,
)
from yotadiff.model.findings import (
    ACTIONABLE_VERDICTS,
    JUDGE_VERDICTS,
    Confidence,
    Delivery,
    Finding,
    Hit,
    Judgement,
    MatchedRange,
    Pair,
    RangeSource,
    Scope,
    Scores,
    Verdict,
)
from yotadiff.model.fingerprint import code_fingerprint, pair_fingerprint
from yotadiff.model.paths import path_excluded
from yotadiff.model.ranges import LineRange, merge_ranges, overlaps_any
from yotadiff.model.records import (
    FailureEvent,
    FittedTransform,
    IndexInfo,
    Outcome,
    OutcomeEvent,
    Suppression,
    TransformKind,
    Vector,
    apply_transform,
    normalise_rows,
)
from yotadiff.model.units import (
    Change,
    DiffUnits,
    FileDiff,
    Hunk,
    Level,
    StatementNode,
    Structure,
    Token,
    TokenKind,
    Unit,
    UnitRef,
    module_of,
)

__all__ = [
    "ACTIONABLE_VERDICTS",
    "DEFAULT_EXCLUDE_GLOBS",
    "JUDGE_EFFORTS",
    "JUDGE_VERDICTS",
    "AdapterError",
    "Change",
    "Confidence",
    "Config",
    "ConfigError",
    "Delivery",
    "DiffUnits",
    "FailureEvent",
    "FileDiff",
    "Finding",
    "FittedTransform",
    "Hit",
    "Hunk",
    "IndexInfo",
    "JudgeRefusedError",
    "Judgement",
    "Level",
    "LineRange",
    "MatchedRange",
    "Outcome",
    "OutcomeEvent",
    "Pair",
    "RangeSource",
    "Representation",
    "Scope",
    "Scores",
    "StageError",
    "StatementNode",
    "Structure",
    "Suppression",
    "Token",
    "TokenKind",
    "TransformKind",
    "Unit",
    "UnitRef",
    "Vector",
    "Verdict",
    "YotadiffError",
    "apply_transform",
    "code_fingerprint",
    "config_from_mapping",
    "merge_ranges",
    "module_of",
    "normalise_rows",
    "overlaps_any",
    "pair_fingerprint",
    "path_excluded",
]
