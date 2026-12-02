import pytest

from calmoor.program_check import (
    check_aquadopp,
    check_file,
    check_microcat,
    check_rbr,
    parse_aquadopp_log,
    parse_microcat_cap,
)

MICROCAT_WAITING = """\
ds
SBE37SM-RS232 3.0h  SERIAL NO. 7514  30 Mar 2026 19:35:05
vMain =  6.94, vLith =  3.25
samplenumber = 0, free = 559240
not logging, waiting to start at 30 Mar 2026 21:45:00
sample interval = 10 seconds
data format = converted engineering alternate
output salinity
transmit real-time = yes
sync mode = no
pump installed = no
S>
"""

MICROCAT_STOPPED = """\
ds
SBE37SMP-ODO-RS232 v6.3.2  SERIAL NO. 26261  30 Mar 2026 06:25:13
vMain = 13.09, vLith =  3.00
samplenumber = 973, free = 398484
not logging, stop command
sample interval = 10 seconds
data format = converted engineering
transmit real time data = yes
sync mode = no
S>
"""

MICROCAT_START_AT_WORDING = """\
ds
SBE37SMP-ODO-RS232 v6.3.2  SERIAL NO. 26261  30 Mar 2026 01:34:37
samplenumber = 0, free = 399457
not logging, start at 30 Mar 2026 03:00:00
sample interval = 10 seconds
transmit real time data = yes
S>
"""

AQUADOPP_LOG = """\
============================================================
Deployment   : dsK3
Current time : 02.05.2026 17:34:18
Start at     : 05.05.2026 05:00:00
Comment:

------------------------------------------------------------
Measurement interval  (s) : 120
Average interval      (s) : 3
Blanking distance     (m) : 0.50
Measurement load      (%) : 74
Power level               : HIGH
Diagnostics interval(min) : 720:00
Diagnostics samples       : 20
Compass upd. rate     (s) : 5
Coordinate System         : BEAM
Speed of sound      (m/s) : MEASURED
Salinity            (ppt) : 35
------------------------------------------------------------
Instrument ID             : AQD13587
Head ID                   : A6L 8314
Firmware version          : 3.42
============================================================
"""


def _write(tmp_path, name, content):
    path = tmp_path / name
    path.write_text(content)
    return path


# ---------------------------------------------------------------------------
# parse_microcat_cap
# ---------------------------------------------------------------------------


def test_parse_microcat_cap_waiting_to_start(tmp_path):
    path = _write(tmp_path, "7514.cap", MICROCAT_WAITING)
    parsed = parse_microcat_cap(path)
    assert parsed["samplenumber"] == 0
    assert parsed["sample_interval_s"] == pytest.approx(10.0)
    assert parsed["transmit_realtime"] is True
    assert parsed["status"] == "waiting_to_start"
    assert parsed["start_time"].isoformat() == "2026-03-30T21:45:00"


def test_parse_microcat_cap_stop_command(tmp_path):
    path = _write(tmp_path, "26261.cap", MICROCAT_STOPPED)
    parsed = parse_microcat_cap(path)
    assert parsed["samplenumber"] == 973
    assert parsed["status"] == "stopped"
    assert "start_time" not in parsed


def test_parse_microcat_cap_start_at_wording_without_waiting_to(tmp_path):
    path = _write(tmp_path, "26261b.cap", MICROCAT_START_AT_WORDING)
    parsed = parse_microcat_cap(path)
    assert parsed["status"] == "waiting_to_start"
    assert parsed["start_time"].isoformat() == "2026-03-30T03:00:00"


# ---------------------------------------------------------------------------
# parse_aquadopp_log
# ---------------------------------------------------------------------------


