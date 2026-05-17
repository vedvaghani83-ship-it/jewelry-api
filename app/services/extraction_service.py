"""
ExtractionService
=================
Orchestrates the full extraction pipeline for one or many PDFs.
Replaces the monolithic process_pdf() function from the old app/main.py
while preserving all business logic unchanged.

  pdf_reader → template_detector → vendor_parser → validator → (excel_exporter)
"""
import logging
import tempfile
from pathlib import Path
from typing import List

from app.core.config import settings
from app.parsers.base_parser import BaseParser, JewelryRecord
from app.parsers.qubestar_parser import QubestarParser
from app.parsers.ved_parser import VedParser
from app.services.pdf_reader import read_pdf, get_full_text
from app.services.validator import validate_records
from app.services.excel_exporter import export_to_excel
from app.utils.template_detector import detect_template
from app.schemas.response import (
    FileExtractionResult,
    JewelryRecordSchema,
    DiamondRowSchema,
    ExtractionError,
)

logger = logging.getLogger(__name__)

# ── Parser registry (order matters for ambiguous PDFs) ───────────────────────
_PARSERS: List[BaseParser] = [
    QubestarParser(),
    VedParser(),
]


def _select_parser(full_text: str) -> BaseParser | None:
    for p in _PARSERS:
        if p.can_parse(full_text):
            return p
    return None


def _record_to_schema(rec: JewelryRecord) -> JewelryRecordSchema:
    return JewelryRecordSchema(
        sku=rec.sku,
        metal_purity=rec.metal_purity,
        gold_weight=rec.gold_weight,
        diamonds=[DiamondRowSchema(shape=d.shape, weight=d.weight) for d in rec.diamonds],
        source_page=rec.source_page,
        flat_rows=rec.to_flat_rows(),
    )


# ── Public API ───────────────────────────────────────────────────────────────

def extract_from_bytes(filename: str, pdf_bytes: bytes, export_excel: bool = True) -> FileExtractionResult:
    """
    Process a single PDF given as raw bytes.
    Returns a FileExtractionResult Pydantic model.

    This is the primary entry point for the FastAPI route.
    """
    errors: List[ExtractionError] = []

    # Write bytes to a temp file so pdfplumber/PyMuPDF can open it
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        tmp.write(pdf_bytes)
        tmp_path = Path(tmp.name)

    try:
        return _run_pipeline(filename, tmp_path, errors, export_excel)
    finally:
        try:
            tmp_path.unlink()
        except OSError:
            pass


def extract_from_path(pdf_path: str | Path, export_excel: bool = True) -> FileExtractionResult:
    """
    Process a single PDF from a filesystem path.
    Kept for backward-compat with any code that still calls the old pipeline.
    """
    pdf_path = Path(pdf_path)
    errors: List[ExtractionError] = []
    return _run_pipeline(pdf_path.name, pdf_path, errors, export_excel)


# ── Internal pipeline ────────────────────────────────────────────────────────

def _run_pipeline(
    filename: str,
    pdf_path: Path,
    errors: List[ExtractionError],
    export_excel: bool,
) -> FileExtractionResult:

    # 1. Read PDF ──────────────────────────────────────────────────────────────
    try:
        pages = read_pdf(pdf_path)
    except Exception as exc:
        logger.error("Failed to read %s: %s", filename, exc)
        errors.append(ExtractionError(type="pdf_read", message=str(exc)))
        return _empty_result(filename, errors)

    full_text = get_full_text(pages)

    # 2. Detect template ───────────────────────────────────────────────────────
    template = detect_template(full_text)
    logger.info("%s: detected template '%s'", filename, template)

    # 3. Select parser ─────────────────────────────────────────────────────────
    parser = _select_parser(full_text)
    if parser is None:
        errors.append(ExtractionError(
            type="template",
            message=f"No parser available for template '{template}'"
        ))
        return _empty_result(filename, errors, template=template)

    # 4. Extract records ───────────────────────────────────────────────────────
    try:
        raw_records: List[JewelryRecord] = parser.extract(pages)
    except Exception as exc:
        logger.exception("Parser error on %s", filename)
        errors.append(ExtractionError(type="parser", message=str(exc)))
        return _empty_result(filename, errors, template=template)

    total_records = len(raw_records)
    logger.info("%s: extracted %d raw records", filename, total_records)

    # 5. Validate ──────────────────────────────────────────────────────────────
    valid_records, validation_errors = validate_records(raw_records)
    for ve in validation_errors:
        errors.append(ExtractionError(
            type="validation",
            sku=ve.get("sku"),
            page=ve.get("page"),
            issues=ve.get("issues"),
        ))

    if not valid_records:
        logger.warning("%s: no valid records after validation", filename)

    # 6. (Optional) Excel export ───────────────────────────────────────────────
    excel_out: str | None = None
    if export_excel and settings.keep_excel_exports and valid_records:
        try:
            out_dir = settings.output_dir
            out_dir.mkdir(parents=True, exist_ok=True)
            stem = Path(filename).stem
            excel_path = out_dir / f"{stem}_extracted.xlsx"
            export_to_excel(valid_records, excel_path)
            excel_out = str(excel_path)
            logger.info("Excel saved: %s", excel_path)
        except Exception as exc:
            logger.error("Excel export failed: %s", exc)
            errors.append(ExtractionError(type="export", message=str(exc)))

    # 7. Build response ────────────────────────────────────────────────────────
    record_schemas = [_record_to_schema(r) for r in valid_records]
    diamond_rows = sum(len(r.diamonds) for r in valid_records)
    val_error_count = sum(1 for e in errors if e.type == "validation")

    return FileExtractionResult(
        filename=filename,
        template=template,
        total_records=total_records,
        valid_records=len(valid_records),
        diamond_rows=diamond_rows,
        validation_errors=val_error_count,
        errors=errors,
        records=record_schemas,
        output_excel=excel_out,
    )


def _empty_result(
    filename: str,
    errors: List[ExtractionError],
    template: str = "unknown",
) -> FileExtractionResult:
    return FileExtractionResult(
        filename=filename,
        template=template,
        total_records=0,
        valid_records=0,
        diamond_rows=0,
        validation_errors=0,
        errors=errors,
        records=[],
        output_excel=None,
    )
