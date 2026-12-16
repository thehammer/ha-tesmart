import custom_components.tesmart  # noqa: F401  (must come before patching custom_components.tesmart.TESmartAPI)

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er

from .conftest import IP, current_data, legacy_data, make_entry

ENTITY = "media_player.tesmart"


async def setup(hass, data):
    entry = make_entry(hass, data)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def open_step(hass, entry, step):
    result = await hass.config_entries.options.async_init(entry.entry_id)
    return await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": step})


def inputs_input(n=16, sort="port", labels=None, disabled=()):
    data = {}
    for i in range(1, n + 1):
        data[f"label_{i}"] = f"HDMI {i}"
        data[f"enabled_{i}"] = i not in disabled
    data["sort_inputs"] = sort
    data.update(labels or {})
    return data


async def submit(hass, form, user_input):
    result = await hass.config_entries.options.async_configure(form["flow_id"], user_input)
    await hass.async_block_till_done()
    return result


@pytest.fixture
def reset_calls(hass):
    calls = []

    async def handler(call):
        calls.append(call.data["entity_id"])

    hass.services.async_register("homekit", "reset_accessory", handler)
    return calls


def source_list(hass):
    return hass.states.get(ENTITY).attributes["source_list"]


async def test_init_shows_menu(hass, mock_api):
    entry = await setup(hass, current_data())
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] == FlowResultType.MENU
    assert result["menu_options"] == ["inputs", "device"]


async def test_inputs_save_updates_entry_and_source_list(hass, mock_api):
    data = current_data(extra_key="keep me")
    entry = await setup(hass, data)
    form = await open_step(hass, entry, "inputs")
    assert form["type"] == FlowResultType.FORM

    result = await submit(hass, form, inputs_input(sort="name", labels={"label_2": "Apple TV"}, disabled=(3,)))

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert entry.state is ConfigEntryState.LOADED
    by_port = {i["physicalInput"]: i for i in entry.data["inputs"]}
    assert by_port[2]["label"] == "Apple TV"
    assert by_port[3]["enabled"] is False
    assert entry.data["sort_inputs"] == "name"
    for key in ("ip_address", "model", "name", "extra_key"):
        assert entry.data[key] == data[key]
    sources = source_list(hass)
    assert "HDMI 3" not in sources
    assert sources == sorted(sources, key=str.casefold)
    assert "Apple TV" in sources and len(sources) == 15


async def test_inputs_validation_errors(hass, mock_api):
    entry = await setup(hass, current_data("8x1"))
    form = await open_step(hass, entry, "inputs")

    result = await submit(hass, form, inputs_input(8, labels={"label_1": "Same", "label_2": "same"}))
    assert result["type"] == FlowResultType.FORM and result["step_id"] == "inputs"
    assert result["errors"]["label_1"] == "label_duplicate"
    assert result["errors"]["label_2"] == "label_duplicate"

    result = await submit(hass, result, inputs_input(8, labels={"label_4": "  "}))
    assert result["errors"] == {"label_4": "label_empty"}

    result = await submit(hass, result, inputs_input(8, labels={"label_4": "x" * 65}))
    assert result["errors"] == {"label_4": "label_too_long"}

    result = await submit(hass, result, inputs_input(8, disabled=range(1, 9)))
    assert result["errors"] == {"base": "no_inputs_enabled"}
    assert entry.data == current_data("8x1")


async def test_device_save(hass, mock_api):
    entry = await setup(hass, current_data())
    mock_api.unmute_buzzer.reset_mock()
    form = await open_step(hass, entry, "device")
    result = await submit(hass, form, {"mute_buzzer": False, "led_timeout": "30s", "polling_interval": 2.5})

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert entry.data["mute_buzzer"] is False
    assert entry.data["led_timeout"] == "30s"
    assert entry.data["polling_interval"] == 2.5
    assert entry.data["inputs"] == current_data()["inputs"]
    mock_api.unmute_buzzer.assert_awaited()
    mock_api.set_led_timeout.assert_awaited_with("30s")


