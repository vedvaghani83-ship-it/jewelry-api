# Jewelry PDF Extractor — v2 API Architecture

## What changed vs v1

| Area | v1 (Streamlit-only) | v2 (FastAPI + Streamlit) |
|------|---------------------|--------------------------|
| Extraction | `process_pdf()` called directly in Streamlit | `ExtractionService` exposed via REST API |
| Frontend | Streamlit reads PDF, calls Python directly | Streamlit uploads to `/extract`, renders JSON |
| Google Sheets | Present (now **removed**) | Removed entirely |
| Excel export | Always generated | Optional (`export_excel` query param) |
| Scalability | Single process | API can be scaled independently |

---

## Project structure

```
jewelry_api/
├── main.py                         ← FastAPI app factory (uvicorn entry point)
├── streamlit_app.py                ← Frontend (calls API via requests)
├── requirements.txt
├── .env.example
├── Dockerfile
├── docker-compose.yml
└── app/
    ├── api/
    │   └── routes/
    │       ├── health.py           ← GET /health
    │       └── extract.py          ← POST /extract
    ├── core/
    │   ├── config.py               ← Pydantic Settings (reads .env)
    │   └── logging.py              ← Centralized logging setup
    ├── parsers/                    ← UNCHANGED from v1
    │   ├── base_parser.py
    │   ├── qubestar_parser.py
    │   └── ved_parser.py
    ├── services/
    │   ├── extraction_service.py   ← Orchestration (replaces app/main.py)
    │   ├── pdf_reader.py           ← UNCHANGED from v1
    │   ├── validator.py            ← UNCHANGED from v1
    │   └── excel_exporter.py       ← UNCHANGED from v1
    ├── schemas/
    │   └── response.py             ← Pydantic response models
    └── utils/                      ← UNCHANGED from v1
        ├── template_detector.py
        └── shape_mapper.py
```

---

## Quick start (local dev)

```bash
# 1. Clone / extract project
cd jewelry_api

# 2. Create virtual environment
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment
cp .env.example .env
# Edit .env if needed (defaults work for local dev)

# 5. Start FastAPI backend
uvicorn main:app --reload --port 8000

# 6. (New terminal) Start Streamlit frontend
API_BASE_URL=http://localhost:8000 streamlit run streamlit_app.py
```

Open:
- API docs: http://localhost:8000/docs
- Streamlit: http://localhost:8501

---

## Docker deployment

```bash
# Build and start both services
docker-compose up --build

# API:       http://localhost:8000
# Streamlit: http://localhost:8501
# API docs:  http://localhost:8000/docs
```

---

## API endpoints

### GET /health

```bash
curl http://localhost:8000/health
```

Response:
```json
{
  "status": "ok",
  "version": "2.0.0",
  "service": "Jewelry PDF Extractor API"
}
```

---

### POST /extract

```bash
# Single file
curl -X POST http://localhost:8000/extract \
  -F "files=@sample.pdf"

# Multiple files
curl -X POST http://localhost:8000/extract \
  -F "files=@qubestar.pdf" \
  -F "files=@ved.pdf"

# Skip Excel export (JSON only)
curl -X POST "http://localhost:8000/extract?export_excel=false" \
  -F "files=@sample.pdf"
```

Response schema:
```json
{
  "success": true,
  "files_processed": 1,
  "total_records": 10,
  "total_valid_records": 9,
  "results": [
    {
      "filename": "sample.pdf",
      "template": "qubestar",
      "total_records": 10,
      "valid_records": 9,
      "diamond_rows": 24,
      "validation_errors": 1,
      "errors": [
        {
          "type": "validation",
          "sku": "Q-LR-1234",
          "page": 3,
          "issues": ["Non-positive gold weight: 0.0"]
        }
      ],
      "records": [
        {
          "sku": "Q-LR-5678",
          "metal_purity": 18,
          "gold_weight": 3.14,
          "diamonds": [
            { "shape": "RND", "weight": 0.77 }
          ],
          "source_page": 1,
          "flat_rows": [
            {
              "SKU": "Q-LR-5678",
              "Metal Purity": 18,
              "Gold Weight (g)": 3.14,
              "Diamond Shape": "RND",
              "Diamond Weight (ct)": 0.77
            }
          ]
        }
      ],
      "output_excel": "outputs/sample_extracted.xlsx"
    }
  ]
}
```

