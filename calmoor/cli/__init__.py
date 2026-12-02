"""calmoor command-line interface.

Entry point: the `calmoor` command dispatches to subcommands.

  calmoor cond   -- MicroCAT conductivity offset figures
  calmoor temp   -- MicroCAT/Solo/TR1050 temperature offset figures
  calmoor press  -- MicroCAT/Aquadopp pressure offset figures
  calmoor csv    -- tidy per-mooring / cross-mooring CSV export
  calmoor check  -- verify instrument capture/log files against the setup/cal-dip protocol
  calmoor diagnostics -- offset-vs-variance diagnostic figure
"""

import sys
import argparse

from calmoor.cli import cond as _cond
from calmoor.cli import temp as _temp
from calmoor.cli import press as _press
from calmoor.cli import csv as _csv
from calmoor.cli import check as _check
from calmoor.cli import diagnostics as _diagnostics


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="calmoor",
        description="Mooring-instrument calibration correction tool",
    )
    subparsers = parser.add_subparsers(dest="command", title="commands", metavar="COMMAND")
    subparsers.required = True

    _cond.build_parser(subparsers)
    _temp.build_parser(subparsers)
    _press.build_parser(subparsers)
    _csv.build_parser(subparsers)
    _check.build_parser(subparsers)
    _diagnostics.build_parser(subparsers)

    args = parser.parse_args(argv)

    if args.command == "cond":
        return _cond.run(args)
    if args.command == "temp":
        return _temp.run(args)
    if args.command == "press":
        return _press.run(args)
    if args.command == "csv":
        return _csv.run(args)
    if args.command == "check":
        return _check.run(args)
    if args.command == "diagnostics":
        return _diagnostics.run(args)


if __name__ == "__main__":
    sys.exit(main())
