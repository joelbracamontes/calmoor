"""Tidy, wide-format per-mooring / cross-mooring CSV export for cond/temp/press."""

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from calmoor import cond, temp, press
from calmoor.paths import YAMLS_DIR, OUTPUTS_DIR

# Each channel (cond/temp/press) gets its own CSV, in wide format: one row per
# (mooring, group, serial, dip[, sensor]), with every result and run parameter
# as its own named column. This module only tags rows with the mooring name
# and concatenates across instrument groups; the fits themselves come from
# each channel's own collect_records().

TEMP_GROUPS = ("microcat", "solo", "trr")
PRESS_GROUPS = ("microcat", "aquadopp")


def collect_cond_records(mooring_yaml_path, **kwargs):
    """cond.collect_records() for one mooring, tagged with the mooring name.

    INPUT:
      mooring_yaml_path  =  path to the mooring's .mooring.yaml   [ str or Path ]
      **kwargs            =  passed through to cond.collect_records()

    OUTPUT:
      tidy-format rows, each with a "mooring" key added     [ list of dict ]
    """
    mooring_yaml_path = Path(mooring_yaml_path)
    records = cond.collect_records(mooring_yaml_path, **kwargs)
    for r in records:
        r["mooring"] = mooring_yaml_path.stem
    return records


def collect_temp_records(mooring_yaml_path, **kwargs):
    """temp.collect_records() for every group (microcat/solo/trr) on one mooring, tagged with
    the mooring name. A group with no matching instruments is skipped, not an error.

    INPUT:
      mooring_yaml_path  =  path to the mooring's .mooring.yaml   [ str or Path ]
      **kwargs            =  passed through to temp.collect_records()

    OUTPUT:
      tidy-format rows, each with a "mooring" key added     [ list of dict ]
    """
    mooring_yaml_path = Path(mooring_yaml_path)
    records = []
    for group_key in TEMP_GROUPS:
        try:
            records.extend(temp.collect_records(group_key, mooring_yaml_path, **kwargs))
        except Exception as exc:
            print(f"  skipped temp/{group_key}: {exc}")
    for r in records:
        r["mooring"] = mooring_yaml_path.stem
    return records


def collect_press_records(mooring_yaml_path, **kwargs):
    """press.collect_records() for every group (microcat/aquadopp) on one mooring, tagged with
    the mooring name. A group with no matching instruments is skipped, not an error.

    INPUT:
      mooring_yaml_path  =  path to the mooring's .mooring.yaml   [ str or Path ]
      **kwargs            =  passed through to press.collect_records()

    OUTPUT:
      tidy-format rows, each with a "mooring" key added     [ list of dict ]
    """
    mooring_yaml_path = Path(mooring_yaml_path)
    records = []
    for group_key in PRESS_GROUPS:
        try:
            records.extend(press.collect_records(group_key, mooring_yaml_path, **kwargs))
        except Exception as exc:
            print(f"  skipped press/{group_key}: {exc}")
    for r in records:
        r["mooring"] = mooring_yaml_path.stem
    return records


_COLLECTORS = {
    "cond": collect_cond_records,
    "temp": collect_temp_records,
    "press": collect_press_records,
}


def build_mooring_csvs(mooring_yaml_path, out_dir, **kwargs):
    """One mooring's three CSVs (cond/temp/press), each wide-format with columns varying by
    channel (pandas fills a row's missing columns with NaN, e.g. cond's slope_z rows don't
    have m_offset).

    INPUT:
      mooring_yaml_path  =  path to the mooring's .mooring.yaml   [ str or Path ]
      out_dir            =  directory to write the CSVs into        [ str or Path ]
      **kwargs            =  passed through to each channel's collect_*_records()

    OUTPUT:
      {"cond": df, "temp": df, "press": df}     [ dict of pandas.DataFrame ]
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = Path(mooring_yaml_path).stem
    dfs = {}
    for channel, collector in _COLLECTORS.items():
        records = collector(mooring_yaml_path, **kwargs)
        df = pd.DataFrame(records)
        df.to_csv(out_dir / f"{channel}_{stem}.csv", index=False)
        dfs[channel] = df
    return dfs


def build_combined_csvs(mooring_yaml_paths, out_dir, **kwargs):
    """Cross-mooring CSVs for whole-mission batch runs: one combined file per channel
    (cond_all.csv/temp_all.csv/press_all.csv), same wide schema as build_mooring_csvs.

    INPUT:
      mooring_yaml_paths  =  paths to each mooring's .mooring.yaml   [ list of str/Path ]
      out_dir             =  directory to write the CSVs into          [ str or Path ]
      **kwargs             =  passed through to each channel's collect_*_records()

    OUTPUT:
      {"cond": df, "temp": df, "press": df}, each concatenated
      across all moorings                                          [ dict of pandas.DataFrame ]
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    per_channel_frames = {"cond": [], "temp": [], "press": []}
    for p in mooring_yaml_paths:
        p = Path(p)
        print(f"collecting {p.stem}...")
        for channel, collector in _COLLECTORS.items():
            records = collector(p, **kwargs)
            per_channel_frames[channel].append(pd.DataFrame(records))

    combined = {}
    for channel, frames in per_channel_frames.items():
        df = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
        df.to_csv(out_dir / f"{channel}_all.csv", index=False)
        combined[channel] = df
    return combined


if __name__ == "__main__":
    out_dir = OUTPUTS_DIR / "csv"

    mooring_yaml_path = YAMLS_DIR / "dsG1_1_2026.mooring.yaml"
    dfs = build_mooring_csvs(mooring_yaml_path, out_dir, pre="2026_1", post="2026_2")
    for channel, df in dfs.items():
        print(f"{channel}: {len(df)} rows -> {out_dir / (channel + '_dsG1_1_2026.csv')}")
        print(df.columns.tolist())

    all_moorings = sorted(YAMLS_DIR.glob("*.mooring.yaml"))
    print(f"\nfound {len(all_moorings)} mooring yamls, building combined CSVs...")
    combined = build_combined_csvs(all_moorings, out_dir, pre="2026_1", post="2026_2")
    for channel, df in combined.items():
        print(f"{channel}_all: {len(df)} rows -> {out_dir / (channel + '_all.csv')}")
