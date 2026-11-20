"""The entry point: builds the versioned Config (N4) and runs the pipeline.

Stub: only `--version` works yet.
"""

import argparse
from collections.abc import Sequence
from importlib.metadata import version


def main(argv: Sequence[str] | None = None) -> int:
    """Parse the command line and return an exit code."""
    parser = argparse.ArgumentParser(prog="yotadiff")
    parser.add_argument("--version", action="version", version=f"yotadiff {version('yotadiff')}")
    parser.parse_args(argv)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
