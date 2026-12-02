"""Mooring .yaml parsing and instrument classification - separate from
caldip-statistics extraction (see extract_stats.py)."""
import re
from pathlib import Path

import yaml


def _clean_serial(s):
    return re.sub(r"[^0-9]", "", str(s))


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


def known_bad_serials(mooring_yaml_path, group="all"):
    """Serials in this mooring's clamp list marked known_bad: true.

    INPUT:
      mooring_yaml_path  =  path to the mooring's .mooring.yaml      [ str or Path ]
      group              =  which instrument group to consider, same
                            choices as load_mooring_instruments()          [ str ]

    OUTPUT:
      set of serials (digits only, leading zeros stripped)                [ set of str ]
    """
    instruments = load_mooring_instruments(mooring_yaml_path, group=group)
    return {_clean_serial(e["serial"]) for e in instruments if e.get("known_bad")}


def clamp_notes(mooring_yaml_path, group="all"):
    """Per-serial free-text notes from this mooring's clamp list (e.g. a
    known instrument-generation quirk), for serials that have a "note" field.

    INPUT:
      mooring_yaml_path  =  path to the mooring's .mooring.yaml      [ str or Path ]
      group              =  which instrument group to consider, same
                            choices as load_mooring_instruments()          [ str ]

    OUTPUT:
      {serial (digits only, leading zeros stripped): note}                [ dict ]
    """
    instruments = load_mooring_instruments(mooring_yaml_path, group=group)
    return {_clean_serial(e["serial"]): e["note"] for e in instruments if e.get("note")}


def build_serial_lookup(yamls_dir):
    """Map every clamp serial, across every *.mooring.yaml in yamls_dir, to
    the mooring it belongs to.

    INPUT:
      yamls_dir  =  directory containing *.mooring.yaml files      [ str or Path ]

    OUTPUT:
      {serial (str): mooring name (str, the yaml's own "name" field,
      or its filename stem if "name" is absent)}; a serial appearing in
      more than one yaml keeps whichever mooring was read last          [ dict ]
    """
    lookup = {}
    for yaml_path in sorted(Path(yamls_dir).glob("*.mooring.yaml")):
        with open(yaml_path) as f:
            cfg = yaml.safe_load(f) or {}
        mooring_name = cfg.get("name", yaml_path.name.removesuffix(".mooring.yaml"))
        for clamp in cfg.get("clamp", []):
            serial = clamp.get("serial")
            if serial is not None:
                lookup[str(serial)] = mooring_name
    return lookup


def write_scaffold_yaml(path, mooring_name, new_clamps):
    """Create or update a minimal scaffold mooring yaml (serial + instrument
    only, no sample_interval/hab/recovery fields), merging with whatever
    clamp entries already exist in it by serial.

    INPUT:
      path          =  where to read/write the scaffold yaml       [ str or Path ]
      mooring_name  =  value to store in the yaml's "name" field          [ str ]
      new_clamps    =  clamp entries to add or overwrite by serial,
                       e.g. [{"serial": "7514", "instrument": "microcat"}]  [ list[dict] ]

    OUTPUT:
      the full merged clamp list that was written                       [ list[dict] ]
    """
    path = Path(path)
    if path.exists():
        with open(path) as f:
            existing = yaml.safe_load(f) or {}
        clamps = {str(c["serial"]): c for c in existing.get("clamp", [])}
    else:
        clamps = {}

    for clamp in new_clamps:
        clamps[str(clamp["serial"])] = clamp

    merged = list(clamps.values())
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        yaml.safe_dump({"name": mooring_name, "clamp": merged}, f, sort_keys=False)
    return merged
