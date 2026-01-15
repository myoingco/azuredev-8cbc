# guided-ui/app.py
import os
import uuid
from typing import Dict, Any, Optional
from fastapi import FastAPI, Form, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, constr
from dotenv import load_dotenv
from azure.identity import DefaultAzureCredential
from azure.core.exceptions import HttpResponseError
# NOTE: Depending on SDK version, one of these imports will work
try:
    from azure.ai.foundry import FoundryClient         # newer style
except ImportError:
    from azure.ai.foundry.clients import FoundryClient  # fallback

# ── Load environment from workspace root (.env is one level up from guided-ui) ─────────────────
ROOT_DOTENV = os.path.join(os.path.dirname(__file__), "..", ".env")
if os.path.exists(ROOT_DOTENV):
    load_dotenv(dotenv_path=ROOT_DOTENV)
FOUNDRY_ENDPOINT = os.getenv("https://d3aisconsriskuks02-resource.services.ai.azure.com/api/projects/d3aisconsriskuks02")
AGENT_ID = os.getenv("FISComplianceAgent:2")
if not FOUNDRY_ENDPOINT or not AGENT_ID:
    raise RuntimeError(
        "FOUNDRY_ENDPOINT and/or AGENT_ID not set. "
        "Add them to the root .env or export as environment variables."
    )
# ── Auth & client ──────────────────────────────────────────────────────────────────────────────
#credential = DefaultAzureCredential(exclude_shared_token_cache_credential=True)
#client = FoundryClient(endpoint=FOUNDRY_ENDPOINT, credential=credential)
# ── FastAPI app ────────────────────────────────────────────────────────────────────────────────
app = FastAPI(title="Compliance Guided UI API", version="1.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],   # tighten for prod
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
# ── Allowed combinations (sector → report types) ───────────────────────────────────────────────
VALID_REPORT_TYPES: Dict[str, list[str]] = {
    "NHS": ["Expense", "Clinical Governance", "Patient Safety"],
    "Non-Healthcare": ["Expense", "Anti-Bribery", "Anti-Fraud", "Data Privacy"],
}
SectorType = constr(strip_whitespace=True, regex=r"^(NHS|Non-Healthcare)$")
ReportType = constr(strip_whitespace=True, min_length=2)  # validated with sector

class GuidedSelection(BaseModel):
    sector: SectorType = Field(..., description="Selected sector")
    reportType: ReportType = Field(..., description="Report type; validated against sector")

# ── Helpers ───────────────────────────────────────────────────────────────────────────────────
def build_agent_inputs(sel: GuidedSelection, file_uri: str) -> Dict[str, Any]:
    """
    Map guided selections → the structured inputs your agent expects.
    Output format is governed by your agent/system prompt in Foundry.
    """
    return {
        "sector": sel.sector,
        "reportType": sel.reportType,
        "documentUri": file_uri,
        # Optional hint to steer retrieval and keep context tight
        "retrievalHint": f"Sector: {sel.sector}. Focus on {sel.reportType} requirements/checklist.",
    }

def infer_mime(filename: str) -> str:
    lower = filename.lower()
    if lower.endswith(".pdf"):
        return "application/pdf"
    if lower.endswith(".docx"):
        return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    if lower.endswith(".txt"):
        return "text/plain"
    return "application/octet-stream"

def stash_upload_locally(tmp_dir: str, upload: UploadFile) -> str:
    """
    Demo-only: write the upload to a local temp folder and return a file:// URI.
    Replace with Azure Blob (SAS URL) or Foundry Files in production.
    """
    os.makedirs(tmp_dir, exist_ok=True)
    token = uuid.uuid4().hex[:8]
    safe_name = f"{token}-{os.path.basename(upload.filename)}"
    dst_path = os.path.join(tmp_dir, safe_name)
    with open(dst_path, "wb") as f:
        f.write(upload.file.read())
    return f"file://{dst_path}"

# ── Endpoints ─────────────────────────────────────────────────────────────────────────────────
@app.get("/healthz")
def health() -> Dict[str, Any]:
    return {"ok": True, "agentId": AGENT_ID, "endpoint": FOUNDRY_ENDPOINT}

@app.post("/run")
async def run_agent(
    sector: str = Form(...),
    reportType: str = Form(...),
    file: UploadFile = File(...)
):
    """
    Accepts sector + (sector-dependent) reportType + file; calls the Foundry agent.
    """
    # 1) Validate sector and sector-specific reportType
    if sector not in VALID_REPORT_TYPES:
        raise HTTPException(status_code=422, detail="Invalid sector selected.")
    if reportType not in VALID_REPORT_TYPES[sector]:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid report type '{reportType}' for sector '{sector}'."
        )
    try:
        sel = GuidedSelection(sector=sector, reportType=reportType)
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"Invalid selection: {e}")
    # 2) Persist upload → get URI
    if not file.filename:
        raise HTTPException(status_code=400, detail="File is required.")
    try:
        file_uri = stash_upload_locally(
            tmp_dir=os.path.join(os.path.dirname(__file__), "_tmp"),
            upload=file
        )
    finally:
        try:
            file.file.seek(0)  # type: ignore
        except Exception:
            pass
    # 3) Structured inputs for the agent
    inputs = build_agent_inputs(sel, file_uri=file_uri)
    # 4) Call the agent
    try:
        # Depending on SDK version, this may be client.agents.run(...) instead of begin_run(...)
        poller = client.agents.begin_run(
            agent_id=AGENT_ID,
            inputs=inputs,
            attachments=[{"uri": file_uri, "mimeType": infer_mime(file.filename)}],
        )
        run_result = poller.result()
        output: Optional[Dict[str, Any]] = getattr(run_result, "output", None)
        text = (output or {}).get("text", "")
        citations = (output or {}).get("citations", [])
        return JSONResponse({"ok": True, "result": text, "citations": citations, "inputs": inputs})
    except HttpResponseError as http_err:
        raise HTTPException(status_code=http_err.status_code or 500, detail=str(http_err))
    except Exception as ex:
        raise HTTPException(status_code=500, detail=f"Agent call failed: {ex}")