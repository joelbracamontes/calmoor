from calmoor.mooring_config import build_serial_lookup

YAML_A = """\
name: dsK3_1_2026
clamp:
- serial: 26210
  instrument: microcat
- serial: 13552
  instrument: aquadopp
"""

YAML_B = """\
name: dsG1_1_2026
clamp:
- serial: 9449
  instrument: aquadopp
"""


def test_build_serial_lookup_maps_serials_to_mooring_name(tmp_path):
    (tmp_path / "dsK3_1_2026.mooring.yaml").write_text(YAML_A)
    (tmp_path / "dsG1_1_2026.mooring.yaml").write_text(YAML_B)

    lookup = build_serial_lookup(tmp_path)

    assert lookup["26210"] == "dsK3_1_2026"
    assert lookup["13552"] == "dsK3_1_2026"
    assert lookup["9449"] == "dsG1_1_2026"


def test_build_serial_lookup_unknown_serial_absent(tmp_path):
    (tmp_path / "dsK3_1_2026.mooring.yaml").write_text(YAML_A)
    lookup = build_serial_lookup(tmp_path)
    assert "99999" not in lookup


def test_build_serial_lookup_empty_dir(tmp_path):
    assert build_serial_lookup(tmp_path) == {}


def test_build_serial_lookup_falls_back_to_filename_stem_without_name_field(tmp_path):
    (tmp_path / "dsK1_1_2026.mooring.yaml").write_text("clamp:\n- serial: 4051\n  instrument: microcat\n")
    lookup = build_serial_lookup(tmp_path)
    assert lookup["4051"] == "dsK1_1_2026"
