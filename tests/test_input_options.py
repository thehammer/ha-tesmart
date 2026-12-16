import copy
import json
import pathlib

import pytest

from tesmart_pure.input_options import (
    apply_inputs,
    homekit_picture_changed,
    normalize_inputs,
    validate_device_settings,
    validate_inputs,
)

STRINGS = pathlib.Path(__file__).resolve().parents[1] / "custom_components" / "tesmart"


def entry(**overrides):
    data = {
        "model": "8x1",
        "sort_inputs": "port",
        "inputs": [{"physicalInput": n, "enabled": True, "label": f"HDMI {n}"} for n in range(1, 9)],
    }
    data.update(overrides)
    return data


def with_input(data, port, **changes):
    data = copy.deepcopy(data)
    for inp in data["inputs"]:
        if inp["physicalInput"] == port:
            inp.update(changes)
    return data


# normalize_inputs
def test_normalize_fills_missing_label_and_enabled():
    result = normalize_inputs([{"physicalInput": 2}, {"physicalInput": 1, "label": "  "}], "16x1")
    assert result == [
        {"physicalInput": 1, "label": "HDMI 1", "enabled": True},
        {"physicalInput": 2, "label": "HDMI 2", "enabled": True},
    ]


def test_normalize_keeps_unknown_keys_and_sorts_by_port():
    result = normalize_inputs([{"physicalInput": 3, "label": "B", "x": 1}, {"physicalInput": 1, "label": "A", "enabled": False}], "8x1")
    assert [i["physicalInput"] for i in result] == [1, 3]
    assert result[1]["x"] == 1
    assert result[0]["enabled"] is False


@pytest.mark.parametrize("empty", [None, []])
def test_normalize_builds_defaults_for_the_model(empty):
    assert len(normalize_inputs(empty, "8x1")) == 8
    assert len(normalize_inputs(empty, "16x1")) == 16
    assert normalize_inputs(empty, "8x1")[0] == {"physicalInput": 1, "enabled": True, "label": "HDMI 1"}


def test_normalize_does_not_mutate():
    inputs = [{"physicalInput": 2}, {"physicalInput": 1}]
    before = copy.deepcopy(inputs)
    normalize_inputs(inputs, "8x1")
    assert inputs == before


# validate_inputs
def ok_labels():
    return {1: "A", 2: "B", 3: "C"}, {1: True, 2: True, 3: True}


def test_valid_inputs():
    labels, enabled = ok_labels()
    assert validate_inputs(labels, enabled, "port") == {}


@pytest.mark.parametrize("label", ["", "   "])
def test_empty_label(label):
    labels, enabled = ok_labels()
    labels[2] = label
    assert validate_inputs(labels, enabled, "port") == {"label_2": "label_empty"}


def test_label_length_limit():
    labels, enabled = ok_labels()
    labels[1] = "x" * 64
    assert validate_inputs(labels, enabled, "port") == {}
    labels[1] = "x" * 65
    assert validate_inputs(labels, enabled, "port") == {"label_1": "label_too_long"}


def test_duplicates_flag_every_port_case_insensitively():
    labels, enabled = ok_labels()
    labels[1], labels[3] = "Apple TV", "apple tv"
    assert validate_inputs(labels, enabled, "port") == {"label_1": "label_duplicate", "label_3": "label_duplicate"}


def test_duplicates_are_compared_after_trimming():
    labels, enabled = ok_labels()
    labels[1], labels[2] = " Apple TV ", "apple tv"
    assert set(validate_inputs(labels, enabled, "port")) == {"label_1", "label_2"}


def test_duplicate_allowed_when_one_is_disabled():
    labels, enabled = ok_labels()
    labels[2] = "A"
    enabled[2] = False
    assert validate_inputs(labels, enabled, "port") == {}


def test_requires_one_enabled_port():
    labels, _ = ok_labels()
    assert validate_inputs(labels, {1: False, 2: False, 3: False}, "port") == {"base": "no_inputs_enabled"}


def test_invalid_sort_mode():
    labels, enabled = ok_labels()
    assert validate_inputs(labels, enabled, "random") == {"sort_inputs": "invalid_sort"}


# validate_device_settings
@pytest.mark.parametrize("value", [0.1, 1, 2.5, 60, 60.0])
def test_polling_in_range(value):
    assert validate_device_settings(value, "never") == {}


@pytest.mark.parametrize("value", [0, -1, 0.09, 60.1, float("nan"), float("inf"), "1", None])
def test_polling_out_of_range(value):
    assert validate_device_settings(value, "never") == {"polling_interval": "invalid_polling_interval"}


def test_led_timeout():
    for value in ("never", "10s", "30s"):
        assert validate_device_settings(1.0, value) == {}
    assert validate_device_settings(1.0, "5s") == {"led_timeout": "invalid_led_timeout"}


# apply_inputs
def test_apply_inputs_trims_and_keeps_unknown_keys():
    inputs = [{"physicalInput": 1, "label": "A", "enabled": True, "x": 1}, {"physicalInput": 2, "label": "B", "enabled": True}]
    result = apply_inputs(inputs, {1: "  New  ", 2: "B"}, {1: True, 2: False})
    assert result[0] == {"physicalInput": 1, "label": "New", "enabled": True, "x": 1}
    assert result[1]["enabled"] is False
    assert inputs[0]["label"] == "A"


# homekit_picture_changed
def test_unchanged():
    assert not homekit_picture_changed(entry(), entry())


def test_legacy_entry_saved_unchanged_is_not_a_change():
    legacy = {"model": "8x1", "inputs": [{"physicalInput": 1}, {"physicalInput": 2, "label": "HDMI 2"}]}
    saved = {**legacy, "sort_inputs": "port", "inputs": [{"physicalInput": 1, "label": "HDMI 1", "enabled": True}, {"physicalInput": 2, "label": "HDMI 2", "enabled": True}]}
    assert not homekit_picture_changed(legacy, saved)


def test_renaming_a_disabled_port_is_not_a_change():
    old = with_input(entry(), 3, enabled=False)
    assert not homekit_picture_changed(old, with_input(old, 3, label="Renamed"))


def test_device_settings_are_not_a_change():
    assert not homekit_picture_changed(entry(), entry(mute_buzzer=True, led_timeout="30s", polling_interval=5.0))


def test_rename_enabled_port_is_a_change():
    assert homekit_picture_changed(entry(), with_input(entry(), 2, label="Apple TV"))


def test_toggling_enabled_is_a_change():
    off = with_input(entry(), 2, enabled=False)
    assert homekit_picture_changed(entry(), off)
    assert homekit_picture_changed(off, entry())


def test_sort_mode_is_a_change():
    assert homekit_picture_changed(entry(), entry(sort_inputs="name"))


# strings
def test_every_error_code_has_a_string():
    errors = json.loads((STRINGS / "strings.json").read_text())["options"]["error"]
    codes = {
        "label_empty", "label_too_long", "label_duplicate", "no_inputs_enabled",
        "invalid_sort", "invalid_polling_interval", "invalid_led_timeout",
    }
    assert codes <= set(errors)


def test_strings_match_translation():
    assert (STRINGS / "strings.json").read_text() == (STRINGS / "translations" / "en.json").read_text()


def test_strings_cover_every_port_field():
    inputs = json.loads((STRINGS / "strings.json").read_text())["options"]["step"]["inputs"]["data"]
    for n in range(1, 17):
        assert f"label_{n}" in inputs and f"enabled_{n}" in inputs
    assert "sort_inputs" in inputs
