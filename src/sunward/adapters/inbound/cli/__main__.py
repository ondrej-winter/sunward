"""Provide the Sunward console entry point."""

from __future__ import annotations

import argparse
from importlib.metadata import version


def main() -> int:
    """Run the Sunward CLI."""
    parser = argparse.ArgumentParser(prog="sunward")
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {version('sunward')}",
        help="Show version information and exit.",
    )
    parser.parse_args()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
