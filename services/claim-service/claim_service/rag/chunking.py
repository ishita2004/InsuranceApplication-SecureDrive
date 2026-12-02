"""Parse approved knowledge documents and split them into citable chunks (BR-CLM-019).

A document is Markdown (or plain text) with a front-matter header. Chunks never cross a `##` section boundary, so every
chunk can be cited by document, section and version.
"""

import re
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

MAX_CHUNK_CHARS = 900
MIN_CHUNK_CHARS = 40


class KnowledgeScope(StrEnum):
    STAFF = "STAFF"   # adjusters and admins
    ADMIN = "ADMIN"   # admins only


class Product(StrEnum):
    ALL = "ALL"
    CAR = "CAR"
    TWO_WHEELER = "TWO_WHEELER"


class InvalidKnowledgeDocument(ValueError):
    """The file is not an approved knowledge document; ingestion skips it with this reason."""


@dataclass(frozen=True)
class SourceMetadata:
    source_id: str
    title: str
    version: str
    effective_date: date
    product: Product
    scope: KnowledgeScope


@dataclass(frozen=True)
class ParsedDocument:
    metadata: SourceMetadata
    body: str


@dataclass(frozen=True)
class Chunk:
    ordinal: int
    section: str
    text: str


_FRONT_MATTER = re.compile(r"\A---\s*\n(?P<head>.*?)\n---\s*\n(?P<body>.*)\Z", re.DOTALL)
_SOURCE_ID = re.compile(r"^[a-z0-9][a-z0-9-]{1,79}$")
REQUIRED_KEYS = ("source_id", "title", "version", "effective_date", "product", "scope", "approved")


def parse_document(text: str) -> ParsedDocument:
    match = _FRONT_MATTER.match(text.replace("\r\n", "\n").lstrip("﻿"))
    if not match:
        raise InvalidKnowledgeDocument("missing front matter")
    fields: dict[str, str] = {}
    for line in match.group("head").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            key, sep, value = line.partition(":")
            if not sep:
                raise InvalidKnowledgeDocument(f"bad front-matter line: {line!r}")
            fields[key.strip().lower()] = value.strip()
    missing = [k for k in REQUIRED_KEYS if not fields.get(k)]
    if missing:
        raise InvalidKnowledgeDocument(f"missing front-matter keys: {', '.join(missing)}")
    if fields["approved"].lower() != "true":
        raise InvalidKnowledgeDocument("not approved")
    if not _SOURCE_ID.match(fields["source_id"]):
        raise InvalidKnowledgeDocument("source_id must be lowercase letters, digits and hyphens")
    try:
        metadata = SourceMetadata(
            source_id=fields["source_id"], title=fields["title"][:200], version=fields["version"][:40],
            effective_date=date.fromisoformat(fields["effective_date"]),
            product=Product(fields["product"].upper()), scope=KnowledgeScope(fields["scope"].upper()),
        )
    except ValueError as exc:
        raise InvalidKnowledgeDocument(f"invalid front-matter value: {exc}") from exc
    body = match.group("body").strip()
    if len(body) < MIN_CHUNK_CHARS:
        raise InvalidKnowledgeDocument("document has no content")
    return ParsedDocument(metadata, body)


def _sections(body: str, default: str) -> list[tuple[str, str]]:
    sections: list[tuple[str, list[str]]] = [(default, [])]
    for line in body.splitlines():
        heading = re.match(r"^##\s+(.+?)\s*#*\s*$", line)
        if heading:
            sections.append((heading.group(1).strip(), []))
        elif not re.match(r"^#\s+", line):  # the document title is already in the metadata
            sections[-1][1].append(line)
    return [(name, "\n".join(lines).strip()) for name, lines in sections if "\n".join(lines).strip()]


def _split_long(text: str) -> list[str]:
    """Packs paragraphs (then sentences) into pieces of at most MAX_CHUNK_CHARS."""
    units: list[str] = []
    for paragraph in re.split(r"\n\s*\n", text):
        paragraph = " ".join(paragraph.split())
        if len(paragraph) <= MAX_CHUNK_CHARS:
            units.append(paragraph)
        else:
            units.extend(s for s in re.split(r"(?<=[.!?])\s+", paragraph) if s)
    pieces: list[str] = []
    current = ""
    for unit in units:
        candidate = f"{current} {unit}".strip()
        if current and len(candidate) > MAX_CHUNK_CHARS:
            pieces.append(current)
            current = unit[:MAX_CHUNK_CHARS]
        else:
            current = candidate[:MAX_CHUNK_CHARS] if not current else candidate
    if current:
        pieces.append(current)
    return pieces


def chunk_document(document: ParsedDocument) -> list[Chunk]:
    chunks: list[Chunk] = []
    for section, text in _sections(document.body, default="Overview"):
        for piece in _split_long(text):
            if len(piece) >= MIN_CHUNK_CHARS:
                chunks.append(Chunk(len(chunks), section[:200], piece))
    return chunks
