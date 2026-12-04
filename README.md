# calmoor

[![Run tests](https://github.com/joelbracamontes/calmoor/actions/workflows/tests.yml/badge.svg)](https://github.com/joelbracamontes/calmoor/actions/workflows/tests.yml)

Mooring-instrument calibration correction tool. Reads caldip's cal-dip
comparison output (reference CTD vs moored instrument, pre/post dip) and
decides whether/how to apply a drift correction, for conductivity,
temperature, and pressure.

## Install

```
pip install -e .
```

## Dependencies

numpy, pandas, matplotlib, pyyaml, scipy

## Input data

`calmoor/data/` holds caldip's run output (`{year}/outputs_uncertainty/*.csv`),
and `calmoor/yamls/` the mooring `.mooring.yaml` configs (see `calmoor/paths.py`).
Copy or symlink them in.

## Running

```
calmoor cond yamls/dsG1_1_2026.mooring.yaml --pre 2026_1 --post 2026_2
calmoor temp yamls/dsG2_1_2026.mooring.yaml --group solo --pre 2026_1 --post 2026_2
calmoor press yamls/dsG3_1_2026.mooring.yaml --group aquadopp --pre 2026_1 --post 2026_2
calmoor csv --all --pre 2026_1 --post 2026_2
calmoor diagnostics yamls/dsK2_1_2026.mooring.yaml --pre 2026_1 --post 2026_2
calmoor check microcat raw/dsG1_1_2026/*.cap --context deployment
```

`calmoor <subcommand> --help` lists all options. Output goes to a sibling
`calmoor-work/<channel>/` directory by default (`--out-dir` to override).

### Key flags

- `--min-press` - only use stops deeper than this (dbar) for the fit/pooled
  average. `cond` drops shallower stops entirely (also has `--max-press`);
  `temp`/`press` keep them on the scatter but exclude them from the fitted
  line, falling back to pooling every stop (flagged `used_fallback`) if fewer
  than 2 clear it.
- `--x-axis {pressure,inst}` (`temp` only) - display choice for the scatter,
  never changes the computed offset.
- `--check-t-dependence` (`temp`, off by default) - also tests for a real
  temperature-dependent slope instead of a flat offset; forces the plot's
  x-axis to `ctd_temp` when on.
- `--pre` / `--post` - the caldip year folders to compare; give one or both.
- `--exclude`, or a mooring's own `known_bad: true` - drop a serial from
  `cond`/`press`.

Every pooled offset (`temp`/`press`) reports `n_eff` (effective sample size)
alongside the plain stop count `n` - a high `n` with low `n_eff` means one
stop dominates the pool.

## Checking instrument programming (before deployment)

```
calmoor check microcat raw/dsG1_1_2026/*.cap --context deployment
calmoor check aquadopp dsK3/*.txt --context cal_dip
calmoor check rbr --context deployment
```

Verifies a MicroCAT/Aquadopp was programmed correctly, straight from its
capture/log file, before any `.mooring.yaml` exists. `--context` is
`deployment` or `cal_dip` (the two disagree on some settings).
`--group-by yaml` groups by looking up each file's serial in
`calmoor/yamls/`, for re-checking an already-recovered mission.
`--build-yaml` writes a scaffold yaml to `calmoor-work/yaml_drafts/`.

## Instrument accuracy constants

`cond`/`temp` compare each offset against these accuracy constants
(`calmoor/registry.py`'s `ACC_TABLE`):

| Constant | Value | Status | Source |
|---|---|---|---|
| `microcat_cond_inst` | 0.003 mS/cm | VERIFIED | Sea-Bird SBE37 MicroCAT Initial Accuracy datasheet |
| `ctd_cond_pre` | 0.00176 mS/cm | EMPIRICAL | residual std, pre-dip bottle-vs-CTD comparison |
| `ctd_cond_post` | 0.00135 mS/cm | EMPIRICAL | residual std, post-dip bottle-vs-CTD comparison |
| `ctd_temp` | 0.001 degC | VERIFIED | Sea-Bird SBE3plus datasheet |
| `microcat_temp_inst` | 0.002 degC | VERIFIED | Sea-Bird SBE37 MicroCAT datasheet |
| `solo_temp_inst` | 0.002 degC | VERIFIED | RBR Ltd Instrument Guide RIG-008815revK |
| `trr_temp_inst` | 0.002 degC | ASSUMED | analogy to RBR Solo, no TR1050 datasheet found |

`VERIFIED` = read off a manufacturer document. `EMPIRICAL` = derived from
this cruise's own comparison - re-derive for a different cruise. `ASSUMED` =
inferred by analogy, no direct source.

## Per-serial known-bad / notes

A clamp entry's `known_bad: true` excludes that serial from `cond`/`press`
by default; a `note: "..."` string shows in `press`'s panel title. Both live
in the mooring's own `.mooring.yaml`, never in calmoor's own code.

## Python API

```python
from calmoor.diagnostics import plot_offset_vs_variance
from pathlib import Path

plot_offset_vs_variance(Path("yamls/dsK2_1_2026.mooring.yaml"), pre="2026_1", post="2026_2")
```

## Tests

```
pip install -e ".[test]"
pytest tests/
```
