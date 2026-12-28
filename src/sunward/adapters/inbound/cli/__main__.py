"""Provide the Sunward console entry point."""

from __future__ import annotations

import argparse
from importlib.metadata import version

from sunward.adapters.inbound.cli.commands import configure_commands, configure_runtime
from sunward.diagnostics import Event, observe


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
    configure_runtime(parser, args)
    with observe(Event("sunward.command", args.command), enabled=args.settings.diagnostics_enabled) as event:
        try:
            code = args.run(args)
        except (ValueError, OSError) as exc:
            if isinstance(exc, ValueError):
                event.outcome = "conflict" if event.cause == "lock" else "rejected"
                event.cause = event.cause or "input"
            else:
                event.cause = event.cause or "filesystem"
            event.exit_code = 2
            parser.error(str(exc))
        event.exit_code = code
        event.outcome = "success" if code == 0 else "incomplete"
        return code


if __name__ == "__main__":
    raise SystemExit(main())
