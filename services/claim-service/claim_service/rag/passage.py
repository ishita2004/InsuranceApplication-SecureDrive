"""A retrieved passage. Framework-free so the AI agent layer can use it without importing persistence."""

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: str
    source_id: str
    title: str
    section: str
    version: str
    effective_date: date
    text: str
    score: float
