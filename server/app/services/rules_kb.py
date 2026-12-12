"""Level 3: grounded retrieval over the ClaimDesk rule books.

The ops knowledge assistant must never hallucinate policy rules, so its
`rules_lookup` tool searches the rule text committed under app/data/ (verbatim
text extracted from the official ACKO_Reference PDFs — never modified) and
returns the most relevant passages with their section labels.

Retrieval is deliberately simple and deterministic: rules are split on their
clause markers (M-1, B1, R6, S2…), a question is tokenised and scored by term
overlap, and the best sections are returned verbatim. No embeddings, no model
in the retrieval path, no invented clauses — the citation the assistant gives
is the literal text, so a handler can check it at a glance.
"""
import logging
import re
from functools import lru_cache
from pathlib import Path

logger = logging.getLogger("claimdesk.rules")

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
SOURCES = {
    "playbook": DATA_DIR / "rules_playbook.txt",
    "problem_statement": DATA_DIR / "rules_problem_statement.txt",
}

# A clause heading: "M-4.", "B2:", "R3.", "S1:", "Part A:", "3.1" etc.
_HEADING = re.compile(r"(?:(?:Part [ABC])|(?:\b[MBRS]\d{1,2}\b)|(?:^\d\.\d))[:.\)]?", re.IGNORECASE)
_WORD = re.compile(r"[a-z]{3,}")


@lru_cache(maxsize=4)
def _sections() -> list[dict]:
    """Split each source into (label, text) chunks at clause headings."""
    chunks: list[dict] = []
    for source, path in SOURCES.items():
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            logger.warning("rules source missing: %s", path)
            continue
        # The extraction is one long flow: split on clause markers.
        positions = [m.start() for m in _HEADING.finditer(text)]
        bounds = sorted(set(positions))
        for i, start in enumerate(bounds):
            end = bounds[i + 1] if i + 1 < len(bounds) else len(text)
            body = text[start:end].strip()
            if len(body) < 40:
                continue
            label_match = re.match(r"((?:Part [ABC]|[MBRS]\d{1,2}|\d\.\d)[:.\)]?)", body, re.IGNORECASE)
            label = label_match.group(1).strip(":.)") if label_match else f"{source}#{i}"
            chunks.append({"label": label, "source": source, "text": body[:1800]})
    return chunks


_STOP = {
    "the", "and", "for", "what", "how", "does", "did", "is", "are", "was", "were",
    "this", "that", "with", "from", "claim", "claims", "about", "when", "why",
    "can", "you", "our", "any", "all", "not", "its", "his", "her", "their",
}


def _terms(question: str) -> list[str]:
    return [w for w in _WORD.findall(question.lower()) if w not in _STOP]


def lookup(query: str, limit: int = 3) -> list[dict]:
    """The rule-book passages most relevant to the question, verbatim with
    section labels. Deterministic term overlap; ties keep rule-book order."""
    terms = _terms(query)
    if not terms:
        return []
    scored = []
    for chunk in _sections():
        haystack = (chunk["label"] + " " + chunk["text"]).lower()
        score = sum(haystack.count(term) for term in terms)
        if score > 0:
            scored.append((score, chunk))
    scored.sort(key=lambda pair: -pair[0])
    return [
        {"label": c["label"], "source": c["source"], "text": c["text"]}
        for _, c in scored[:limit]
    ]
