"""
Qubestar Packing List Parser
============================
Handles the QUBE STAR "PACKING LIST" PDF format.

Layout per item block:
  Sr. | LR | 14 KT | GrsWt | NtWt | Purity | Fine | Rate | Amt | <diamond rows> | W1234 / Q-LR-XXXX
"""
import re
from typing import List, Optional

from app.parsers.base_parser import BaseParser, DiamondRow, JewelryRecord
from app.utils.shape_mapper import normalize_qubestar_shape

# ── regexes ────────────────────────────────────────────────────────────────
RE_SKU         = re.compile(r'\b((?:PQ-|QSI-)?Q[-][A-Z0-9]+-\d{4,})\b')
RE_PURITY      = re.compile(r'\b(9|14|18)\s*KT\b', re.IGNORECASE)
RE_WEIGHT_LINE = re.compile(
    r'^(?P<sr>\d+)\s+\w+\s+(?P<purity>\d+)\s+KT\s+'
    r'(?P<grswt>\d+\.\d+)\s+(?P<ntwt>\d+\.\d+)',
    re.IGNORECASE
)

# Shape names present in Qubestar PDFs (order: longer first to avoid partial)
SHAPE_NAMES = [
    "Princess", "Marquise", "Emerald", "Radiant", "Trillion", "Tringle",
    "Cushion", "Round", "Heart", "Oval", "Pan",
]
RE_SHAPE = re.compile(
    r'\b(' + '|'.join(SHAPE_NAMES) + r')\b',
    re.IGNORECASE
)

# Diamond row: "<Shape text> <count> <weight>"  e.g. "Princess 0.30-0.50 VVS-EF 2 0.770"
RE_DIA_ROW = re.compile(
    r'(?:' + '|'.join(SHAPE_NAMES) + r')'
    r'[\w\s\.\-/]*?'
    r'(\d+)\s+(\d+\.\d+)',
    re.IGNORECASE
)

# Simpler: just "  <count>  <weight>" on a line that follows a shape line
RE_PCS_WTS  = re.compile(r'\b(\d+)\s+(\d+\.\d{2,3})\b')
RE_FLOAT    = re.compile(r'\d+\.\d+')


class QubestarParser(BaseParser):

    @property
    def vendor_name(self) -> str:
        return "Qubestar Packing List"

    def can_parse(self, text: str) -> bool:
        return "PACKING LIST" in text.upper()

    # ── public entry point ──────────────────────────────────────────────────
    def extract(self, pages: List[dict]) -> List[JewelryRecord]:
        records: List[JewelryRecord] = []
        for page in pages:
            records.extend(self._parse_page(page))
        return records

    # ── page-level ──────────────────────────────────────────────────────────
    def _parse_page(self, page: dict) -> List[JewelryRecord]:
        """
        Split raw page text into per-item blocks by detecting Sr. numbers,
        then parse each block independently.
        """
        lines = page["text"].splitlines()
        blocks = self._split_into_item_blocks(lines)
        records = []
        for block_lines in blocks:
            rec = self._parse_item_block(block_lines, page["page_num"])
            if rec:
                records.append(rec)
        return records

    # ── block splitter ──────────────────────────────────────────────────────
    def _split_into_item_blocks(self, lines: List[str]) -> List[List[str]]:
        """
        Each item starts with a line like "1 LR  14 KT …" where the first
        token is a standalone integer (the serial number).
        """
        blocks: List[List[str]] = []
        current: List[str] = []

        for line in lines:
            stripped = line.strip()
            # Detect a new item line: starts with digits, then whitespace, then alpha
            if re.match(r'^\d+\s+[A-Z]{1,4}\s+\d+\s+KT', stripped, re.IGNORECASE):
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
        ntwt     = self._extract_ntwt(block)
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
        SKU is the last match of the Q-… pattern in the block
        (after any design/ref codes like W3337).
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

    def _extract_ntwt(self, block: List[str]) -> Optional[float]:
        """
        Net weight is the 3rd float on the first data line that contains
        "<qty> KT <grswt> <ntwt>", i.e. after purity column.
        """
        for line in block:
            m = re.search(
                r'\b(?:9|14|18)\s*KT\s+'
                r'(\d+\.\d+)\s+'   # GrsWt
                r'(\d+\.\d+)',      # NtWt
                line, re.IGNORECASE
            )
            if m:
                return float(m.group(2))
        return None

    def _extract_diamonds(self, block: List[str]) -> List[DiamondRow]:
        """
        Find diamond rows: a line containing a shape name followed by
        <pcs> <wts> somewhere on that line or the next.
        We search AFTER the shape name position to avoid matching
        metal-section numbers that appear before the shape.
        """
        diamonds: List[DiamondRow] = []
        i = 0
        while i < len(block):
            line = block[i]
            shape_m = RE_SHAPE.search(line)
            if shape_m:
                raw_shape = shape_m.group(1)
                code = normalize_qubestar_shape(raw_shape)

                # Only look at the substring AFTER the shape name match
                after_shape = line[shape_m.end():]
                floats_here = RE_FLOAT.findall(after_shape)

                wts = self._pick_weight_from_floats(floats_here, after_shape)

                if wts is None and i + 1 < len(block):
                    # Weight may spill onto the next line
                    next_line = block[i + 1]
                    floats_next = RE_FLOAT.findall(next_line)
                    wts = self._pick_weight_from_floats(floats_next, next_line)

                if wts is not None:
                    diamonds.append(DiamondRow(shape=code, weight=wts))
            i += 1

        return diamonds

    def _pick_weight_from_floats(self, floats: List[str], line: str) -> Optional[float]:
        """
        From a list of floats on a diamond row, pick the diamond weight.
        The Wts column always follows an integer piece count: "2 0.770".
        We search for integer + float pairs; the float is the carat weight.
        Fallback: last small float (< 10) that isn't a known non-weight value.
        """
        # Primary: explicit "pcs wts" pair — integer immediately before float
        m = re.search(r'\b(\d+)\s+(\d+\.\d{2,3})\b', line)
        if m:
            wts = float(m.group(2))
            # Sanity: piece count reasonable (1-200), weight reasonable
            pcs = int(m.group(1))
            if 1 <= pcs <= 200 and 0.01 <= wts <= 30.0:
                return wts

        # Fallback: last float in carat range, excluding known non-weight values
        EXCLUDE = {58.50, 75.00, 9.00, 22500.0, 18000.0, 26000.0, 27000.0}
        for f in reversed(floats):
            v = float(f)
            if 0.01 <= v <= 9.99 and v not in EXCLUDE:
                return v
        return None
