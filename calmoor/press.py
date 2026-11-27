"""MicroCAT/Aquadopp pressure offset vs ctd_press - plain pooled constant offset."""

import math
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
from calmoor.fits import pooled_offset_plain
from calmoor.registry import PRESS_GROUPS as GROUPS
from calmoor.extract_stats import extract_mooring_stats
from calmoor.paths import YAMLS_DIR, OUTPUTS_DIR

_COLORS = {"pre": "tab:blue", "post": "tab:red"}
_SENSOR_STYLES = {"s01": "-", "s02": "--"}
_SENSOR_MARKERS = {"s01": "o", "s02": "^"}

_LEGEND_HANDLES = [
    Line2D([0], [0], color=_COLORS["pre"], lw=1.6, label="pre-dip"),
    Line2D([0], [0], color=_COLORS["post"], lw=1.6, label="post-dip"),
    Line2D([0], [0], color="black", lw=1.6, ls="-", label="s01 (solid)"),
    Line2D([0], [0], color="black", lw=1.6, ls="--", label="s02 (dashed)"),
    Line2D([0], [0], color="dimgray", lw=0.7, ls=":", label="ref. line (user-chosen, not accuracy)"),
]

_DEMO_MOORINGS = {
    "microcat": YAMLS_DIR / "dsK2_1_2026.mooring.yaml",
    "aquadopp": YAMLS_DIR / "dsG3_1_2026.mooring.yaml",
}


def _plot_one_press_panel(ax, sub, serial, fit_min_press, title_suffix="", records=None,
                           ref_line_dbar=None):
    """Draw one serial's panel: press_diff_paired vs ctd_press, with the pooled constant
    offset per dip/sensor.

    INPUT:
      ax             =  axes to draw into                        [ matplotlib.axes.Axes ]
      sub            =  this serial's data                         [ pandas.DataFrame ]
      serial         =  instrument serial number                      [ str or int ]
      fit_min_press  =  only fit stops deeper than this (dbar)          [ float ]
      title_suffix   =  text appended to the panel title                  [ str ]
      records        =  if given, tidy-format rows are appended to it for
                        CSV export                                         [ list or None ]
      ref_line_dbar  =  user-chosen reference line (+/-) drawn for visual
                        scale only, or None to omit it                      [ float or None ]

    OUTPUT:
      none; draws onto ax and appends to records in place
    """
    label = sub["label"].iloc[0]
    group = sub["group"].iloc[0]

    for (dip, sens), g in sub.groupby(["dip", "sensor"]):
        ax.scatter(g["ctd_press"], g["press_diff_paired"], color=_COLORS[dip],
                   marker=_SENSOR_MARKERS.get(sens, "o"), alpha=0.5, s=15)

    result_lines = []
    for dip, sens in product(["pre", "post"], sorted(sub["sensor"].unique())):
        g = sub[(sub["dip"] == dip) & (sub["sensor"] == sens)]
        press = g["ctd_press"].to_numpy(dtype=float)
        diff = g["press_diff_paired"].to_numpy(dtype=float)
        std = g["press_std_paired"].to_numpy(dtype=float)
        fit_mask = press > fit_min_press
        if fit_mask.sum() < 2:
            result_lines.append(f"{dip}/{sens}: n<2 deep stops, skipped")
            continue
        fit = pooled_offset_plain(diff[fit_mask], std[fit_mask])

        color = _COLORS[dip]
        style = _SENSOR_STYLES.get(sens, "-")
        ax.axhline(fit["offset"], color=color, linestyle=style, linewidth=1.6)

        result_lines.append(f"{dip}/{sens}: offset={fit['offset']:+.3f} dbar (n={fit['n']})")

        if records is not None:
            records.append({"group": group, "serial": str(serial), "label": label, "dip": dip,
                             "sensor": sens, "offset": fit["offset"], "n": fit["n"]})

    ax.text(0.02, 0.98, "\n".join(result_lines), transform=ax.transAxes,
            fontsize=6.5, family="monospace", va="top", ha="left", zorder=4,
            bbox=dict(boxstyle="round,pad=0.35", fc="white", ec="gray", alpha=0.55))

    ax.axhline(0.0, color="gray", linewidth=0.6)
    if ref_line_dbar is not None:
        ax.axhline(ref_line_dbar, color="dimgray", linestyle=":", linewidth=0.7, alpha=0.5)
        ax.axhline(-ref_line_dbar, color="dimgray", linestyle=":", linewidth=0.7, alpha=0.5)
    ax.set_xlabel("CTD pressure, ctd_press (dbar)")
    ax.set_ylabel("Pressure offset, inst - ctd (dbar)")
    ax.set_title(f"serial {serial} ({label}){title_suffix}", fontsize=8)


