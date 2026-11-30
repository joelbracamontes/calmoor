"""Accuracy constants and per-instrument-group config for cond.py/temp.py/press.py.

Every entry in ACC_TABLE carries a status (VERIFIED/ASSUMED/EMPIRICAL) and a
source, so a number is never just a bare constant with no way to check it.
"""

ACC_TABLE = {
    "microcat_cond_inst": {
        "value": 0.003, "status": "VERIFIED", "units": "mS/cm",
        "source": "Sea-Bird SBE37 MicroCAT Initial Accuracy = 0.0003 S/m = 0.003 mS/cm",
    },
    # EMPIRICAL values are specific to one year's reference CTD and bottle comparison -
    # re-derive them before trusting results from a different year/cruise.
    "ctd_cond_pre": {
        "value": 0.00176, "status": "EMPIRICAL", "units": "mS/cm",
        "source": "residual std, pre-dip (MSM142 2026) bottle-vs-CTD comparison",
    },
    "ctd_cond_post": {
        "value": 0.00135, "status": "EMPIRICAL", "units": "mS/cm",
        "source": "residual std, post-dip (Odon de Buen 2026) bottle-vs-CTD comparison",
    },
    "ctd_temp": {
        "value": 0.001, "status": "VERIFIED", "units": "degC",
        "source": "Sea-Bird SBE3plus datasheet",
    },
    "microcat_temp_inst": {
        "value": 0.002, "status": "VERIFIED", "units": "degC",
        "source": "Sea-Bird SBE37 MicroCAT datasheet",
    },
    "solo_temp_inst": {
        "value": 0.002, "status": "VERIFIED", "units": "degC",
        "source": "RBR Ltd Instrument Guide RIG-008815revK, section 3.2",
    },
    "trr_temp_inst": {
        "value": 0.002, "status": "ASSUMED", "units": "degC",
        "source": "analogy to RBR Solo - same manufacturer/thermistor tech, no official "
                  "TR1050 datasheet found (TR1050 looks discontinued/legacy)",
    },
}

# Manually curated, not computed - same basis as PRESS_GROUPS' known_bad_serials below.
COND_KNOWN_BAD_SERIALS = {"7514"}

# All three temperature groups use a pooled constant offset + accuracy threshold + verdict
# (fits.pooled_offset_with_threshold), not the gain+offset regression used for conductivity.
TEMP_GROUPS = {
    "microcat": {"extract_group": "microcat", "acc_key": "microcat_temp_inst", "title": "MicroCAT"},
    "solo": {"extract_group": "solo", "acc_key": "solo_temp_inst", "title": "RBR Solo"},
    "trr": {"extract_group": "trr", "acc_key": "trr_temp_inst", "title": "RBR TR1050"},
}

# Both pressure groups use a plain pooled constant offset, with no gain/slope term and no
# significance verdict (fits.pooled_offset_plain). ref_line_dbar is a user-chosen reference
# line drawn on the figures for visual scale - NOT a manufacturer accuracy spec, and not used
# in any computation.
PRESS_GROUPS = {
    "microcat": {
        "extract_group": "microcat", "sensor_default": "both",
        # Manually curated, not computed - these serials were identified by inspection, not
        # by an anomaly-detection rule.
        "known_bad_serials": {"7514"}, "title": "MicroCAT",
        "ref_line_dbar": 5.0,
        "known_annotations": {},
    },
    "aquadopp": {
        "extract_group": "aquadopp", "sensor_default": "s01",
        "known_bad_serials": set(), "title": "Aquadopp",
        "ref_line_dbar": 5.0,
        # Manually curated per-serial plot annotations, same basis as known_bad_serials.
        # Serial 9920 is an older instrument generation lacking the fleet's zero-correction,
        # flagged here rather than excluded or treated as a different model.
        "known_annotations": {"9920": "known 9920 generation difference"},
    },
}
