# NCD Adherence System

Prompt-engineering case study for NCD (Non-Communicable Disease) appointment adherence. Patient replies to a reminder are classified by a Claude-powered extractor; high-risk cancellations surface on an ASHA worker dashboard for human follow-up.

See `project.md` for the full assignment context and architecture.

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# put your ANTHROPIC_API_KEY in .env

uvicorn backend.main:app --reload --port 8000
```

Then open:

- Patient chat:  http://localhost:8000/
- ASHA dashboard: http://localhost:8000/dashboard

## Running the evaluation

```bash
python -m eval.run_eval        # accuracy across all 4 prompts
python -m eval.risk_suite      # injection + adversarial tests
```

Results are written to `eval/results/`.

## Layout

See `project.md` § Repository layout.
