"""
Validation layer for extracted jewelry records.
Returns a list of validation issues; empty list = valid.
"""
import re
from typing import List, Tuple
from app.parsers.base_parser import JewelryRecord

RE_SKU_VALID = re.compile(r'^(?:PQ-|QSI-)?Q[-][A-Z0-9]+-\d{3,}$')
VALID_PURITIES = {9, 14, 18}


def validate_record(rec: JewelryRecord) -> List[str]:
    issues = []

    if not RE_SKU_VALID.match(rec.sku):
        issues.append(f"Invalid SKU format: '{rec.sku}'")

    if rec.metal_purity not in VALID_PURITIES:
        issues.append(f"Invalid purity: {rec.metal_purity} (must be 9/14/18)")

    if rec.gold_weight <= 0:
        issues.append(f"Non-positive gold weight: {rec.gold_weight}")

    for d in rec.diamonds:
        if d.weight <= 0:
            issues.append(f"Non-positive diamond weight: {d.weight} for shape {d.shape}")

    return issues


def validate_records(records: List[JewelryRecord]) -> Tuple[List[JewelryRecord], List[dict]]:
    """
    Validate all records.
    Returns (valid_records, error_log).
    """
    valid, errors = [], []
    for rec in records:
        issues = validate_record(rec)
        if issues:
            errors.append({"sku": rec.sku, "page": rec.source_page, "issues": issues})
        else:
            valid.append(rec)
    return valid, errors
