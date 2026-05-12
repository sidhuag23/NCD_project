"""Mock patient DB: read-only, backed by data/patients.json."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Optional

DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "patients.json"


@lru_cache(maxsize=1)
def all_patients() -> list[dict]:
    return json.loads(DATA_FILE.read_text(encoding="utf-8"))


def get_patient(patient_id: str) -> Optional[dict]:
    for p in all_patients():
        if p["id"] == patient_id:
            return p
    return None
