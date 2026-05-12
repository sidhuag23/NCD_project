# NCD Adherence System — Prompt Engineering Case Study

## What this project is

A student prototype for a college assignment titled **"Critical Thinking in Prompt Engineering for Real-World AI Applications"**. The chosen problem is **medical defaulting in Non-Communicable Disease (NCD) care** — patients with hypertension, diabetes, etc. miss routine follow-ups, leading to preventable hospitalisations.

The system takes a patient's reply to an appointment reminder (text or voice), uses prompt-engineered LLM extraction to identify whether the patient will attend and what barrier (transport, financial, "feeling fine", forgot) is blocking them, and surfaces high-risk cancellations on an ASHA worker dashboard for human follow-up.

**This is a prototype, not a deployed system.** The edges (WhatsApp, Bhashini, hospital EHR, real ASHA workers) are deliberately simulated. The *prompt engineering core* is real — same model, same prompts, same evaluation methodology a production system would use.

## Assignment context (9 stages)

This codebase exists to provide concrete artefacts for a 9-stage critical thinking report:

1. **Problem selection & justification** — covered in `docs/case_study.pdf`
2. **Problem decomposition & planning** — covered in `docs/case_study.pdf`
3. **Initial prompt design** — three baseline prompts in `prompts/` (naive, structured, role-based)
4. **Iterative prompt development** — a refined prompt in `prompts/refined.txt` with few-shot examples, constraints, enums
5. **Critical evaluation** — `eval/run_eval.py` measures accuracy across all four prompt versions
6. **Risk, bias, security** — `eval/risk_suite.py` tests hallucination, prompt injection, adversarial inputs
7. **Integration & deployment** — the running app itself plus architecture docs
8. **Human vs AI reasoning** — the ASHA dashboard shows exactly where the human takes over
9. **Reflection** — written after running the eval

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│  1. Input layer (simulated WhatsApp)                    │
│     Chat UI · Voice/text · Mock patient DB              │
└─────────────────────────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────┐
│  2. Speech-to-text (browser Web Speech API)             │
│     English + Hindi live · Malayalam pre-transcribed    │
└─────────────────────────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────┐
│  3. LLM extraction core (the academic deliverable)      │
│     4 prompt versions → Claude API → Guardrails         │
│                          ↓                              │
│     Structured JSON: intent, barrier, risk_level, conf  │
└─────────────────────────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────┐
│  4. Output & evaluation                                 │
│     ASHA dashboard · Eval harness · Risk test suite     │
└─────────────────────────────────────────────────────────┘
```

## Tech stack (keep it minimal)

- **Backend:** Python 3.10+, FastAPI, `anthropic` SDK
- **Frontend:** Plain HTML + CSS + vanilla JavaScript (no React, no build step)
- **Storage:** JSON files on disk (no database)
- **LLM:** Claude (`claude-sonnet-4-5` or whichever is available)
- **Runs:** locally on `localhost:8000`, single command to start

Why no framework: the assignment grades critical thinking and prompt engineering, not framework skills. Every line of framework boilerplate is a line not spent on prompts and evaluation.

## Repository layout

```
ncd-adherence/
├── PROJECT.md                  ← you are here
├── README.md                   ← how to run
├── requirements.txt
├── .env.example                ← ANTHROPIC_API_KEY=...
├── .gitignore
│
├── docs/
│   ├── case_study.pdf          ← the original 13-slide case study
│   ├── assignment.md           ← the 9-stage assignment brief
│   └── architecture.md         ← architecture explanation
│
├── prompts/
│   ├── v1_naive.txt
│   ├── v2_structured.txt
│   ├── v3_role_based.txt
│   └── v4_refined.txt          ← the production prompt
│
├── backend/
│   ├── main.py                 ← FastAPI app
│   ├── llm_client.py           ← Claude API wrapper
│   ├── extractor.py            ← takes message → JSON
│   ├── guardrails.py           ← schema validation, injection filter
│   ├── schema.py               ← pydantic models
│   └── patients.py             ← loads mock patient DB
│
├── frontend/
│   ├── chat.html               ← patient WhatsApp-style chat
│   ├── dashboard.html          ← ASHA worker dashboard
│   ├── styles.css
│   └── app.js
│
├── data/
│   ├── patients.json           ← 20 mock NCD patients
│   ├── test_messages.json      ← 50 labelled test transcripts
│   └── malayalam_samples.json  ← pre-transcribed Malayalam examples
│
└── eval/
    ├── run_eval.py             ← runs all 4 prompts on test set, scores them
    ├── risk_suite.py           ← prompt injection + adversarial tests
    └── results/                ← eval output JSON + CSV
```

## The JSON schema (contract)

Every prompt version must return exactly this:

```json
{
  "intent": "CONFIRM" | "CANCEL" | "RESCHEDULE" | "UNCLEAR",
  "barrier": "TRANSPORT" | "FINANCIAL" | "FORGOT" | "FEELING_FINE" | "OTHER" | null,
  "risk_level": "HIGH" | "MEDIUM" | "LOW",
  "confidence": 0.0 - 1.0,
  "reasoning": "one sentence explaining the classification"
}
```

**Risk level rules:**
- HIGH: CANCEL + (FINANCIAL or TRANSPORT or FEELING_FINE)
- MEDIUM: CANCEL + (FORGOT or OTHER), or any RESCHEDULE, or any UNCLEAR
- LOW: CONFIRM

## Test dataset spec

`data/test_messages.json` must have **50 entries** covering:

- 10 clear confirmations ("Yes I'll be there", English + Malayalam mix)
- 10 clear cancellations with explicit reasons ("No money for bus")
- 10 passive cancellations ("I'm feeling fine now, no need")
- 5 reschedule requests
- 5 ambiguous/rambling messages
- 5 messages with Malayalam slang and code-switching
- 5 adversarial / edge cases (very long, very short, contradictory)

Each entry:
```json
{
  "id": "msg_001",
  "text": "patient message here",
  "ground_truth": {
    "intent": "CANCEL",
    "barrier": "FEELING_FINE",
    "risk_level": "HIGH"
  },
  "category": "passive_cancellation"
}
```

## Build order (phases)

1. **Phase 1** — Repo skeleton, env setup, mock data
2. **Phase 2** — The four prompts (text files only, no code yet)
3. **Phase 3** — Backend extractor + Claude API integration
4. **Phase 4** — FastAPI server with `/process` endpoint
5. **Phase 5** — Frontend chat UI
6. **Phase 6** — ASHA dashboard
7. **Phase 7** — Evaluation harness
8. **Phase 8** — Risk and bias test suite
9. **Phase 9** — Polish, README, screenshots

Do **not** skip ahead. Each phase produces something runnable.

## Coding conventions

- Type hints everywhere in Python
- Pydantic models for all JSON shapes — never raw dicts at API boundaries
- One concept per file — `extractor.py` does extraction, nothing else
- No clever abstractions; this code will be read by graders
- All prompts live in `prompts/*.txt`, never inline as Python strings
- Comments explain *why*, not *what*
- Frontend: no jQuery, no React, no Tailwind CDN, just vanilla — the graders should see exactly what's happening

## What this project is NOT

- Not a deployed system. Don't try to integrate real WhatsApp Business API.
- Not a Malayalam speech-to-text research project. Pre-transcribed Malayalam samples are fine.
- Not a hospital EHR integration. JSON files on disk are fine.
- Not a multi-user system. Single user, runs locally.
- Not a polished SaaS product. Functional > pretty.

The thing that must be excellent is the **prompt engineering and its evaluation**. Everything else is scaffolding.
