# calmoor

Mooring-instrument calibration correction tool. Reads caldip's cal-dip
comparison output (reference CTD vs moored instrument, pre/post dip) and
decides whether/how to apply a drift correction, for conductivity,
temperature, and pressure.

## Dependencies

- numpy
- pandas
- matplotlib
- pyyaml
- scipy (Student's t critical value in `fits.coef_significance`)

## Input data

`calmoor/data/` must contain caldip's run output ({year}/outputs_uncertainty/*.csv),
and `calmoor/yamls/` the mooring .mooring.yaml configs (see `calmoor/paths.py`).
Either copy them in directly, or link to avoid duplicating them.


## Install

```
pip install -e .
```

## Running

```
calmoor cond yamls/dsG1_1_2026.mooring.yaml --pre 2026_1 --post 2026_2
calmoor temp yamls/dsG2_1_2026.mooring.yaml --group solo --pre 2026_1 --post 2026_2
calmoor press yamls/dsG3_1_2026.mooring.yaml --group aquadopp --pre 2026_1 --post 2026_2
calmoor csv yamls/dsG1_1_2026.mooring.yaml --pre 2026_1 --post 2026_2
calmoor csv --all --pre 2026_1 --post 2026_2
```

If `calmoor` isn't on PATH, run `python -m calmoor <subcommand> ...` instead.
`calmoor <subcommand> --help` lists all options. Each writes into a sibling
`calmoor-work/<channel>/` directory by default (override with `--out-dir`).
Generated output never lives inside this repo.

`--min-press` means the same thing in `cond`/`temp`/`press`: only use stops
deeper than this for whatever calculation that command does (a regression
fit for `cond`, a pooled weighted average for `temp`/`press`). The
mechanics differ slightly: `cond` drops shallower stops from the data
entirely (`cond` also has `--max-press`, for an upper bound), so they never
appear on the scatter either; `temp`/`press` keep every stop on the
scatter and only exclude the shallow ones from the fitted offset/threshold
line, so you can still see them for context.

`temp` also takes `--x-axis {pressure,inst}` to choose what the offset is
plotted against (bl_press, or the instrument's own temperature reading).
Display only; it never changes the computed offset or verdict. `cond`'s
x-axis is always the instrument's own conductivity reading, since that's
the regression's actual independent variable, not just a plot choice.
Offset-vs-uncertainty is a separate question, not an x-axis choice here;
see `diagnostics.py` below.

`--pre`/`--post` give the caldip year folders to compare (e.g. `2026_1` for
the pre-deployment dip, `2026_2` for post-recovery). Give one alone for a
single dip, or both to compare pre vs post.

`temp`/`press` never report nothing just because too few stops pass
`--min-press`. If fewer than 2 stops clear it, they fall back to pooling
every stop instead, and say so on the plot/CSV (`used_fallback`) rather than
silently returning no result. Every pooled offset also reports `n_eff`
(Kish's effective sample size, `(sum(w))^2 / sum(w^2)` for the `1/std^2`
weights) alongside the plain stop count `n` - when one stop's weight
dominates the pool, `n_eff` collapses towards 1 even if `n` is larger, and
the plot/CSV flags it as dominated by one stop (`dominated_by_one_stop`,
threshold `N_EFF_FLAG_THRESHOLD` in `temp.py`/`press.py`). A high `n` is not
by itself evidence of a robust, multi-stop result - check `n_eff` too.

`cond`'s SIG/NS verdict (is the fitted intercept a real offset beyond gain)
uses the correct Student's t critical value for the fit's actual degrees of
freedom (`fits.coef_significance`), not a fixed "2 SE" large-sample
shortcut. At cond's real per-dip sample sizes (commonly 4-5 stops), the
correct critical value is 3.18-4.30, not 2 - the old shortcut called some
offsets "SIG" that a properly-sized test does not. This is the same
underlying nested-F-test idea already used for the offset-vs-gain-only
comparison (see `weighted_linear_fit`'s docstring, F = t^2 for one added
parameter) - only the critical value changed, not the test itself or what
`b` means (Sea-Bird App Note 31's own "offset", the fitted value at zero
conductivity).

`temp` also takes `--check-t-dependence`, off by default: fits the offset
against `ctd_temp` (not `inst_temp` - testing the bias against the
instrument's own reading would partly test the bias against itself) and
flags a real temperature-dependent slope using the same `coef_significance`
test. This is a model-validity question - is a flat offset even right for
this instrument - separate from the existing offset-vs-threshold verdict,
which is unaffected either way. Turning it on also forces the plot's x-axis
to `ctd_temp`, overriding `--x-axis` - the scatter always matches what the
slope test is actually fit against, so the visual and the statistic can't
diverge (saved files get a `_tdep` suffix instead of the usual `--x-axis`
one). Most groups don't need it (MicroCAT, and the
newer Solo 240xxx batch, are confirmed flat); turn it on for TR1050 and the
old Solo 101xxx batch, which have a real, cross-cruise-confirmed
temperature-dependent gain. Because per-mooring sample sizes are small
(2-9 stops per dip), this flag can easily miss a real effect that's only
clearly significant once pooled across many casts - a dip that doesn't
trigger it is not proof the instrument is actually flat, just that this one
mooring's data didn't clear a properly strict bar on its own.

## Checking instrument programming (before deployment)

`calmoor check` verifies that a MicroCAT or Aquadopp was actually programmed
the way the mooring setup or cal-dip protocol requires, straight from its
capture/log file - before any `.mooring.yaml` exists (that file is only
written after recovery).

```
calmoor check microcat raw/dsG1_1_2026/*.cap --context deployment
calmoor check aquadopp dsK3/*.txt --context cal_dip
calmoor check rbr --context deployment
```

`--context` is `deployment` or `cal_dip`. The two protocols disagree on
some things: `SAMPLENUM=0` erases the instrument's logged data, which a
fresh deployment requires but a cal-dip on a still-deployed instrument
must not send.

Results are grouped into one `.txt` table per mooring, by default each
file's containing directory (the normal case, since files are already laid
out per mooring on disk). Use `--group-by yaml` instead to group by looking
up each file's serial number in `calmoor/yamls/*.mooring.yaml`, for
re-checking an already-recovered mission.

`--build-yaml` (only with the default directory grouping) also writes a
minimal scaffold `.mooring.yaml` (serial + instrument only) per group to
`calmoor-work/yaml_drafts/`, useful as a starting point for the real yaml.
It never writes into `calmoor/yamls/` itself.

RBR soloT has no capture file at all; the protocol relies on a screenshot
instead, so `calmoor check rbr` just reports that explicitly.

## Instrument accuracy constants

`cond`/`temp` compare each offset against these manufacturer- or
measurement-based accuracy constants (`calmoor/registry.py`'s `ACC_TABLE`).
Each one's full status and source:

| Constant | Value | Status | Source |
|---|---|---|---|
| `microcat_cond_inst` | 0.003 mS/cm | VERIFIED | Sea-Bird SBE37 MicroCAT Initial Accuracy datasheet (0.0003 S/m) |
| `ctd_cond_pre` | 0.00176 mS/cm | EMPIRICAL | residual std, pre-dip bottle-vs-CTD comparison |
| `ctd_cond_post` | 0.00135 mS/cm | EMPIRICAL | residual std, post-dip bottle-vs-CTD comparison |
| `ctd_temp` | 0.001 degC | VERIFIED | Sea-Bird SBE3plus datasheet |
| `microcat_temp_inst` | 0.002 degC | VERIFIED | Sea-Bird SBE37 MicroCAT datasheet |
| `solo_temp_inst` | 0.002 degC | VERIFIED | RBR Ltd Instrument Guide RIG-008815revK, section 3.2 |
| `trr_temp_inst` | 0.002 degC | ASSUMED | analogy to RBR Solo, same manufacturer/thermistor tech; no TR1050 datasheet found |

`VERIFIED` = read directly off a cited manufacturer document. `EMPIRICAL` =
derived from this cruise's own bottle/CTD comparison, not a spec sheet;
re-derive before trusting it for a different year/cruise. `ASSUMED` =
inferred by analogy, no direct source. The figures themselves only show the
bare value now; this table is the place to check what backs it.

## Per-serial known-bad / notes

A clamp entry's `known_bad: true` excludes that serial from `cond`/`press`
by default (same as passing `--exclude`), and a `note: "..."` string gets
shown in `press`'s panel title. Both live in the mooring's own
`.mooring.yaml`, never in `calmoor`'s own code: they're facts about one
physical unit on one mooring, not a generic instrument-model constant like
the accuracy table above.

## Diagnostics

```
calmoor diagnostics yamls/dsK2_1_2026.mooring.yaml --pre 2026_1 --post 2026_2
```

Plots temperature offset against per-stop uncertainty, one panel per
instrument group (microcat_sm, microcat_smp, tr1050, solo). This is the
offset-vs-uncertainty view mentioned above, kept separate from `temp`'s
`--x-axis` since it isn't part of that command's threshold/decision logic.

Or call the underlying function directly:

```python
from calmoor.diagnostics import plot_offset_vs_variance
from pathlib import Path

plot_offset_vs_variance(
    Path("yamls/dsK2_1_2026.mooring.yaml"), pre="2026_1", post="2026_2",
)
```

## Tests

```
pip install -e ".[test]"
pytest tests/
```