def _load_press_data(group_key, mooring_yaml_path, pre, post, sensor, exclude_serials):
    cfg = GROUPS[group_key]
    df = extract_mooring_stats(
        mooring_yaml_path, group=cfg["extract_group"], pre=pre, post=post, sensor=sensor,
        only=["press_diff_paired", "press_std_paired", "ctd_press"],
    )
    df = df.dropna(subset=["press_diff_paired", "press_std_paired", "ctd_press"])
    df = df[~df["serial"].astype(str).isin(exclude_serials)]
    return df


def collect_records(group_key, mooring_yaml_path, pre="2026_1", post="2026_2", sensor=None,
                     exclude_serials=None, fit_min_press=800.0):
    """Tidy rows for every serial in this group on this mooring, for CSV export. Draws into a
    throwaway figure (discarded) using the same panel function as plot_grid()/plot_individual(),
    so the CSV and the figures can't diverge.

    INPUT:
      group_key          =  "microcat" or "aquadopp"                 [ str ]
      mooring_yaml_path  =  path to the mooring's .mooring.yaml        [ str or Path ]
      pre                =  year folder for the pre-dip, or None         [ str or None ]
      post               =  year folder for the post-dip, or None        [ str or None ]
      sensor             =  which CTD sensor to use, or None for the
                            group's default                                [ str or None ]
      exclude_serials     =  serials to drop, or None for the group's
                            default                                          [ set/list or None ]
      fit_min_press      =  only fit stops deeper than this (dbar)              [ float ]

    OUTPUT:
      one tidy-format dict per (serial, dip, sensor) row     [ list of dict ]
    """
    cfg = GROUPS[group_key]
    sensor = cfg["sensor_default"] if sensor is None else sensor
    exclude_serials = cfg["known_bad_serials"] if exclude_serials is None else exclude_serials
    df = _load_press_data(group_key, mooring_yaml_path, pre, post, sensor, exclude_serials)
    if df.empty:
        return []
    records = []
    for serial in df["serial"].unique():
        fig, ax = plt.subplots()
        _plot_one_press_panel(ax, df[df["serial"] == serial], serial, fit_min_press,
                               records=records)
        plt.close(fig)

    # exclude_serials is deliberately not recorded - known_bad_serials is a manual judgment
    # call, not a computed result, and shouldn't be presented as fit metadata.
    for r in records:
        r["fit_min_press_filter"] = fit_min_press
    return records


def _suptitle_text(cfg, mooring_yaml_path, fit_min_press):
    return (f"{cfg['title']} pressure offset vs ctd_press \u2014 {mooring_yaml_path.stem}\n"
            f"pooled CONSTANT offset only (no gain/slope term, no significance test), "
            f"fit on ctd_press>{fit_min_press:.0f} dbar; "
            f"ref. line at \u00b1{cfg['ref_line_dbar']:.0f} dbar (user-chosen, not accuracy)")


