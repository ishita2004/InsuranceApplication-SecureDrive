# CLAUDE.md

Read `.claude/context.md` first — it defines the mandatory reading order (skill.md → context/ → docs/ → service specs)
and the SDD workflow. Role-specific agents live in `.claude/agents/`.

Quick commands:

```bash
pip install -r requirements-dev.txt
python -m pytest                      # all tests (unit, integration, contract, ai-evals, performance)
python -m pytest services/claim-service   # one service
ruff check .
python scripts/run_evals.py           # AI evaluation report
```
