"""General-purpose data extraction for caldip's outputs_uncertainty CSVs - not
tied to any one plot. Pulls every column by default so you can check whatever
you need (std, std_paired, temp_diff, cond_diff, bl_press, ...) directly as a
DataFrame, instead of only what a specific plotting script happened to keep.

CALDIP_BASE points at calmoor/data/, a local junction into caldip's own run
directory (see paths.py for where it points and how to recreate it).
"""
import re
import sys
from pathlib import Path

import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from calmoor.paths import DATA_DIR

CALDIP_BASE = DATA_DIR
STATS_SUBDIR = "outputs_uncertainty"


def _instrument_group(e):
    """Classify a mooring YAML clamp entry: "microcat_sm" (unpumped),
    "microcat_smp" (pumped), "tr1050", "solo", "aquadopp", or None.

    ASSUMED: SBE37 naming convention is "SM" = unpumped, "SMP" = pumped (the
    extra P). Real labels seen in these moorings carry a trailing "-p" on
    BOTH variants (e.g. "SM-p" and "SMP-p"), so that suffix is treated as an
    unrelated per-cast tag, not itself a pump indicator - only the "smp"
    substring decides pumped vs not.
    """
    instrument = str(e.get("instrument", "")).strip().lower()
    label = str(e.get("label", "")).strip().lower()

    is_microcat = instrument in {"microcat", "sbe37"} or label.startswith("sm")
    if is_microcat:
        return "microcat_smp" if "smp" in label else "microcat_sm"
    if instrument == "rbr" or "tr1050" in label or "solo" in label:
        if "tr1050" in label:
            return "tr1050"
        if "solo" in label:
            return "solo"
    if instrument == "aquadopp" or "aquadopp" in label:
        return "aquadopp"
    return None


_GROUP_ALIASES = {
    "microcat": {"microcat_sm", "microcat_smp"},
    "sm": {"microcat_sm"},
    "smp": {"microcat_smp"},
    "tr1050": {"tr1050"},
    "trr": {"tr1050"},
    "solo": {"solo"},
    "tsolo": {"solo"},
    "aquadopp": {"aquadopp"},
    "aqd": {"aquadopp"},
    "all": {"microcat_sm", "microcat_smp", "tr1050", "solo", "aquadopp"},
}


def load_mooring_instruments(mooring_yaml_path, group="all"):
    """group: "all", "microcat" (both sm+smp), "sm", "smp", "tr1050"/"trr",
    or "solo"/"tsolo"."""
    with open(mooring_yaml_path) as f:
        cfg = yaml.safe_load(f)
    clamps = cfg.get("clamp", [])
    wanted = _GROUP_ALIASES.get(group, {group})
    return [e for e in clamps if _instrument_group(e) in wanted]


def _clean_serial(s):
    return re.sub(r"[^0-9]", "", str(s))


def _find_rows(year, serial, sensor):
    year_dir = CALDIP_BASE / year / STATS_SUBDIR
    target = _clean_serial(serial)
    frames = []
    for csv_path in sorted(year_dir.glob(f"*_{sensor}_detailed_statistics.csv")):
        df = pd.read_csv(csv_path)
        match = df[df["serial"].astype(str).map(_clean_serial) == target]
        if not match.empty:
            frames.append(match.assign(source_file=csv_path.name))
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def extract_stats(serial, pre=None, post=None, sensor="s01", only=None):
    """Pull every (or a chosen subset of) statistics column for one instrument.

    INPUT:
      serial  =  instrument serial number (any format - digits are matched,
                 so "013874" and "13874" both work)                [ str/int ]
      pre     =  year folder for the pre-deployment dip, e.g. "2026_1"
                 [ str or None ]
      post    =  year folder for the post-recovery dip, e.g. "2026_2"
                 [ str or None ]
                 Give either one alone for a single (unique) dip, or both for
                 pre+post together - at least one of pre/post is required.
      sensor  =  "s01", "s02", or "both" to stack both sensors   [ str ]
      only    =  optional list of column names to keep, in addition to the
                 identifying columns (dip, sensor, serial, bl_press,
                 source_file), which are always kept. None keeps everything.
                 [ list of str or None ]

    OUTPUT:
      One DataFrame, one row per bottle stop per dip per sensor, with every
      statistics column caldip wrote (ctd_temp, inst_temp, temp_diff,
      temp_diff_paired, temp_std_paired, ctd_cond, inst_cond, cond_diff,
      cond_std, ctd_press, inst_press, press_diff, press_std, ...) unless
      narrowed by `only`.
    """
    if pre is None and post is None:
        raise ValueError("give at least one of pre= or post=")

    sensors = ["s01", "s02"] if sensor == "both" else [sensor]
    dips = [("pre", pre), ("post", post)]

    frames = []
    for dip_label, year in dips:
        if year is None:
            continue
        for sens in sensors:
            rows = _find_rows(year, serial, sens)
            if rows.empty:
                continue
            rows = rows.copy()
            rows["dip"] = dip_label
            rows["sensor"] = sens
            rows["year"] = year
            frames.append(rows)

    if not frames:
        return pd.DataFrame()

    result = pd.concat(frames, ignore_index=True)

    id_cols = ["dip", "sensor", "year", "serial", "bl_press", "source_file"]
    if only is not None:
        keep = [c for c in id_cols if c in result.columns]
        keep += [c for c in only if c in result.columns and c not in keep]
        result = result[keep]

    return result


def extract_mooring_stats(mooring_yaml_path, group="all", pre=None, post=None,
                           sensor="s01", only=None):
    """Same as extract_stats, but for every instrument of the chosen group
    ("all", "microcat", "sm", "smp", "tr1050"/"trr", "solo"/"tsolo") on one
    mooring, stacked into a single DataFrame with "group" and "label" columns
    added so you can filter/compare across instrument types afterward.

    INPUT: same as extract_stats, plus
      mooring_yaml_path  =  path to the mooring's .mooring.yaml     [ Path ]
      group              =  which instrument group to pull          [ str ]

    OUTPUT:
      One DataFrame, every matching instrument's rows stacked, with "group"
      and "label" columns added.
    """
    instruments = load_mooring_instruments(mooring_yaml_path, group=group)
    frames = []
    for e in instruments:
        df = extract_stats(e["serial"], pre=pre, post=post, sensor=sensor, only=only)
        if df.empty:
            continue
        df = df.copy()
        df["group"] = _instrument_group(e)
        df["label"] = e.get("label")
        frames.append(df)

    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)
