"""Media player platform for TESmart HDMI switches.

Exposes each TESmart switch as a media_player entity with source selection
for HDMI inputs, mirroring the HomeKit Television service behavior.
"""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.media_player import (
    MediaPlayerDeviceClass,
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    CONF_INPUTS,
    CONF_LED_TIMEOUT,
    CONF_MODEL,
    CONF_MUTE_BUZZER,
    CONF_POLLING_INTERVAL,
    CONF_SWITCH_IP,
    CONF_SORT_INPUTS,
    CONF_SWITCH_NAME,
    DEFAULT_MODEL,
    DEFAULT_POLLING_INTERVAL,
    DOMAIN,
)
from .display_order import SORT_MODES, SORT_PORT, ordered_labels
from .input_options import normalize_inputs
from .switch_api import TESmartAPI

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up TESmart media player from a config entry."""
    api: TESmartAPI = hass.data[DOMAIN][entry.entry_id]

    # Apply initial settings
    if entry.data.get(CONF_MUTE_BUZZER):
        await api.mute_buzzer()
    else:
        await api.unmute_buzzer()

    led_timeout = entry.data.get(CONF_LED_TIMEOUT, "never")
    await api.set_led_timeout(led_timeout)

    async_add_entities([TESmartMediaPlayer(entry, api)])


class TESmartMediaPlayer(MediaPlayerEntity):
    """Representation of a TESmart HDMI switch as a media player."""

    _attr_device_class = MediaPlayerDeviceClass.RECEIVER
    _attr_supported_features = (
        MediaPlayerEntityFeature.SELECT_SOURCE
        | MediaPlayerEntityFeature.TURN_ON
        | MediaPlayerEntityFeature.TURN_OFF
    )
    _attr_has_entity_name = True

    def __init__(self, entry: ConfigEntry, api: TESmartAPI) -> None:
        self._entry = entry
        self._api = api

        self._attr_unique_id = entry.data[CONF_SWITCH_IP]
        self._attr_name = None  # Use device name only (has_entity_name=True)

        # Build source list from configured inputs
        self._input_config: list[dict] = normalize_inputs(
            entry.data.get(CONF_INPUTS, []), entry.data.get(CONF_MODEL, DEFAULT_MODEL)
        )
        self._enabled_inputs: dict[int, str] = {}
        self._source_to_input: dict[str, int] = {}

        for inp in self._input_config:
            if inp["enabled"]:
                num = inp["physicalInput"]
                label = inp["label"]
                self._enabled_inputs[num] = label
                self._source_to_input[label] = num

        # Listed by port number by default, or alphabetically with sort_inputs: "name". HomeKit shows them in this order
        # (see homekit_display_order.py), and its input identifiers follow it, so changing it needs the accessory reset.
        sort_mode = entry.data.get(CONF_SORT_INPUTS, SORT_PORT)
        if sort_mode not in SORT_MODES:
            _LOGGER.warning("Unknown %s %r, listing inputs by port", CONF_SORT_INPUTS, sort_mode)
            sort_mode = SORT_PORT
        self._attr_source_list = ordered_labels(self._enabled_inputs, sort_mode)

        self._attr_device_info = {
            "identifiers": {(DOMAIN, entry.data[CONF_SWITCH_IP])},
            "name": entry.data.get(CONF_SWITCH_NAME, "TESmart HDMI Switch"),
            "manufacturer": "TESmart",
            "model": entry.data.get(CONF_MODEL, "16x1").upper() + " HDMI Switch",
        }

        # Register callback for input changes from the switch
        self._api._on_input_change = self._handle_input_change

        # Polling for active input
        interval = entry.data.get(CONF_POLLING_INTERVAL, DEFAULT_POLLING_INTERVAL)
        self._polling_interval = interval

    @callback
    def _handle_input_change(self, new_input: int) -> None:
        """Handle input change notification from the switch."""
        self.async_write_ha_state()

    @property
    def state(self) -> MediaPlayerState:
        if not self._api.connected:
            return MediaPlayerState.OFF
        return MediaPlayerState.ON

    @property
    def source(self) -> str | None:
        active = self._api.active_input
        return self._enabled_inputs.get(active)

    async def async_select_source(self, source: str) -> None:
        """Select input source."""
        input_num = self._source_to_input.get(source)
        if input_num is not None:
            await self._api.switch_to(input_num)

    async def async_turn_on(self) -> None:
        """Turn on (reconnect if needed)."""
        if not self._api.connected:
            await self._api.connect()

    async def async_turn_off(self) -> None:
        """Turn off is a no-op — the switch doesn't have power control."""
        pass

    async def async_update(self) -> None:
        """Poll the switch for the current input."""
        if self._api.connected:
            await self._api.request_active_input()

    async def async_will_remove_from_hass(self) -> None:
        """Clean up on removal."""
        await self._api.disconnect()

    @property
    def should_poll(self) -> bool:
        return True

    @property
    def scan_interval(self) -> float:
        return self._polling_interval
