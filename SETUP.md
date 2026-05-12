# How to run this project on another system

A step-by-step guide to clone, configure, and run the NCD Adherence System
end-to-end on a fresh machine (Linux, macOS, or Windows).

---

## 1. Prerequisites

| Tool       | Version       | Check command          |
| ---------- | ------------- | ---------------------- |
| Python     | 3.10 or newer | `python3 --version`    |
| pip        | 22+           | `pip --version`        |
| git        | any           | `git --version`        |
| Web browser | any modern   | —                      |

**An Anthropic API key is NOT required.** The app ships with a built-in
rule-based classifier (`backend/local_extractor.py`) that runs entirely
offline. If a key is configured the system uses Claude; if not, it
transparently falls back to the local classifier — chat, dashboard, and
eval all work either way.

---

## 2. Get the code

If the project is in a git repository:

```bash
git clone <your-repo-url> CT_project
cd CT_project
```

Otherwise just copy the `CT_project/` folder onto the target machine and
`cd` into it.

Sanity check — the directory should contain:

```
backend/  frontend/  eval/  data/  prompts/  docs/
requirements.txt  README.md  project.md  .env.example
```

---

## 3. Create a virtual environment

**Linux / macOS:**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

**Windows (PowerShell):**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

You should now see `(.venv)` in your shell prompt.

---

## 4. Install Python dependencies

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

This installs:

- `anthropic`       — Claude API client
- `fastapi`         — HTTP server framework
- `uvicorn[standard]` — ASGI server with auto-reload
- `pydantic`        — schema validation
- `python-dotenv`   — loads `.env` into env vars

No Node.js, npm, or database is required. The frontend is plain HTML/CSS/JS
served directly by FastAPI, and interactions are persisted to
`data/interactions.json`.

---

## 5. Configure environment variables (OPTIONAL — skip if you have no API key)

**If you do not have an Anthropic API key, skip this step entirely.**
The server will start, detect the missing key, and use the local rule-based
classifier for every request. You will see `engine: local` in the dashboard
rows — that is expected.

If you *do* have a key:

```bash
cp .env.example .env          # Linux/macOS
copy .env.example .env        # Windows
```

Open `.env` and fill in:

```
ANTHROPIC_API_KEY=sk-ant-...your-key-here...
ANTHROPIC_MODEL=claude-sonnet-4-5
```

You can change `ANTHROPIC_MODEL` to any Claude model your key has access to.

> Note: `.env` and `key.txt` are in `.gitignore`, so secrets never leave your
> machine. A fresh clone on another system will not contain a key — that is
> the intended default.

---

## 6. Run the server

```bash
uvicorn backend.main:app --reload --port 8000
```

Wait for the line `Uvicorn running on http://127.0.0.1:8000`.

Then open in your browser:

- Patient chat UI:   http://localhost:8000/
- ASHA dashboard:    http://localhost:8000/dashboard
- API docs (Swagger): http://localhost:8000/docs

Send a message from the chat page — it should appear on the dashboard. If the
risk level is HIGH it will be flagged for human follow-up.

---

## 7. Run the evaluation suites (optional)

From the project root, with the venv activated:

```bash
# No API key? Use this — runs entirely offline against the local classifier
python -m eval.run_eval --engine local

# With an API key — accuracy across all 4 prompt versions
python -m eval.run_eval

# Quick smoke test — only 5 messages
python -m eval.run_eval --limit 5

# Injection + adversarial + fairness suite (requires API key)
python -m eval.risk_suite
```

`risk_suite.py` only exercises the LLM path, so without a key use
`run_eval.py --engine local` to validate behaviour.

Results land in `eval/results/` as JSON + CSV files (timestamped).

---

## 8. Common problems

| Symptom                                            | Fix                                                                                                  |
| -------------------------------------------------- | ---------------------------------------------------------------------------------------------------- |
| `ANTHROPIC_API_KEY is not set` warning             | Safe to ignore — the system auto-falls-back to the local classifier. Only set a key if you want the LLM path. |
| `ModuleNotFoundError: No module named 'backend'`   | Run commands from the project root, not from inside `backend/` or `eval/`.                           |
| `Address already in use` on port 8000              | Use a different port: `uvicorn backend.main:app --port 8001`.                                        |
| API returns 502 with "billing" / "credit"          | Your Anthropic account is out of credit. The app will auto-fallback to the local classifier.         |
| Dashboard is empty                                 | Send at least one message from `/` first — `data/interactions.json` is created on the first request. |
| Windows: `Activate.ps1` blocked by execution policy| Run: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`                                            |

---

## 9. Stopping & cleaning up

- Stop the server: press `Ctrl+C` in the terminal running uvicorn.
- Deactivate the venv: `deactivate`.
- To reset all stored interactions: delete `data/interactions.json` (it will be
  recreated on the next message).

---

## 10. File layout reference

```
CT_project/
├── backend/             # FastAPI app + extractor + guardrails
│   ├── main.py          # entrypoint:  uvicorn backend.main:app
│   ├── extractor.py     # LLM-first, falls back to local_extractor
│   ├── local_extractor.py  # rule-based offline classifier
│   ├── llm_client.py    # thin Anthropic SDK wrapper
│   ├── guardrails.py    # injection detection + JSON validation
│   ├── schema.py        # pydantic models (Intent / Barrier / RiskLevel)
│   ├── storage.py       # JSON-file interaction log
│   └── patients.py      # mock patient lookup
├── frontend/            # static HTML/CSS/JS served by FastAPI
├── eval/                # accuracy + risk evaluation scripts
├── data/                # patients.json, test_messages.json, etc.
├── prompts/             # v1..v4 prompt templates
├── docs/                # architecture + assignment notes
├── requirements.txt     # Python deps (this file's companion)
└── .env.example         # copy to .env and fill in your API key
```
