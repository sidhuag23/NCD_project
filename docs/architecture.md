# Architecture

## End-to-end flow

```
patient phone ──► simulated WhatsApp UI (chat.html)
                       │
                       │  POST /api/process { patient_id, message, prompt_version }
                       ▼
                  FastAPI (backend/main.py)
                       │
                       ▼
              backend/extractor.py
                       │
                       ├──► backend/llm_client.py ──► Claude API
                       │       (renders prompts/<version>.txt)
                       │
                       ├──► backend/guardrails.py
                       │       · strips code fences
                       │       · parses JSON
                       │       · validates with pydantic (backend/schema.py)
                       │       · enforces deterministic risk rule
                       │
                       └──► backend/storage.py
                               · appends to data/interactions.json
                       │
                       ▼
               JSON Extraction { intent, barrier, risk_level, confidence, reasoning }
                       │
                       ├──► chat.html — patient sees a "system" bubble with the classification
                       └──► dashboard.html — ASHA worker sees a sortable / filterable list
```

## Why this shape

- **The LLM is one component, not the system.** Prompt rendering, JSON parsing, schema
  validation, and deterministic risk mapping are kept out of the model so the auditable
  bits remain auditable.
- **Risk level is enforced in code, not trusted from the model.** `guardrails.enforce_risk_rule`
  is the source of truth — the model may suggest a risk_level, but we override it with the
  rule from `project.md`. This is the line where critical-thinking review actually changes
  behaviour.
- **Prompts live in `prompts/*.txt`.** Easy to diff, easy to A/B, easy for a grader to read
  without scrolling through Python.
- **Storage is a single JSON file** because the dashboard's worst case is 50 entries from a
  demo session, not a real workload.

## Where the human takes over

The dashboard surfaces every HIGH-risk extraction and offers a "Mark contacted" button.
Marking moves the interaction out of the "Needs follow-up" filter. **The LLM never sends a
message back to the patient.** A human ASHA worker is the only entity that contacts the
patient — this is by design and is the answer to assignment stage 8 (human vs AI reasoning).

## What is simulated vs real

| Component                  | Status     | Notes                                                     |
|----------------------------|------------|-----------------------------------------------------------|
| WhatsApp messaging         | Simulated  | A chat UI mimics WhatsApp; no Business API integration    |
| Speech-to-text (en, hi)    | Real       | Browser Web Speech API                                    |
| Speech-to-text (Malayalam) | Pre-recorded | Browser support is unreliable; we ship 5 transcripts    |
| LLM extraction             | Real       | Calls Claude API with our 4 prompts                       |
| Guardrails                 | Real       | Regex injection detection + schema validation             |
| ASHA dashboard             | Real (UI)  | Functional; backed by JSON storage                        |
| Patient EHR                | Simulated  | `data/patients.json` with 20 mock records                 |
| Evaluation                 | Real       | `eval/run_eval.py` over 50 labelled messages              |
