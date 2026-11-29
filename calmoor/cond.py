"""MicroCAT conductivity offset vs inst_cond - gain+offset regression model."""

import math
import re
import sys
from itertools import product
from pathlib import Path

import matplotlib
matplotlib.use("Agg")   # non-interactive backend for __main__; callers using show=True
                         # should set an interactive backend before importing this module
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from calmoor.fits import weighted_linear_fit, gain_only_fit, fallback_std
from calmoor.registry import ACC_TABLE
from calmoor.extract_stats import extract_mooring_stats
from calmoor.paths import DATA_DIR, YAMLS_DIR, OUTPUTS_DIR

# MicroCAT conductivity uses a gain+offset regression model, not the pooled models in
# temp.py/press.py - see fits.py and registry.py.

ACC_INST_COND = ACC_TABLE["microcat_cond_inst"]["value"]
ACC_CTD_COND = {"pre": ACC_TABLE["ctd_cond_pre"]["value"], "post": ACC_TABLE["ctd_cond_post"]["value"]}
ACC_QUAD = {dip: math.sqrt(a ** 2 + ACC_INST_COND ** 2) for dip, a in ACC_CTD_COND.items()}

_COLORS = {"pre": "tab:blue", "post": "tab:red"}
_SENSOR_STYLES = {"s01": "-", "s02": "--"}      # solid=s01 (primary CTD), dashed=s02 (secondary CTD)
_SENSOR_MARKERS = {"s01": "o", "s02": "^"}

# Manually curated, not computed by anything in this module.
KNOWN_BAD_SERIALS = {"7514"}

CALDIP_BASE = DATA_DIR

_LEGEND_HANDLES = [
    Line2D([0], [0], color=_COLORS["pre"], lw=1.6, label="pre-dip"),
    Line2D([0], [0], color=_COLORS["post"], lw=1.6, label="post-dip"),
    Line2D([0], [0], color="black", lw=1.6, ls="-", label="s01 (solid)"),
    Line2D([0], [0], color="black", lw=1.6, ls="--", label="s02 (dashed)"),
    Line2D([0], [0], color="black", lw=2.2, alpha=1.0, label="m+b fit (thick)"),
    Line2D([0], [0], color="black", lw=1.0, alpha=0.5, label="m fit, gain-only (thin)"),
    Line2D([0], [0], color="dimgray", lw=0.7, ls=":", label="acc_quad band (per dip)"),
]


def _build_microcat_cond_cal_date_lookup():
    """MicroCAT conductivity-sensor calibration date, keyed by serial. Reads each .xmlcon's
    own <ConductivitySensor> content rather than the filename, since some filenames glue the
    serial to an unrelated model-code prefix."""
    lookup = {}
    for f in CALDIP_BASE.rglob("*.[Xx][Mm][Ll][Cc][Oo][Nn]"):
        if f.name.startswith("._"):
            continue
        text = f.read_text(encoding="latin-1", errors="replace")
        m = re.search(r'<ConductivitySensor SensorID="\d+" >\s*<SerialNumber>([^<]*)</SerialNumber>'
                      r'\s*<CalibrationDate>([^<]*)</CalibrationDate>', text)
        if m:
            serial_clean = m.group(1).strip().lstrip("0") or "0"
            lookup.setdefault(serial_clean, m.group(2).strip())
    for f in CALDIP_BASE.rglob("*_cal_dip_data.asc"):
        if f.name.startswith("._"):
            continue
        serial_clean = f.name.split("_")[0].lstrip("0") or "0"
        if serial_clean in lookup:
            continue
        text = f.read_text(encoding="latin-1", errors="replace")
        m = re.search(r"conductivity:\s+(\S+)", text)
        if m:
            lookup[serial_clean] = m.group(1)
    return lookup


_microcat_cond_cal_date_cache = None
_CAL_DATE_CACHE_PATH = OUTPUTS_DIR / "microcat_cond_cal_dates.txt"


def _read_cal_date_cache_file():
    lookup = {}
    with open(_CAL_DATE_CACHE_PATH, encoding="utf-8") as f:
        for line in f:
            serial, date = line.rstrip("\n").split(",", 1)
            lookup[serial] = date
    return lookup


def _write_cal_date_cache_file(lookup):
    _CAL_DATE_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(_CAL_DATE_CACHE_PATH, "w", encoding="utf-8") as f:
        for serial, date in sorted(lookup.items()):
            f.write(f"{serial},{date}\n")


