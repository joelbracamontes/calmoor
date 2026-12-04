"""calmoor temp -- MicroCAT/Solo/TR1050 temperature offset figures."""

import sys
import argparse
from pathlib import Path

from calmoor import temp as _temp
from calmoor.paths import OUTPUTS_DIR

_GROUPS = ("microcat", "solo", "trr")


def build_parser(subparsers=None):
    kwargs = dict(
        help="MicroCAT/Solo/TR1050 temperature offset figures",
        description="Pooled temperature offset vs bl_press, with an accuracy threshold and verdict",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  calmoor temp yamls/dsG2_1_2026.mooring.yaml
  calmoor temp yamls/dsG2_1_2026.mooring.yaml --group solo
  calmoor temp yamls/dsG2_1_2026.mooring.yaml --pre 2012_1 --post 2012_2 --min-press 500
  calmoor temp yamls/dsG2_1_2026.mooring.yaml --x-axis inst
  calmoor temp yamls/dsG2_1_2026.mooring.yaml --group trr --check-t-dependence
        """,
    )
    if subparsers is not None:
        parser = subparsers.add_parser("temp", **kwargs)
    else:
        parser = argparse.ArgumentParser(prog="calmoor temp", **kwargs)

    parser.add_argument("mooring", help="path to the mooring's .mooring.yaml")
    parser.add_argument("--group", choices=_GROUPS + ("all",), default="all",
                         help="instrument group to process (default: all)")
    parser.add_argument("--pre", default=None, help="year folder for the pre-dip (give --pre and/or --post)")
    parser.add_argument("--post", default=None, help="year folder for the post-dip (give --pre and/or --post)")
    parser.add_argument("--sensor", default="s01", help="CTD sensor to use (default: s01)")
    parser.add_argument("--min-press", type=float, default=800.0,
                         help="only fit stops deeper than this, in dbar (default: 800.0)")
    parser.add_argument("--x-axis", choices=("pressure", "inst"), default="pressure",
                         help="what to plot the offset against: bl_press, or the instrument's "
                              "own temperature reading (default: pressure). Display only - "
                              "never changes the fitted offset/threshold.")
    parser.add_argument("--check-t-dependence", action="store_true",
                         help="also test for a real temperature-dependent slope (vs ctd_temp), "
                              "flagging when a flat offset may not be the right model - off by "
                              "default; useful for TR1050 and the old Solo 101xxx batch, not "
                              "needed for MicroCAT or the newer Solo 240xxx batch")
    parser.add_argument("--out-dir", default=None, help="directory to save figures into")
    parser.add_argument("--grid", action="store_true", help="also save the combined grid overview figure")
    parser.add_argument("--show", action="store_true", help="display each figure interactively")
    return parser


def run(args):
    """Execute the temp subcommand. Returns exit code."""
    mooring_yaml_path = Path(args.mooring)
    out_dir = Path(args.out_dir) if args.out_dir else OUTPUTS_DIR / "temp"
    groups = _GROUPS if args.group == "all" else (args.group,)

    grid_suffix = "" if args.x_axis == "pressure" else f"_x{args.x_axis}"
    for group_key in groups:
        saved = _temp.plot_individual(
            group_key, mooring_yaml_path, out_dir, pre=args.pre, post=args.post,
            sensor=args.sensor, min_press=args.min_press, x_axis=args.x_axis, show=args.show,
            check_t_dependence=args.check_t_dependence,
        )
        print(f"saved {len(saved)} {group_key} individual figures under {out_dir}")

        if args.grid:
            fig = _temp.plot_grid(
                group_key, mooring_yaml_path, pre=args.pre, post=args.post,
                sensor=args.sensor, min_press=args.min_press, x_axis=args.x_axis, show=False,
                check_t_dependence=args.check_t_dependence,
            )
            if fig is not None:
                grid_path = out_dir / f"{group_key}_grid{grid_suffix}.png"
                fig.savefig(grid_path, dpi=150)
                print(f"saved {group_key} grid figure: {grid_path}")
    return 0


def main(argv=None):
    args = build_parser().parse_args(argv)
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