---

### Python / requests example

```python
import requests

API = "http://localhost:8000"

# Health check
r = requests.get(f"{API}/health")
print(r.json())

# Extract from files
with open("qubestar.pdf", "rb") as f1, open("ved.pdf", "rb") as f2:
    r = requests.post(
        f"{API}/extract",
        files=[
            ("files", ("qubestar.pdf", f1, "application/pdf")),
            ("files", ("ved.pdf",      f2, "application/pdf")),
        ],
    )

data = r.json()
for result in data["results"]:
    print(f"{result['filename']}: {result['valid_records']} valid records")
    for rec in result["records"]:
        print(f"  SKU={rec['sku']}  Au={rec['gold_weight']}g  diamonds={len(rec['diamonds'])}")
```

---

### Postman

1. Create new **POST** request to `http://localhost:8000/extract`
2. **Body** → **form-data**
3. Add key `files`, type **File**, select PDF
4. To upload multiple: add another `files` key with another file
5. Send — response is JSON

---

## Error handling

All errors are returned inside the `errors` array of the matching file result, **not** as HTTP errors (unless the request itself is invalid).

| Error type | Cause |
|---|---|
| `pdf_read` | File is corrupt or not a valid PDF |
| `template` | No parser found for this PDF format |
| `parser` | Parser raised an unexpected exception |
| `validation` | Extracted record fails business rules |
| `export` | Excel file could not be written |

HTTP-level errors:
- `400` — too many files
- `413` — file too large
- `415` — not a PDF
- `422` — missing `files` field

---

## Environment variables

| Variable | Default | Description |
|---|---|---|
| `APP_NAME` | `Jewelry PDF Extractor API` | Shown in docs |
| `DEBUG` | `false` | Enable FastAPI debug mode |
| `HOST` | `0.0.0.0` | Bind address |
| `PORT` | `8000` | Bind port |
| `OUTPUT_DIR` | `outputs` | Where Excel files are saved |
| `KEEP_EXCEL_EXPORTS` | `true` | Set `false` to disable all Excel output |
| `MAX_UPLOAD_SIZE_MB` | `50` | Per-file upload cap |
| `MAX_FILES_PER_REQUEST` | `20` | Files per /extract call |
| `LOG_LEVEL` | `INFO` | DEBUG / INFO / WARNING / ERROR |
| `API_BASE_URL` | `http://localhost:8000` | Used by Streamlit frontend |

---

## Migration steps from v1

1. **Keep parsers unchanged** — copy `app/parsers/` as-is (done).
2. **Keep services unchanged** — `pdf_reader`, `validator`, `excel_exporter` are not modified.
3. **Replace `app/main.py`** with `app/services/extraction_service.py` — same logic, returns Pydantic models.
4. **Add FastAPI layer** — `main.py` + `app/api/routes/`.
5. **Update Streamlit** — replace `from app.main import process_pdf` with `requests.post(...)`.
6. **Remove Google Sheets** — there was no gspread in this codebase; nothing to remove.
7. **Update requirements.txt** — add `fastapi`, `uvicorn`, `python-multipart`, `pydantic-settings`, `requests`.

---

## Production recommendations

- Set `DEBUG=false` and restrict `CORS` origins to your Streamlit domain in `main.py`.
- Run uvicorn behind **nginx** or a load balancer with TLS.
- Mount `outputs/` as a persistent volume when using Docker.
- Add API key auth (`fastapi.security.APIKeyHeader`) if the API is public-facing.
- Use `gunicorn -k uvicorn.workers.UvicornWorker` for multi-worker production deployments.
