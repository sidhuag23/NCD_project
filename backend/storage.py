"""Append-only JSON store for processed interactions, used by the dashboard."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Optional

from .schema import Extraction, Interaction

STORE_FILE = Path(__file__).resolve().parent.parent / "data" / "interactions.json"
_lock = Lock()


def _read_all() -> list[dict]:
    if not STORE_FILE.exists():
        return []
    try:
        return json.loads(STORE_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []


def _write_all(items: list[dict]) -> None:
    STORE_FILE.write_text(json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8")


def record(
    *,
    patient_id: Optional[str],
    patient_name: Optional[str],
    message: str,
    language: Optional[str],
    prompt_version: str,
    extraction: Extraction,
    raw_model_text: str,
    engine: str = "api",
    fallback_reason: Optional[str] = None,
) -> Interaction:
    interaction = Interaction(
        id=str(uuid.uuid4()),
        patient_id=patient_id,
        patient_name=patient_name,
        message=message,
        language=language,
        prompt_version=prompt_version,
        extraction=extraction,
        raw_model_text=raw_model_text,
        timestamp=datetime.now(timezone.utc).isoformat(),
        flagged_for_human=extraction.risk_level == "HIGH",
        engine=engine,
        fallback_reason=fallback_reason,
    )
    with _lock:
        items = _read_all()
        items.append(interaction.model_dump())
        _write_all(items)
    return interaction


def list_recent(limit: int = 100) -> list[dict]:
    items = _read_all()
    # newest first
    items.sort(key=lambda x: x.get("timestamp", ""), reverse=True)
    return items[:limit]


def mark_handled(interaction_id: str) -> bool:
    with _lock:
        items = _read_all()
        for item in items:
            if item["id"] == interaction_id:
                item["flagged_for_human"] = False
                _write_all(items)
                return True
        return False
