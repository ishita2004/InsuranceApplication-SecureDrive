# Adjuster Copilot Agent

| Item | Value |
|---|---|
| Owner | fraud-ai-engineer |
| Service | claim-service (`claim_service.ai.adjuster_copilot`) |
| Trigger | `POST /api/v1/assistant/ask` (ADJUSTER / ADMIN only) |
| Mode | `AI_PROVIDER=rules` (default, extractive) or `anthropic` (Claude writes the answer) |
| Retrieval | `claim_service.rag` — knowledge index separate from claim.db |
| Spec | BR-CLM-018 … BR-CLM-025, skill.md §13 (RAG) |

## Purpose
Answer adjusters' questions about approved policy wording, claims procedures and internal guidance, with citations, so
they don't have to search documents by hand. It never decides a claim.

## Input (`CopilotInput`)
| Field | Notes |
|---|---|
| question | staff question, 5–1000 chars |
| passages | chunks returned by the retriever at or above `RAG_MIN_SCORE` (already filtered by scope, product, version) |
| claim_context | optional, minimal facts of one claim: status, damage_category, claimed_amount_inr, FIR provided/uploaded, fraud_review_required |

## Output (`CopilotAnswer`)
| Field | Notes |
|---|---|
| answer | text; statements cited as `[1]`, `[2]` matching the order of `citations` |
| supported | false when no passage supports an answer |
| citations | retrieved passages actually used (subset of the input passages) |
| source | `rules` or `llm` |
| latency_ms, cost_usd | telemetry for the eval harness |

## Algorithm
1. **No passages** ⇒ fixed "not enough support" answer, `supported=false`, no LLM call (BR-CLM-021).
2. **Rules mode** (default): from the top 3 passages, take up to 2 sentences each that share the most terms with the
   question; cite each passage used. Deterministic, zero cost.
3. **LLM mode**: prompt in `prompt.md`; passages labelled `P1…Pn`; structured output `LLMAnswer`.
4. **Guards** (BR-CLM-022): refusal, API error or schema failure ⇒ rules answer and `ai.fallback` log. A citation id not
   in the input, or a supported answer with no citations ⇒ rules answer (logged as ungrounded). `supported=false` from
   the model ⇒ the fixed no-support answer with no citations.

## Safety
- Passages, question and claim context are wrapped in tags and treated as data; tag look-alikes are stripped.
- The claim description is not sent (customer free text, may contain personal data).
- Read-only: the agent has no access to repositories, HTTP clients or the event bus.

## Evaluation
`evaluation-dataset.json` holds staff questions against the sample corpus in `knowledge/`, with the source that must be
cited, plus out-of-scope questions that must be refused. Gates are in `tests/ai-evals/eval_harness.py`.
