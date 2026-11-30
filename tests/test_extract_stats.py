import pytest

from calmoor.extract_stats import _clean_serial, extract_mooring_stats, extract_stats
from calmoor.mooring_config import _instrument_group, load_mooring_instruments

_MOORING_YAML = """
clamp:
- serial: "13874*"
  label: "TR1050"
  instrument: rbr
- serial: "7514"
  label: "SM-p"
- serial: "9999"
  label: "SMP-p"
- serial: "8888"
  label: "Aquadopp"
  instrument: nortek
"""


@pytest.fixture
def mooring_yaml(tmp_path):
    path = tmp_path / "test.mooring.yaml"
    path.write_text(_MOORING_YAML)
    return path


# ---------------------------------------------------------------------------
# _clean_serial
# ---------------------------------------------------------------------------


def test_clean_serial_strips_non_digits():
    assert _clean_serial("013874") == "013874"
    assert _clean_serial("13560*") == "13560"
    assert _clean_serial(7514) == "7514"


# ---------------------------------------------------------------------------
# _instrument_group
# ---------------------------------------------------------------------------


def test_instrument_group_microcat_unpumped_from_label():
    assert _instrument_group({"label": "SM-p"}) == "microcat_sm"


def test_instrument_group_microcat_pumped_from_label():
    assert _instrument_group({"label": "SMP-p"}) == "microcat_smp"


def test_instrument_group_tr1050_from_label():
    assert _instrument_group({"instrument": "rbr", "label": "TR1050"}) == "tr1050"


def test_instrument_group_aquadopp_from_label_not_instrument():
    # Real moorings carry instrument="nortek" with label="Aquadopp" - label wins.
    assert _instrument_group({"instrument": "nortek", "label": "Aquadopp"}) == "aquadopp"


def test_instrument_group_unknown_returns_none():
    assert _instrument_group({"instrument": "mystery", "label": "???"}) is None


# ---------------------------------------------------------------------------
# load_mooring_instruments
# ---------------------------------------------------------------------------


def test_load_mooring_instruments_all_returns_every_classified_entry(mooring_yaml):
    result = load_mooring_instruments(mooring_yaml, group="all")
    assert {e["serial"] for e in result} == {"13874*", "7514", "9999", "8888"}


def test_load_mooring_instruments_microcat_includes_both_sm_and_smp(mooring_yaml):
    result = load_mooring_instruments(mooring_yaml, group="microcat")
    assert {e["serial"] for e in result} == {"7514", "9999"}


def test_load_mooring_instruments_trr_alias_matches_tr1050(mooring_yaml):
    result = load_mooring_instruments(mooring_yaml, group="trr")
    assert {e["serial"] for e in result} == {"13874*"}


# ---------------------------------------------------------------------------
# extract_stats
# ---------------------------------------------------------------------------


def test_extract_stats_requires_pre_or_post():
    with pytest.raises(ValueError):
        extract_stats("7514", pre=None, post=None)


def test_extract_stats_matches_serial_ignoring_trailing_quality_marker(caldip_tree):
    # CSV has plain "13874"; query with the real mooring-YAML convention for a
    # flagged serial, "13874*" (seen in real moorings, e.g. "SM-p*").
    result = extract_stats("13874*", pre="2026_1", sensor="s01")
    assert len(result) == 1
    assert result.iloc[0]["temp_diff"] == pytest.approx(0.010)


def test_extract_stats_unmatched_serial_returns_empty(caldip_tree):
    result = extract_stats("00000", pre="2026_1", sensor="s01")
    assert result.empty


def test_extract_stats_pre_and_post_stack_with_correct_dip_labels(caldip_tree):
    result = extract_stats("7514", pre="2026_1", post="2026_2", sensor="s01")
    assert sorted(result["dip"]) == ["post", "pre"]
    pre_row = result[result["dip"] == "pre"].iloc[0]
    post_row = result[result["dip"] == "post"].iloc[0]
    assert pre_row["temp_diff"] == pytest.approx(0.020)
    assert post_row["temp_diff"] == pytest.approx(0.040)


def test_extract_stats_sensor_both_stacks_s01_and_s02(caldip_tree):
    result = extract_stats("7514", pre="2026_1", sensor="both")
    assert sorted(result["sensor"]) == ["s01", "s02"]


def test_extract_stats_only_keeps_id_columns_plus_requested(caldip_tree):
    result = extract_stats("7514", pre="2026_1", sensor="s01", only=["temp_diff"])
    assert set(result.columns) == {"dip", "sensor", "year", "serial", "bl_press", "source_file", "temp_diff"}


# ---------------------------------------------------------------------------
# extract_mooring_stats
# ---------------------------------------------------------------------------


def test_extract_mooring_stats_tags_group_and_label(caldip_tree, mooring_yaml):
    result = extract_mooring_stats(mooring_yaml, group="all", pre="2026_1", sensor="s01")
    # 9999 and 8888 have no matching stats rows in the fixture tree, so only
    # 013874 (tr1050) and 7514 (microcat_sm) should appear.
    assert set(result["group"]) == {"tr1050", "microcat_sm"}
    assert set(result["label"]) == {"TR1050", "SM-p"}


def test_extract_mooring_stats_group_filter_excludes_other_groups(caldip_tree, mooring_yaml):
    result = extract_mooring_stats(mooring_yaml, group="tr1050", pre="2026_1", sensor="s01")
    assert set(result["group"]) == {"tr1050"}
