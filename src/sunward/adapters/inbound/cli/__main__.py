"""Provide the Sunward console entry point."""

from __future__ import annotations

import argparse
from importlib.metadata import version

from sunward.adapters.inbound.cli.commands import configure_commands


def main() -> int:
    """Run the Sunward CLI."""
    parser = argparse.ArgumentParser(prog="sunward")
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {version('sunward')}",
        help="Show version information and exit.",
    )
    configure_commands(parser)
    args = parser.parse_args()
    if not hasattr(args, "run"):
        return 0
    try:
        return args.run(args)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
