"""
Diamond shape name normalisation.
Qubestar uses full names (Princess, Round …); VED uses short codes (PRS, RND …).
"""

QUBESTAR_SHAPE_MAP = {
    "princess":  "PRS",
    "round":     "RND",
    "marquise":  "MRQ",
    "emerald":   "EMR",
    "oval":      "OVL",
    "heart":     "HRT",
    "radiant":   "RDT",
    "trillion":  "TRI",
    "tringle":   "TRI",   # typo variant seen in PDFs
    "cushion":   "CSH",
    "pan":       "PAN",
}

# VED already ships short codes — keep as-is
VED_KNOWN_SHAPES = {"RND", "PRS", "MRQ", "EMR", "HRT", "RDT", "OVL", "KIT",
                    "TRI", "CSH", "PAN", "EGL"}


def normalize_qubestar_shape(raw: str) -> str:
    """Map a full Qubestar shape name to its 3-letter code."""
    key = raw.strip().lower()
    return QUBESTAR_SHAPE_MAP.get(key, raw.upper()[:3])


def normalize_ved_shape(raw: str) -> str:
    """VED shapes are already short codes; just uppercase and strip."""
    return raw.strip().upper()
