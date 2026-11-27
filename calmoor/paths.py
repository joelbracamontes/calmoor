"""The one place defining where calmoor's input data lives and its outputs go.

data/ and yamls/ are local, machine-specific directories (never committed -
see ../.gitignore). They are NTFS directory junctions, not copies, into
caldip's own output:
  calmoor/data/   -> caldip's run directory ({year}/outputs_uncertainty/*.csv,
                     plus the .xmlcon/.asc calibration files cond.py scans)
  calmoor/yamls/  -> the mooring .mooring.yaml configs

On a fresh clone these folders won't exist - recreate them as junctions to
wherever caldip was actually run:
  New-Item -ItemType Junction -Path data  -Target <path to caldip's run dir>
  New-Item -ItemType Junction -Path yamls -Target <path to caldip's yamls dir>

Generated figures/CSVs go to calmoor-work/, a sibling of this repo (not
inside it), so nothing calmoor generates can ever end up in the git tree.

No other module in this package should hardcode an absolute path.
"""
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

DATA_DIR = REPO_ROOT / "data"
YAMLS_DIR = REPO_ROOT / "yamls"
OUTPUTS_DIR = REPO_ROOT.parent / "calmoor-work"
