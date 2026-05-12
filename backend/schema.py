from __future__ import annotations

from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field, ConfigDict


class Intent(str, Enum):
    CONFIRM = "CONFIRM"
    CANCEL = "CANCEL"
    RESCHEDULE = "RESCHEDULE"
    UNCLEAR = "UNCLEAR"


class Barrier(str, Enum):
    TRANSPORT = "TRANSPORT"
    FINANCIAL = "FINANCIAL"
    FORGOT = "FORGOT"
    FEELING_FINE = "FEELING_FINE"
    OTHER = "OTHER"


class RiskLevel(str, Enum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class Extraction(BaseModel):
    """The JSON contract every prompt must produce."""
    model_config = ConfigDict(use_enum_values=True)

    intent: Intent
    barrier: Optional[Barrier] = None
    risk_level: RiskLevel
    confidence: float = Field(ge=0.0, le=1.0)
    reasoning: str


class ProcessRequest(BaseModel):
    patient_id: Optional[str] = None
    message: str
    prompt_version: str = "v4_refined"
    language: Optional[str] = None  # informational only


class Interaction(BaseModel):
    """A single processed message, stored on disk for the dashboard."""
    id: str
    patient_id: Optional[str]
    patient_name: Optional[str]
    message: str
    language: Optional[str]
    prompt_version: str
    extraction: Extraction
    raw_model_text: str
    timestamp: str
    flagged_for_human: bool = False
    engine: str = "api"               # "api" or "local"
    fallback_reason: Optional[str] = None
