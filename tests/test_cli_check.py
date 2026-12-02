import yaml

from calmoor.cli import check

MICROCAT_A = """\
ds
SBE37SM-RS232 3.0h  SERIAL NO. 7514  30 Mar 2026 19:35:05
samplenumber = 0, free = 559240
not logging, waiting to start at 30 Mar 2026 21:45:00
sample interval = 10 seconds
transmit real-time = yes
S>
"""

MICROCAT_B = """\
ds
SBE37SM-RS232 3.0h  SERIAL NO. 99999  30 Mar 2026 19:35:05
samplenumber = 0, free = 559240
not logging, waiting to start at 30 Mar 2026 21:45:00
sample interval = 10 seconds
transmit real-time = yes
S>
"""

MOORING_YAML = """\
name: dsK3_1_2026
clamp:
- serial: 7514
  instrument: microcat
"""


def test_run_groups_by_directory_by_default(tmp_path, monkeypatch):
    monkeypatch.setattr(check, "YAMLS_DIR", tmp_path / "yamls")  # unused in this mode

    (tmp_path / "dsG1_1_2026").mkdir()
    (tmp_path / "dsG1_1_2026" / "7514.cap").write_text(MICROCAT_A)
    (tmp_path / "dsK2_1_2026").mkdir()
    (tmp_path / "dsK2_1_2026" / "99999.cap").write_text(MICROCAT_B)

    out_dir = tmp_path / "out"
    args = check.build_parser().parse_args([
        "microcat",
        str(tmp_path / "dsG1_1_2026" / "*.cap"), str(tmp_path / "dsK2_1_2026" / "*.cap"),
        "--context", "deployment", "--out-dir", str(out_dir),
    ])
    exit_code = check.run(args)

    assert exit_code == 0
    g1 = list(out_dir.glob("microcat_deployment_dsG1_1_2026_*.txt"))
    k2 = list(out_dir.glob("microcat_deployment_dsK2_1_2026_*.txt"))
    assert len(g1) == 1
    assert len(k2) == 1
    assert "7514" in g1[0].read_text()
    assert "99999" in k2[0].read_text()


def test_run_groups_by_yaml_lookup_when_requested(tmp_path, monkeypatch):
    yamls_dir = tmp_path / "yamls"
    yamls_dir.mkdir()
    (yamls_dir / "dsK3_1_2026.mooring.yaml").write_text(MOORING_YAML)
    monkeypatch.setattr(check, "YAMLS_DIR", yamls_dir)

    (tmp_path / "7514.cap").write_text(MICROCAT_A)
    (tmp_path / "99999.cap").write_text(MICROCAT_B)

    out_dir = tmp_path / "out"
    args = check.build_parser().parse_args([
        "microcat", str(tmp_path / "*.cap"), "--context", "deployment",
        "--group-by", "yaml", "--out-dir", str(out_dir),
    ])
    exit_code = check.run(args)

    assert exit_code == 0
    assigned = list(out_dir.glob("microcat_deployment_dsK3_1_2026_*.txt"))
    unassigned = list(out_dir.glob("microcat_deployment_unassigned_*.txt"))
    assert len(assigned) == 1
    assert len(unassigned) == 1
    assert "7514" in assigned[0].read_text()
    assert "99999" not in assigned[0].read_text()
    assert "99999" in unassigned[0].read_text()


def test_run_build_yaml_writes_scaffold_per_directory_group(tmp_path, monkeypatch):
    mooring_dir = tmp_path / "dsG1_1_2026"
    mooring_dir.mkdir()
    (mooring_dir / "7514.cap").write_text(MICROCAT_A)

    out_dir = tmp_path / "out"
    work_dir = tmp_path / "calmoor-work"
    monkeypatch.setattr(check, "OUTPUTS_DIR", work_dir)

    args = check.build_parser().parse_args([
        "microcat", str(mooring_dir / "*.cap"), "--context", "deployment",
        "--build-yaml", "--out-dir", str(out_dir),
    ])
    exit_code = check.run(args)
    assert exit_code == 0

    scaffold_path = work_dir / "yaml_drafts" / "dsG1_1_2026.mooring.draft.yaml"
    assert scaffold_path.exists()
    scaffold = yaml.safe_load(scaffold_path.read_text())
    assert scaffold["name"] == "dsG1_1_2026"
    assert scaffold["clamp"] == [{"serial": "7514", "instrument": "microcat"}]


def test_run_build_yaml_rejected_with_group_by_yaml(tmp_path):
    out_dir = tmp_path / "out"
    args = check.build_parser().parse_args([
        "microcat", str(tmp_path / "*.cap"), "--context", "deployment",
        "--group-by", "yaml", "--build-yaml", "--out-dir", str(out_dir),
    ])
    exit_code = check.run(args)
    assert exit_code == 1


def test_run_reports_exit_code_1_when_issues_found(tmp_path):
    # samplenumber=0 but status is waiting_to_start with no issues for deployment -
    # use cal_dip context instead, where a fresh (samplenumber=0) file is flagged.
    (tmp_path / "7514.cap").write_text(MICROCAT_A)
    out_dir = tmp_path / "out"
    args = check.build_parser().parse_args([
        "microcat", str(tmp_path / "*.cap"), "--context", "cal_dip", "--out-dir", str(out_dir),
    ])
    exit_code = check.run(args)
    assert exit_code == 1


def test_run_no_files_matched_returns_error(tmp_path):
    out_dir = tmp_path / "out"
    args = check.build_parser().parse_args([
        "microcat", str(tmp_path / "*.cap"), "--context", "deployment", "--out-dir", str(out_dir),
    ])
    exit_code = check.run(args)
    assert exit_code == 1


def test_run_rbr_writes_single_note_report(tmp_path):
    out_dir = tmp_path / "out"
    args = check.build_parser().parse_args(["rbr", "--context", "deployment", "--out-dir", str(out_dir)])
    exit_code = check.run(args)
    assert exit_code == 0
    reports = list(out_dir.glob("rbr_deployment_*.txt"))
    assert len(reports) == 1
    assert "Screenshot" in reports[0].read_text()