def get_microcat_cond_cal_date(serial, refresh=False):
    """MicroCAT conductivity-sensor calibration date for one serial. The lookup is scanned
    from .xmlcon/.asc files only once, then saved to _CAL_DATE_CACHE_PATH; later calls (even
    in a new process) read that file instead of rescanning.

    INPUT:
      serial   =  instrument serial number (any format)       [ str or int ]
      refresh  =  rescan .xmlcon/.asc files instead of using
                  the cached lookup                              [ bool ]

    OUTPUT:
      calibration date string, or "unknown" if not found         [ str ]
    """
    global _microcat_cond_cal_date_cache
    if refresh:
        _microcat_cond_cal_date_cache = None
    if _microcat_cond_cal_date_cache is None:
        if not refresh and _CAL_DATE_CACHE_PATH.exists():
            _microcat_cond_cal_date_cache = _read_cal_date_cache_file()
        else:
            _microcat_cond_cal_date_cache = _build_microcat_cond_cal_date_lookup()
            _write_cal_date_cache_file(_microcat_cond_cal_date_cache)
    serial_clean = str(serial).lstrip("0") or "0"
    return _microcat_cond_cal_date_cache.get(serial_clean, "unknown")


# Units with no pressure sensor substitute a fixed nominal pressure (0.0 dbar) into the SBE37
# conductivity equation C = F/(1+CTCOR*T+CPCOR*P). This recomputes it with the real pressure
# (bl_press) instead. Detection is row-level (inst_press.isna()), not a per-serial list, since
# a single serial can have some stops with a real pressure reading and some without.
CTCOR = 3.25e-6
CPCOR = -9.57e-8


def apply_no_pressure_correction(df):
    """Recompute cond_diff for any row whose inst_press is missing, using the real bl_press
    instead of the firmware's nominal-0 assumption. Row-level, not serial-level.

    INPUT:
      df  =  rows with cond_diff, inst_cond, inst_temp, bl_press,
             ctd_cond, inst_press columns                     [ pandas.DataFrame ]

    OUTPUT:
      df with cond_diff recomputed for rows missing inst_press;
      unchanged otherwise                                       [ pandas.DataFrame ]
    """
    mask = df["inst_press"].isna()
    if not mask.any():
        return df
    df = df.copy()
    T = df.loc[mask, "inst_temp"].to_numpy(dtype=float)
    P = df.loc[mask, "bl_press"].to_numpy(dtype=float)
    C_wrong = df.loc[mask, "inst_cond"].to_numpy(dtype=float)
    C_correct = C_wrong * (1 + CTCOR * T) / (1 + CTCOR * T + CPCOR * P)
    df.loc[mask, "cond_diff"] = C_correct - df.loc[mask, "ctd_cond"].to_numpy(dtype=float)
    return df


def _load_cond_data(mooring_yaml_path, pre, post, exclude_serials, min_press, max_press):
    """Shared data load+filter for plot_grid()/plot_individual()/collect_records()."""
    df = extract_mooring_stats(
        mooring_yaml_path, group="microcat", pre=pre, post=post, sensor="both",
        only=["cond_diff", "cond_std", "ctd_cond", "bl_press", "inst_cond", "inst_temp", "inst_press"],
    )
    # cond_std is NOT in this subset - a missing per-stop uncertainty falls back to the
    # instrument's accuracy constant (see fallback_std) rather than dropping the row.
    df = df.dropna(subset=["cond_diff", "ctd_cond", "inst_cond"])
    df = apply_no_pressure_correction(df)
    df = df[~df["serial"].astype(str).isin(exclude_serials)]
    if min_press is not None:
        df = df[df["bl_press"] > min_press]
    if max_press is not None:
        df = df[df["bl_press"] < max_press]
    return df


