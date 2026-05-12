# Assignment mapping — 9 stages → artefacts

| Stage | Topic                                  | Where it lives                                                       |
|------:|----------------------------------------|----------------------------------------------------------------------|
| 1     | Problem selection & justification      | `docs/case_study.pdf` (slides 1–4)                                   |
| 2     | Problem decomposition & planning       | `docs/case_study.pdf` (slides 5–7); `project.md` § Architecture      |
| 3     | Initial prompt design                  | `prompts/v1_naive.txt`, `v2_structured.txt`, `v3_role_based.txt`     |
| 4     | Iterative prompt development           | `prompts/v4_refined.txt` (few-shot, enums, injection clause)         |
| 5     | Critical evaluation                    | `eval/run_eval.py` → `eval/results/summary_*.csv`                    |
| 6     | Risk, bias, security                   | `eval/risk_suite.py` → `eval/results/risk_*.json`                    |
| 7     | Integration & deployment               | `backend/`, `frontend/`, runs on localhost:8000                      |
| 8     | Human vs AI reasoning                  | `frontend/dashboard.html` — HIGH-risk goes to a human; AI never replies to patient |
| 9     | Reflection                             | Written AFTER running `eval/` — placeholder section below            |

## Stage 9 — Reflection (fill in after running the eval)

- Which prompt won, and by how much?
- Which categories did v4 still get wrong?
- What did the risk suite catch that the accuracy eval missed?
- What is the smallest change that would meaningfully improve v4?
- What can the LLM *not* do here that the ASHA worker *can*?
