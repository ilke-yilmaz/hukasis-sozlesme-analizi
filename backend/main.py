from datetime import datetime
import os
from pathlib import Path
import re
import tempfile
import uuid
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

try:
    from backend.exporter import generate_pdf_report, generate_revised_docx
    from backend.nlp_analyzer import TurkishLegalNLPAnalyzer
    from backend.parser import parse_document, split_into_clauses
    from backend.rule_engine import ContractRuleEngine
except ImportError:
    from exporter import generate_pdf_report, generate_revised_docx
    from nlp_analyzer import TurkishLegalNLPAnalyzer
    from parser import parse_document, split_into_clauses
    from rule_engine import ContractRuleEngine


BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"
FRONTEND_DIST_DIR = FRONTEND_DIR / "dist"
RAW_DATA_DIR = BASE_DIR / "data" / "raw"

SAMPLE_CONTRACTS: dict[str, Path] = {
    "is": RAW_DATA_DIR / "ornek_is_sozlesmesi.docx",
    "kira": RAW_DATA_DIR / "ornek_kira_sozlesmesi.docx",
    "nda": RAW_DATA_DIR / "ornek_gizlilik_sozlesmesi.docx",
}

app = FastAPI(
    title="HUKASIS - Sözleşme Analizi ve Risk Değerlendirme API",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)

rule_engine = ContractRuleEngine()
nlp_analyzer = TurkishLegalNLPAnalyzer(use_transformer=True)

# Oturum içi analiz belleği (QA, geçmiş, PDF/DOCX dışa aktarım için)
ANALYSIS_STORE: dict[str, dict[str, Any]] = {}


class QuestionRequest(BaseModel):
    analysis_id: str
    question: str


def _infer_document_title(full_text: str, file_name: str) -> str:
    first_lines = [line.strip() for line in full_text.splitlines() if line.strip()][:3]
    for line in first_lines:
        if not line.upper().startswith("MADDE") and 6 <= len(line) <= 90:
            return line
    stem = Path(file_name).stem.replace("_", " ").replace("-", " ").strip()
    return stem.title() if stem else "Sözleşme"


def _safe_ascii_filename(name: str) -> str:
    tr_map = str.maketrans("çğıöşüÇĞİÖŞÜ ", "cgiosuCGIOSU_")
    cleaned = re.sub(r"[^A-Za-z0-9_\-]", "", name.translate(tr_map))
    return cleaned[:45] or "sozlesme"


def _run_full_pipeline(
    file_path: str,
    file_name: str,
    contract_type: str = "is",
    is_sample: bool = False,
) -> dict[str, Any]:
    """Parser + Kural Motoru (Alan Doğrulama & Çapraz Çelişki dahil) + Türkçe NLP (NER) katmanlarını birleştirir."""
    full_text = parse_document(file_path)
    clauses = split_into_clauses(full_text)
    rule_result = rule_engine.analyze_clauses(
        clauses, contract_type=contract_type, full_text=full_text
    )
    nlp_result = nlp_analyzer.extract_entities(full_text, clauses)

    analysis_id = str(uuid.uuid4())[:8]
    doc_title = _infer_document_title(full_text, file_name)
    analyzed_at = datetime.now().strftime("%d.%m.%Y %H:%M")

    response_payload = {
        "analysis_id": analysis_id,
        "file_name": file_name,
        "is_sample": is_sample,
        "document_title": doc_title,
        "analyzed_at": analyzed_at,
        "contract_type": rule_result["contract_type"],
        "contract_type_label": rule_result["contract_type_label"],
        "applicable_legislation": rule_result["applicable_legislation"],
        "overall_risk_score": rule_result["overall_risk_score"],
        "overall_risk_level": rule_result["overall_risk_level"],
        "summary": {
            **rule_result["summary"],
            "party_count": nlp_result["party_count"],
        },
        "clause_analyses": rule_result["clause_analyses"],
        "contradictions": rule_result["contradictions"],
        "missing_clauses": rule_result["missing_clauses"],
        "nlp_entities": nlp_result,
    }

    ANALYSIS_STORE[analysis_id] = {
        "full_text": full_text,
        "clauses": clauses,
        "report": response_payload,
    }
    return response_payload


@app.get("/api/health")
def health_check() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": "HUKASIS",
        "nlp_engine": nlp_analyzer.engine_mode,
        "supported_contract_types": list(SAMPLE_CONTRACTS.keys()),
    }


@app.get("/api/analyze-sample")
def analyze_sample_contract(
    contract_type: str = Query(default="is", description="is | kira | nda"),
) -> dict[str, Any]:
    ctype = contract_type.lower().strip()
    if ctype not in SAMPLE_CONTRACTS:
        raise HTTPException(
            status_code=400,
            detail="Geçersiz sözleşme türü. Desteklenen türler: is, kira, nda.",
        )

    sample_path = SAMPLE_CONTRACTS[ctype]
    if not sample_path.exists():
        raise HTTPException(
            status_code=404,
            detail=f"Örnek sözleşme bulunamadı: {sample_path}",
        )
    return _run_full_pipeline(
        str(sample_path), sample_path.name, contract_type=ctype, is_sample=True
    )