def plot_grid(group_key, mooring_yaml_path, pre="2026_1", post="2026_2", sensor=None,
              exclude_serials=None, fit_min_press=800.0, show=True):
    """Grid-of-panels figure, one panel per serial.

    INPUT:
      group_key          =  "microcat" or "aquadopp"                 [ str ]
      mooring_yaml_path  =  path to the mooring's .mooring.yaml        [ str or Path ]
      pre                =  year folder for the pre-dip, or None         [ str or None ]
      post               =  year folder for the post-dip, or None        [ str or None ]
      sensor             =  which CTD sensor, or None for the group's
                            default                                        [ str or None ]
      exclude_serials     =  serials to drop, or None for the group's
                            default                                          [ set/list or None ]
      fit_min_press      =  only fit stops deeper than this (dbar)              [ float ]
      show               =  call plt.show() before returning                     [ bool ]

    OUTPUT:
      the figure, or None if no data matched           [ matplotlib.figure.Figure or None ]
    """
    cfg = GROUPS[group_key]
    sensor = cfg["sensor_default"] if sensor is None else sensor
    exclude_serials = cfg["known_bad_serials"] if exclude_serials is None else exclude_serials
    df = _load_press_data(group_key, mooring_yaml_path, pre, post, sensor, exclude_serials)
    if df.empty:
        print(f"No {cfg['title']} data found")
        return None

    serials = df["serial"].unique()
    n = len(serials)
    ncols = 2
    nrows = math.ceil(n / ncols)
    fig, axes = plt.subplots(nrows, ncols, figsize=(14, 5 * nrows))
    axes = np.atleast_1d(axes).flatten()

    for ax, serial in zip(axes, serials):
        # Serial 9920 is an older instrument generation lacking the fleet's zero-correction,
        # flagged here rather than excluded or treated as a different model.
        suffix = "  [known 9920 generation difference]" if str(serial).strip() == "9920" else ""
        _plot_one_press_panel(ax, df[df["serial"] == serial], serial, fit_min_press, suffix,
                              ref_line_dbar=cfg["ref_line_dbar"])
    for ax in axes[n:]:
        ax.set_visible(False)

    fig.suptitle(_suptitle_text(cfg, mooring_yaml_path, fit_min_press), y=1.10, fontsize=10)
    fig.legend(handles=_LEGEND_HANDLES, loc="upper center", bbox_to_anchor=(0.5, 1.02),
               ncol=3, fontsize=8, frameon=False)
    fig.tight_layout(rect=[0, 0, 1, 0.88])
    if show:
        plt.show()
    return fig


def plot_individual(group_key, mooring_yaml_path, out_dir, pre="2026_1", post="2026_2",
                     sensor=None, exclude_serials=None, fit_min_press=800.0, show=False):
    """One standalone figure per serial, saved to out_dir.

    INPUT:
      group_key          =  "microcat" or "aquadopp"                 [ str ]
      mooring_yaml_path  =  path to the mooring's .mooring.yaml        [ str or Path ]
      out_dir            =  directory to save figures into               [ str or Path ]
      pre                =  year folder for the pre-dip, or None            [ str or None ]
      post               =  year folder for the post-dip, or None           [ str or None ]
      sensor             =  which CTD sensor, or None for the group's
                            default                                           [ str or None ]
      exclude_serials     =  serials to drop, or None for the group's
                            default                                             [ set/list or None ]
      fit_min_press      =  only fit stops deeper than this (dbar)                [ float ]
      show               =  call plt.show() for each figure                        [ bool ]

    OUTPUT:
      paths of the saved PNG files, one per serial     [ list of Path ]
    """
    cfg = GROUPS[group_key]
    sensor = cfg["sensor_default"] if sensor is None else sensor
    exclude_serials = cfg["known_bad_serials"] if exclude_serials is None else exclude_serials
    df = _load_press_data(group_key, mooring_yaml_path, pre, post, sensor, exclude_serials)
    if df.empty:
        print(f"No {cfg['title']} data found")
        return []

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    suptitle = _suptitle_text(cfg, mooring_yaml_path, fit_min_press)
    saved = []
    for serial in df["serial"].unique():
        suffix = "  [known 9920 generation difference]" if str(serial).strip() == "9920" else ""
        fig, ax = plt.subplots(figsize=(7, 5))
        _plot_one_press_panel(ax, df[df["serial"] == serial], serial, fit_min_press, suffix,
                              ref_line_dbar=cfg["ref_line_dbar"])
        fig.suptitle(suptitle, y=1.18, fontsize=7)
        fig.legend(handles=_LEGEND_HANDLES, loc="upper center", bbox_to_anchor=(0.5, 0.02),
                   ncol=2, fontsize=6.5, frameon=False)
        fig.tight_layout(rect=[0, 0.14, 1, 0.86])
        out_path = out_dir / f"{group_key}_press_{serial}_{mooring_yaml_path.stem}.png"
        fig.savefig(out_path, dpi=150, bbox_inches="tight")
        saved.append(out_path)
        if show:
            plt.show()
        else:
            plt.close(fig)
    return saved


if __name__ == "__main__":
    out_root = OUTPUTS_DIR / "press"
    for group_key in ("microcat", "aquadopp"):
        mooring_yaml_path = _DEMO_MOORINGS[group_key]
        saved_paths = plot_individual(group_key, mooring_yaml_path, out_root, show=False)
        print(f"saved {len(saved_paths)} {group_key} individual figures under {out_root}")
