"""Lexical retrieval (BM25) over reviewed library passages — the RAG retrieval step (PRD §28.2).

Retrieval selects passages; the agent may then ask an LLM to explain them, and
every cited passage id is validated against the retrieved set. When nothing
matches, a coverage gap is returned instead of an answer.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

TOKEN_RE = re.compile(r"[a-z0-9]+")
STOPWORDS = {
    "a", "an", "the", "and", "or", "of", "to", "in", "for", "on", "with", "is", "are", "be", "by", "as", "at", "it", "this",
    "that", "do", "does", "i", "my", "we", "our", "you", "your", "what", "which", "need", "needs", "if", "can", "how",
    "from", "under", "about", "any", "all", "will", "may", "must", "should", "there", "who", "when", "where", "have", "has",
}
SYNONYMS = {
    "licence": ["license", "licensing", "registration"],
    "license": ["licence", "registration"],
    "fssai": ["food", "foscos"],
    "gst": ["tax", "goods", "services"],
    "employee": ["employees", "staff", "persons"],
    "employees": ["employee", "staff", "persons"],
    "staff": ["employees", "persons"],
    "msme": ["udyam"],
    "subsidy": ["scheme", "pmfme"],
    "label": ["labelling", "packaged", "declarations"],
    "labels": ["labelling", "packaged", "declarations"],
    "shop": ["establishment", "establishments", "shops"],
    "trade": ["municipal", "licence"],
    "bakery": ["food", "bakery"],
}


def tokenize(text: str) -> list[str]:
    tokens = [t for t in TOKEN_RE.findall((text or "").lower()) if t not in STOPWORDS and len(t) > 1]
    return tokens


def expand(tokens: Iterable[str]) -> list[str]:
    result = []
    for token in tokens:
        result.append(token)
        result.extend(SYNONYMS.get(token, []))
    return result


@dataclass
class Document:
    doc_id: str
    text: str
    meta: dict[str, Any]


class BM25Index:
    def __init__(self, documents: list[Document], k1: float = 1.4, b: float = 0.75):
        self.documents = documents
        self.k1 = k1
        self.b = b
        self.doc_tokens = [tokenize(d.text) for d in documents]
        self.doc_freqs = [Counter(tokens) for tokens in self.doc_tokens]
        self.avgdl = (sum(len(t) for t in self.doc_tokens) / len(self.doc_tokens)) if documents else 0.0
        df: Counter[str] = Counter()
        for tokens in self.doc_tokens:
            df.update(set(tokens))
        n = len(documents)
        self.idf = {term: math.log(1 + (n - freq + 0.5) / (freq + 0.5)) for term, freq in df.items()}

    def search(self, query: str, k: int = 5, min_score: float = 0.3) -> list[tuple[Document, float]]:
        query_terms = expand(tokenize(query))
        if not query_terms or not self.documents:
            return []
        scored = []
        for index, freqs in enumerate(self.doc_freqs):
            length = len(self.doc_tokens[index]) or 1
            score = 0.0
            for term in query_terms:
                if term not in freqs:
                    continue
                tf = freqs[term]
                idf = self.idf.get(term, 0.0)
                score += idf * (tf * (self.k1 + 1)) / (tf + self.k1 * (1 - self.b + self.b * length / (self.avgdl or 1)))
            if score >= min_score:
                scored.append((self.documents[index], round(score, 4)))
        scored.sort(key=lambda item: item[1], reverse=True)
        return scored[:k]


def entry_matches_scope(entry: dict[str, Any], *, activity: str | None, state: str | None, country: str | None) -> bool:
    activities = entry.get("activities") or ["*"]
    if activity and "*" not in activities and activity not in activities:
        return False
    if entry.get("country") and country and entry["country"] != country:
        return False
    if entry.get("state") and state and entry["state"] != state:
        return False
    return True
