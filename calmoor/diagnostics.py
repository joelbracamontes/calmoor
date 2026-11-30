"""Offset-vs-variance diagnostic: does a noisier stop tend to show a bigger
offset (which would mean "offset" is partly an artifact of noise, not a
stable sensor property), or is offset independent of stop noise (which
supports it being real)? Cross-group, cross-serial - a different question
than the per-serial fits in temp.py."""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import numpy as np
import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from calmoor.registry import ACC_TABLE
from calmoor.extract_stats import extract_mooring_stats
from calmoor.paths import YAMLS_DIR, OUTPUTS_DIR

_GROUPS = ["microcat_sm", "microcat_smp", "tr1050", "solo"]

# Same acc_key assignment as registry.TEMP_GROUPS, just split into the finer
# sm/smp groups this diagnostic uses (extract_mooring_stats's "group" column
# already carries that finer label regardless of which alias selected the rows).
_ACC_KEY_BY_GROUP = {
    "microcat_sm": "microcat_temp_inst",
    "microcat_smp": "microcat_temp_inst",
    "solo": "solo_temp_inst",
    "tr1050": "trr_temp_inst",
}

# Marker encodes pre vs post (group is already fixed per subplot, so that
# slot is free) - pre is filled, post is hollow (same shape), so a shift
# between pre and post shows up as filled vs hollow points separating, not
# just as more/fewer points.
_DIP_MARKERS = {"pre": "o", "post": "^"}
_DIP_FILLED = {"pre": True, "post": False}

# Depth bins for color - "we can't trust data close to the surface" shows up
# directly this way: black points (0-120 dbar) are the untrustworthy/noisy
# near-surface ones, so a bad pattern dominated by black is a surface
# artifact, not a real deep-water signal.
_DEPTH_BINS = [0, 120, 800, 1200, 2000, float("inf")]
_DEPTH_COLORS = ["black", "red", "blue", "green", "gold"]
_DEPTH_LABELS = ["0-120 dbar", "120-800 dbar", "800-1200 dbar", "1200-2000 dbar", ">2000 dbar"]


def _depth_colors(press):
    idx = np.digitize(press, _DEPTH_BINS[1:-1])
    return np.asarray(_DEPTH_COLORS)[idx]


def plot_offset_vs_variance(mooring_yaml_path, pre=None, post=None, sensor="s01", show=True):
    """One subplot per instrument group (microcat_sm, microcat_smp, tr1050,
    solo): temp_diff_paired (offset) vs temp_std_paired (std) for every stop
    in that group. Color is depth bin; marker shape/fill is pre vs post
    (filled circle = pre, hollow triangle = post).

    INPUT:
      mooring_yaml_path  =  path to the mooring's .mooring.yaml     [ str or Path ]
      pre                =  year folder for the pre-dip, or None       [ str or None ]
      post               =  year folder for the post-dip, or None      [ str or None ]
      sensor             =  which CTD sensor to use                      [ str ]
      show               =  call plt.show() before returning               [ bool ]

    OUTPUT:
      the figure, or None if no data matched           [ matplotlib.figure.Figure or None ]
    """
    df = extract_mooring_stats(
        mooring_yaml_path, group="all", pre=pre, post=post, sensor=sensor,
        only=["temp_diff_paired", "temp_std_paired"],
    )
    df = df.dropna(subset=["temp_diff_paired", "temp_std_paired"])
    if df.empty:
        print("No data found")
        return None

    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    axes = axes.flatten()

    for ax, grp_type in zip(axes, _GROUPS):
        sub = df[df["group"] == grp_type]
        if sub.empty:
            ax.set_visible(False)
            continue

        for dip, dip_grp in sub.groupby("dip"):
            colors = _depth_colors(dip_grp["bl_press"].to_numpy(dtype=float))
            marker = _DIP_MARKERS.get(dip, "o")
            if _DIP_FILLED.get(dip, True):
                ax.scatter(
                    dip_grp["temp_std_paired"], dip_grp["temp_diff_paired"],
                    c=colors, marker=marker, alpha=0.7, edgecolors="none",
                )
            else:
                ax.scatter(
                    dip_grp["temp_std_paired"], dip_grp["temp_diff_paired"],
                    facecolors="none", edgecolors=colors, marker=marker,
                    alpha=0.9, linewidths=1.3,
                )

        acc_entry = ACC_TABLE[_ACC_KEY_BY_GROUP[grp_type]]
        acc_ctd = ACC_TABLE["ctd_temp"]["value"]
        threshold = np.sqrt(acc_entry["value"] ** 2 + acc_ctd ** 2)
        ax.axhline(0.0, color="k", linewidth=0.8)
        ax.axhline(threshold, color="k", linewidth=1, linestyle="--")
        ax.axhline(-threshold, color="k", linewidth=1, linestyle="--")
        ax.set_ylim(-0.02, 0.02)
        ax.set_xlim(0.0, 0.02)
        ax.set_xlabel("temp_std_paired (deg C)")
        ax.set_ylabel("temp_diff_paired, offset (deg C)")
        ax.set_title(f"{grp_type}  (n={len(sub)})")

    depth_handles = [
        plt.Line2D([0], [0], marker="o", color=c, linestyle="none", label=lbl)
        for c, lbl in zip(_DEPTH_COLORS, _DEPTH_LABELS)
    ]
    dip_handles = [
        plt.Line2D([0], [0], marker=_DIP_MARKERS[dip], linestyle="none",
                    markerfacecolor="gray" if _DIP_FILLED[dip] else "none",
                    markeredgecolor="gray", label=dip)
        for dip in ("pre", "post")
    ]
    fig.legend(handles=depth_handles + dip_handles, fontsize=8, loc="upper center",
               ncol=len(depth_handles) + len(dip_handles), title="depth / dip",
               bbox_to_anchor=(0.5, 1.02))

    fig.suptitle(f"Offset vs variance by instrument group — {mooring_yaml_path.stem}", y=1.06)
    fig.tight_layout()
    if show:
        plt.show()
    return fig


if __name__ == "__main__":
    mooring_yaml_path = YAMLS_DIR / "dsK2_1_2026.mooring.yaml"
    fig = plot_offset_vs_variance(mooring_yaml_path, pre="2026_1", post="2026_2", show=False)
    if fig is not None:
        out_path = OUTPUTS_DIR / "diagnostics" / f"offset_vs_variance_{mooring_yaml_path.stem}.png"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(out_path, dpi=150, bbox_inches="tight")
        print(f"saved {out_path}")
