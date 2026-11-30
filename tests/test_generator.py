from core.generator import BLANK, clean_markdown, generate_cards

NOTES = """# Cloud
Cloud computing is the on-demand delivery of IT resources over the internet.
IaaS stands for Infrastructure as a Service.
- Latency: the delay before a transfer of data begins.
Amazon S3 stores objects in buckets that are replicated across multiple Availability Zones.
It is a very useful tool for most students today.
"""


def by_source(cards, source):
    return [c for c in cards if c.source == source]


def test_definition_sentence_becomes_question_card():
    cards = {c.front: c for c in by_source(generate_cards(NOTES), "definition")}
    card = cards["What is Cloud computing?"]
    assert "on-demand delivery" in card.back


def test_stands_for_sentence_becomes_expansion_question():
    fronts = [c.front for c in generate_cards(NOTES)]
    assert "What does IaaS stand for?" in fronts


def test_term_colon_line_becomes_card():
    card = by_source(generate_cards(NOTES), "term-colon")[0]
    assert card.front == "What is Latency?"
    assert card.back.startswith("the delay")


def test_cloze_card_hides_a_key_term():
    card = by_source(generate_cards(NOTES), "cloze")[0]
    assert card.card_type == "cloze"
    assert BLANK in card.front
    assert card.back not in card.front


def test_pronoun_sentences_do_not_become_definitions():
    fronts = [c.front for c in generate_cards("It is a very useful tool for students.")]
    assert not any(f.startswith("What is It") for f in fronts)


def test_results_are_sorted_by_confidence_and_limited():
    cards = generate_cards(NOTES, max_cards=2)
    assert len(cards) == 2
    assert cards[0].confidence >= cards[1].confidence


def test_duplicate_fronts_are_removed():
    text = (
        "A router is a device that forwards packets.\nA router is a device that forwards packets."
    )
    assert len([c for c in generate_cards(text) if c.source == "definition"]) == 1


def test_empty_text_returns_no_cards():
    assert generate_cards("") == []
    assert generate_cards("   \n  ") == []


def test_clean_markdown_removes_markers():
    assert clean_markdown("## Title\n- **Bold** item\n1. Numbered") == "Title\nBold item\nNumbered"
