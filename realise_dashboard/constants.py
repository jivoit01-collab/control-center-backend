from __future__ import annotations

ALLOWED_SUB_GROUPS = {
    "BLENDED",
    "COTTON SEED",
    "MUSTARD",
    "RICE BRAN",
    "SLICED OLIVE",
    "SOYABEAN",
    "SUNFLOWER",
    "CANOLA",
    "COCONUT",
    "EXTRA VIRGIN OLIVE",
    "GHEE",
    "GROUNDNUT",
    "OLIVE",
    "SESAME",
    "YELLOW MUSTARD",
}

DEFAULT_TARGETS = {
    "COMMODITY|BLENDED": {"tgt_ltrs": 30000, "tgt_rate": 130},
    "COMMODITY|COTTON SEED": {"tgt_ltrs": 20000, "tgt_rate": 131},
    "COMMODITY|MUSTARD": {"tgt_ltrs": 625000, "tgt_rate": 145},
    "COMMODITY|RICE BRAN": {"tgt_ltrs": 25000, "tgt_rate": 130},
    "PREMIUM|SLICED OLIVE": {"tgt_ltrs": 0, "tgt_rate": 0},
    "COMMODITY|SOYABEAN": {"tgt_ltrs": 400000, "tgt_rate": 123},
    "COMMODITY|SUNFLOWER": {"tgt_ltrs": 135000, "tgt_rate": 145},
    "PREMIUM|BLENDED": {"tgt_ltrs": 10000, "tgt_rate": 190},
    "PREMIUM|CANOLA": {"tgt_ltrs": 350000, "tgt_rate": 205},
    "PREMIUM|COCONUT": {"tgt_ltrs": 5000, "tgt_rate": 449},
    "PREMIUM|EXTRA VIRGIN OLIVE": {"tgt_ltrs": 10000, "tgt_rate": 500},
    "PREMIUM|GHEE": {"tgt_ltrs": 15000, "tgt_rate": 536},
    "PREMIUM|GROUNDNUT": {"tgt_ltrs": 50000, "tgt_rate": 175},
    "PREMIUM|OLIVE": {"tgt_ltrs": 310000, "tgt_rate": 253},
    "PREMIUM|SESAME": {"tgt_ltrs": 5000, "tgt_rate": 0},
    "PREMIUM|YELLOW MUSTARD": {"tgt_ltrs": 10000, "tgt_rate": 180},
}

DRILL_COLUMNS = ["State", "U_Main_Group", "U_Chain", "ItemName", "CardName"]
MONTHS_ORDER = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]

RECLASSIFY_RULES = [
    ("YELLOW MUSTARD", "PREMIUM", "YELLOW MUSTARD"),
    ("EXTRA VIRGIN COCONUT", "PREMIUM", "COCONUT"),
    ("EXTRA VIRGIN", "PREMIUM", "EXTRA VIRGIN OLIVE"),
    ("SLICED OLIVE", "PREMIUM", "SLICED OLIVE"),
]
