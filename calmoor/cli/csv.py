"""calmoor csv -- tidy per-mooring / cross-mooring CSV export."""

import sys
import argparse
from pathlib import Path

from calmoor import csv_export as _csv_export
from calmoor.paths import OUTPUTS_DIR, YAMLS_DIR


def build_parser(subparsers=None):
    kwargs = dict(
        help="tidy per-mooring / cross-mooring CSV export",
        description="Writes cond/temp/press CSVs (wide format) for one mooring, or combined "
                    "across every mooring yaml found in calmoor/yamls/",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  calmoor csv yamls/dsG1_1_2026.mooring.yaml
  calmoor csv --all
  calmoor csv --all --pre 2012_1 --post 2012_2
        """,
    )
    if subparsers is not None:
        parser = subparsers.add_parser("csv", **kwargs)
    else:
        parser = argparse.ArgumentParser(prog="calmoor csv", **kwargs)

    parser.add_argument("mooring", nargs="?", default=None,
                         help="path to one mooring's .mooring.yaml (omit if using --all)")
    parser.add_argument("--all", action="store_true",
                         help="process every *.mooring.yaml found in calmoor/yamls/ and write combined CSVs")
    parser.add_argument("--pre", default=None, help="year folder for the pre-dip (give --pre and/or --post)")
    parser.add_argument("--post", default=None, help="year folder for the post-dip (give --pre and/or --post)")
    parser.add_argument("--out-dir", default=None, help="directory to save CSVs into")
    return parser


def run(args):
    """Execute the csv subcommand. Returns exit code."""
    out_dir = Path(args.out_dir) if args.out_dir else OUTPUTS_DIR / "csv"

    if args.all:
        moorings = sorted(YAMLS_DIR.glob("*.mooring.yaml"))
        if not moorings:
            print(f"Error: no *.mooring.yaml files found under {YAMLS_DIR}")
            return 1
        combined = _csv_export.build_combined_csvs(moorings, out_dir, pre=args.pre, post=args.post)
        for channel, df in combined.items():
            print(f"{channel}_all: {len(df)} rows -> {out_dir / (channel + '_all.csv')}")
        return 0

    if not args.mooring:
        print("Error: provide a mooring yaml path, or use --all")
        return 1

    mooring_yaml_path = Path(args.mooring)
    dfs = _csv_export.build_mooring_csvs(mooring_yaml_path, out_dir, pre=args.pre, post=args.post)
    for channel, df in dfs.items():
        print(f"{channel}: {len(df)} rows -> {out_dir / (channel + '_' + mooring_yaml_path.stem + '.csv')}")
    return 0


def main(argv=None):
    args = build_parser().parse_args(argv)
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
