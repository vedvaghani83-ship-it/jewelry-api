"""
POST /extract — accepts one or more PDF uploads, returns structured JSON.

FIX (Pydantic v2 + FastAPI ≥0.111 compatibility):
  - Use `Annotated[list[UploadFile], File(...)]` instead of
    `List[UploadFile] = File(...)`.
  - Pydantic v2 treats bare `List[UploadFile]` as a generic array and
    emits `{"type": "array"}` with NO item schema, so Swagger never renders
    the binary file picker.
  - The `Annotated` form preserves the `File` metadata through Pydantic v2's
    model-field pipeline and causes FastAPI to emit the correct
    `{"type": "string", "format": "binary"}` item schema.
  - `openapi_extra` provides a belt-and-suspenders guarantee: even if a
    future FastAPI/Pydantic version regresses the schema, the override
    ensures Swagger always renders "Choose Files".
"""

import logging
from typing import Annotated, List

from fastapi import APIRouter, File, HTTPException, Query, UploadFile

from app.core.config import settings
from app.schemas.response import ExtractionResponse, FileExtractionResult
from app.services.extraction_service import extract_from_bytes

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Extraction"])

_MB = 1024 * 1024


@router.post(
    "/extract",
    response_model=ExtractionResponse,
    summary="Extract jewelry data from PDF(s)",
    description=(
        "Upload one or more jewelry PDF files (multipart/form-data). "
        "Vendor template is auto-detected. Returns structured JSON with "
        "extracted records, validation results, and optional Excel path."
    ),
    # ── Belt-and-suspenders OpenAPI override ─────────────────────────────────
    # Guarantees the Swagger UI renders a real "Choose Files" file picker
    # regardless of FastAPI/Pydantic version behaviour.
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "properties": {
                            "files": {
                                "type": "array",
                                "items": {
                                    "type": "string",
                                    "format": "binary",
                                },
                                "description": "One or more PDF files to process",
                            },
                            "export_excel": {
                                "type": "boolean",
                                "default": True,
                                "description": (
                                    "Set to false to skip Excel generation "
                                    "and return JSON only"
                                ),
                            },
                        },
                        "required": ["files"],
                    }
                }
            },
        }
    },
)
async def extract(
    # ── KEY FIX: Annotated[] keeps File() metadata intact through Pydantic v2 ─
    files: Annotated[list[UploadFile], File(description="One or more PDF files")],
    export_excel: bool = Query(
        default=True,
        description="Set to false to skip Excel generation and return JSON only",
    ),
) -> ExtractionResponse:
    """
    Accepts multipart/form-data with field name ``files`` (one or many PDFs).

    Validation order
    ----------------
    1. File count — reject if > ``settings.max_files_per_request``
    2. Content-type — reject non-PDF early (saves bandwidth)
    3. Size — reject after reading bytes if > ``settings.max_upload_size_mb``
    """

    # ── Guard: file count ─────────────────────────────────────────────────────
    if not files:
        raise HTTPException(status_code=422, detail="No files were uploaded.")

    if len(files) > settings.max_files_per_request:
        raise HTTPException(
            status_code=400,
            detail=f"Maximum {settings.max_files_per_request} files per request.",
        )

    results: List[FileExtractionResult] = []

    for upload in files:
        # ── Guard: content type ───────────────────────────────────────────────
        # Some browsers send "application/octet-stream" for PDFs, so only
        # hard-reject if the type is explicitly set AND wrong.
        if upload.content_type and upload.content_type not in (
            "application/pdf",
            "application/octet-stream",
        ):
            logger.warning(
                "Rejected non-PDF file: %s (%s)", upload.filename, upload.content_type
            )
            raise HTTPException(
                status_code=415,
                detail=(
                    f"File '{upload.filename}' is not a PDF "
                    f"(got {upload.content_type})."
                ),
            )

        # ── Read bytes ────────────────────────────────────────────────────────
        pdf_bytes = await upload.read()

        # ── Guard: empty file ─────────────────────────────────────────────────
        if not pdf_bytes:
            raise HTTPException(
                status_code=400,
                detail=f"File '{upload.filename}' is empty.",
            )

        # ── Guard: PDF magic bytes (basic sanity check) ───────────────────────
        if not pdf_bytes.startswith(b"%PDF"):
            raise HTTPException(
                status_code=415,
                detail=(
                    f"File '{upload.filename}' does not appear to be a valid PDF "
                    "(missing %PDF header)."
                ),
            )

        # ── Guard: size ───────────────────────────────────────────────────────
        size_mb = len(pdf_bytes) / _MB
        if size_mb > settings.max_upload_size_mb:
            raise HTTPException(
                status_code=413,
                detail=(
                    f"File '{upload.filename}' is {size_mb:.1f} MB; "
                    f"max allowed is {settings.max_upload_size_mb} MB."
                ),
            )

        logger.info(
            "Processing upload: %s (%.2f MB, content_type=%s)",
            upload.filename,
            size_mb,
            upload.content_type,
        )

        result = extract_from_bytes(
            filename=upload.filename or "upload.pdf",
            pdf_bytes=pdf_bytes,
            export_excel=export_excel,
        )
        results.append(result)

    total_records = sum(r.total_records for r in results)
    total_valid = sum(r.valid_records for r in results)

    return ExtractionResponse(
        success=True,
        files_processed=len(results),
        total_records=total_records,
        total_valid_records=total_valid,
        results=results,
    )
