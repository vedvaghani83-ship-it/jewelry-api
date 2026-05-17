"""
VED Estimate Parser
===================
Handles the "ESTIMATE" PDF format produced by VED / similar vendors.

Layout per item block:
  Sr. | Description block (multi-line incl. Q-SKU) | Pcs | Purity | Gross Wt. | Net Wt.
  DIAMOND rows: <SHAPE>-<clarity>-<clarity> <size_range>  <weight>  <rate>  <dia_amount>
  CERTI / HALLMARK lines (to be ignored)
"""
import re
from typing import List, Optional, Tuple

from app.parsers.base_parser import BaseParser, DiamondRow, JewelryRecord
from app.utils.shape_mapper import normalize_ved_shape

# ── regexes ────────────────────────────────────────────────────────────────
RE_SKU       = re.compile(r'\b((?:PQ-|QSI-)?Q[-][A-Z0-9]+-\d{3,})\b')
RE_PURITY    = re.compile(r'\b(9|14|18)LGD\b', re.IGNORECASE)
RE_NET_WT    = re.compile(r'(\d+\.\d+)\s+(\d+)\s+(\d+,?\d*)')  # net wt, rate, metal_amt

# VED diamond row starts with a shape code like RND, PRS, EMR, MRQ, HRT …
# followed by clarity/grade info then a weight (and optionally rate, amount)
RE_DIA_SHAPE = re.compile(
    r'^([A-Z]{2,4})-[A-Z]{2,3}-[A-Z]{2,3}',   # e.g. RND-VVS-VS
    re.IGNORECASE
)

RE_DIA_LINE  = re.compile(
    r'^([A-Z]{2,4})'               # shape code
    r'[-\s]'
    r'[\w\s\.\-+/]*?'             # clarity / size descriptor (greedy but lazy)
    r'\s+(\d+\.\d{2,3})'          # weight (e.g. 1.060)
    r'(?:\s+[\d,]+)?'             # optional rate
    r'(?:\s+[\d,]+\.\d{2})?',     # optional amount
    re.IGNORECASE
)

# Simpler: shape code at start of line + last float on the line
RE_SHAPE_START = re.compile(r'^([A-Z]{2,4})[-\s]', re.IGNORECASE)
RE_FLOAT       = re.compile(r'\d+\.\d+')

IGNORE_KEYWORDS = {"CERTI", "HALLMARK", "RODIUM", "DIAMOND", "TOTAL"}


