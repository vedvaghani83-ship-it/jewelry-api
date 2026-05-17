"""
Pydantic schemas for API request/response models.
"""
from typing import List, Optional, Any
from pydantic import BaseModel, Field


# ── Sub-models ───────────────────────────────────────────────────────────────

class DiamondRowSchema(BaseModel):
    shape: str
    weight: float

    model_config = {"from_attributes": True}


class JewelryRecordSchema(BaseModel):
    sku: str
    metal_purity: int
    gold_weight: float
    diamonds: List[DiamondRowSchema] = []
    source_page: int = 0
    flat_rows: List[dict] = []      # pre-expanded rows for frontend tables

    model_config = {"from_attributes": True}


class ExtractionError(BaseModel):
    type: str                       # "pdf_read" | "template" | "parser" | "validation" | "export"
    message: Optional[str] = None
    sku: Optional[str] = None
    page: Optional[int] = None
    issues: Optional[List[str]] = None


# ── Per-file result ──────────────────────────────────────────────────────────

class FileExtractionResult(BaseModel):
    filename: str
    template: str
    total_records: int
    valid_records: int
    diamond_rows: int
    validation_errors: int
    errors: List[ExtractionError] = []
    records: List[JewelryRecordSchema] = []
    output_excel: Optional[str] = None  # server-side path; None when Excel disabled


# ── Top-level response ───────────────────────────────────────────────────────

class ExtractionResponse(BaseModel):
    success: bool
    files_processed: int
    total_records: int
    total_valid_records: int
    results: List[FileExtractionResult]


# ── Health check ─────────────────────────────────────────────────────────────

class HealthResponse(BaseModel):
    status: str = "ok"
    version: str
    service: str
