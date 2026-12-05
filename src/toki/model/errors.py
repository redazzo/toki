"""Typed errors. Stages raise them; `pipeline.py` catches them and fails open (N6)."""


class TokiError(Exception):
    """Base of every error the package raises on purpose. `reason` is its message as a person
    reads it: what happened and what to do, without the name of the part that raised it.
    `str()` is the message after `prefix: ` when a `prefix` is given."""

    def __init__(self, message: str, prefix: str | None = None) -> None:
        super().__init__(message if prefix is None else f"{prefix}: {message}")
        self.reason = message


class ConfigError(TokiError):
    """A `Config` value is missing or out of range."""


class StageError(TokiError):
    """A stage could not finish. `stage` names it for the failure event."""

    def __init__(self, stage: str, message: str) -> None:
        super().__init__(message, stage)
        self.stage = stage


class AdapterError(TokiError):
    """An adapter's external service failed (git, a model, the index). `adapter` names it."""

    def __init__(self, adapter: str, message: str) -> None:
        super().__init__(message, adapter)
        self.adapter = adapter


class JudgeRefusedError(AdapterError):
    """The judge's service declined to classify one pair (e.g. a safety refusal).

    Stage 7 drops that pair alone and logs it, rather than failing the whole check: a
    refusal says nothing about the pair, and precision comes first (N1).
    """


def reason_of(error: BaseException) -> str:
    """What went wrong, for the person who ran toki: a `TokiError`'s `reason`; any other error
    is a bug in toki, and named as one."""
    if isinstance(error, TokiError):
        return error.reason
    return f"a bug in toki stopped it ({type(error).__name__}: {error}); please report it"
