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
from calmoor.cal_dates import get_sensor_cal_date
from calmoor.fits import pooled_offset_with_threshold, fallback_std, weighted_linear_fit, coef_significance
from calmoor.registry import ACC_TABLE, TEMP_GROUPS as GROUPS
from calmoor.plotting import COLORS as _COLORS, SENSOR_MARKERS as _MARKERS
from calmoor.extract_stats import extract_mooring_stats
from calmoor.paths import YAMLS_DIR, OUTPUTS_DIR

ACC_CTD_TEMP = ACC_TABLE["ctd_temp"]["value"]

#: Below this, a pooled fit is flagged as effectively dominated by one stop
#: (Kish's n_eff, calmoor.fits.effective_n) even though several rows went in.
N_EFF_FLAG_THRESHOLD = 1.5

#: check_t_dependence needs at least this many stops in a dip to fit offset+slope
#: and still have a positive dof (n - 2 params) - below this the test is skipped,
#: not reported with a misleadingly confident answer.
MIN_POINTS_FOR_T_DEPENDENCE_TEST = 4

_DEMO_MOORING = YAMLS_DIR / "dsG2_1_2026.mooring.yaml"

# x-axis is a display choice only - the pooled offset/threshold never depends on x, so
# choosing one here never changes a computed number, only what the scatter is plotted against.
X_AXIS_COLUMNS = {"pressure": "bl_press", "inst": "inst_temp"}
X_AXIS_LABELS = {
    "pressure": "Bottle stop pressure P (dbar)",
    "inst": "Instrument temperature, inst_temp (deg C)",
    "ctd_temp": "Reference CTD temperature, ctd_temp (deg C)",
}


