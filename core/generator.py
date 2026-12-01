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

# --- "fact" notes: "The professor of this course is Professor Cintas",
#     "The class meets in room 4022", "Q: ... A: ..." --------------------------------------------
PERSON_WORDS = {
    "professor",
    "teacher",
    "instructor",
    "author",
    "president",
    "manager",
    "founder",
    "creator",
    "ceo",
    "director",
    "leader",
    "principal",
    "coach",
    "captain",
    "chair",
    "dean",
    "inventor",
}
MONTHS = {
    "january",
    "february",
    "march",
    "april",
    "may",
    "june",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
}
EVENT_VERBS = {
    "meets": "meet",
    "starts": "start",
    "begins": "begin",
    "ends": "end",
    "opens": "open",
    "closes": "close",
    "takes place": "take place",
}
NAMED_RE = re.compile(
    r"^(?P<subj>.{2,60}?)\s+(?P<be>is|are)\s+(?P<verb>named|called)\s+(?P<value>.+)$", re.IGNORECASE
)
ATTRIBUTE_RE = re.compile(r"^(?P<subj>the\s+.{2,60}?)\s+(?:is|are)\s+(?P<value>.+)$", re.IGNORECASE)
EVENT_RE = re.compile(
    r"^(?P<subj>.{2,50}?)\s+(?P<verb>meets|starts|begins|ends|opens|closes|takes place)\s+"
    r"(?P<prep>in|at|on|every|from|by)\s+(?P<rest>.+)$",
    re.IGNORECASE,
)
HELD_RE = re.compile(
    r"^(?P<subj>.{2,50}?)\s+(?P<be>is|are)\s+(?P<verb>held|located|scheduled|taught)\s+"
    r"(?P<prep>in|at|on)\s+(?P<rest>.+)$",
    re.IGNORECASE,
)
QA_PREFIX_RE = re.compile(
    r"^(?:q|question)\s*[:.)-]\s*(?P<q>.+?)\s*(?:\||\s+(?:a|answer)\s*[:.)-])\s*(?P<a>.+)$",
    re.IGNORECASE,
)
QUESTION_ANSWER_RE = re.compile(r"^(?P<q>[A-Z][^?]{4,150}\?)\s+(?P<a>\S.{0,300})$")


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


def _lower_first(text: str) -> str:
    """Lower-case a leading 'The'/'A'/'An' so the subject reads naturally mid-question."""
    first, _, rest = text.partition(" ")
    return f"{first.lower()} {rest}" if first.lower() in {"the", "a", "an"} else text


def _capitalise(text: str) -> str:
    text = text.strip()
    return text[:1].upper() + text[1:]


def _explicit_qa_card(line: str) -> SuggestedCard | None:
    """Lines that already contain a question and answer ("Q: ... A: ..." or "Question? Answer")."""
    match = QA_PREFIX_RE.match(line.strip()) or QUESTION_ANSWER_RE.match(line.strip())
    if not match:
        return None
    question, answer = match.group("q").strip(), match.group("a").strip().lstrip("|:- ")
    if not question.endswith("?"):
        question += "?"
    return SuggestedCard(_capitalise(question), _capitalise(answer), "qa", 1.0, "question-answer")


def _fact_card(sentence: str) -> SuggestedCard | None:  # pylint: disable=too-many-return-statements
    """Short factual statements become who/what/when/where questions with a short answer."""
    text = sentence.strip().rstrip(".")
    if not text or text.split()[0].lower() in PRONOUN_STARTS:
        return None

    named = NAMED_RE.match(text)
    if named and (named.group("verb").lower() == "named" or len(named.group("subj").split()) <= 4):
        subject, verb = named.group("subj"), named.group("verb").lower()
        be = named.group("be").lower()
        return SuggestedCard(
            f"What {be} {_lower_first(subject)} {verb}?",
            _capitalise(named.group("value")),
            "qa",
            0.95,
            "fact",
        )

    event = EVENT_RE.match(text)
    if event:
        subject = _lower_first(event.group("subj"))
        base = EVENT_VERBS[event.group("verb").lower()]
        prep, rest = event.group("prep").lower(), event.group("rest").strip()
        first_word = rest.split()[0].lower()
        has_clock = bool(re.search(r"\d\s*(?::\d\d|am|pm|a\.m|p\.m)", rest, re.IGNORECASE))
        if prep in {"at", "from", "by"} and has_clock:
            return SuggestedCard(
                f"What time does {subject} {base}?", _capitalise(rest), "qa", 0.95, "fact"
            )
        if prep in {"every", "on"} or first_word in MONTHS or re.fullmatch(r"\d{4}", first_word):
            answer = f"{prep} {rest}" if prep == "every" else rest
            return SuggestedCard(
                f"When does {subject} {base}?", _capitalise(answer), "qa", 0.95, "fact"
            )
        if prep in {"in", "at"}:
            return SuggestedCard(
                f"Where does {subject} {base}?", _capitalise(rest), "qa", 0.95, "fact"
            )

    held = HELD_RE.match(text)
    if held:
        subject = _lower_first(held.group("subj"))
        verb, be = held.group("verb").lower(), held.group("be").lower()
        rest = held.group("rest").strip()
        first_word = rest.split()[0].lower()
        when = (
            first_word in MONTHS
            or re.fullmatch(r"\d{4}", first_word)
            or re.search(r"\d\s*(?::\d\d|am|pm)", rest, re.I)
        )
        asks = "When" if (when or held.group("prep").lower() == "on") else "Where"
        return SuggestedCard(
            f"{asks} {be} {subject} {verb}?", _capitalise(rest), "qa", 0.95, "fact"
        )

    attribute = ATTRIBUTE_RE.match(text)
    if attribute:
        subject, value = attribute.group("subj"), attribute.group("value").strip()
        if (
            len(value.split()) <= 8
            and len(subject.split()) <= 7
            and not re.match(r"(?:a|an|the)\s", value, re.IGNORECASE)
        ):
            head = subject.split(" of ")[0].split()[-1].lower()
            word = "Who" if head in PERSON_WORDS else "What"
            return SuggestedCard(
                f"{word} is {_lower_first(subject)}?", _capitalise(value), "qa", 0.95, "fact"
            )
    return None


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
        explicit = _explicit_qa_card(line) or _colon_card(line)
        if explicit:
            suggestions.append(explicit)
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
            card = (
                _fact_card(sent.text) or _definition_card(sent.text) or _cloze_card(sent, frequency)
            )
            if card:
                suggestions.append(card)

    unique: dict[str, SuggestedCard] = {}
    for card in suggestions:
        unique.setdefault(" ".join(card.front.lower().split()), card)
    ranked = sorted(unique.values(), key=lambda c: -c.confidence)
    return ranked[:max_cards]
