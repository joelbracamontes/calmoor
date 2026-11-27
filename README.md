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

```
# Windows: mklink /J data <path>      or symlink equivalents on macOS/Linux: ln -s <path> data
```

## Install

```
pip install -e .
```

## Running

```
calmoor cond yamls/dsG1_1_2026.mooring.yaml
calmoor temp yamls/dsG2_1_2026.mooring.yaml --group solo
calmoor press yamls/dsG3_1_2026.mooring.yaml --group aquadopp
calmoor csv yamls/dsG1_1_2026.mooring.yaml
calmoor csv --all
```

If `calmoor` isn't on PATH, run `python -m calmoor <subcommand> ...` instead.
`calmoor <subcommand> --help` lists all options. Each writes into a sibling
`calmoor-work/<channel>/` directory by default (override with `--out-dir`) -
generated output never lives inside this repo.
