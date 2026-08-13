from __future__ import annotations

import json
import re
from functools import lru_cache
from typing import Any

from qiutou.paths import LEXICON_PATH


@lru_cache(maxsize=1)
def load_lexicon() -> dict[str, list[str]]:
    data = json.loads(LEXICON_PATH.read_text(encoding="utf-8"))
    return {k: list(v) for k, v in data.items()}


def _norm(text: str) -> str:
    return text.replace("\u3000", " ").replace("\xa0", " ")


def _contains(haystack: str, term: str) -> bool:
    if re.search(r"[A-Za-z]", term):
        return bool(
            re.search(
                rf"(?<![A-Za-z0-9+#./]){re.escape(term)}(?![A-Za-z0-9+#./])",
                haystack,
                re.I,
            )
        )
    return term in haystack


def extract_keywords(text: str) -> dict[str, Any]:
    lexicon = load_lexicon()
    haystack = _norm(text)
    found: dict[str, list[str]] = {}
    seen: set[str] = set()
    for group, terms in lexicon.items():
        hits: list[str] = []
        for term in terms:
            if term in seen:
                continue
            if _contains(haystack, term):
                hits.append(term)
                seen.add(term)
        found[group] = hits
    all_terms: list[str] = []
    for group in ("directions", "skills", "tools", "cities"):
        all_terms.extend(found.get(group, []))
    skip_all = {"directions", "skills", "tools", "cities", "degrees"}
    for extra in found:
        if extra not in skip_all:
            all_terms.extend(found[extra])
    return {
        "directions": found.get("directions", []),
        "skills": found.get("skills", []),
        "tools": found.get("tools", []),
        "cities": found.get("cities", []),
        "degrees": found.get("degrees", []),
        "all": all_terms,
        "counts": {k: len(v) for k, v in found.items()},
    }
