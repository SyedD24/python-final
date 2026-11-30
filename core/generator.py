"""Flashcard generator: turns plain-text study notes into suggested cards.

Three rules produce suggestions (each with a confidence score so the best ones
are shown first):

1. ``Term: definition`` lines (typical of bullet-point notes).
2. Definition sentences such as "X is a ...", "X stands for ...", "X refers to ...".
3. Cloze (fill-in-the-blank) cards built from other informative sentences, where
   spaCy's named-entity recogniser, acronym detection, and noun-chunk frequency
   pick the key term to hide.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

import spacy
from spacy.language import Language

BLANK = "_____"
PRONOUN_STARTS = {
    "it",
    "this",
    "that",
    "these",
    "those",
    "they",
    "there",
    "he",
    "she",
    "which",
    "we",
    "you",
    "i",
}
SKIPPED_ENTITY_LABELS = {"DATE", "TIME", "PERCENT", "MONEY", "QUANTITY", "CARDINAL", "ORDINAL"}
DEFINITION_RE = re.compile(
    r"^(?P<term>[A-Za-z0-9][\w\-/'() ]{0,60}?)\s+"
    r"(?P<verb>stands for|refers to|is defined as|is called|means|is|are)\s+"
    r"(?P<definition>.{8,})$",
    re.IGNORECASE,
)
COLON_RE = re.compile(r"^(?P<term>[^:]{2,50}):\s+(?P<definition>.{8,})$")
ACRONYM_RE = re.compile(r"\b[A-Z][A-Z0-9]{1,}\b")
MARKDOWN_PREFIX_RE = re.compile(r"^\s*(?:#{1,6}\s+|[-*+]\s+|\d+[.)]\s+)")


@dataclass
class SuggestedCard:
    """A card proposed by the generator; the student accepts, edits, or rejects it."""

    front: str
    back: str
    card_type: str  # "qa" or "cloze"
    confidence: float
    source: str  # which rule produced it


@lru_cache(maxsize=1)
def load_nlp() -> Language:
    """Load the spaCy pipeline once and cache it (falls back to a blank pipeline)."""
    try:
        return spacy.load("en_core_web_sm")
    except OSError:
        nlp = spacy.blank("en")
        nlp.add_pipe("sentencizer")
        return nlp


def clean_markdown(text: str) -> str:
    """Strip markdown markers (headings, bullets, bold) but keep line structure."""
    lines = []
    for raw in text.splitlines():
        line = MARKDOWN_PREFIX_RE.sub("", raw).replace("**", "").replace("__", "").replace("`", "")
        lines.append(line.strip())
    return "\n".join(lines)


def _clean_term(term: str) -> str:
    return term.strip(" .,:;")


def _definition_card(sentence: str) -> SuggestedCard | None:
    match = DEFINITION_RE.match(sentence.strip().rstrip("."))
    if not match:
        return None
    term = _clean_term(match.group("term"))
    words = term.split()
    if not words or len(words) > 6 or words[0].lower() in PRONOUN_STARTS:
        return None
    if words[0].lower() in {"the", "a", "an"} and len(words) > 1:
        term = " ".join([words[0].lower(), *words[1:]])
    verb = match.group("verb").lower()
    if verb == "stands for":
        front = f"What does {term} stand for?"
    elif verb in {"is called"}:
        front = f"What is {match.group('definition').strip()} called?"
        return SuggestedCard(front, term, "qa", 0.7, "definition")
    else:
        front = f"What {'is' if verb != 'are' else 'are'} {term}?"
    back = sentence.strip()
    return SuggestedCard(front, back, "qa", 0.9, "definition")


def _colon_card(line: str) -> SuggestedCard | None:
    match = COLON_RE.match(line.strip())
    if not match:
        return None
    term = match.group("term").strip()
    if len(term.split()) > 6 or term.lower().split()[0] in PRONOUN_STARTS:
        return None
    return SuggestedCard(
        f"What is {term}?", match.group("definition").strip(), "qa", 0.85, "term-colon"
    )


def _key_terms(sent, frequency: Counter) -> list[tuple[str, float]]:
    """Candidate words to hide in a cloze card, scored by how 'key' they look."""
    scored: dict[str, float] = {}
    for match in ACRONYM_RE.finditer(sent.text):
        scored[match.group()] = max(scored.get(match.group(), 0), 3.0)
    for ent in sent.ents:
        if ent.label_ not in SKIPPED_ENTITY_LABELS:
            scored[ent.text] = max(scored.get(ent.text, 0), 2.5)
    if sent.doc.has_annotation("DEP"):
        for chunk in sent.noun_chunks:
            root = chunk.root
            if root.is_stop or not root.is_alpha or len(root.text) < 4:
                continue
            words = [t for t in chunk if not t.is_stop and not t.is_punct and t.pos_ != "DET"]
            if not words:
                continue
            text = " ".join(t.text for t in words)
            scored[text] = max(scored.get(text, 0), 1.0 + 0.5 * frequency[root.lemma_.lower()])
    return sorted(scored.items(), key=lambda item: (-item[1], item[0]))


def _cloze_card(sent, frequency: Counter) -> SuggestedCard | None:
    text = sent.text.strip()
    if not 6 <= len(text.split()) <= 35 or text.endswith("?"):
        return None
    for term, score in _key_terms(sent, frequency):
        pattern = re.compile(rf"\b{re.escape(term)}\b")
        if pattern.search(text) and len(term) < len(text) / 2:
            front = pattern.sub(BLANK, text, count=1)
            return SuggestedCard(
                front, term, "cloze", round(min(0.75, 0.3 + 0.1 * score), 2), "cloze"
            )
    return None


def generate_cards(text: str, max_cards: int = 30) -> list[SuggestedCard]:
    """Generate up to ``max_cards`` suggested flashcards from ``text``."""
    if not text or not text.strip():
        return []
    nlp = load_nlp()
    cleaned = clean_markdown(text)
    suggestions: list[SuggestedCard] = []
    prose_lines: list[str] = []

    for line in cleaned.splitlines():
        if not line:
            continue
        colon = _colon_card(line)
        if colon:
            suggestions.append(colon)
        else:
            prose_lines.append(line)

    # Each note line is parsed on its own so headings without a full stop do not
    # get glued onto the sentence that follows them.
    docs = list(nlp.pipe(prose_lines))
    frequency = Counter(
        t.lemma_.lower() for doc in docs for t in doc if t.pos_ in {"NOUN", "PROPN"}
    )
    for doc in docs:
        for sent in doc.sents:
            if len(sent.text.split()) < 4:
                continue
            card = _definition_card(sent.text) or _cloze_card(sent, frequency)
            if card:
                suggestions.append(card)

    unique: dict[str, SuggestedCard] = {}
    for card in suggestions:
        unique.setdefault(" ".join(card.front.lower().split()), card)
    ranked = sorted(unique.values(), key=lambda c: -c.confidence)
    return ranked[:max_cards]