def _plot_one_microcat_cond_panel(ax, sub, serial, records=None):
    """Draw one serial's panel: scatter, gain+offset and gain-only fits per dip/sensor, the
    pre-vs-post slope test, and the summary text box.

    INPUT:
      ax       =  axes to draw into                              [ matplotlib.axes.Axes ]
      sub      =  this serial's already-filtered data               [ pandas.DataFrame ]
      serial   =  instrument serial number                           [ str or int ]
      records  =  if given, tidy-format rows are appended to it for
                  CSV export (same numbers as drawn into the panel)    [ list or None ]

    OUTPUT:
      none; draws onto ax and appends to records in place
    """
    group = sub["group"].iloc[0]
    label = sub["label"].iloc[0]
    cal_date = get_microcat_cond_cal_date(serial)

    for (dip, sensor), g in sub.groupby(["dip", "sensor"]):
        ax.scatter(g["inst_cond"], g["cond_diff"], color=_COLORS[dip],
                   marker=_SENSOR_MARKERS[sensor], alpha=0.5, s=15)

    x_all = sub["inst_cond"].to_numpy(dtype=float)
    x_line = np.linspace(x_all.min(), x_all.max(), 50)

    result_lines = []
    slope_fits = {}   # sensor -> {dip: (m_offset, se_m)}, for the pre-vs-post slope test
    for dip, sensor in product(["pre", "post"], ["s01", "s02"]):
        g = sub[(sub["dip"] == dip) & (sub["sensor"] == sensor)]
        x = g["inst_cond"].to_numpy(dtype=float)
        y = g["cond_diff"].to_numpy(dtype=float)
        ctd = g["ctd_cond"].to_numpy(dtype=float)
        std = fallback_std(g["cond_std"].to_numpy(dtype=float), ACC_INST_COND)

        n_unique = len(np.unique(np.round(x, 4)))
        if n_unique < 4:
            result_lines.append(f"{dip}/{sensor}: only {n_unique} unique inst_cond values, skipped (need >=4)")
            continue

        color = _COLORS[dip]
        style = _SENSOR_STYLES[sensor]
        acc = ACC_QUAD[dip]

        w = 1.0 / std ** 2
        m_offset, b, se_m, se_b = weighted_linear_fit(x, y, w)
        m_direct = 1 - m_offset   # regressor is inst_cond here, not ctd_cond
        rss_gainoffset = float(np.sum(w * (y - (m_offset * x + b)) ** 2))

        # Separately-fit through-origin gain-only model, not the same number as m_direct -
        # must not be combined with this fit's b/c.
        m_gainonly, rss_gainonly = gain_only_fit(x, ctd, w)

        verdict = "SIG" if abs(b) > max(acc, 2 * se_b) else "NS"

        n_missing_press = int(g["inst_press"].isna().sum())
        press_marker = "  [recomputed*]" if n_missing_press > 0 else ""

        ax.plot(x_line, m_offset * x_line + b, color=color, linestyle=style,
                linewidth=2.2, alpha=1.0, zorder=3)
        ax.plot(x_line, (1 - m_gainonly) * x_line, color=color, linestyle=style,
                linewidth=1.0, alpha=0.5, zorder=2)
        result_lines.append(
            f"{dip}/{sensor}: diff={m_offset:+.5f}·x{b:+.4f}  (m_direct={m_direct:.5f})  [{verdict}]{press_marker}"
        )
        result_lines.append(
            f"    m={m_gainonly:.6f}  RSS(m)={rss_gainonly:.5f}  |  RSS(m+b)={rss_gainoffset:.5f}"
        )
        slope_fits.setdefault(sensor, {})[dip] = (m_offset, se_m)

        if records is not None:
            acc_ctd_key = f"ctd_cond_{dip}"
            records.append({
                "group": group, "serial": str(serial), "label": label, "dip": dip,
                "sensor": sensor, "inst_cal_date": cal_date,
                "n": len(x), "n_press_recomputed": n_missing_press,
                "m_offset": m_offset, "b_offset": b, "se_b": se_b, "m_direct": m_direct,
                "verdict": verdict, "m_gainonly": m_gainonly, "rss_gainonly": rss_gainonly,
                "rss_gainoffset": rss_gainoffset,
                "acc_inst_value": ACC_INST_COND,
                "acc_inst_status": ACC_TABLE["microcat_cond_inst"]["status"],
                "acc_ctd_value": ACC_CTD_COND[dip],
                "acc_ctd_status": ACC_TABLE[acc_ctd_key]["status"],
            })

    for sensor in ("s01", "s02"):
        fits = slope_fits.get(sensor, {})
        if "pre" in fits and "post" in fits:
            (m_pre, se_pre), (m_post, se_post) = fits["pre"], fits["post"]
            se_diff = math.sqrt(se_pre ** 2 + se_post ** 2)
            z = (m_pre - m_post) / se_diff if se_diff > 0 else np.nan
            slope_verdict = "SIG" if abs(z) > 2 else "NS"
            result_lines.append(f"slope diff {sensor} (pre vs post): z={z:+.2f}  [{slope_verdict}]")
            if records is not None:
                # dip="pre_vs_post" marks a row that compares the two real dips against each
                # other, rather than describing either one - the other fit columns are left
                # unset and become NaN in the CSV.
                records.append({"group": group, "serial": str(serial), "label": label,
                                 "dip": "pre_vs_post", "sensor": sensor,
                                 "slope_z": z, "slope_verdict": slope_verdict})

    for dip in ("pre", "post"):
        ax.axhline(ACC_QUAD[dip], color=_COLORS[dip], linestyle=":", linewidth=0.7, alpha=0.5)
        ax.axhline(-ACC_QUAD[dip], color=_COLORS[dip], linestyle=":", linewidth=0.7, alpha=0.5)

    ax.text(0.02, 0.98, "\n".join(result_lines), transform=ax.transAxes,
            fontsize=6.5, family="monospace", va="top", ha="left", zorder=4,
            bbox=dict(boxstyle="round,pad=0.35", fc="white", ec="gray", alpha=0.55))

    ax.axhline(0.0, color="gray", linewidth=0.6)
    ax.set_xlabel("Instrument conductivity, inst_cond (mS/cm)")
    ax.set_ylabel("Conductivity offset, inst - ctd (mS/cm)")
    n_press_corrected = int(sub["inst_press"].isna().sum())
    if n_press_corrected == 0:
        title_suffix = ""
    elif n_press_corrected == len(sub):
        title_suffix = "  [pressure-corrected: no inst. pressure sensor]"
    else:
        title_suffix = f"  [pressure-corrected: {n_press_corrected}/{len(sub)} stops missing inst_press]"
    ax.set_title(f"serial {serial} ({label}, {group}) — inst C_cal: {cal_date}{title_suffix}", fontsize=8)


