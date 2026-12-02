"""calmoor diagnostics -- offset-vs-variance diagnostic figure."""

import sys
import argparse
from pathlib import Path

from calmoor import diagnostics as _diagnostics
from calmoor.paths import OUTPUTS_DIR


def build_parser(subparsers=None):
    kwargs = dict(
        help="offset-vs-variance diagnostic figure",
        description="Temperature offset vs per-stop uncertainty, one panel per instrument "
                    "group (microcat_sm, microcat_smp, tr1050, solo)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  calmoor diagnostics yamls/dsK2_1_2026.mooring.yaml --pre 2026_1 --post 2026_2
        """,
    )
    if subparsers is not None:
        parser = subparsers.add_parser("diagnostics", **kwargs)
    else:
        parser = argparse.ArgumentParser(prog="calmoor diagnostics", **kwargs)

    parser.add_argument("mooring", help="path to the mooring's .mooring.yaml")
    parser.add_argument("--pre", default=None, help="year folder for the pre-dip (give --pre and/or --post)")
    parser.add_argument("--post", default=None, help="year folder for the post-dip (give --pre and/or --post)")
    parser.add_argument("--sensor", default="s01", help="CTD sensor to use (default: s01)")
    parser.add_argument("--out-dir", default=None, help="directory to save the figure into")
    parser.add_argument("--show", action="store_true", help="display the figure interactively")
    return parser


def run(args):
    """Execute the diagnostics subcommand. Returns exit code."""
    mooring_yaml_path = Path(args.mooring)
    out_dir = Path(args.out_dir) if args.out_dir else OUTPUTS_DIR / "diagnostics"

    fig = _diagnostics.plot_offset_vs_variance(
        mooring_yaml_path, pre=args.pre, post=args.post, sensor=args.sensor, show=args.show,
    )
    if fig is None:
        return 1

    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"offset_vs_variance_{mooring_yaml_path.stem}.png"
    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    print(f"saved offset-vs-variance figure: {out_path}")
    return 0


def main(argv=None):
    args = build_parser().parse_args(argv)
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
