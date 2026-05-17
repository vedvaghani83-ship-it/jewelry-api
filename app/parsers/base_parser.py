"""
Base parser interface for all vendor-specific jewelry PDF parsers.
Every parser must subclass this and implement extract().
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class DiamondRow:
    shape: str
    weight: float


@dataclass
class JewelryRecord:
    sku: str
    metal_purity: int
    gold_weight: float
    diamonds: List[DiamondRow] = field(default_factory=list)
    source_page: int = 0
    raw_text: str = ""

    def to_flat_rows(self) -> List[dict]:
        """Expand one record into one row per diamond (for Excel output)."""
        if not self.diamonds:
            return [{
                "SKU": self.sku,
                "Metal Purity": self.metal_purity,
                "Gold Weight (g)": self.gold_weight,
                "Diamond Shape": "",
                "Diamond Weight (ct)": "",
            }]
        return [
            {
                "SKU": self.sku,
                "Metal Purity": self.metal_purity,
                "Gold Weight (g)": self.gold_weight,
                "Diamond Shape": d.shape,
                "Diamond Weight (ct)": d.weight,
            }
            for d in self.diamonds
        ]


class BaseParser(ABC):
    """Abstract base class for all vendor parsers."""

    @abstractmethod
    def can_parse(self, text: str) -> bool:
        """Return True if this parser handles the given PDF text."""
        ...

    @abstractmethod
    def extract(self, pages: List[dict]) -> List[JewelryRecord]:
        """
        Extract jewelry records from a list of page dicts.
        Each page dict: {"page_num": int, "text": str, "words": list, "tables": list}
        """
        ...

    @property
    @abstractmethod
    def vendor_name(self) -> str:
        """Human-readable vendor/template name."""
        ...