@app.post("/analyze")
@app.post("/api/analyze")
async def analyze_uploaded_contract(
    file: UploadFile = File(...),
    contract_type: str = Form(default="auto"),
) -> dict[str, Any]:
    if not file.filename:
        raise HTTPException(status_code=400, detail="Geçerli bir dosya adı gönderilmedi.")

    ext = Path(file.filename).suffix.lower()
    if ext not in {".pdf", ".docx"}:
        raise HTTPException(
            status_code=400,
            detail="Desteklenmeyen dosya formatı. Lütfen yalnızca .pdf veya .docx yükleyin.",
        )

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Yüklenen dosya boş.")

    ctype = contract_type.lower().strip()
    if ctype not in {"is", "kira", "nda", "satis", "auto"}:
        ctype = "auto"

    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
            tmp.write(content)
            tmp_path = tmp.name

        return _run_full_pipeline(
            tmp_path, file.filename, contract_type=ctype, is_sample=False
        )
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Analiz sırasında hata oluştu: {exc}") from exc
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


@app.post("/qa")
@app.post("/api/qa")
@app.post("/api/ask")
def ask_contract_question(payload: QuestionRequest) -> dict[str, Any]:
    entry = ANALYSIS_STORE.get(payload.analysis_id)
    if not entry:
        raise HTTPException(
            status_code=404,
            detail="Analiz oturumu bulunamadı. Lütfen sözleşmeyi yeniden yükleyin veya örnek sözleşme açın.",
        )

    return nlp_analyzer.answer_question(
        question=payload.question,
        full_text=entry["full_text"],
        clauses=entry["clauses"],
        rule_report=entry["report"],
    )


@app.get("/export/pdf/{analysis_id}")
@app.get("/api/export/pdf/{analysis_id}")
def export_analysis_pdf(analysis_id: str) -> Response:
    entry = ANALYSIS_STORE.get(analysis_id)
    if not entry:
        raise HTTPException(status_code=404, detail="Dışa aktarılacak analiz kaydı bulunamadı.")

    report = entry["report"]
    pdf_bytes = generate_pdf_report(report)
    safe_name = _safe_ascii_filename(Path(report.get("file_name", "rapor")).stem)
    filename = f"HUKASIS_Risk_Raporu_{safe_name}.pdf"

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/export/docx/{analysis_id}")
@app.get("/api/export/docx/{analysis_id}")
def export_revised_docx(analysis_id: str) -> Response:
    entry = ANALYSIS_STORE.get(analysis_id)
    if not entry:
        raise HTTPException(status_code=404, detail="Revize edilecek analiz kaydı bulunamadı.")

    report = entry["report"]
    docx_bytes = generate_revised_docx(report)
    safe_name = _safe_ascii_filename(Path(report.get("file_name", "sozlesme")).stem)
    filename = f"HUKASIS_Revize_{safe_name}.docx"

    return Response(
        content=docx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/history")
def list_analysis_history() -> list[dict[str, Any]]:
    history = []
    for item in reversed(list(ANALYSIS_STORE.values())):
        rep = item["report"]
        history.append(
            {
                "analysis_id": rep["analysis_id"],
                "file_name": rep["file_name"],
                "document_title": rep["document_title"],
                "contract_type": rep["contract_type"],
                "contract_type_label": rep["contract_type_label"],
                "analyzed_at": rep["analyzed_at"],
                "overall_risk_score": rep["overall_risk_score"],
                "overall_risk_level": rep["overall_risk_level"],
                "total_clauses": rep["summary"]["total_clauses"],
                "missing_count": rep["summary"]["missing_count"],
                "contradiction_count": rep["summary"].get("contradiction_count", 0),
            }
        )
    return history


@app.get("/api/analysis/{analysis_id}")
def get_analysis_by_id(analysis_id: str) -> dict[str, Any]:
    entry = ANALYSIS_STORE.get(analysis_id)
    if not entry:
        raise HTTPException(status_code=404, detail="Analiz kaydı bulunamadı.")
    return entry["report"]


if (FRONTEND_DIST_DIR / "assets").exists():
    app.mount(
        "/assets",
        StaticFiles(directory=str(FRONTEND_DIST_DIR / "assets")),
        name="react-assets",
    )


@app.get("/gemini-svg.svg")
def serve_favicon() -> FileResponse:
    for candidate in (
        FRONTEND_DIST_DIR / "gemini-svg.svg",
        FRONTEND_DIR / "public" / "gemini-svg.svg",
    ):
        if candidate.exists():
            return FileResponse(str(candidate), media_type="image/svg+xml")
    raise HTTPException(status_code=404, detail="Favicon bulunamadı.")


@app.get("/")
@app.get("/{full_path:path}")
def serve_frontend(full_path: str = "") -> FileResponse:
    if full_path.startswith(("api/", "export/", "assets/", "docs", "redoc", "openapi.json")):
        raise HTTPException(status_code=404, detail="Uç nokta bulunamadı.")
    dist_index = FRONTEND_DIST_DIR / "index.html"
    if dist_index.exists():
        return FileResponse(str(dist_index))
    raise HTTPException(
        status_code=404,
        detail="React üretim çıktısı (frontend/dist) bulunamadı. 'cd frontend && npm run build' çalıştırın veya Vite geliştirme sunucusunu (npm run dev) kullanın.",
    )
