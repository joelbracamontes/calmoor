"""calmoor press -- MicroCAT/Aquadopp pressure offset figures."""

import sys
import argparse
from pathlib import Path

from calmoor import press as _press
from calmoor.paths import OUTPUTS_DIR

_GROUPS = ("microcat", "aquadopp")


def build_parser(subparsers=None):
    kwargs = dict(
        help="MicroCAT/Aquadopp pressure offset figures",
        description="Pooled constant pressure offset vs ctd_press, no gain term, no verdict",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  calmoor press yamls/dsK2_1_2026.mooring.yaml
  calmoor press yamls/dsG3_1_2026.mooring.yaml --group aquadopp
  calmoor press yamls/dsK2_1_2026.mooring.yaml --pre 2012_1 --post 2012_2
        """,
    )
    if subparsers is not None:
        parser = subparsers.add_parser("press", **kwargs)
    else:
        parser = argparse.ArgumentParser(prog="calmoor press", **kwargs)

    parser.add_argument("mooring", help="path to the mooring's .mooring.yaml")
    parser.add_argument("--group", choices=_GROUPS + ("all",), default="all",
                         help="instrument group to process (default: all)")
    parser.add_argument("--pre", default=None, help="year folder for the pre-dip (give --pre and/or --post)")
    parser.add_argument("--post", default=None, help="year folder for the post-dip (give --pre and/or --post)")
    parser.add_argument("--sensor", default=None, help="CTD sensor to use (default: group's own default)")
    parser.add_argument("--exclude", default=None,
                         help="comma-separated serials to drop "
                              "(default: this mooring's own known_bad: true clamp entries)")
    parser.add_argument("--min-press", type=float, default=800.0,
                         help="only fit stops deeper than this, in dbar (default: 800.0)")
    parser.add_argument("--out-dir", default=None, help="directory to save figures into")
    parser.add_argument("--grid", action="store_true", help="also save the combined grid overview figure")
    parser.add_argument("--show", action="store_true", help="display each figure interactively")
    return parser


def run(args):
    """Execute the press subcommand. Returns exit code."""
    mooring_yaml_path = Path(args.mooring)
    out_dir = Path(args.out_dir) if args.out_dir else OUTPUTS_DIR / "press"
    groups = _GROUPS if args.group == "all" else (args.group,)
    exclude = set(args.exclude.split(",")) if args.exclude else None

    for group_key in groups:
        saved = _press.plot_individual(
            group_key, mooring_yaml_path, out_dir, pre=args.pre, post=args.post,
            sensor=args.sensor, exclude_serials=exclude, min_press=args.min_press,
            show=args.show,
        )
        print(f"saved {len(saved)} {group_key} individual figures under {out_dir}")

        if args.grid:
            fig = _press.plot_grid(
                group_key, mooring_yaml_path, pre=args.pre, post=args.post,
                sensor=args.sensor, exclude_serials=exclude, min_press=args.min_press,
                show=False,
            )
            if fig is not None:
                grid_path = out_dir / f"{group_key}_grid.png"
                fig.savefig(grid_path, dpi=150)
                print(f"saved {group_key} grid figure: {grid_path}")
    return 0


def main(argv=None):
    args = build_parser().parse_args(argv)
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
