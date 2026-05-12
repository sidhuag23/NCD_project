"""Message -> Extraction. Tries the LLM first; falls back to the local rule-based
classifier when the API is unavailable (no credit, no key, no network)."""
from __future__ import annotations

from dataclasses import dataclass

from anthropic import APIConnectionError, APIStatusError, AuthenticationError

from . import llm_client, local_extractor
from .guardrails import detect_injection, parse_and_validate
from .schema import Extraction


@dataclass
class ExtractionResult:
    extraction: Extraction
    raw_model_text: str
    prompt_version: str
    injection_suspected: bool
    engine: str                # "api" or "local"
    fallback_reason: str | None  # set when we fell back from api to local


# When the API call fails with one of these, we consider the API unusable for
# this request and fall back to the local classifier instead of erroring.
_FALLBACK_EXCEPTIONS = (AuthenticationError, APIConnectionError)


def _looks_like_billing_error(exc: APIStatusError) -> bool:
    msg = str(exc).lower()
    return "credit" in msg or "billing" in msg or "quota" in msg


def extract(message: str, prompt_version: str = "v4_refined", *,
            force_engine: str | None = None) -> ExtractionResult:
    """force_engine='local' skips the API call entirely; 'api' disables fallback."""
    injection = detect_injection(message)

    if force_engine == "local":
        local = local_extractor.classify(message)
        return ExtractionResult(local.extraction, local.raw_model_text, prompt_version,
                                injection, engine="local", fallback_reason="forced")

    # try API first
    try:
        prompt = llm_client.render(prompt_version, message)
        raw = llm_client.complete(prompt)
        extraction, _ = parse_and_validate(raw)
        return ExtractionResult(extraction, raw, prompt_version, injection,
                                engine="api", fallback_reason=None)
    except _FALLBACK_EXCEPTIONS as exc:
        if force_engine == "api":
            raise
        reason = f"api unavailable: {type(exc).__name__}"
    except APIStatusError as exc:
        if force_engine == "api":
            raise
        if not _looks_like_billing_error(exc):
            raise
        reason = "api billing/credit error"
    except RuntimeError as exc:
        if force_engine == "api":
            raise
        # llm_client raises this when ANTHROPIC_API_KEY is unset
        reason = "api key not configured"

    # fall back
    local = local_extractor.classify(message)
    return ExtractionResult(local.extraction, local.raw_model_text, prompt_version,
                            injection, engine="local", fallback_reason=reason)
