"""Per-sensor calibration date lookup for SBE37 MicroCATs, scanned from
caldip's .xmlcon files and cached to a local file so later calls (even in a
new process) skip rescanning.
"""
import re
from pathlib import Path

from calmoor.paths import DATA_DIR, OUTPUTS_DIR

CALDIP_BASE = DATA_DIR

_SENSOR_TAGS = {
    "temperature": "TemperatureSensor",
    "conductivity": "ConductivitySensor",
    "pressure": "PressureSensor",
}

_cal_date_caches = {}


def _cache_path(sensor_kind):
    return OUTPUTS_DIR / f"{sensor_kind}_cal_dates.txt"


def _read_cache_file(path):
    lookup = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            serial, date = line.rstrip("\n").split(",", 1)
            lookup[serial] = date
    return lookup


def _write_cache_file(path, lookup):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for serial, date in sorted(lookup.items()):
            f.write(f"{serial},{date}\n")


def _build_lookup(sensor_kind):
    """Scan every .xmlcon under CALDIP_BASE for the given sensor's
    CalibrationDate, keyed by the instrument serial parsed from the
    filename - not the sensor's own embedded SerialNumber, since a
    PressureSensor module carries its own internal serial, distinct from
    the instrument housing it's installed in.

    INPUT:
      sensor_kind  =  "temperature", "conductivity", or "pressure"   [ str ]

    OUTPUT:
      {instrument serial (str, leading zeros stripped): calibration
      date string}                                                    [ dict ]
    """
    tag = _SENSOR_TAGS[sensor_kind]
    pattern = re.compile(rf'<{tag} SensorID="\d+" >.*?<CalibrationDate>([^<]*)</CalibrationDate>',
                          re.DOTALL)
    lookup = {}
    for f in CALDIP_BASE.rglob("*.[Xx][Mm][Ll][Cc][Oo][Nn]"):
        if f.name.startswith("._"):
            continue
        text = f.read_text(encoding="latin-1", errors="replace")
        m = pattern.search(text)
        if not m:
            continue
        file_serial = f.name.split("_")[0].lstrip("0") or "0"
        lookup.setdefault(file_serial, m.group(1).strip())
    return lookup


def get_sensor_cal_date(sensor_kind, serial, refresh=False):
    """Calibration date for one serial's given sensor.

    INPUT:
      sensor_kind  =  "temperature", "conductivity", or "pressure"      [ str ]
      serial       =  instrument serial number (any format)       [ str or int ]
      refresh      =  rescan .xmlcon files instead of using the
                      cached lookup                                     [ bool ]

    OUTPUT:
      calibration date string, or "unknown" if not found                [ str ]
    """
    if refresh:
        _cal_date_caches.pop(sensor_kind, None)
    if sensor_kind not in _cal_date_caches:
        cache_path = _cache_path(sensor_kind)
        if not refresh and cache_path.exists():
            _cal_date_caches[sensor_kind] = _read_cache_file(cache_path)
        else:
            lookup = _build_lookup(sensor_kind)
            _write_cache_file(cache_path, lookup)
            _cal_date_caches[sensor_kind] = lookup
    serial_clean = str(serial).lstrip("0") or "0"
    return _cal_date_caches[sensor_kind].get(serial_clean, "unknown")
