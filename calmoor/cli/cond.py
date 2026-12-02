"""calmoor cond -- MicroCAT conductivity offset figures."""

import sys
import argparse
from pathlib import Path

from calmoor import cond as _cond
from calmoor.paths import OUTPUTS_DIR


def build_parser(subparsers=None):
    kwargs = dict(
        help="MicroCAT conductivity offset figures",
        description="MicroCAT conductivity offset vs inst_cond, gain+offset model",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  calmoor cond yamls/dsG1_1_2026.mooring.yaml
  calmoor cond yamls/dsG1_1_2026.mooring.yaml --min-press 250
  calmoor cond yamls/dsG1_1_2026.mooring.yaml --pre 2012_1 --post 2012_2 --grid
        """,
    )
    if subparsers is not None:
        parser = subparsers.add_parser("cond", **kwargs)
    else:
        parser = argparse.ArgumentParser(prog="calmoor cond", **kwargs)

    parser.add_argument("mooring", help="path to the mooring's .mooring.yaml")
    parser.add_argument("--pre", default=None, help="year folder for the pre-dip (give --pre and/or --post)")
    parser.add_argument("--post", default=None, help="year folder for the post-dip (give --pre and/or --post)")
    parser.add_argument("--min-press", type=float, default=None, help="keep only bl_press greater than this")
    parser.add_argument("--max-press", type=float, default=None, help="keep only bl_press less than this")
    parser.add_argument("--exclude", default=None,
                         help="comma-separated serials to drop "
                              "(default: this mooring's own known_bad: true clamp entries)")
    parser.add_argument("--out-dir", default=None, help="directory to save figures into")
    parser.add_argument("--grid", action="store_true", help="also save the combined grid overview figure")
    parser.add_argument("--show", action="store_true", help="display each figure interactively")
    return parser


def run(args):
    """Execute the cond subcommand. Returns exit code."""
    mooring_yaml_path = Path(args.mooring)
    out_dir = Path(args.out_dir) if args.out_dir else OUTPUTS_DIR / "cond"
    exclude = set(args.exclude.split(",")) if args.exclude else None

    saved = _cond.plot_individual(
        mooring_yaml_path, out_dir, pre=args.pre, post=args.post, exclude_serials=exclude,
        min_press=args.min_press, max_press=args.max_press, show=args.show,
    )
    print(f"saved {len(saved)} individual figures under {out_dir}")

    if args.grid:
        fig = _cond.plot_grid(
            mooring_yaml_path, pre=args.pre, post=args.post, exclude_serials=exclude,
            min_press=args.min_press, max_press=args.max_press, show=False,
        )
        if fig is not None:
            grid_path = out_dir / "grid.png"
            fig.savefig(grid_path, dpi=150)
            print(f"saved grid figure: {grid_path}")
    return 0


def main(argv=None):
    args = build_parser().parse_args(argv)
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