class VedParser(BaseParser):

    @property
    def vendor_name(self) -> str:
        return "VED Estimate"

    def can_parse(self, text: str) -> bool:
        return "ESTIMATE" in text.upper()

    # ── public entry point ──────────────────────────────────────────────────
    def extract(self, pages: List[dict]) -> List[JewelryRecord]:
        records: List[JewelryRecord] = []
        for page in pages:
            records.extend(self._parse_page(page))
        return records

    # ── page-level ──────────────────────────────────────────────────────────
    def _parse_page(self, page: dict) -> List[JewelryRecord]:
        lines = page["text"].splitlines()
        blocks = self._split_into_item_blocks(lines)
        results = []
        for block in blocks:
            rec = self._parse_item_block(block, page["page_num"])
            if rec:
                results.append(rec)
        return results

    # ── block splitter ──────────────────────────────────────────────────────
    def _split_into_item_blocks(self, lines: List[str]) -> List[List[str]]:
        """
        New item block starts with a line like:
          "1  BALI-18KT-LGD  2  18LGD  3.154  2.942  11468  33,740 …"
        i.e. leading integer followed by an uppercase product code.
        """
        blocks: List[List[str]] = []
        current: List[str] = []

        for line in lines:
            stripped = line.strip()
            # Detect header: leading integer + whitespace + capital letters (product code)
            if re.match(r'^\d+\s+[A-Z][-A-Z0-9]+', stripped) and \
               re.search(r'\b(9|14|18)LGD\b', stripped, re.IGNORECASE):
                if current:
                    blocks.append(current)
                current = [stripped]
            elif current:
                current.append(stripped)

        if current:
            blocks.append(current)
        return blocks

    # ── item block parser ───────────────────────────────────────────────────
    def _parse_item_block(self, block: List[str], page_num: int) -> Optional[JewelryRecord]:
        full_text = "\n".join(block)
        sku      = self._extract_sku(block)
        purity   = self._extract_purity(block)
        ntwt     = self._extract_net_wt(block)
        diamonds = self._extract_diamonds(block)

        if not sku or purity is None or ntwt is None:
            return None

        return JewelryRecord(
            sku=sku,
            metal_purity=purity,
            gold_weight=ntwt,
            diamonds=diamonds,
            source_page=page_num,
            raw_text=full_text,
        )

    # ── field extractors ────────────────────────────────────────────────────

    def _extract_sku(self, block: List[str]) -> Optional[str]:
        """
        Take the LAST Q-… match across all lines (spec: last line in description).
        """
        candidates = []
        for line in block:
            for m in RE_SKU.finditer(line):
                candidates.append(m.group(1))
        return candidates[-1] if candidates else None

    def _extract_purity(self, block: List[str]) -> Optional[int]:
        for line in block:
            m = RE_PURITY.search(line)
            if m:
                return int(m.group(1))
        return None

    def _extract_net_wt(self, block: List[str]) -> Optional[float]:
        """
        Net Wt is the 2nd float on the header line (Gross Wt, Net Wt, Rate …).
        The header line is the first line that contains the purity marker.
        """
        for line in block:
            if RE_PURITY.search(line):
                floats = RE_FLOAT.findall(line)
                # Pattern: ... Gross Wt  Net Wt  Rate ...
                # Rate values are large integers (e.g. 11468), not floats here.
                # We want floats < 100 (weights) — first two such floats.
                wt_floats = [float(f) for f in floats if float(f) < 100]
                if len(wt_floats) >= 2:
                    return wt_floats[1]   # Net Wt (second weight)
                elif len(wt_floats) == 1:
                    return wt_floats[0]
        return None

    def _extract_diamonds(self, block: List[str]) -> List[DiamondRow]:
        """
        Diamond rows in VED format look like:
          RND-VVS-VS +11-11.5 1.060 22,500 23,850.00
          PRS-VVS-VS 0.11-0.17 0.580 27,000 15,660.00
          EMR-VVS-VS 0.51-0.70 1.730 27,000 46,710.00
          MRQ-VVS-VS 0.01-0.10 0.330 27,000 8,910.00
          RDT-VS-SI 1.00-1.49 1.060 25,500 27,030.00

        The weight is the FIRST plain decimal (no preceding +/sign) that:
          - is between 0.010 and 30.0
          - is NOT preceded immediately by a + or embedded in a size range
        The size range always comes before the weight.
        Rate values are large integers (> 1000) or have commas.
        """
        diamonds: List[DiamondRow] = []
        in_diamond_section = False

        for line in block:
            stripped = line.strip()

            if stripped.upper().startswith("DIAMOND"):
                in_diamond_section = True
                continue

            if any(stripped.upper().startswith(kw) for kw in IGNORE_KEYWORDS if kw != "DIAMOND"):
                continue

            if not in_diamond_section:
                continue

            shape_m = RE_SHAPE_START.match(stripped)
            if not shape_m:
                continue

            raw_shape = shape_m.group(1).upper()

            # Remove size-range portion: things like "+11-11.5", "0.11-0.17", "1.00-1.49"
            # These are always: optional-sign, digits, dash, digits (possibly float)
            # Strip them so we don't accidentally pick them up
            cleaned = re.sub(r'[+\-]?\d+(?:\.\d+)?[-–]\d+(?:\.\d+)?', ' ', stripped)
            # Also remove large comma-formatted numbers (rates/amounts)
            cleaned = re.sub(r'\d{2,3},\d{3}(?:\.\d+)?', ' ', cleaned)

            # Now find the first float in carat range
            floats = RE_FLOAT.findall(cleaned)
            wts = None
            for f in floats:
                v = float(f)
                if 0.010 <= v <= 30.0:
                    wts = v
                    break

            if wts is not None:
                code = normalize_ved_shape(raw_shape)
                diamonds.append(DiamondRow(shape=code, weight=wts))

        return diamonds
