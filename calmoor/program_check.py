"""Check an instrument's capture/log file against what its setup protocol
requires to have been programmed, for a given deployment context.
"""
import datetime
import re
from pathlib import Path

MICROCAT_DATE_FMT = "%d %b %Y %H:%M:%S"
AQUADOPP_DATE_FMT = "%d.%m.%Y %H:%M:%S"

MICROCAT_NOT_CHECKABLE = (
    "Date & time ok?", "STORETIME", "NAVG",
    "OutputExecutedTag/Outputformat/BaudRate", "Transfer to server?",
)
AQUADOPP_NOT_CHECKABLE = ("Date & time ok?", "Transfer to server?")
RBR_NOT_CHECKABLE = (
    "Date & time ok?", "Sample interval", "Start date/time",
    "Enabled?", "Screenshot?", "Transfer to server?",
)

AQUADOPP_REQUIRED_FIELDS = (
    "start_time", "sample_interval_s", "average_interval_s",
    "blanking_distance_m", "compass_update_s", "coordinate_system",
    "speed_of_sound_mode",
)

_AQD_FIELD_PATTERNS = {
    "serial": (r"Instrument ID\s*:\s*AQD(\d+)", str),
    "start_time_raw": (r"Start at\s*:\s*(.+)", str),
    "sample_interval_s": (r"Measurement interval\s*\(s\)\s*:\s*([\d.]+)", float),
    "average_interval_s": (r"Average interval\s*\(s\)\s*:\s*([\d.]+)", float),
    "blanking_distance_m": (r"Blanking distance\s*\(m\)\s*:\s*([\d.]+)", float),
    "compass_update_s": (r"Compass upd\. rate\s*\(s\)\s*:\s*([\d.]+)", float),
    "coordinate_system": (r"Coordinate System\s*:\s*(\w+)", str),
    "speed_of_sound_mode": (r"Speed of sound\s*\(m/s\)\s*:\s*(\w+)", str),
    "salinity_ppt": (r"Salinity\s*\(ppt\)\s*:\s*([\d.]+)", float),
    "diag_interval": (r"Diagnostics interval\(min\)\s*:\s*([\d:]+)", str),
    "diag_samples": (r"Diagnostics samples\s*:\s*(\d+)", int),
}


def parse_microcat_cap(path):
    """Extract the fields a MicroCAT `ds` status capture reports.

    INPUT:
      path  =  path to a MicroCAT .cap file                    [ str or Path ]

    OUTPUT:
      dict with whichever of "serial" (str), "samplenumber" (int),
      "sample_interval_s" (float), "transmit_realtime" (bool), "status"
      ("waiting_to_start", "stopped", or "logging"), and "start_time"
      (datetime, only when status is "waiting_to_start") were found;
      keys not found are simply absent                                [ dict ]
    """
    text = Path(path).read_text(encoding="ascii", errors="replace")
    result = {}

    m = re.search(r"SERIAL NO\.\s*(\d+)", text, re.IGNORECASE)
    if m:
        result["serial"] = m.group(1)

    m = re.search(r"samplenumber\s*=\s*(\d+)", text, re.IGNORECASE)
    if m:
        result["samplenumber"] = int(m.group(1))

    m = re.search(r"sample interval\s*=\s*([\d.]+)\s*seconds", text, re.IGNORECASE)
    if m:
        result["sample_interval_s"] = float(m.group(1))

    m = re.search(r"transmit real[- ]time(?: data)?\s*=\s*(yes|no)", text, re.IGNORECASE)
    if m:
        result["transmit_realtime"] = m.group(1).lower() == "yes"

    m = re.search(r"not logging,\s*(?:waiting to )?start at\s*(.+)", text, re.IGNORECASE)
    if m:
        result["status"] = "waiting_to_start"
        try:
            result["start_time"] = datetime.datetime.strptime(m.group(1).strip(), MICROCAT_DATE_FMT)
        except ValueError:
            pass
    elif re.search(r"not logging,\s*stop command", text, re.IGNORECASE):
        result["status"] = "stopped"
    elif re.search(r"^\s*logging", text, re.IGNORECASE | re.MULTILINE):
        result["status"] = "logging"

    return result


def parse_aquadopp_log(path):
    """Extract the fields an Aquadopp deployment-planning .txt/.log reports.

    INPUT:
      path  =  path to an Aquadopp .txt/.log file                [ str or Path ]

    OUTPUT:
      dict with whichever recognized fields were found (serial,
      start_time, sample_interval_s, average_interval_s,
      blanking_distance_m, compass_update_s, coordinate_system,
      speed_of_sound_mode, salinity_ppt, diag_interval, diag_samples);
      keys not found are simply absent                               [ dict ]
    """
    text = Path(path).read_text(encoding="ascii", errors="replace")
    result = {}
    for key, (pattern, caster) in _AQD_FIELD_PATTERNS.items():
        m = re.search(pattern, text, re.IGNORECASE)
        if m:
            result[key] = caster(m.group(1))

    if "start_time_raw" in result:
        raw = result.pop("start_time_raw")
        try:
            result["start_time"] = datetime.datetime.strptime(raw, AQUADOPP_DATE_FMT)
        except ValueError:
            pass

    return result


