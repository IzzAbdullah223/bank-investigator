"""Search in the UAE anti-money-laundering rules, and the check that quotes are real.

Search is by meaning only. We also measured keyword search and both combined, and both were worse (evals/rules_search.py).
"""

import json
import re
from functools import lru_cache
from typing import Annotated

from fastembed import TextEmbedding
from langchain.tools import tool
from pydantic import Field

from .db import query
from .report import RuleQuote

MODEL = "BAAI/bge-small-en-v1.5"  # 67 MB, runs on the processor, free


@lru_cache(maxsize=1)
def model() -> TextEmbedding:
    return TextEmbedding(MODEL, cache_dir=".models")


def embed_texts(texts: list[str]) -> list[list[float]]:
    return [vector.tolist() for vector in model().embed(texts)]


def embed_question(text: str) -> str:
    return str(next(iter(model().query_embed(text))).tolist())


def search_by_meaning(question: str, limit: int) -> list[str]:
    rows = query("SELECT id FROM rules ORDER BY embedding <=> %s::vector LIMIT %s", (embed_question(question), limit))
    return [r["id"] for r in rows]


def find_rules(ids: list[str]) -> dict[str, dict]:
    return {r["id"]: r for r in query("SELECT id, source, url, place, title, page, body FROM rules WHERE id = ANY(%s)", (ids,))}


@tool
def search_rules(
    question: Annotated[str, Field(description="One thing you want to know, in a short plain sentence")],
) -> str:
    """Search the UAE anti-money-laundering rules by meaning. Returns the 5 closest pieces, with their exact text."""
    ids = search_by_meaning(question, 5)
    found = find_rules(ids)
    return json.dumps([{"rule_id": id, "source": found[id]["source"], "place": found[id]["place"],
                        "title": found[id]["title"], "text": found[id]["body"]} for id in ids])


def letters(text: str) -> str:
    """Only letters and digits, so that line breaks, bullets and quote marks do not matter when comparing."""
    return re.sub(r"[^a-z0-9]", "", text.lower())


def checked(quotes: list[RuleQuote]) -> list[dict]:
    """Keep only quotes that really are in the rule they name, and add where to read it."""
    found = find_rules([q.rule_id for q in quotes])
    return [
        q.model_dump() | {k: found[q.rule_id][k] for k in ("source", "place", "title", "page", "url")}
        for q in quotes
        if q.rule_id in found and len(letters(q.quote)) >= 20 and letters(q.quote) in letters(found[q.rule_id]["body"])
    ]
