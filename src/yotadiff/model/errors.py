"""Typed errors. Stages raise them; `pipeline.py` catches them and fails open (N6)."""


class YotadiffError(Exception):
    """Base of every error the package raises on purpose."""


class ConfigError(YotadiffError):
    """A `Config` value is missing or out of range."""


class StageError(YotadiffError):
    """A stage could not finish. `stage` names it for the failure event."""

    def __init__(self, stage: str, message: str) -> None:
        super().__init__(f"{stage}: {message}")
        self.stage = stage


class AdapterError(YotadiffError):
    """An adapter's external service failed (git, a model, the index). `adapter` names it."""

    def __init__(self, adapter: str, message: str) -> None:
        super().__init__(f"{adapter}: {message}")
        self.adapter = adapter


class JudgeRefusedError(AdapterError):
    """The judge's service declined to classify one pair (e.g. a safety refusal).

    Stage 7 drops that pair alone and logs it, rather than failing the whole check: a
    refusal says nothing about the pair, and precision comes first (N1).
    """