@pytest.mark.parametrize("value", [0, 0.05, 60.5, -1])
async def test_device_polling_out_of_range(hass, mock_api, value):
    entry = await setup(hass, current_data())
    form = await open_step(hass, entry, "device")
    result = await submit(hass, form, {"mute_buzzer": True, "led_timeout": "never", "polling_interval": value})
    assert result["type"] == FlowResultType.FORM
    assert result["errors"] == {"polling_interval": "invalid_polling_interval"}


async def test_identity_is_unchanged_after_save(hass, mock_api):
    entry = await setup(hass, current_data())
    before = er.async_get(hass).async_get(ENTITY)
    form = await open_step(hass, entry, "inputs")
    await submit(hass, form, inputs_input(labels={"label_1": "Renamed"}))

    after = er.async_get(hass).async_get(ENTITY)
    assert (after.unique_id, after.entity_id) == (before.unique_id, before.entity_id) == (IP, ENTITY)
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert [d.identifiers for d in devices] == [{("tesmart", IP)}]


async def test_save_reloads_the_entry(hass, mock_api):
    entry = await setup(hass, current_data())
    connects = mock_api.connect.await_count
    form = await open_step(hass, entry, "device")
    await submit(hass, form, {"mute_buzzer": True, "led_timeout": "10s", "polling_interval": 1.0})
    assert mock_api.connect.await_count == connects + 1
    assert entry.state is ConfigEntryState.LOADED


async def test_homekit_reset_after_relevant_change(hass, mock_api, reset_calls):
    entry = await setup(hass, current_data())
    form = await open_step(hass, entry, "inputs")
    await submit(hass, form, inputs_input(labels={"label_2": "Apple TV"}))
    assert reset_calls == [[ENTITY]]


async def test_no_homekit_reset_without_relevant_change(hass, mock_api, reset_calls):
    entry = await setup(hass, current_data())
    form = await open_step(hass, entry, "device")
    await submit(hass, form, {"mute_buzzer": False, "led_timeout": "10s", "polling_interval": 3.0})

    form = await open_step(hass, entry, "inputs")
    await submit(hass, form, inputs_input())
    assert reset_calls == []


async def test_save_works_without_homekit(hass, mock_api):
    assert not hass.services.has_service("homekit", "reset_accessory")
    entry = await setup(hass, current_data())
    form = await open_step(hass, entry, "inputs")
    result = await submit(hass, form, inputs_input(labels={"label_1": "Zed"}))
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert "Zed" in source_list(hass)


async def test_failing_homekit_does_not_fail_the_save(hass, mock_api):
    async def boom(call):
        raise HomeAssistantError("nope")

    hass.services.async_register("homekit", "reset_accessory", boom)
    entry = await setup(hass, current_data())
    form = await open_step(hass, entry, "inputs")
    result = await submit(hass, form, inputs_input(labels={"label_1": "Zed"}))
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert entry.state is ConfigEntryState.LOADED
    assert "Zed" in source_list(hass)


async def test_legacy_entry_opens_and_saves(hass, mock_api, reset_calls):
    entry = await setup(hass, legacy_data())
    form = await open_step(hass, entry, "inputs")
    assert form["type"] == FlowResultType.FORM
    defaults = {str(k): k.default() for k in form["data_schema"].schema if hasattr(k, "default")}
    assert defaults["label_2"] == "HDMI 2"
    assert defaults["enabled_3"] is True
    assert defaults["sort_inputs"] == "port"

    result = await submit(hass, form, inputs_input())
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert entry.data["sort_inputs"] == "port"
    # Saving a legacy entry without edits does not change what HomeKit sees
    assert reset_calls == []


async def test_current_entry_preselects_sort_mode(hass, mock_api):
    entry = await setup(hass, current_data(sort_inputs="name"))
    form = await open_step(hass, entry, "inputs")
    defaults = {str(k): k.default() for k in form["data_schema"].schema if hasattr(k, "default")}
    assert defaults["sort_inputs"] == "name"


async def test_8x1_entry_shows_eight_ports(hass, mock_api):
    entry = await setup(hass, current_data("8x1"))
    form = await open_step(hass, entry, "inputs")
    keys = {str(k) for k in form["data_schema"].schema}
    assert "label_8" in keys and "label_9" not in keys