def _suptitle_text(mooring_yaml_path, min_press, max_press):
    press_label = f"bl_press in ({min_press if min_press is not None else '-inf'}, " \
                  f"{max_press if max_press is not None else 'inf'})"
    return (f"MicroCAT conductivity offset vs inst_cond — {mooring_yaml_path.stem}\n"
            f"s01/s02 fit SEPARATELY (not pooled); {press_label}\n"
            f"acc_inst={ACC_INST_COND:.5f} mS/cm (VERIFIED); acc_ctd(pre)={ACC_CTD_COND['pre']:.5f}, "
            f"acc_ctd(post)={ACC_CTD_COND['post']:.5f} mS/cm (empirical)\n"
            f"[SIG]/[NS] = |b| > max(acc_quad, 2·se_b); * = cond_diff recomputed "
            f"for stops missing inst. pressure sensor")


def collect_records(mooring_yaml_path, pre=None, post=None,
                     exclude_serials=KNOWN_BAD_SERIALS, min_press=None, max_press=None):
    """Tidy rows for every serial on this mooring, for CSV export. Draws into a throwaway
    figure (discarded) using the same panel function as plot_grid()/plot_individual(), so
    the CSV and the figures can't diverge.

    INPUT:
      mooring_yaml_path  =  path to the mooring's .mooring.yaml       [ str or Path ]
      pre                =  year folder for the pre-dip, e.g. "2024_1"
                             or None to skip it                        [ str or None ]
      post               =  year folder for the post-dip, or None       [ str or None ]
      exclude_serials     =  serials to drop before fitting                [ set/list of str ]
      min_press          =  keep only bl_press > this, or None             [ float or None ]
      max_press          =  keep only bl_press < this, or None              [ float or None ]

    OUTPUT:
      one tidy-format dict per (serial, dip[, sensor]) row               [ list of dict ]
    """
    df = _load_cond_data(mooring_yaml_path, pre, post, exclude_serials, min_press, max_press)
    if df.empty:
        return []
    records = []
    for serial in df["serial"].unique():
        fig, ax = plt.subplots()
        _plot_one_microcat_cond_panel(ax, df[df["serial"] == serial], serial, records=records)
        plt.close(fig)

    # exclude_serials is deliberately not recorded here - KNOWN_BAD_SERIALS is a manual
    # judgment call, not a computed result, and shouldn't be presented as fit metadata.
    for r in records:
        r["min_press_filter"] = min_press
        r["max_press_filter"] = max_press
    return records


