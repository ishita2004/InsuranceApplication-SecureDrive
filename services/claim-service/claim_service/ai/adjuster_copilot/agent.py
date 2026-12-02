"""Adjuster Copilot Agent — see agent.md in this folder.

Answers staff questions from retrieved, approved passages only. Rules mode (default) builds an extractive answer by
quoting the most relevant sentences; with an LLM client, Claude writes the answer. Either way every citation must point
to a retrieved passage (BR-CLM-022). Any LLM failure, refusal or citation outside the retrieved set falls back to the
extractive answer, which is always cited.
"""

import logging
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import BaseModel, Field

from claim_service.rag.embeddings import tokens
from claim_service.rag.passage import RetrievedChunk
from insurance_shared.ai import LLMClient, load_prompt_sections

logger = logging.getLogger(__name__)

PROMPT_PATH = Path(__file__).with_name("prompt.md")
NO_SUPPORT_ANSWER = (
    "I couldn't find support for this in the approved knowledge sources, so I can't answer it. "
    "Check the policy wording or ask a senior adjuster."
)
MAX_EXTRACT_PASSAGES = 3
MAX_SENTENCES_PER_PASSAGE = 2


@dataclass(frozen=True)
class CopilotInput:
    question: str
    passages: list[RetrievedChunk]
    claim_context: dict[str, str] | None = None


class LLMAnswer(BaseModel):
    """Schema Claude must return (structured output)."""

    supported: bool
    answer: str = Field(max_length=1500)
    citations: list[str] = Field(description="Passage ids such as P1, P2 that support the answer")


@dataclass
class CopilotAnswer:
    answer: str
    supported: bool
    citations: list[RetrievedChunk]
    source: str  # rules | llm
    latency_ms: float = 0.0
    cost_usd: float = 0.0
    hallucinated_citations: list[str] = field(default_factory=list)


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def extractive_answer(question: str, passages: list[RetrievedChunk]) -> CopilotAnswer:
    """Deterministic answer: the passages' sentences that share the most terms with the question, each cited."""
    if not passages:
        return CopilotAnswer(NO_SUPPORT_ANSWER, False, [], "rules")
    wanted = set(tokens(question))
    used: list[RetrievedChunk] = []
    parts: list[str] = []
    for passage in passages[:MAX_EXTRACT_PASSAGES]:
        sentences = _sentences(passage.text)
        ranked = sorted(range(len(sentences)), key=lambda i: (-len(wanted & set(tokens(sentences[i]))), i))
        chosen = [i for i in ranked[:MAX_SENTENCES_PER_PASSAGE] if wanted & set(tokens(sentences[i]))]
        if not chosen and used:
            continue
        chosen = sorted(chosen or ranked[:1])
        used.append(passage)
        parts.append(" ".join(sentences[i] for i in chosen) + f" [{len(used)}]")
    return CopilotAnswer("From the approved guidance: " + " ".join(parts), True, used, "rules")


class AdjusterCopilotAgent:
    def __init__(self, llm: LLMClient | None = None) -> None:
        self.llm = llm
        self._prompt = load_prompt_sections(PROMPT_PATH) if llm else {}

    def answer(self, data: CopilotInput) -> CopilotAnswer:
        started = time.perf_counter()
        if not data.passages:
            result = CopilotAnswer(NO_SUPPORT_ANSWER, False, [], "rules")  # BR-CLM-021: no LLM call
        elif self.llm is None:
            result = extractive_answer(data.question, data.passages)
        else:
            result = self._llm_answer(data)
        result.latency_ms = round((time.perf_counter() - started) * 1000, 3)
        logger.info("ai.copilot_answered", extra={
            "supported": result.supported, "source": result.source, "citations": [c.chunk_id for c in result.citations],
            "latency_ms": result.latency_ms, "cost_usd": result.cost_usd,
        })
        return result

    def _llm_answer(self, data: CopilotInput) -> CopilotAnswer:
        if self.llm is None:
            return extractive_answer(data.question, data.passages)
        labelled = {f"P{i}": p for i, p in enumerate(data.passages, start=1)}
        user = self._prompt["user template"].format(
            question=_strip_tags(data.question),
            claim_context=_format_context(data.claim_context),
            passages="\n".join(
                f'<passage id="{pid}" source="{p.title}" section="{p.section}" version="{p.version}">\n'
                f"{_strip_tags(p.text)}\n</passage>" for pid, p in labelled.items()
            ),
        )
        response = self.llm.structured(self._prompt["system"], user, LLMAnswer)
        cost = response.usage.cost_usd(response.model)
        output = response.output
        if not response.ok or output is None:
            logger.warning("ai.fallback", extra={"agent": "adjuster_copilot", "refused": response.refused,
                                                 "error": response.error})
            return _with_cost(extractive_answer(data.question, data.passages), cost)
        if not output.supported:
            return CopilotAnswer(NO_SUPPORT_ANSWER, False, [], "llm", cost_usd=cost)
        unknown = [c for c in output.citations if c not in labelled]
        cited = [labelled[c] for c in dict.fromkeys(output.citations) if c in labelled]
        if unknown or not cited:
            # BR-CLM-022: a citation that was not retrieved means the answer is not grounded.
            logger.warning("ai.fallback", extra={"agent": "adjuster_copilot", "reason": "ungrounded_citations",
                                                 "unknown": unknown})
            fallback = _with_cost(extractive_answer(data.question, data.passages), cost)
            fallback.hallucinated_citations = unknown
            return fallback
        answer = output.answer
        for number, pid in enumerate(dict.fromkeys(c for c in output.citations if c in labelled), start=1):
            answer = answer.replace(f"[{pid}]", f"[{number}]")
        return CopilotAnswer(answer, True, cited, "llm", cost_usd=cost)


def _with_cost(answer: CopilotAnswer, cost: float) -> CopilotAnswer:
    answer.cost_usd = cost
    return answer


def _strip_tags(text: str) -> str:
    return re.sub(r"</?(passage|question|claim_context)[^>]*>", "", text, flags=re.IGNORECASE)


def _format_context(context: dict[str, str] | None) -> str:
    if not context:
        return "none"
    return "\n".join(f"{key}: {_strip_tags(value)}" for key, value in context.items())