def test_parse_aquadopp_log_all_fields(tmp_path):
    path = _write(tmp_path, "aqd_13587.txt", AQUADOPP_LOG)
    parsed = parse_aquadopp_log(path)
    assert parsed["serial"] == "13587"
    assert parsed["start_time"].isoformat() == "2026-05-05T05:00:00"
    assert parsed["sample_interval_s"] == pytest.approx(120.0)
    assert parsed["average_interval_s"] == pytest.approx(3.0)
    assert parsed["blanking_distance_m"] == pytest.approx(0.50)
    assert parsed["compass_update_s"] == pytest.approx(5.0)
    assert parsed["coordinate_system"] == "BEAM"
    assert parsed["speed_of_sound_mode"] == "MEASURED"
    assert parsed["salinity_ppt"] == pytest.approx(35.0)
    assert parsed["diag_samples"] == 20


# ---------------------------------------------------------------------------
# check_microcat
# ---------------------------------------------------------------------------


def test_check_microcat_deployment_clean(tmp_path):
    path = _write(tmp_path, "7514.cap", MICROCAT_WAITING)
    result = check_microcat(path, "deployment")
    assert result["issues"] == []


def test_check_microcat_deployment_flags_nonzero_samplenumber(tmp_path):
    path = _write(tmp_path, "26261.cap", MICROCAT_STOPPED)
    result = check_microcat(path, "deployment")
    assert any("samplenumber" in issue for issue in result["issues"])


def test_check_microcat_deployment_flags_wrong_status(tmp_path):
    path = _write(tmp_path, "26261.cap", MICROCAT_STOPPED)
    result = check_microcat(path, "deployment")
    assert any("waiting_to_start" in issue for issue in result["issues"])


def test_check_microcat_cal_dip_clean_when_not_reset(tmp_path):
    path = _write(tmp_path, "26261.cap", MICROCAT_STOPPED)
    result = check_microcat(path, "cal_dip")
    assert result["issues"] == []


def test_check_microcat_cal_dip_flags_erased_samplenumber(tmp_path):
    path = _write(tmp_path, "7514.cap", MICROCAT_WAITING)
    result = check_microcat(path, "cal_dip")
    assert any("erases" in issue for issue in result["issues"])


def test_check_microcat_invalid_context_raises(tmp_path):
    path = _write(tmp_path, "7514.cap", MICROCAT_WAITING)
    with pytest.raises(ValueError):
        check_microcat(path, "bogus")


def test_check_microcat_reports_not_checkable_items(tmp_path):
    path = _write(tmp_path, "7514.cap", MICROCAT_WAITING)
    result = check_microcat(path, "deployment")
    assert "Transfer to server?" in result["not_checkable"]


# ---------------------------------------------------------------------------
# check_aquadopp
# ---------------------------------------------------------------------------


def test_check_aquadopp_clean(tmp_path):
    path = _write(tmp_path, "aqd_13587.txt", AQUADOPP_LOG)
    result = check_aquadopp(path)
    assert result["issues"] == []


def test_check_aquadopp_flags_missing_salinity_when_measured(tmp_path):
    text = AQUADOPP_LOG.replace("Salinity            (ppt) : 35\n", "")
    path = _write(tmp_path, "aqd_13587.txt", text)
    result = check_aquadopp(path)
    assert any("salinity" in issue for issue in result["issues"])


def test_check_aquadopp_flags_missing_field(tmp_path):
    text = AQUADOPP_LOG.replace("Blanking distance     (m) : 0.50\n", "")
    path = _write(tmp_path, "aqd_13587.txt", text)
    result = check_aquadopp(path)
    assert any("blanking_distance_m" in issue for issue in result["issues"])


# ---------------------------------------------------------------------------
# check_rbr / check_file dispatch
# ---------------------------------------------------------------------------


def test_check_rbr_reports_not_checkable_with_note():
    result = check_rbr()
    assert result["issues"] == []
    assert "Screenshot?" in result["not_checkable"]
    assert "note" in result


def test_check_file_dispatches_by_instrument_type(tmp_path):
    path = _write(tmp_path, "7514.cap", MICROCAT_WAITING)
    result = check_file(path, "microcat", "deployment")
    assert result["issues"] == []


def test_check_file_unknown_instrument_type_raises(tmp_path):
    path = _write(tmp_path, "7514.cap", MICROCAT_WAITING)
    with pytest.raises(ValueError):
        check_file(path, "bogus", "deployment")
