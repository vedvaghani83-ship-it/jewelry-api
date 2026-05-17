"""
Jewelry PDF Data Extraction — Streamlit Frontend (API Mode)
===========================================================
This file is the frontend ONLY.
All extraction logic runs in the FastAPI backend (see main.py / app/).

Set API_BASE_URL in your .env or environment before running:
  API_BASE_URL=http://localhost:8000
"""
import os
import logging
import requests
import pandas as pd
import streamlit as st

logging.basicConfig(level=logging.INFO)

# ── Config ────────────────────────────────────────────────────────────────────
API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000").rstrip("/")

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Jewelry PDF Extractor",
    page_icon="💎",
    layout="wide",
)

# ── Custom CSS (unchanged from original) ─────────────────────────────────────
st.markdown("""
<style>
  .metric-card {
    background: linear-gradient(135deg, #1a237e 0%, #283593 100%);
    border-radius: 12px;
    padding: 1.2rem 1.5rem;
    color: white;
    text-align: center;
    margin-bottom: 0.5rem;
  }
  .metric-card .number { font-size: 2.2rem; font-weight: 700; }
  .metric-card .label  { font-size: 0.85rem; opacity: 0.85; margin-top: 0.2rem; }
  .template-badge {
    display: inline-block;
    background: #1565c0;
    color: white;
    border-radius: 20px;
    padding: 0.2rem 0.9rem;
    font-size: 0.8rem;
    font-weight: 600;
    letter-spacing: 0.05em;
  }
  .error-box {
    background: #ffebee;
    border-left: 4px solid #c62828;
    padding: 0.6rem 1rem;
    border-radius: 4px;
    margin-bottom: 0.4rem;
    font-size: 0.85rem;
  }
  .success-box {
    background: #e8f5e9;
    border-left: 4px solid #2e7d32;
    padding: 0.6rem 1rem;
    border-radius: 4px;
    font-size: 0.85rem;
  }
</style>
""", unsafe_allow_html=True)

# ── Header ────────────────────────────────────────────────────────────────────
st.markdown("# 💎 Jewelry PDF Data Extractor")
st.markdown(
    "Upload **Qubestar Packing Lists** or **VED Estimate** PDFs. "
    "The app auto-detects the vendor template, extracts structured data, "
    "and exports a clean Excel file."
)
st.divider()

# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("### ⚙️ Settings")
    include_invalid = st.checkbox("Include records with validation warnings", value=False)
    show_debug      = st.checkbox("Show debug / raw extraction log", value=False)
    export_excel    = st.checkbox("Generate Excel on server", value=True)
    st.divider()
    st.markdown(f"**API:** `{API_BASE_URL}`")
    st.divider()
    st.markdown("**Supported Templates**")
    st.markdown("- 🟦 Qubestar Packing List")
    st.markdown("- 🟩 VED Estimate")
    st.divider()
    st.markdown("**Output Columns**")
    for col in ["SKU", "Metal Purity", "Gold Weight (g)", "Diamond Shape", "Diamond Weight (ct)"]:
        st.markdown(f"  • {col}")

# ── Upload ────────────────────────────────────────────────────────────────────
uploaded_files = st.file_uploader(
    "📁 Upload PDF file(s)",
    type=["pdf"],
    accept_multiple_files=True,
    help="Drag & drop or click to browse. Multiple files supported.",
)

if not uploaded_files:
    st.info("👆 Upload one or more jewelry PDFs to get started.")
    st.stop()

