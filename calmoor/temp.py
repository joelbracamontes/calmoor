"""MicroCAT/Solo/TR1050 temperature offset vs bl_press - pooled offset + accuracy threshold."""

import math
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")   # non-interactive backend for __main__; callers using show=True
                         # should set an interactive backend before importing this module
import numpy as np
import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from calmoor.fits import pooled_offset_with_threshold, fallback_std
from calmoor.registry import ACC_TABLE, TEMP_GROUPS as GROUPS
from calmoor.extract_stats import extract_mooring_stats
from calmoor.paths import YAMLS_DIR, OUTPUTS_DIR

ACC_CTD_TEMP = ACC_TABLE["ctd_temp"]["value"]

_COLORS = {"pre": "tab:blue", "post": "tab:red"}
_MARKERS = {"s01": "o", "s02": "^"}

_DEMO_MOORING = YAMLS_DIR / "dsG2_1_2026.mooring.yaml"


def _plot_one_temp_panel(ax, sub, serial, acc_inst, sensor, fit_min_press, records=None):
    """Draw one serial's panel: temp_diff_paired vs bl_press, colored by dip, with the pooled
    offset, threshold lines, and a CORRECT/No verdict.

    INPUT:
      ax             =  axes to draw into                       [ matplotlib.axes.Axes ]
      sub            =  this serial's data                        [ pandas.DataFrame ]
      serial         =  instrument serial number                     [ str or int ]
      acc_inst       =  instrument's accuracy constant                 [ float ]
      sensor         =  which CTD sensor these rows came from              [ str ]
      fit_min_press  =  only fit stops deeper than this (dbar)               [ float ]
      records        =  if given, tidy-format rows are appended to it for
                        CSV export                                           [ list or None ]

    OUTPUT:
      none; draws onto ax and appends to records in place
    """
    group = sub["group"].iloc[0]
    label = sub["label"].iloc[0]

    for dip, grp in sub.groupby("dip"):
        diff = grp["temp_diff_paired"].to_numpy(dtype=float)
        std = grp["temp_std_paired"].to_numpy(dtype=float)
        press = grp["bl_press"].to_numpy(dtype=float)
        # A missing per-stop std (e.g. a cruise/year where it wasn't computed) falls back to
        # acc_inst rather than dropping the row.
        valid = ~np.isnan(diff)
        if valid.sum() < 2:
            continue
        diff, std, press = diff[valid], fallback_std(std[valid], acc_inst), press[valid]

        ax.scatter(press, diff, color=_COLORS[dip], marker=_MARKERS.get(sensor, "o"),
                   alpha=0.7, label=dip)

        fit_mask = press > fit_min_press
        if fit_mask.sum() < 2:
            continue
        fit = pooled_offset_with_threshold(diff[fit_mask], std[fit_mask], ACC_CTD_TEMP, acc_inst)
        verdict = "CORRECT" if abs(fit["offset"]) > fit["threshold"] else "No"

        ax.axhline(fit["offset"], color=_COLORS[dip], linewidth=2)
        ax.axhline(fit["threshold"], color=_COLORS[dip], linewidth=1, linestyle="--")
        ax.axhline(-fit["threshold"], color=_COLORS[dip], linewidth=1, linestyle="--")
        ax.annotate(
            f"{dip}: {fit['offset']:+.4f}  (\u00b1{fit['threshold']:.4f})  [{verdict}]",
            xy=(1.02, fit["offset"]), xycoords=("axes fraction", "data"),
            fontsize=7, color=_COLORS[dip], va="center",
        )

        if records is not None:
            records.append({
                "group": group, "serial": str(serial), "label": label, "dip": dip,
                "sensor": sensor, "offset": fit["offset"], "threshold": fit["threshold"],
                "verdict": verdict, "n": fit["n"],
            })

    ax.axhline(0.0, color="k", linewidth=0.8)
    ax.set_xlabel("Bottle stop pressure P (dbar)")
    ax.set_ylabel("Temperature offset, inst - ctd (deg C)")
    ax.set_title(f"serial {serial} ({label}, {group})")
    ax.legend(fontsize=7, loc="upper left")


def _load_temp_data(group_key, mooring_yaml_path, pre, post, sensor):
    cfg = GROUPS[group_key]
    return extract_mooring_stats(
        mooring_yaml_path, group=cfg["extract_group"], pre=pre, post=post, sensor=sensor,
        only=["temp_diff_paired", "temp_std_paired"],
    )


