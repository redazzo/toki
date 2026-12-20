"""Pure helpers for the words toki prints: a number with its noun."""


def count(k: int, noun: str) -> str:
    """`k` and `noun`, plural unless `k` is 1: `1 file`, `3 files`."""
    return f"{k} {noun}" if k == 1 else f"{k} {noun}s"