# ── Extract button ────────────────────────────────────────────────────────────
if st.button("🚀 Extract Data", type="primary", use_container_width=True):

    # Build multipart payload.
    # NOTE: st.file_uploader returns BytesIO-like objects — calling .read()
    # inside a list comprehension is safe here, but we call .seek(0) first
    # in case the buffer was partially consumed by a previous st.stop() path.
    files_payload = []
    for f in uploaded_files:
        f.seek(0)
        files_payload.append(("files", (f.name, f.read(), "application/pdf")))

    progress = st.progress(0, text="Sending to API…")

    try:
        response = requests.post(
            f"{API_BASE_URL}/extract",
            files=files_payload,
            params={"export_excel": str(export_excel).lower()},
            timeout=120,
        )
        progress.progress(0.9, text="Processing response…")
        response.raise_for_status()
        data = response.json()
    except requests.exceptions.ConnectionError:
        st.error(
            f"❌ Cannot connect to API at `{API_BASE_URL}`. "
            "Make sure the FastAPI backend is running."
        )
        st.stop()
    except requests.exceptions.Timeout:
        st.error("❌ API request timed out. The PDFs may be very large.")
        st.stop()
    except requests.exceptions.HTTPError as exc:
        detail = ""
        try:
            detail = exc.response.json().get("detail", "")
        except Exception:
            pass
        st.error(f"❌ API error {exc.response.status_code}: {detail or exc}")
        st.stop()

    progress.progress(1.0, text="✅ Done!")

    # ── Build combined DataFrame from flat_rows in API response ───────────────
    all_records_df = pd.DataFrame()
    all_results    = data.get("results", [])

    for file_result in all_results:
        rows = []
        for rec in file_result.get("records", []):
            rows.extend(rec.get("flat_rows", []))
        if rows:
            df_part = pd.DataFrame(rows)
            df_part["Source File"] = file_result["filename"]
            df_part["Template"]    = file_result["template"].title()
            all_records_df = pd.concat([all_records_df, df_part], ignore_index=True)

    st.divider()

    # ── Per-file results ──────────────────────────────────────────────────────
    for file_result in all_results:
        fname = file_result["filename"]
        with st.expander(f"📄 {fname}  —  {file_result['valid_records']} records", expanded=True):
            c1, c2, c3, c4 = st.columns(4)
            with c1:
                st.markdown(f"""<div class="metric-card">
                    <div class="number">{file_result['total_records']}</div>
                    <div class="label">Raw records</div></div>""", unsafe_allow_html=True)
            with c2:
                st.markdown(f"""<div class="metric-card">
                    <div class="number">{file_result['valid_records']}</div>
                    <div class="label">Valid records</div></div>""", unsafe_allow_html=True)
            with c3:
                st.markdown(f"""<div class="metric-card">
                    <div class="number">{file_result['diamond_rows']}</div>
                    <div class="label">Diamond rows</div></div>""", unsafe_allow_html=True)
            with c4:
                st.markdown(f"""<div class="metric-card">
                    <div class="number">{file_result['validation_errors']}</div>
                    <div class="label">Validation issues</div></div>""", unsafe_allow_html=True)

            st.markdown(
                f'Template detected: <span class="template-badge">{file_result["template"].upper()}</span>',
                unsafe_allow_html=True
            )

            # Validation errors
            val_errors = [e for e in file_result.get("errors", []) if e["type"] == "validation"]
            if val_errors:
                st.markdown("**⚠️ Validation Issues:**")
                for e in val_errors[:10]:
                    issues_str = "; ".join(e.get("issues") or [])
                    st.markdown(
                        f'<div class="error-box">SKU <b>{e.get("sku","?")}</b> '
                        f'(page {e.get("page","?")}): {issues_str}</div>',
                        unsafe_allow_html=True,
                    )

            # Critical errors
            crit_errors = [e for e in file_result.get("errors", []) if e["type"] != "validation"]
            for e in crit_errors:
                st.error(f"**{e['type'].upper()}**: {e.get('message', '')}")

            # Debug
            if show_debug and file_result.get("records"):
                with st.expander("🔍 Raw extraction debug"):
                    for rec in file_result["records"]:
                        st.json(rec)

    # ── Combined preview ──────────────────────────────────────────────────────
    st.divider()
    st.markdown("## 📊 Combined Extraction Preview")

    if all_records_df.empty:
        st.warning("No valid records extracted from any file.")
    else:
        total_rows    = len(all_records_df)
        unique_skus   = all_records_df["SKU"].nunique()
        unique_shapes = all_records_df.get("Diamond Shape", pd.Series()).nunique()

        col1, col2, col3 = st.columns(3)
        col1.metric("Total Output Rows", total_rows)
        col2.metric("Unique SKUs", unique_skus)
        col3.metric("Unique Diamond Shapes", unique_shapes)

        if "Diamond Shape" in all_records_df.columns:
            shape_counts = (
                all_records_df[all_records_df["Diamond Shape"] != ""]["Diamond Shape"].value_counts()
            )
            if not shape_counts.empty:
                st.markdown("**Diamond Shape Distribution**")
                st.bar_chart(shape_counts)

        display_cols = [c for c in [
            "SKU", "Metal Purity", "Gold Weight (g)",
            "Diamond Shape", "Diamond Weight (ct)", "Template", "Source File"
        ] if c in all_records_df.columns]
        st.dataframe(all_records_df[display_cols], use_container_width=True, height=400)

        # ── Download combined Excel from data ────────────────────────────────
        # Build in-browser via pandas (no server path needed)
        import io
        buf = io.BytesIO()
        all_records_df[display_cols].to_excel(buf, index=False, engine="openpyxl")
        buf.seek(0)
        st.download_button(
            label="⬇️ Download Combined Excel (all files)",
            data=buf.read(),
            file_name="all_jewelry_extracted.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            type="primary",
            use_container_width=True,
        )