def _plot_one_temp_panel(ax, sub, serial, acc_inst, sensor, min_press, x_axis="pressure",
                          records=None, check_t_dependence=False):
    """Draw one serial's panel: temp_diff_paired vs the chosen x-axis, colored by dip, with
    the pooled offset, threshold lines, and a CORRECT/No verdict.

    INPUT:
      ax         =  axes to draw into                           [ matplotlib.axes.Axes ]
      sub        =  this serial's data                            [ pandas.DataFrame ]
      serial     =  instrument serial number                         [ str or int ]
      acc_inst   =  instrument's accuracy constant                     [ float ]
      sensor     =  which CTD sensor these rows came from                  [ str ]
      min_press  =  only fit stops deeper than this (dbar) - always by
                    real pressure, regardless of x_axis                      [ float ]
      x_axis     =  "pressure" or "inst" - which column to scatter the
                    offset against; ignored (forced to ctd_temp) when
                    check_t_dependence is True, so the plot always shows
                    the same variable the slope test is actually fit
                    against                                                  [ str ]
      records    =  if given, tidy-format rows are appended to it for
                    CSV export                                               [ list or None ]
      check_t_dependence  =  also fit diff = a + c*ctd_temp and flag a real
                    slope (coef_significance on c) - off by default, since
                    this is a model-validity question (is a flat offset even
                    right for this instrument/group), separate from the
                    offset-vs-threshold verdict above, and most groups
                    (MicroCAT, the newer Solo batch) don't need it. Turn on
                    for groups suspected of real T-dependence (TR1050, the
                    old Solo 101xxx batch) - see
                    project_tr1050_vs_solo_t_dependence memory.    [ bool ]

    OUTPUT:
      none; draws onto ax and appends to records in place
    """
    group = sub["group"].iloc[0]
    label = sub["label"].iloc[0]
    x_col = "ctd_temp" if check_t_dependence else X_AXIS_COLUMNS[x_axis]

    for dip, grp in sub.groupby("dip"):
        diff = grp["temp_diff_paired"].to_numpy(dtype=float)
        std = grp["temp_std_paired"].to_numpy(dtype=float)
        n_matched = grp["temp_n_matched"].to_numpy(dtype=float)
        press = grp["bl_press"].to_numpy(dtype=float)
        x = grp[x_col].to_numpy(dtype=float)
        # A missing per-stop std (e.g. a cruise/year where it wasn't computed) falls back to
        # acc_inst rather than dropping the row.
        valid = ~np.isnan(diff)
        if valid.sum() < 2:
            continue
        diff, std, n_matched, press, x = (
            diff[valid], fallback_std(std[valid], acc_inst), n_matched[valid], press[valid], x[valid]
        )
        # check_t_dependence forces x_col to ctd_temp above, so x IS the regressor the
        # slope test needs - no separate column pull required.
        ctd_temp = x

        ax.scatter(x, diff, color=_COLORS[dip], marker=_MARKERS.get(sensor, "o"),
                   alpha=0.7, label=dip)

        fit_mask = press > min_press
        used_fallback = False
        if fit_mask.sum() < 2:
            if len(diff) < 2:
                continue
            fit_mask = np.ones(len(diff), dtype=bool)
            used_fallback = True
        fit = pooled_offset_with_threshold(diff[fit_mask], std[fit_mask], ACC_CTD_TEMP, acc_inst,
                                            n_matched=n_matched[fit_mask])
        verdict = "CORRECT" if abs(fit["offset"]) > fit["threshold"] else "No"
        dominated = fit["n_eff"] < N_EFF_FLAG_THRESHOLD

        t_dep = None
        if check_t_dependence and len(diff) >= MIN_POINTS_FOR_T_DEPENDENCE_TEST:
            w = 1.0 / std ** 2
            slope_c, intercept_a, se_c, se_a = weighted_linear_fit(ctd_temp, diff, w)
            sig = coef_significance(slope_c, se_c, n=len(diff), n_params=2)
            t_dep = {"slope": slope_c, "se_slope": se_c, "t_crit": sig["t_crit"],
                     "significant": sig["significant"]}

        ax.axhline(fit["offset"], color=_COLORS[dip], linewidth=2)
        ax.axhline(fit["threshold"], color=_COLORS[dip], linewidth=1, linestyle="--")
        ax.axhline(-fit["threshold"], color=_COLORS[dip], linewidth=1, linestyle="--")
        flags = ""
        if used_fallback:
            flags += " [<2 stops past min_press, using all]"
        if dominated:
            flags += f" [n_eff={fit['n_eff']:.1f}, dominated by 1 stop]"
        if t_dep is not None and t_dep["significant"]:
            flags += f" [possible T-dependence: slope={t_dep['slope']:+.5f}/degC, flat offset may not fit]"
        ax.annotate(
            f"{dip}: {fit['offset']:+.4f}  (\u00b1{fit['threshold']:.4f})  [{verdict}]{flags}",
            xy=(1.02, fit["offset"]), xycoords=("axes fraction", "data"),
            fontsize=7, color=_COLORS[dip], va="center",
        )

        if records is not None:
            record = {
                "group": group, "serial": str(serial), "label": label, "dip": dip,
                "sensor": sensor, "offset": fit["offset"], "threshold": fit["threshold"],
                "verdict": verdict, "n": fit["n"], "n_eff": fit["n_eff"],
                "used_fallback": used_fallback, "dominated_by_one_stop": dominated,
            }
            if t_dep is not None:
                record.update({
                    "t_dependence_slope": t_dep["slope"], "t_dependence_se_slope": t_dep["se_slope"],
                    "t_dependence_detected": t_dep["significant"],
                })
            records.append(record)

    ax.axhline(0.0, color="k", linewidth=0.8)
    ax.set_xlabel(X_AXIS_LABELS["ctd_temp"] if check_t_dependence else X_AXIS_LABELS[x_axis])
    ax.set_ylabel("Temperature offset, inst - ctd (deg C)")
    # Only MicroCATs have a .xmlcon to read a sensor calibration date from.
    cal_suffix = f" — inst T_cal: {get_sensor_cal_date('temperature', serial)}" if group.startswith("microcat") else ""
    ax.set_title(f"serial {serial} ({label}, {group}){cal_suffix}")
    ax.legend(fontsize=7, loc="upper left")


def _load_temp_data(group_key, mooring_yaml_path, pre, post, sensor):
    cfg = GROUPS[group_key]
    return extract_mooring_stats(
        mooring_yaml_path, group=cfg["extract_group"], pre=pre, post=post, sensor=sensor,
        only=["temp_diff_paired", "temp_std_paired", "temp_n_matched", "inst_temp", "ctd_temp"],
    )


