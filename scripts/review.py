"""A shim for `toki review`, kept until the repositories whose instructions name this script
call the command instead (ADR-0019, decision 5). It does no I/O of its own.

    .venv/bin/python scripts/review.py [ARGS]    is    toki review [ARGS]
"""

import sys

from toki import cli

if __name__ == "__main__":
    raise SystemExit(cli.main(["review", *sys.argv[1:]]))
