"""
PDF Reader Service
==================
Reads a PDF and returns a list of page dicts:
  {"page_num": int, "text": str, "words": list, "tables": list}

Uses pdfplumber as primary; falls back to PyMuPDF if text is sparse.
"""
import logging
from pathlib import Path
from typing import List, Optional

import pdfplumber

logger = logging.getLogger(__name__)


def read_pdf(path: str | Path) -> List[dict]:
    """
    Read all pages of a PDF. Returns list of page dicts.
    Falls back to PyMuPDF when pdfplumber yields < 50 chars per page.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"PDF not found: {path}")

    pages = _read_with_pdfplumber(path)

    # Quality check: if most pages are empty, try PyMuPDF
    total_chars = sum(len(p["text"]) for p in pages)
    if total_chars < 100 and len(pages) > 0:
        logger.warning("pdfplumber yielded sparse text; trying PyMuPDF fallback.")
        pages = _read_with_pymupdf(path)

    return pages


# ── pdfplumber reader ───────────────────────────────────────────────────────

def _read_with_pdfplumber(path: Path) -> List[dict]:
    pages = []
    with pdfplumber.open(path) as pdf:
        for i, page in enumerate(pdf.pages, start=1):
            text   = page.extract_text(x_tolerance=3, y_tolerance=3) or ""
            words  = page.extract_words() or []
            tables = page.extract_tables() or []
            pages.append({
                "page_num": i,
                "text": text,
                "words": words,
                "tables": tables,
            })
    return pages


# ── PyMuPDF fallback ────────────────────────────────────────────────────────

def _read_with_pymupdf(path: Path) -> List[dict]:
    try:
        import fitz  # PyMuPDF
    except ImportError:
        logger.error("PyMuPDF not installed; cannot use fallback.")
        return []

    pages = []
    doc = fitz.open(str(path))
    for i, page in enumerate(doc, start=1):
        text = page.get_text("text") or ""
        pages.append({
            "page_num": i,
            "text": text,
            "words": [],
            "tables": [],
        })
    doc.close()
    return pages


def get_full_text(pages: List[dict]) -> str:
    """Concatenate all page texts for template detection."""
    return "\n".join(p["text"] for p in pages)
