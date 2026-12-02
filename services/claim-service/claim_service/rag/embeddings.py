"""Embedding port and the default local embedder.

The embedding provider is an open choice (skill.md §13). `HashingEmbedder` is a deterministic, dependency-free
default: it hashes word unigrams and bigrams into a fixed-size, L2-normalised vector. It needs no network or
credentials, so CI and local runs are reproducible. A hosted embedding model can replace it by implementing `Embedder`
and re-ingesting (vectors are tagged with the embedder's `model_id`, so mixed vectors are never compared).
"""

import hashlib
import itertools
import math
import re
from collections import Counter
from typing import Protocol

STOPWORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "been", "before", "but", "by", "can", "could", "do", "does", "for",
    "from", "had", "has", "have", "how", "i", "if", "in", "into", "is", "it", "its", "may", "me", "must", "my", "no",
    "not", "of", "on", "or", "our", "should", "so", "than", "that", "the", "their", "them", "then", "there", "these",
    "this", "those", "to", "up", "was", "we", "what", "when", "where", "which", "while", "who", "why", "will",
    "with", "would", "you", "your",
})
_TOKEN = re.compile(r"[a-z0-9₹]+(?:[.,][0-9]+)*")


class Embedder(Protocol):
    model_id: str

    def embed(self, text: str) -> list[float]: ...


_SUFFIXES = (
    "ations", "ation", "ating", "ated", "ates", "ate", "ments", "ment", "ions", "ion", "ings", "ing", "ies", "ied",
    "als", "al", "ed", "es", "e", "s",
)


def _stem(token: str) -> str:
    """Light suffix stripping so approve/approved/approval and calculate/calculation share a feature."""
    for suffix in _SUFFIXES:
        if len(token) > len(suffix) + 3 and token.endswith(suffix):
            return token[: -len(suffix)] + ("y" if suffix in ("ies", "ied") else "")
    return token


def tokens(text: str) -> list[str]:
    cleaned = text.lower().replace("_", " ")
    return [_stem(t.replace(",", "")) for t in _TOKEN.findall(cleaned) if t not in STOPWORDS]


class HashingEmbedder:
    def __init__(self, dimensions: int = 4096) -> None:
        self.dimensions = dimensions
        self.model_id = f"hashing-v1-{dimensions}"

    def _bucket(self, feature: str) -> tuple[int, float]:
        digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
        value = int.from_bytes(digest, "big")
        return value % self.dimensions, 1.0 if (value >> 63) & 1 else -1.0

    def embed(self, text: str) -> list[float]:
        words = tokens(text)
        features = Counter(words)
        features.update(f"{a} {b}" for a, b in itertools.pairwise(words))
        vector = [0.0] * self.dimensions
        for feature, count in features.items():
            index, sign = self._bucket(feature)
            weight = (1.0 + math.log(count)) * (1.5 if " " in feature else 1.0)
            vector[index] += sign * weight
        norm = math.sqrt(sum(v * v for v in vector))
        return [v / norm for v in vector] if norm else vector


def cosine(a: list[float], b: list[float]) -> float:
    """Both vectors are L2-normalised, so the dot product is the cosine similarity."""
    return sum(x * y for x, y in zip(a, b, strict=True))
