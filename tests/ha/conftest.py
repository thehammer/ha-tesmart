from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

IP = "192.0.2.10"


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations):
    yield


@pytest.fixture
def mock_api():
    """Patch TESmartAPI for the whole test so reloads get the mock too."""
    with patch("custom_components.tesmart.TESmartAPI") as cls:
        api = MagicMock()
        api.connect = AsyncMock(return_value=True)
        for name in ("disconnect", "mute_buzzer", "unmute_buzzer", "set_led_timeout", "request_active_input", "switch_to"):
            setattr(api, name, AsyncMock())
        api.connected = True
        api.active_input = 1
        cls.return_value = api
        yield api


def legacy_data(model="16x1"):
    """A 1.0.0-shaped entry: no sort_inputs, some inputs missing label or enabled."""
    count = 8 if model == "8x1" else 16
    inputs = []
    for n in range(1, count + 1):
        inp = {"physicalInput": n}
        if n % 2:
            inp["label"] = f"HDMI {n}"
        if n % 3:
            inp["enabled"] = True
        inputs.append(inp)
    return {"name": "TESmart", "ip_address": IP, "model": model, "inputs": inputs,
            "mute_buzzer": True, "led_timeout": "never", "polling_interval": 1.0}


def current_data(model="16x1", **extra):
    """A 1.1.x-shaped entry."""
    count = 8 if model == "8x1" else 16
    data = {
        "name": "TESmart", "ip_address": IP, "model": model, "sort_inputs": "port",
        "inputs": [{"physicalInput": n, "enabled": True, "label": f"HDMI {n}"} for n in range(1, count + 1)],
        "mute_buzzer": True, "led_timeout": "never", "polling_interval": 1.0,
    }
    data.update(extra)
    return data


def make_entry(hass, data):
    entry = MockConfigEntry(domain="tesmart", unique_id=IP, data=data)
    entry.add_to_hass(hass)
    return entry
