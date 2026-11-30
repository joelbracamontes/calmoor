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
Either copy them in directly, or link to avoid duplicating them:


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

`--pre`/`--post` give the caldip year folders to compare (e.g. `2026_1` for
the pre-deployment dip, `2026_2` for post-recovery) - give one alone for a
single dip, or both to compare pre vs post.

## Diagnostics

`calmoor/diagnostics.py` isn't wired into the `calmoor` command yet - run it
directly:

```python
from calmoor.diagnostics import plot_offset_vs_variance
from pathlib import Path

plot_offset_vs_variance(
    Path("yamls/dsK2_1_2026.mooring.yaml"), pre="2026_1", post="2026_2",
)
```

Plots temperature offset against per-stop uncertainty, one panel per
instrument group - tests whether a noisier stop tends to show a bigger
offset (offset would then be a noise artifact) or whether offset is
independent of noise (supports it being a real, stable sensor property).

## Tests

```
pip install -e ".[test]"
pytest tests/
```

26 tests, under a second - no real caldip data needed, a synthetic fixture
tree covers the CSV/YAML-reading layer, and the fit math is checked against
hand-computed expected values. Runs in CI on every push/PR to `main`.
