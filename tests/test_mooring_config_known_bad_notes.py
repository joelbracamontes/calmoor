from calmoor.mooring_config import clamp_notes, known_bad_serials

YAML_TEXT = """\
name: dsG2_1_2026
clamp:
- serial: 7514
  instrument: microcat
  label: SM-p
  known_bad: true
- serial: 7515
  instrument: microcat
  label: SM-p
- serial: 9920
  instrument: aquadopp
  label: Aquadopp
  note: known 9920 generation difference
- serial: 400115
  instrument: aquadopp
  label: Aquadopp
"""


def _write(tmp_path, text=YAML_TEXT):
    path = tmp_path / "test.mooring.yaml"
    path.write_text(text)
    return path


def test_known_bad_serials_includes_flagged_only(tmp_path):
    path = _write(tmp_path)
    assert known_bad_serials(path, group="all") == {"7514"}


def test_known_bad_serials_respects_group_filter(tmp_path):
    path = _write(tmp_path)
    assert known_bad_serials(path, group="aquadopp") == set()
    assert known_bad_serials(path, group="microcat") == {"7514"}


def test_known_bad_serials_empty_when_none_flagged(tmp_path):
    path = _write(tmp_path, "clamp:\n- serial: 1\n  instrument: microcat\n  label: SM\n")
    assert known_bad_serials(path) == set()


def test_clamp_notes_maps_serial_to_note_text(tmp_path):
    path = _write(tmp_path)
    notes = clamp_notes(path, group="all")
    assert notes == {"9920": "known 9920 generation difference"}


def test_clamp_notes_respects_group_filter(tmp_path):
    path = _write(tmp_path)
    assert clamp_notes(path, group="microcat") == {}
    assert clamp_notes(path, group="aquadopp") == {"9920": "known 9920 generation difference"}


def test_clamp_notes_empty_when_none_present(tmp_path):
    path = _write(tmp_path, "clamp:\n- serial: 1\n  instrument: microcat\n  label: SM\n")
    assert clamp_notes(path) == {}
