"""calmoor check -- verify instrument capture/log files against the mooring
setup/cal-dip programming protocol.
"""

import argparse
import datetime
import glob
import sys
from pathlib import Path

from calmoor.mooring_config import build_serial_lookup, write_scaffold_yaml
from calmoor.paths import OUTPUTS_DIR, YAMLS_DIR
from calmoor.program_check import check_file

_INSTRUMENT_TYPES = ("microcat", "aquadopp", "rbr")

_TABLE_COLUMNS = {
    "microcat": [
        ("SN", "serial"), ("samplenumber", "samplenumber"),
        ("sample_interval_s", "sample_interval_s"), ("status", "status"),
        ("start_time", "start_time"), ("transmit_realtime", "transmit_realtime"),
    ],
    "aquadopp": [
        ("SN", "serial"), ("start_time", "start_time"),
        ("sample_interval_s", "sample_interval_s"), ("average_interval_s", "average_interval_s"),
        ("blanking_distance_m", "blanking_distance_m"), ("compass_update_s", "compass_update_s"),
        ("coordinate_system", "coordinate_system"), ("speed_of_sound_mode", "speed_of_sound_mode"),
        ("salinity_ppt", "salinity_ppt"),
    ],
}


def build_parser(subparsers=None):
    description = (
        "Checks MicroCAT .cap / Aquadopp .txt,.log files against what the "
        "mooring setup or cal-dip protocol requires to have been programmed. "
        "RBR soloT has no capture file to check. Output is grouped into one "
        ".txt table per mooring - by each file's containing directory (the "
        "normal case: this runs before a real .mooring.yaml exists, since "
        "that file is only written after recovery), or by looking up each "
        "file's serial number against every *.mooring.yaml in calmoor/yamls/ "
        "with --group-by yaml, for re-checking an already-recovered mission."
    )
    epilog = """
Examples:
  calmoor check microcat raw/dsG1_1_2026/*.cap --context deployment
  calmoor check aquadopp dsK3/*.txt --context cal_dip --build-yaml
  calmoor check microcat *.cap --context cal_dip --group-by yaml
  calmoor check rbr --context deployment
    """
    if subparsers is not None:
        parser = subparsers.add_parser(
            "check",
            help="verify instrument capture/log files against the setup/cal-dip protocol",
            description=description,
            formatter_class=argparse.RawDescriptionHelpFormatter,
            epilog=epilog,
        )
    else:
        parser = argparse.ArgumentParser(
            prog="calmoor check",
            description=description,
            formatter_class=argparse.RawDescriptionHelpFormatter,
            epilog=epilog,
        )

    parser.add_argument("instrument_type", choices=_INSTRUMENT_TYPES,
                         help="instrument type to check")
    parser.add_argument("files", nargs="*",
                         help="capture/log file(s) or glob pattern(s); not needed for rbr")
    parser.add_argument("--context", required=True, choices=("deployment", "cal_dip"),
                         help="which protocol this file is being checked against")
    parser.add_argument("--group-by", choices=("directory", "yaml"), default="directory",
                         help="how to group files into one .txt table each: by each "
                              "file's containing directory (default - works before any "
                              "real .mooring.yaml exists), or by looking up the serial "
                              "number in calmoor/yamls/*.mooring.yaml")
    parser.add_argument("--build-yaml", action="store_true",
                         help="also write/update a minimal scaffold .mooring.yaml "
                              "(serial + instrument only) per directory group, under "
                              "calmoor-work/yaml_drafts/ - only valid with --group-by directory")
    parser.add_argument("--out-dir", default=None,
                         help="directory to write the .txt report(s) into "
                              "(default: calmoor-work/check/)")
    return parser


def _expand(patterns):
    paths = []
    for pattern in patterns:
        matches = sorted(glob.glob(pattern))
        if not matches:
            print(f"Warning: no files matched {pattern!r}")
        paths.extend(matches)
    return paths


def _format_table(instrument_type, context, mooring_name, rows):
    columns = _TABLE_COLUMNS[instrument_type]
    header = [label for label, _ in columns] + ["issues"]
    lines = [
        f"calmoor check - {instrument_type} - context: {context} - mooring: {mooring_name}",
        "",
        "\t".join(header),
    ]
    not_checkable = None
    for _, result in rows:
        parsed = result["parsed"]
        values = [str(parsed.get(key, "")) for _, key in columns]
        values.append("; ".join(result["issues"]) if result["issues"] else "-")
        lines.append("\t".join(values))
        not_checkable = result.get("not_checkable")
    if not_checkable:
        lines.append("")
        lines.append("not checkable from these files (verify manually): " + ", ".join(not_checkable))
    return "\n".join(lines)


def _format_report_rbr(context, result):
    lines = [
        f"calmoor check - rbr - context: {context}",
        "",
        result.get("note", ""),
        "",
        "not checkable from any file (verify manually): " + ", ".join(result["not_checkable"]),
    ]
    return "\n".join(lines)


def run(args):
    """Execute the check subcommand. Returns exit code."""
    out_dir = Path(args.out_dir) if args.out_dir else OUTPUTS_DIR / "check"
    out_dir.mkdir(parents=True, exist_ok=True)
    timestamp = f"{datetime.datetime.now():%Y%m%dT%H%M%S}"

    if args.instrument_type == "rbr":
        result = check_file(None, "rbr", args.context)
        print(f"note    {result['note']}")
        out_path = out_dir / f"rbr_{args.context}_{timestamp}.txt"
        out_path.write_text(_format_report_rbr(args.context, result))
        print(f"\nFull report written to {out_path}")
        return 0

    if args.build_yaml and args.group_by != "directory":
        print("Error: --build-yaml only applies with --group-by directory")
        return 1

    paths = _expand(args.files)
    if not paths:
        print("Error: provide at least one file or glob pattern")
        return 1

    lookup = build_serial_lookup(YAMLS_DIR) if args.group_by == "yaml" else None

    groups = {}
    any_issues = False
    for path in paths:
        result = check_file(path, args.instrument_type, args.context)
        if result["issues"]:
            any_issues = True
            print(f"ISSUES  {path}")
            for issue in result["issues"]:
                print(f"  - {issue}")
        else:
            print(f"ok      {path}")

        serial = result["parsed"].get("serial")
        if args.group_by == "yaml":
            group_name = "no_serial_found" if serial is None else lookup.get(serial, "unassigned")
        else:
            group_name = Path(path).resolve().parent.name
        groups.setdefault(group_name, []).append((path, result))

    for mooring_name, rows in groups.items():
        out_path = out_dir / f"{args.instrument_type}_{args.context}_{mooring_name}_{timestamp}.txt"
        out_path.write_text(_format_table(args.instrument_type, args.context, mooring_name, rows))
        print(f"\n{mooring_name}: {len(rows)} file(s) -> {out_path}")

        if args.build_yaml:
            new_clamps = [
                {"serial": result["parsed"]["serial"], "instrument": args.instrument_type}
                for _, result in rows if "serial" in result["parsed"]
            ]
            if new_clamps:
                yaml_path = OUTPUTS_DIR / "yaml_drafts" / f"{mooring_name}.mooring.draft.yaml"
                write_scaffold_yaml(yaml_path, mooring_name, new_clamps)
                print(f"           scaffold yaml updated -> {yaml_path}")

    return 1 if any_issues else 0


def main(argv=None):
    args = build_parser().parse_args(argv)
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
