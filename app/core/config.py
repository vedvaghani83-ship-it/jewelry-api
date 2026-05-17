"""
Application configuration loaded from environment variables / .env file.
"""
from pydantic_settings import BaseSettings, SettingsConfigDict
from pathlib import Path


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Server
    app_name: str = "Jewelry PDF Extractor API"
    app_version: str = "2.0.0"
    debug: bool = False
    host: str = "0.0.0.0"
    port: int = 8000

    # Output
    output_dir: Path = Path("outputs")
    keep_excel_exports: bool = True  # Set False to return JSON only, skip Excel

    # Upload limits
    max_upload_size_mb: int = 50
    max_files_per_request: int = 20

    # Logging
    log_level: str = "INFO"


settings = Settings()
