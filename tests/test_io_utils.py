import json
from types import SimpleNamespace

from core import io_utils


def card(front="Q", back="A", tags="t", card_type="qa"):
    return SimpleNamespace(front=front, back=back, tags=tags, card_type=card_type)


def test_parse_csv_valid_and_invalid_rows():
    text = "front,back,tags\nWhat is DNS?,Domain Name System,net\n,missing front,x\n"
    result = io_utils.parse_csv(text)
    assert len(result.rows) == 1 and result.rows[0]["tags"] == "net"
    assert len(result.errors) == 1 and "Row 3" in result.errors[0]


def test_parse_csv_requires_columns():
    assert io_utils.parse_csv("question,answer\na,b\n").errors


def test_parse_json_list_and_wrapped_object():
    rows = [{"front": "a", "back": "b"}]
    assert len(io_utils.parse_json(json.dumps(rows)).rows) == 1
    assert len(io_utils.parse_json(json.dumps({"cards": rows})).rows) == 1


def test_parse_json_rejects_bad_input():
    assert io_utils.parse_json("{not json").errors
    assert io_utils.parse_json('"text"').errors
    assert io_utils.parse_json('[1, {"front": "x"}]').errors


def test_overlong_text_is_rejected():
    long_text = "x" * 2001
    assert io_utils.parse_json(json.dumps([{"front": long_text, "back": "b"}])).errors


def test_unknown_card_type_defaults_to_qa():
    rows = io_utils.parse_json('[{"front":"a","back":"b","card_type":"weird"}]').rows
    assert rows[0]["card_type"] == "qa"


def test_export_round_trip_csv_and_json():
    cards = [card("What is DNS?", "Domain Name System, a phonebook")]
    assert io_utils.parse_csv(io_utils.export_csv(cards)).rows[0]["back"].startswith("Domain Name")
    assert io_utils.parse_json(io_utils.export_json(cards)).rows[0]["front"] == "What is DNS?"


def test_decode_upload_handles_utf8_bom_and_latin1():
    assert io_utils.decode_upload("café".encode("utf-8-sig")) == "café"
    assert io_utils.decode_upload("café".encode("latin-1")) == "café"