def check_microcat(path, context):
    """Check a MicroCAT .cap capture against what the setup/cal-dip
    protocol requires to have been sent, for the given context.

    Only checks what the `ds` status capture actually reports. Several
    protocol checklist items are not echoed by `ds` at all and cannot be
    checked here - see MICROCAT_NOT_CHECKABLE.

    SAMPLENUM=0 erases the instrument's logged data, not just a counter -
    required for a fresh deployment, but destructive if sent to an
    instrument that is still mid-deployment (cal_dip context).

    INPUT:
      path     =  path to a MicroCAT .cap file                  [ str or Path ]
      context  =  "deployment" or "cal_dip"                            [ str ]

    OUTPUT:
      dict with "parsed" (the raw extracted fields, see parse_microcat_cap),
      "issues" (list of str problems found), and "not_checkable" (protocol
      items this function cannot verify from the file)                [ dict ]
    """
    if context not in ("deployment", "cal_dip"):
        raise ValueError(f"context must be 'deployment' or 'cal_dip', got {context!r}")

    parsed = parse_microcat_cap(path)
    issues = []

    if "samplenumber" not in parsed:
        issues.append("samplenumber not found in capture")
    elif context == "deployment" and parsed["samplenumber"] != 0:
        issues.append(
            f"samplenumber = {parsed['samplenumber']}, expected 0 (SAMPLENUM=0 "
            f"must have been sent to erase old data before a fresh deployment)"
        )
    elif context == "cal_dip" and parsed["samplenumber"] == 0:
        issues.append(
            "samplenumber = 0 - this erases the instrument's logged data; "
            "must not be sent to an instrument still mid-deployment"
        )

    if "sample_interval_s" not in parsed:
        issues.append("sample interval not found in capture")

    if "status" not in parsed:
        issues.append("logging/start status not found in capture")
    elif context == "deployment" and parsed["status"] != "waiting_to_start":
        issues.append(
            f"status = {parsed['status']!r}, expected 'waiting_to_start' "
            f"(proof STARTLATER was sent and accepted)"
        )
    elif (
        context == "deployment"
        and parsed["status"] == "waiting_to_start"
        and "start_time" not in parsed
    ):
        issues.append("status is waiting_to_start but no start time could be parsed")

    return {"parsed": parsed, "issues": issues, "not_checkable": MICROCAT_NOT_CHECKABLE}


def check_aquadopp(path, context="deployment"):
    """Check an Aquadopp deployment-planning .txt/.log against what the
    setup/cal-dip protocol requires to have been set.

    INPUT:
      path     =  path to an Aquadopp .txt/.log file             [ str or Path ]
      context  =  "deployment" or "cal_dip"; the protocol requires
                  the same fields either way                            [ str ]

    OUTPUT:
      dict with "parsed" (see parse_aquadopp_log), "issues" (list of str
      problems found), and "not_checkable"                            [ dict ]
    """
    parsed = parse_aquadopp_log(path)
    issues = [f"{field} not found in log" for field in AQUADOPP_REQUIRED_FIELDS if field not in parsed]

    if (
        parsed.get("speed_of_sound_mode", "").upper() == "MEASURED"
        and "salinity_ppt" not in parsed
    ):
        issues.append("speed of sound is MEASURED but no salinity value found")

    return {"parsed": parsed, "issues": issues, "not_checkable": AQUADOPP_NOT_CHECKABLE}


def check_rbr(path=None, context="deployment"):
    """RBR soloT has no machine-readable capture file under either
    protocol - both require a screenshot instead.

    OUTPUT:
      dict with an empty "parsed"/"issues" and the full protocol
      checklist under "not_checkable", plus an explanatory "note"      [ dict ]
    """
    return {
        "parsed": {},
        "issues": [],
        "not_checkable": RBR_NOT_CHECKABLE,
        "note": "RBR soloT has no capture file - verify against the required screenshot instead.",
    }


INSTRUMENT_CHECKERS = {
    "microcat": check_microcat,
    "aquadopp": check_aquadopp,
    "rbr": check_rbr,
}


def check_file(path, instrument_type, context):
    """Dispatch to the right checker by instrument_type.

    INPUT:
      path             =  path to the instrument's capture/log file,
                          or None for an instrument type with no file
                          (e.g. "rbr")                      [ str, Path, or None ]
      instrument_type  =  "microcat", "aquadopp", or "rbr"              [ str ]
      context          =  "deployment" or "cal_dip"                     [ str ]

    OUTPUT:
      see the matching check_* function                                [ dict ]
    """
    if instrument_type not in INSTRUMENT_CHECKERS:
        raise ValueError(
            f"unknown instrument_type {instrument_type!r}, expected one of "
            f"{sorted(INSTRUMENT_CHECKERS)}"
        )
    return INSTRUMENT_CHECKERS[instrument_type](path, context)
