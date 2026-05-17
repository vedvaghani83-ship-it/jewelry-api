"""
Detect which vendor template a PDF belongs to by scanning its raw text.
Add new templates here without touching existing parsers.
"""

TEMPLATE_SIGNATURES = {
    "qubestar": ["PACKING LIST", "QUBESTAR", "QUBESTAR.COM"],
    "ved":      ["ESTIMATE", "BALI-18KT", "18LGD", "14LGD"],
}


def detect_template(full_text: str) -> str:
    """
    Return a template key ("qubestar", "ved", or "unknown")
    based on keywords found in the PDF text.
    """
    text_upper = full_text.upper()

    # Qubestar must come first (more specific)
    if "PACKING LIST" in text_upper:
        return "qubestar"

    if "ESTIMATE" in text_upper:
        return "ved"

    # Fallback heuristics
    for template, sigs in TEMPLATE_SIGNATURES.items():
        if all(s in text_upper for s in sigs[:1]):
            return template

    return "unknown"
