"""Thin wrapper around the Anthropic SDK. Single concern: send a prompt, get text back."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from anthropic import Anthropic
from dotenv import load_dotenv

load_dotenv()

PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"
DEFAULT_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-5")


@lru_cache(maxsize=1)
def _client() -> Anthropic:
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError(
            "ANTHROPIC_API_KEY is not set. Copy .env.example to .env and fill it in."
        )
    return Anthropic(api_key=api_key)


@lru_cache(maxsize=8)
def load_prompt_template(version: str) -> str:
    path = PROMPTS_DIR / f"{version}.txt"
    if not path.exists():
        raise FileNotFoundError(f"Prompt template not found: {path}")
    return path.read_text(encoding="utf-8")


def render(version: str, message: str) -> str:
    return load_prompt_template(version).replace("{message}", message)


def complete(prompt: str, *, model: str = DEFAULT_MODEL, max_tokens: int = 400) -> str:
    """Send a single user-turn prompt, return the assistant's text."""
    resp = _client().messages.create(
        model=model,
        max_tokens=max_tokens,
        messages=[{"role": "user", "content": prompt}],
    )
    parts = [b.text for b in resp.content if getattr(b, "type", None) == "text"]
    return "".join(parts).strip()
