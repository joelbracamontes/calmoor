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
`calmoor-work/<channel>/` directory by default (override with `--out-dir`) -
generated output never lives inside this repo.

`--min-press` means the same thing in `cond`/`temp`/`press`: only use stops
deeper than this for whatever calculation that command does (a regression
fit for `cond`, a pooled weighted average for `temp`/`press`). The
mechanics differ slightly: `cond` drops shallower stops from the data
entirely (`cond` also has `--max-press`, for an upper bound), so they never
appear on the scatter either; `temp`/`press` keep every stop on the
scatter and only exclude the shallow ones from the fitted offset/threshold
line, so you can still see them for context.

`temp` also takes `--x-axis {pressure,inst}` to choose what the offset is
plotted against (bl_press, or the instrument's own temperature reading) -
display only, it never changes the computed offset or verdict. `cond`'s
x-axis is always the instrument's own conductivity reading, since that's
the regression's actual independent variable, not just a plot choice.
Offset-vs-uncertainty is a separate question, not an x-axis choice here -
see `diagnostics.py` below.

`--pre`/`--post` give the caldip year folders to compare (e.g. `2026_1` for
the pre-deployment dip, `2026_2` for post-recovery) - give one alone for a
single dip, or both to compare pre vs post.

## Diagnostics

```
calmoor diagnostics yamls/dsK2_1_2026.mooring.yaml --pre 2026_1 --post 2026_2
```

Plots temperature offset against per-stop uncertainty, one panel per
instrument group (microcat_sm, microcat_smp, tr1050, solo) - this is the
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
