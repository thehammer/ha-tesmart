import base64

import pytest

from tesmart_pure.display_order import SORT_NAME, SORT_PORT, encode_display_order, ordered_labels

INPUTS = {2: "Alienware Alpha", 1: "Switch 2", 7: "Switch", 8: "Wii U", 9: "Wii", 13: "PlayStation 5", 16: "apple TV"}


def test_port_order_lists_labels_by_port_number():
    assert ordered_labels(INPUTS, SORT_PORT) == [
        "Switch 2", "Alienware Alpha", "Switch", "Wii U", "Wii", "PlayStation 5", "apple TV",
    ]


def test_port_order_is_the_default_and_the_fallback():
    assert ordered_labels(INPUTS) == ordered_labels(INPUTS, SORT_PORT)
    assert ordered_labels(INPUTS, "nonsense") == ordered_labels(INPUTS, SORT_PORT)


def test_name_order_is_alphabetical_ignoring_case():
    assert ordered_labels(INPUTS, SORT_NAME) == [
        "Alienware Alpha", "apple TV", "PlayStation 5", "Switch", "Switch 2", "Wii", "Wii U",
    ]


def test_name_order_breaks_ties_by_port_so_it_is_stable():
    same = {5: "HDMI", 3: "hdmi", 4: "HDMI"}
    assert ordered_labels(same, SORT_NAME) == ["hdmi", "HDMI", "HDMI"]  # ports 3, 4, 5


def test_no_inputs_gives_an_empty_list():
    assert ordered_labels({}, SORT_PORT) == []
    assert ordered_labels({}, SORT_NAME) == []


def test_encode_matches_what_hap_nodejs_produced_for_the_homebridge_plugin():
    # hap-nodejs encode(1, [0, 1, 2]).toString("hex") -> 01010000000101010000010102 (checked against the library itself)
    assert encode_display_order(3).hex() == "01010000000101010000010102"


def test_encode_is_a_tlv_with_a_zero_delimiter_between_entries():
    assert encode_display_order(1).hex() == "010100"
    assert encode_display_order(2).hex() == "010100" + "0000" + "010101"


def test_encode_sixteen_inputs_lists_identifiers_zero_to_fifteen_in_order():
    raw = encode_display_order(16)
    entries = [raw[i:i + 3] for i in range(0, len(raw), 5)]  # 3 bytes per entry, 2-byte delimiter between
    assert [e[2] for e in entries] == list(range(16))
    assert all(e[:2] == b"\x01\x01" for e in entries)
    assert len(raw) == 16 * 3 + 15 * 2


def test_encode_zero_inputs_is_empty():
    assert encode_display_order(0) == b""


def test_encode_rejects_more_inputs_than_a_byte_can_identify():
    with pytest.raises(ValueError):
        encode_display_order(256)
    with pytest.raises(ValueError):
        encode_display_order(-1)


def test_the_value_homekit_receives_is_valid_base64_of_the_tlv():
    assert base64.b64encode(encode_display_order(2)).decode() == "AQEAAAABAQE="