def collect_records(group_key, mooring_yaml_path, pre=None, post=None, sensor="s01",
                     fit_min_press=800.0):
    """Tidy rows for every serial in this group on this mooring, for CSV export. Draws into a
    throwaway figure (discarded) using the same panel function as plot_grid()/plot_individual(),
    so the CSV and the figures can't diverge.

    INPUT:
      group_key          =  "microcat", "solo", or "trr"                [ str ]
      mooring_yaml_path  =  path to the mooring's .mooring.yaml           [ str or Path ]
      pre                =  year folder for the pre-dip, or None            [ str or None ]
      post               =  year folder for the post-dip, or None           [ str or None ]
      sensor             =  which CTD sensor to use                           [ str ]
      fit_min_press      =  only fit stops deeper than this (dbar)              [ float ]

    OUTPUT:
      one tidy-format dict per (serial, dip) row     [ list of dict ]
    """
    cfg = GROUPS[group_key]
    acc_entry = ACC_TABLE[cfg["acc_key"]]
    df = _load_temp_data(group_key, mooring_yaml_path, pre, post, sensor)
    if df.empty:
        return []
    records = []
    for serial in df["serial"].unique():
        fig, ax = plt.subplots()
        _plot_one_temp_panel(ax, df[df["serial"] == serial], serial,
                              acc_entry["value"], sensor, fit_min_press, records=records)
        plt.close(fig)

    for r in records:
        r["acc_inst_value"] = acc_entry["value"]
        r["acc_inst_status"] = acc_entry["status"]
        r["acc_ctd_value"] = ACC_CTD_TEMP
        r["acc_ctd_status"] = ACC_TABLE["ctd_temp"]["status"]
        r["fit_min_press_filter"] = fit_min_press
    return records


def _suptitle_text(cfg, acc_entry, mooring_yaml_path, fit_min_press):
    return (f"{cfg['title']} temperature offset vs pressure \u2014 {mooring_yaml_path.stem}\n"
            f"acc_inst={acc_entry['value']:.3f} degC ({acc_entry['status']}: {acc_entry['source']}); "
            f"acc_ctd={ACC_CTD_TEMP:.3f} degC; fit on bl_press>{fit_min_press:.0f} dbar")


def plot_grid(group_key, mooring_yaml_path, pre=None, post=None, sensor="s01",
              fit_min_press=800.0, show=True):
    """Grid-of-panels figure, one panel per serial.

    INPUT:
      group_key          =  "microcat", "solo", or "trr"                [ str ]
      mooring_yaml_path  =  path to the mooring's .mooring.yaml           [ str or Path ]
      pre                =  year folder for the pre-dip, or None            [ str or None ]
      post               =  year folder for the post-dip, or None           [ str or None ]
      sensor             =  which CTD sensor to use                           [ str ]
      fit_min_press      =  only fit stops deeper than this (dbar)              [ float ]
      show               =  call plt.show() before returning                     [ bool ]

    OUTPUT:
      the figure, or None if no data matched           [ matplotlib.figure.Figure or None ]
    """
    cfg = GROUPS[group_key]
    acc_entry = ACC_TABLE[cfg["acc_key"]]
    df = _load_temp_data(group_key, mooring_yaml_path, pre, post, sensor)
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
        _plot_one_temp_panel(ax, df[df["serial"] == serial], serial,
                              acc_entry["value"], sensor, fit_min_press)
    for ax in axes[n:]:
        ax.set_visible(False)

    fig.suptitle(_suptitle_text(cfg, acc_entry, mooring_yaml_path, fit_min_press), y=1.03)
    fig.tight_layout()
    if show:
        plt.show()
    return fig


def plot_individual(group_key, mooring_yaml_path, out_dir, pre=None, post=None,
                     sensor="s01", fit_min_press=800.0, show=False):
    """One standalone figure per serial, saved to out_dir.

    INPUT:
      group_key          =  "microcat", "solo", or "trr"                [ str ]
      mooring_yaml_path  =  path to the mooring's .mooring.yaml           [ str or Path ]
      out_dir            =  directory to save figures into                 [ str or Path ]
      pre                =  year folder for the pre-dip, or None              [ str or None ]
      post               =  year folder for the post-dip, or None             [ str or None ]
      sensor             =  which CTD sensor to use                             [ str ]
      fit_min_press      =  only fit stops deeper than this (dbar)                [ float ]
      show               =  call plt.show() for each figure                        [ bool ]

    OUTPUT:
      paths of the saved PNG files, one per serial     [ list of Path ]
    """
    cfg = GROUPS[group_key]
    acc_entry = ACC_TABLE[cfg["acc_key"]]
    df = _load_temp_data(group_key, mooring_yaml_path, pre, post, sensor)
    if df.empty:
        print(f"No {cfg['title']} data found")
        return []

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    suptitle = _suptitle_text(cfg, acc_entry, mooring_yaml_path, fit_min_press)
    saved = []
    for serial in df["serial"].unique():
        fig, ax = plt.subplots(figsize=(7, 5))
        _plot_one_temp_panel(ax, df[df["serial"] == serial], serial,
                              acc_entry["value"], sensor, fit_min_press)
        fig.suptitle(suptitle, y=1.12, fontsize=7)
        fig.tight_layout(rect=[0, 0, 1, 0.88])
        out_path = out_dir / f"{group_key}_temp_{serial}_{mooring_yaml_path.stem}.png"
        fig.savefig(out_path, dpi=150, bbox_inches="tight")
        saved.append(out_path)
        if show:
            plt.show()
        else:
            plt.close(fig)
    return saved


if __name__ == "__main__":
    out_root = OUTPUTS_DIR / "temp"
    for group_key in ("microcat", "solo", "trr"):
        saved_paths = plot_individual(group_key, _DEMO_MOORING, out_root,
                                       pre="2026_1", post="2026_2", show=False)
        print(f"saved {len(saved_paths)} {group_key} individual figures under {out_root}")