def plot_grid(mooring_yaml_path, pre=None, post=None, exclude_serials=KNOWN_BAD_SERIALS,
              min_press=None, max_press=None, show=True):
    """Grid-of-panels figure, one panel per serial.

    INPUT:
      mooring_yaml_path  =  path to the mooring's .mooring.yaml     [ str or Path ]
      pre                =  year folder for the pre-dip, or None      [ str or None ]
      post               =  year folder for the post-dip, or None      [ str or None ]
      exclude_serials     =  serials to drop before fitting                [ set/list of str ]
      min_press          =  keep only bl_press > this, or None              [ float or None ]
      max_press          =  keep only bl_press < this, or None               [ float or None ]
      show               =  call plt.show() before returning                  [ bool ]

    OUTPUT:
      the figure, or None if no data matched the filters      [ matplotlib.figure.Figure or None ]
    """
    df = _load_cond_data(mooring_yaml_path, pre, post, exclude_serials, min_press, max_press)
    if df.empty:
        print("No data found")
        return None

    serials = df["serial"].unique()
    n = len(serials)
    ncols = 2
    nrows = math.ceil(n / ncols)
    fig, axes = plt.subplots(nrows, ncols, figsize=(14, 5 * nrows))
    axes = np.atleast_1d(axes).flatten()

    for ax, serial in zip(axes, serials):
        _plot_one_microcat_cond_panel(ax, df[df["serial"] == serial], serial)
    for ax in axes[n:]:
        ax.set_visible(False)

    fig.suptitle(_suptitle_text(mooring_yaml_path, min_press, max_press), y=1.12, fontsize=10)
    fig.legend(handles=_LEGEND_HANDLES, loc="upper center", bbox_to_anchor=(0.5, 1.02),
               ncol=4, fontsize=8, frameon=False)
    fig.tight_layout(rect=[0, 0, 1, 0.88])
    if show:
        plt.show()
    return fig


def plot_individual(mooring_yaml_path, out_dir, pre=None, post=None,
                     exclude_serials=KNOWN_BAD_SERIALS, min_press=None, max_press=None,
                     show=False):
    """One standalone figure per serial, saved to out_dir.

    INPUT:
      mooring_yaml_path  =  path to the mooring's .mooring.yaml     [ str or Path ]
      out_dir            =  directory to save figures into            [ str or Path ]
      pre                =  year folder for the pre-dip, or None          [ str or None ]
      post               =  year folder for the post-dip, or None          [ str or None ]
      exclude_serials     =  serials to drop before fitting                    [ set/list of str ]
      min_press          =  keep only bl_press > this, or None                  [ float or None ]
      max_press          =  keep only bl_press < this, or None                   [ float or None ]
      show               =  call plt.show() for each figure                       [ bool ]

    OUTPUT:
      paths of the saved PNG files, one per serial     [ list of Path ]
    """
    df = _load_cond_data(mooring_yaml_path, pre, post, exclude_serials, min_press, max_press)
    if df.empty:
        print("No data found")
        return []

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    suptitle = _suptitle_text(mooring_yaml_path, min_press, max_press)
    saved = []
    for serial in df["serial"].unique():
        fig, ax = plt.subplots(figsize=(7, 5))
        _plot_one_microcat_cond_panel(ax, df[df["serial"] == serial], serial)
        fig.suptitle(suptitle, y=1.14, fontsize=6.5)
        fig.legend(handles=_LEGEND_HANDLES, loc="upper center", bbox_to_anchor=(0.5, 0.02),
                   ncol=2, fontsize=6.5, frameon=False)
        fig.tight_layout(rect=[0, 0.14, 1, 0.86])
        out_path = out_dir / f"microcat_cond_{serial}_{mooring_yaml_path.stem}.png"
        # bbox_inches="tight" because the legend sits below the tight_layout rect; without it
        # savefig clips to the canvas and drops the legend.
        fig.savefig(out_path, dpi=150, bbox_inches="tight")
        saved.append(out_path)
        if show:
            plt.show()
        else:
            plt.close(fig)
    return saved


if __name__ == "__main__":
    mooring_yaml_path = YAMLS_DIR / "dsG1_1_2026.mooring.yaml"
    out_dir = OUTPUTS_DIR / "cond"
    saved_paths = plot_individual(mooring_yaml_path, out_dir=out_dir, pre="2026_1", post="2026_2",
                                   min_press=250, show=False)
    print(f"saved {len(saved_paths)} individual figures under {out_dir}")
