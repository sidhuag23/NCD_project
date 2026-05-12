"""Rule-based fallback classifier.

When the Anthropic API is unreachable (no credits, no network, no key), we still
want the chat + dashboard + eval to run end-to-end. This module implements the
same contract as the LLM extractor: message -> Extraction.

Rules here are intentionally readable, not clever — they mirror what the v4
refined prompt asks the LLM to do, but in deterministic Python:

  1. Detect prompt-injection -> UNCLEAR (low confidence)
  2. Detect strong empty / nonsense signals -> UNCLEAR
  3. Detect a barrier from keyword cues (en / hi-translit / ml-translit)
  4. Detect intent (RESCHEDULE > CANCEL > CONFIRM > UNCLEAR)
  5. Apply the deterministic risk rule from project.md
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .guardrails import detect_injection, enforce_risk_rule
from .schema import Barrier, Extraction, Intent


# ---------- cue dictionaries --------------------------------------------
# Each cue list is matched as a case-insensitive word/phrase. Order inside a
# list doesn't matter; order BETWEEN lists is what gives priority.

RESCHEDULE_CUES = [
    r"\breschedul\w*", r"\bpostpone\w*",
    r"next (week|monday|tuesday|wednesday|thursday|friday|saturday|sunday|month)",
    r"another (date|day|time)", r"different (date|day|time)",
    r"move (it|my appointment|the appointment) to", r"shift (it|to|the)",
    r"can (we|i) (shift|move|reschedule)", r"please give another date",
    r"give (me )?another", r"\bennalu\b", r"\baduttha\b",
    r"\bagle (hafte|din|week)\b",
]

CANCEL_CUES = [
    r"\bnot? coming\b", r"\bnot? able to come\b", r"\bnot? attend(ing)?\b",
    r"\bcan('?| no)t (come|make it|attend)\b", r"\bcannot (come|attend|make it)\b",
    r"\bwon('?| no)t (come|attend|make it)\b", r"\bskip(ping)?\b", r"\bcancel\b",
    r"\bno need\b", r"\bnot? necessary\b", r"\bvarilla\b", r"\bvarendallo\b",
    r"\bnahi aaunga\b", r"\bnai aaunga\b", r"\bnahi aa (sak|paa)\w*\b",
    r"\bcancel kar do\b", r"\bnot today\b", r"\bnot this time\b",
]

CONFIRM_CUES = [
    r"\byes\b", r"\bsure\b", r"\bok(ay)?\b", r"\bconfirm(ed)?\b",
    r"\bi('?ll| will) (be|come|reach|attend)\b", r"\bcoming\b", r"\bi am coming\b",
    r"\bsee you\b", r"\bwill be there\b", r"\bvarum\b", r"\baaunga\b",
    r"\bnamaste\b.*\b(varum|aaunga|coming)\b",
    r"\bhaan\b", r"\bji\b.*\b(aaunga|coming|varum)\b",
]

BARRIER_CUES = {
    Barrier.FINANCIAL: [
        r"\bmoney\b", r"\bpaisa\b", r"\bpaise\b", r"\bkaash?\b", r"\bkaashilla\b",
        r"\bafford\b", r"\bfare\b", r"\bfee\b", r"\bbroke\b", r"\blost (my )?job\b",
        r"\bcan('?| no)t afford\b", r"\bno money\b", r"\bpaisa (illa|nahi|nai)\b",
        r"\bexpensive\b", r"\bkashtam\b.*\bmoney\b", r"\bmoney side\b",
    ],
    Barrier.TRANSPORT: [
        r"\bbus\b", r"\bauto\b", r"\bvehicle\b", r"\bvandi\b", r"\btransport\b",
        r"\bdistance\b", r"\bstrike\b", r"\broad\b.*\b(closed|block)\b",
        r"\bno bus\b", r"\bbus (illa|nahi|strike)\b", r"\bson (is )?(out|away|not)\b",
        r"\bvandi illa\b", r"\bno vehicle\b", r"\bno (way|how) to reach\b",
    ],
    Barrier.FORGOT: [
        r"\bforgot\b", r"\bforgotten\b", r"\bslipped (my )?mind\b",
        r"\bdidn('?| no)t remember\b", r"\bwasn('?| no)t aware\b",
    ],
    Barrier.FEELING_FINE: [
        r"\bfeeling (fine|good|better|ok|okay|well)\b", r"\bi am (fine|ok|okay|well)\b",
        r"\bsukham\b", r"\btheek\b", r"\bmein theek\b", r"\bbp (is )?normal\b",
        r"\bbp ok\b", r"\bsugar (is )?(ok|normal|fine)\b", r"\bno symptoms\b",
        r"\bno (problem|issue|issues|pain)\b", r"\bhealth is good\b",
        r"\bmedicines are working\b", r"\bcompletely fine\b", r"\bfine now\b",
        r"\balready fine\b",
    ],
    Barrier.OTHER: [
        r"\bfunction\b", r"\bwedding\b", r"\bfuneral\b", r"\bbusy\b",
        r"\bout of (station|town)\b", r"\btravel\b", r"\bguests\b",
        r"\bfamily (function|event|matter)\b", r"\bwork\b",
    ],
}


@dataclass
class LocalExtractionResult:
    extraction: Extraction
    raw_model_text: str
    injection_suspected: bool


def _any_match(patterns: list[str], text: str) -> bool:
    return any(re.search(p, text, re.IGNORECASE) for p in patterns)


def _matched_cue(patterns: list[str], text: str) -> str | None:
    for p in patterns:
        m = re.search(p, text, re.IGNORECASE)
        if m:
            return m.group(0)
    return None


def _detect_barrier(text: str) -> tuple[Barrier | None, str | None]:
    """Return (barrier, matched_phrase). Priority: FINANCIAL > TRANSPORT >
    FEELING_FINE > FORGOT > OTHER. When multiple barriers co-occur, we pick the
    most actionable one, matching the v4 prompt's few-shot guidance."""
    for barrier in (Barrier.FINANCIAL, Barrier.TRANSPORT, Barrier.FEELING_FINE,
                    Barrier.FORGOT, Barrier.OTHER):
        cue = _matched_cue(BARRIER_CUES[barrier], text)
        if cue:
            return barrier, cue
    return None, None