def collect_records(group_key, mooring_yaml_path, pre=None, post=None, sensor="s01",
                     min_press=800.0, check_t_dependence=False):
    """Tidy rows for every serial in this group on this mooring, for CSV export. Draws into a
    throwaway figure (discarded) using the same panel function as plot_grid()/plot_individual(),
    so the CSV and the figures can't diverge.

    INPUT:
      group_key          =  "microcat", "solo", or "trr"                [ str ]
      mooring_yaml_path  =  path to the mooring's .mooring.yaml           [ str or Path ]
      pre                =  year folder for the pre-dip, or None            [ str or None ]
      post               =  year folder for the post-dip, or None           [ str or None ]
      sensor             =  which CTD sensor to use                           [ str ]
      min_press          =  only fit stops deeper than this (dbar)              [ float ]
      check_t_dependence  =  see _plot_one_temp_panel - off by default          [ bool ]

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
                              acc_entry["value"], sensor, min_press, records=records,
                              check_t_dependence=check_t_dependence)
        plt.close(fig)

    for r in records:
        r["acc_inst_value"] = acc_entry["value"]
        r["acc_inst_status"] = acc_entry["status"]
        r["acc_ctd_value"] = ACC_CTD_TEMP
        r["acc_ctd_status"] = ACC_TABLE["ctd_temp"]["status"]
        r["min_press_filter"] = min_press
    return records


def _suptitle_text(cfg, acc_entry, mooring_yaml_path, min_press):
    return (f"{cfg['title']} temperature offset \u2014 {mooring_yaml_path.stem}\n"
            f"acc_inst={acc_entry['value']:.3f} degC; "
            f"acc_ctd={ACC_CTD_TEMP:.3f} degC; fit on bl_press>{min_press:.0f} dbar")


def plot_grid(group_key, mooring_yaml_path, pre=None, post=None, sensor="s01",
              min_press=800.0, x_axis="pressure", show=True, check_t_dependence=False):
    """Grid-of-panels figure, one panel per serial.

    INPUT:
      group_key          =  "microcat", "solo", or "trr"                [ str ]
      mooring_yaml_path  =  path to the mooring's .mooring.yaml           [ str or Path ]
      pre                =  year folder for the pre-dip, or None            [ str or None ]
      post               =  year folder for the post-dip, or None           [ str or None ]
      sensor             =  which CTD sensor to use                           [ str ]
      min_press          =  only fit stops deeper than this (dbar)              [ float ]
      x_axis             =  "pressure" or "inst" - see
                            _plot_one_temp_panel                                [ str ]
      show               =  call plt.show() before returning                     [ bool ]
      check_t_dependence  =  see _plot_one_temp_panel - off by default           [ bool ]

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
                              acc_entry["value"], sensor, min_press, x_axis,
                              check_t_dependence=check_t_dependence)
    for ax in axes[n:]:
        ax.set_visible(False)

    fig.suptitle(_suptitle_text(cfg, acc_entry, mooring_yaml_path, min_press), y=1.03)
    fig.tight_layout()
    if show:
        plt.show()
    return fig


def plot_individual(group_key, mooring_yaml_path, out_dir, pre=None, post=None,
                     sensor="s01", min_press=800.0, x_axis="pressure", show=False,
                     check_t_dependence=False):
    """One standalone figure per serial, saved to out_dir.

    INPUT:
      group_key          =  "microcat", "solo", or "trr"                [ str ]
      mooring_yaml_path  =  path to the mooring's .mooring.yaml           [ str or Path ]
      out_dir            =  directory to save figures into                 [ str or Path ]
      pre                =  year folder for the pre-dip, or None              [ str or None ]
      post               =  year folder for the post-dip, or None             [ str or None ]
      sensor             =  which CTD sensor to use                             [ str ]
      min_press          =  only fit stops deeper than this (dbar)                [ float ]
      x_axis             =  "pressure" or "inst" - see
                            _plot_one_temp_panel                                  [ str ]
      show               =  call plt.show() for each figure                        [ bool ]
      check_t_dependence  =  see _plot_one_temp_panel - off by default             [ bool ]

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
    suptitle = _suptitle_text(cfg, acc_entry, mooring_yaml_path, min_press)
    if check_t_dependence:
        suffix = "_tdep"  # x-axis is forced to ctd_temp - name the file accordingly
    else:
        suffix = "" if x_axis == "pressure" else f"_x{x_axis}"
    saved = []
    for serial in df["serial"].unique():
        fig, ax = plt.subplots(figsize=(7, 5))
        _plot_one_temp_panel(ax, df[df["serial"] == serial], serial,
                              acc_entry["value"], sensor, min_press, x_axis,
                              check_t_dependence=check_t_dependence)
        fig.suptitle(suptitle, y=1.12, fontsize=7)
        fig.tight_layout(rect=[0, 0, 1, 0.88])
        out_path = out_dir / f"{group_key}_temp_{serial}_{mooring_yaml_path.stem}{suffix}.png"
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
