"""FastAPI server: serves the static frontend and exposes /api endpoints."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from anthropic import APIStatusError, AuthenticationError
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import extractor, patients, storage
from .schema import ProcessRequest

ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIR = ROOT / "frontend"

app = FastAPI(title="NCD Adherence System")


@app.get("/api/patients")
def list_patients() -> list[dict]:
    return patients.all_patients()


@app.get("/api/malayalam-samples")
def malayalam_samples() -> list[dict]:
    import json as _json
    path = ROOT / "data" / "malayalam_samples.json"
    return _json.loads(path.read_text(encoding="utf-8"))


@app.get("/api/patients/{patient_id}")
def get_patient(patient_id: str) -> dict:
    p = patients.get_patient(patient_id)
    if not p:
        raise HTTPException(404, f"patient {patient_id} not found")
    return p


@app.post("/api/process")
def process(req: ProcessRequest) -> dict:
    if not req.message.strip():
        raise HTTPException(400, "message is empty")

    patient = patients.get_patient(req.patient_id) if req.patient_id else None
    try:
        result = extractor.extract(req.message, prompt_version=req.prompt_version)
    except APIStatusError as exc:
        raise HTTPException(502, f"Anthropic API error: {exc.status_code} {exc.message}")
    except ValueError as exc:
        raise HTTPException(422, f"Model output could not be parsed: {exc}")

    interaction = storage.record(
        patient_id=req.patient_id,
        patient_name=patient["name"] if patient else None,
        message=req.message,
        language=req.language,
        prompt_version=req.prompt_version,
        extraction=result.extraction,
        raw_model_text=result.raw_model_text,
        engine=result.engine,
        fallback_reason=result.fallback_reason,
    )
    return {
        "interaction": interaction.model_dump(),
        "injection_suspected": result.injection_suspected,
        "engine": result.engine,
        "fallback_reason": result.fallback_reason,
    }


@app.get("/api/interactions")
def interactions(limit: int = 100) -> list[dict]:
    return storage.list_recent(limit=limit)


class HandledRequest(BaseModel):
    interaction_id: str


@app.post("/api/interactions/handled")
def mark_handled(req: HandledRequest) -> dict:
    ok = storage.mark_handled(req.interaction_id)
    if not ok:
        raise HTTPException(404, "interaction not found")
    return {"ok": True}


# --- Static frontend routes (kept simple; no SPA router) -----------------

@app.get("/")
def chat_page() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "chat.html")


@app.get("/dashboard")
def dashboard_page() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "dashboard.html")


app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")