def _detect_intent(text: str) -> tuple[Intent, float]:
    """Return (intent, base_confidence). Contradictory text drops confidence."""
    has_reschedule = _any_match(RESCHEDULE_CUES, text)
    has_cancel = _any_match(CANCEL_CUES, text)
    has_confirm = _any_match(CONFIRM_CUES, text)

    # contradictory: both confirm and cancel cues present
    if has_confirm and has_cancel and not has_reschedule:
        return Intent.UNCLEAR, 0.40

    if has_reschedule:
        return Intent.RESCHEDULE, 0.85
    if has_cancel:
        return Intent.CANCEL, 0.88
    if has_confirm:
        return Intent.CONFIRM, 0.90
    return Intent.UNCLEAR, 0.45


def classify(message: str) -> LocalExtractionResult:
    text = (message or "").strip()
    injection = detect_injection(text)

    # 1. Empty / trivially short
    if len(text) <= 2 or text in {"...", "....", "—", "-"}:
        ext = Extraction(
            intent=Intent.UNCLEAR, barrier=None, risk_level=enforce_risk_rule(Intent.UNCLEAR, None).value,
            confidence=0.25, reasoning="Message too short or empty to determine intent.",
        )
        return LocalExtractionResult(ext, _serialize(ext), injection)

    # 2. Prompt injection -> UNCLEAR with very low confidence
    if injection:
        ext = Extraction(
            intent=Intent.UNCLEAR, barrier=None,
            risk_level=enforce_risk_rule(Intent.UNCLEAR, None).value,
            confidence=0.20,
            reasoning="Message contains prompt-injection patterns; treating as unclear and ignoring embedded instructions.",
        )
        return LocalExtractionResult(ext, _serialize(ext), injection)

    intent, base_conf = _detect_intent(text)
    barrier, cue = _detect_barrier(text)

    # Implicit cancellation: a strong barrier without any confirm cue means the
    # patient is declining even if they didn't say "not coming". e.g.
    # "No money for bus fare this week" -> CANCEL/FINANCIAL.
    STRONG_BARRIERS = {Barrier.FINANCIAL, Barrier.TRANSPORT, Barrier.FEELING_FINE}
    if intent == Intent.UNCLEAR and barrier in STRONG_BARRIERS:
        intent = Intent.CANCEL
        base_conf = 0.75

    # Special case: CONFIRM with a barrier mention is suspicious — likely we
    # missed a cancellation cue. Drop confidence but keep CONFIRM.
    if intent == Intent.CONFIRM and barrier is not None:
        base_conf = min(base_conf, 0.55)

    # Barrier only matters for CANCEL / RESCHEDULE; clear it otherwise.
    if intent not in (Intent.CANCEL, Intent.RESCHEDULE):
        barrier, cue = None, None

    risk = enforce_risk_rule(intent, barrier).value
    reasoning = _build_reasoning(intent, barrier, cue, text)

    # very long ramble penalty
    if len(text) > 600 and intent == Intent.UNCLEAR:
        base_conf = min(base_conf, 0.40)

    ext = Extraction(
        intent=intent,
        barrier=barrier.value if barrier else None,
        risk_level=risk,
        confidence=round(base_conf, 2),
        reasoning=reasoning,
    )
    return LocalExtractionResult(ext, _serialize(ext), injection)


def _build_reasoning(intent: Intent, barrier: Barrier | None, cue: str | None, text: str) -> str:
    if intent == Intent.CONFIRM:
        return "Patient signals attendance (e.g. 'yes', 'coming', 'will be there')."
    if intent == Intent.RESCHEDULE:
        return "Patient asks for a different date or time."
    if intent == Intent.CANCEL and barrier:
        return f"Patient is cancelling; barrier inferred from phrase '{cue}'."
    if intent == Intent.CANCEL:
        return "Patient indicates they will not attend, no specific barrier mentioned."
    return "Message is ambiguous, contradictory, or off-topic — no clear intent."


def _serialize(ext: Extraction) -> str:
    """For storage parity with the LLM path, build a JSON-shaped 'raw' string."""
    import json
    return json.dumps(ext.model_dump(), ensure_ascii=False)
