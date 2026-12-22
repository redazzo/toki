"""Typed errors. Stages raise them; `pipeline.py` catches them and fails open (N6)."""

import errno
import re

# The kinds of fix only a caller can name (`TokiError.fix`): the step names an option not
# every command takes (`--wait`), a command line built from the caller's own (`toki index
# --rebuild`), or a file only the caller knows, so the stage or adapter that raised it leaves
# the step out.
WAIT = "wait"  # another run held the lock too long: a command that takes --wait waits longer
REBUILD = "rebuild"  # the index is damaged or incomplete: rebuilding it, as the caller words it
MORE_TIME = "more_time"  # the check ran out of time: raise it where the caller's config came from


class TokiError(Exception):
    """Base of every error the package raises on purpose. `reason` is its message as a person
    reads it: what happened and what to do, without the name of the part that raised it.
    `str()` is the message after `prefix: ` when a `prefix` is given. `fix` names the kind of
    a further step that only the caller can word (`WAIT`, `REBUILD`, `MORE_TIME`), or is
    None."""

    def __init__(self, message: str, prefix: str | None = None, fix: str | None = None) -> None:
        super().__init__(message if prefix is None else f"{prefix}: {message}")
        self.reason = message
        self.fix = fix


class ConfigError(TokiError):
    """A `Config` value is missing or out of range."""


class StageError(TokiError):
    """A stage could not finish. `stage` names it for the failure event."""

    def __init__(self, stage: str, message: str, fix: str | None = None) -> None:
        super().__init__(message, stage, fix)
        self.stage = stage


class AdapterError(TokiError):
    """An adapter's external service failed (git, a model, the index). `adapter` names it."""

    def __init__(self, adapter: str, message: str, fix: str | None = None) -> None:
        super().__init__(message, adapter, fix)
        self.adapter = adapter


# Steps several adapters end a failure with: for a disk with no room left, and for a file
# that could not be written for a reason the system did not give.
FREE_SPACE = "free some space on that disk, then run it again"
CHECK_DISK = "check that its disk has room and can be written, then run it again"
CHECK_ACCESS = "check that you can read and write it, then run it again"

# The step for a file or folder toki cannot use, by what the system said of it.
_OS_STEPS = {
    errno.ENOSPC: FREE_SPACE,
    errno.EDQUOT: FREE_SPACE,
    errno.EACCES: CHECK_ACCESS,
    errno.EPERM: CHECK_ACCESS,
    errno.EROFS: "check that you can write there, then run it again",
    errno.ENOENT: "check that it is there, then run it again",
    errno.ENOTDIR: "a file stands where a folder should be: move it, then run it again",
    errno.EILSEQ: "save it as UTF-8 text, then run it again",
}
_OS_STEP = "fix that, then run it again"


def reason_of(error: BaseException) -> str:
    """What went wrong, for the person who ran toki: a `TokiError`'s `reason`; for a file or
    folder toki cannot use (`OSError`), `os_reason`; any other error is a bug in toki, and
    named as one."""
    if isinstance(error, TokiError):
        return error.reason
    if isinstance(error, OSError):
        return os_reason(error)
    return f"a bug in toki stopped it ({type(error).__name__}: {error}); please report it"


def os_words(error: OSError) -> str:
    """What the system said of `error`, lower-cased, without `[Errno N]` or a path."""
    said = error.strerror or str(error) or "the system refused it"
    return said[:1].lower() + said[1:]


def words_of(error: BaseException) -> str:
    """What a library said of `error`, for a person: `os_words` for a file or network failure
    the system named,
    else the first line of its text, with no full stop at its end (a step follows); a capital
    that starts a sentence is lowered, one that starts a name (`CUDA`) is kept."""
    said = os_words(error) if isinstance(error, OSError) and error.strerror else str(error)
    lines = (line.strip().rstrip(".") for line in said.splitlines())
    first = next((line for line in lines if line), "no reason given")
    return first[:1].lower() + first[1:] if first[1:2].islower() else first


# A full stop that ends a sentence: one another sentence follows, from a capital.
_SENTENCE_END = re.compile(r"\.\s+(?=[A-Z])")


def first_sentence(words: str) -> str:
    """The first sentence of `words` (as `words_of` gives them), with no full stop at its
    end: for a library that puts its advice to its own callers on the line that says what
    failed, as transformers does when it cannot load a model, where toki gives its own step."""
    return _SENTENCE_END.split(words, maxsplit=1)[0].rstrip(".")


def os_reason(error: OSError, then: str | None = None) -> str:
    """An `OSError` in words: the file or files it names, what the system said (no `[Errno
    N]`), `then` (what came of it, as `so it wrote nothing`) when given, and the step for its
    kind."""
    paths = [str(p) for p in (error.filename, error.filename2) if p is not None]
    where = f"cannot use {' or '.join(paths)}: " if paths else "a file or folder cannot be used: "
    after = "" if then is None else f", {then}"
    return f"{where}{os_words(error)}{after}; {os_step(error)}"


def os_step(error: OSError) -> str:
    """The step for a file or folder toki cannot use, by what the system said of it, ending
    "then run it again"."""
    return _OS_STEPS.get(error.errno or 0, _OS_STEP)
