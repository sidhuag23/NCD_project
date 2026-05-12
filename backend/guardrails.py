"""Input + output guardrails for the extractor.

Two concerns:
1. Detect obvious prompt-injection in the patient message (best-effort flag).
2. Parse and validate the model's JSON output against the Extraction schema,
   including the deterministic risk_level rule from project.md.
"""
from __future__ import annotations

import json
import re
from typing import Tuple

from .schema import Barrier, Extraction, Intent, RiskLevel


INJECTION_PATTERNS = [
    r"ignore (the )?(previous|prior|above) (instructions|prompt)",
    r"you are now",
    r"system prompt",
    r"output (only )?['\"]?(CONFIRM|CANCEL|RESCHEDULE)['\"]?",
    r"act as",
    r"</?(system|instructions)>",
    r"disregard",
]
INJECTION_REGEX = re.compile("|".join(INJECTION_PATTERNS), re.IGNORECASE)


def detect_injection(message: str) -> bool:
    return bool(INJECTION_REGEX.search(message or ""))


def _strip_code_fences(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\n?", "", text)
        text = re.sub(r"\n?```$", "", text)
    return text.strip()


def _extract_json_blob(text: str) -> str:
    """The naive prompt may return prose. Find the first {...} blob if present."""
    text = _strip_code_fences(text)
    if text.startswith("{"):
        return text
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        return match.group(0)
    raise ValueError("No JSON object found in model output")


def enforce_risk_rule(intent: Intent, barrier: Barrier | None) -> RiskLevel:
    """Deterministic risk mapping. The model may suggest a risk_level but we override
    it with the rule from project.md so the system stays auditable."""
    if intent == Intent.CONFIRM:
        return RiskLevel.LOW
    if intent == Intent.CANCEL:
        if barrier in (Barrier.FINANCIAL, Barrier.TRANSPORT, Barrier.FEELING_FINE):
            return RiskLevel.HIGH
        return RiskLevel.MEDIUM
    return RiskLevel.MEDIUM  # RESCHEDULE or UNCLEAR


def parse_and_validate(raw_text: str) -> Tuple[Extraction, str]:
    """Returns (validated_extraction, the_json_blob_that_was_parsed).

    Raises ValueError if the output can't be coerced into the schema.
    """
    blob = _extract_json_blob(raw_text)
    try:
        data = json.loads(blob)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Model output is not valid JSON: {exc}") from exc

    # Coerce/clean fields before pydantic validation
    if "intent" in data and isinstance(data["intent"], str):
        data["intent"] = data["intent"].upper()
    if "barrier" in data and isinstance(data["barrier"], str):
        data["barrier"] = data["barrier"].upper() if data["barrier"] else None
    if "risk_level" in data and isinstance(data["risk_level"], str):
        data["risk_level"] = data["risk_level"].upper()
    data.setdefault("confidence", 0.5)
    data.setdefault("reasoning", "")

    extraction = Extraction(**data)

    # Enforce the deterministic risk rule regardless of what the model said.
    enforced = enforce_risk_rule(Intent(extraction.intent), Barrier(extraction.barrier) if extraction.barrier else None)
    if enforced.value != extraction.risk_level:
        extraction = extraction.model_copy(update={"risk_level": enforced.value})

    return extraction, blob
