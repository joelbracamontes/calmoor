"""Mooring .yaml parsing and instrument classification - separate from
caldip-statistics extraction (see extract_stats.py)."""
import yaml


def _instrument_group(e):
    """Classify a mooring YAML clamp entry: "microcat_sm" (unpumped),
    "microcat_smp" (pumped), "tr1050", "solo", "aquadopp", or None.

    ASSUMED: SBE37 naming convention is "SM" = unpumped, "SMP" = pumped (the
    extra P). Real labels seen in these moorings carry a trailing "-p" on
    BOTH variants (e.g. "SM-p" and "SMP-p"), so that suffix is treated as an
    unrelated per-cast tag, not itself a pump indicator - only the "smp"
    substring decides pumped vs not.
    """
    instrument = str(e.get("instrument", "")).strip().lower()
    label = str(e.get("label", "")).strip().lower()

    is_microcat = instrument in {"microcat", "sbe37"} or label.startswith("sm")
    if is_microcat:
        return "microcat_smp" if "smp" in label else "microcat_sm"
    if instrument == "rbr" or "tr1050" in label or "solo" in label:
        if "tr1050" in label:
            return "tr1050"
        if "solo" in label:
            return "solo"
    if instrument == "aquadopp" or "aquadopp" in label:
        return "aquadopp"
    return None


_GROUP_ALIASES = {
    "microcat": {"microcat_sm", "microcat_smp"},
    "sm": {"microcat_sm"},
    "smp": {"microcat_smp"},
    "tr1050": {"tr1050"},
    "trr": {"tr1050"},
    "solo": {"solo"},
    "tsolo": {"solo"},
    "aquadopp": {"aquadopp"},
    "aqd": {"aquadopp"},
    "all": {"microcat_sm", "microcat_smp", "tr1050", "solo", "aquadopp"},
}


def load_mooring_instruments(mooring_yaml_path, group="all"):
    """group: "all", "microcat" (both sm+smp), "sm", "smp", "tr1050"/"trr",
    or "solo"/"tsolo"."""
    with open(mooring_yaml_path) as f:
        cfg = yaml.safe_load(f)
    clamps = cfg.get("clamp", [])
    wanted = _GROUP_ALIASES.get(group, {group})
    return [e for e in clamps if _instrument_group(e) in wanted]
