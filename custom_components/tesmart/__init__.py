"""TESmart HDMI Switch integration for Home Assistant."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .const import CONF_SWITCH_IP, DOMAIN
from .switch_api import TESmartAPI

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.MEDIA_PLAYER]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up TESmart from a config entry."""
    hass.data.setdefault(DOMAIN, {})

    api = TESmartAPI(host=entry.data[CONF_SWITCH_IP])

    if not await api.connect():
        _LOGGER.error("Could not connect to TESmart switch at %s", entry.data[CONF_SWITCH_IP])
        # Don't fail setup — the reconnect logic will keep trying
        # return False

    hass.data[DOMAIN][entry.entry_id] = api

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

    if unload_ok:
        api: TESmartAPI = hass.data[DOMAIN].pop(entry.entry_id)
        await api.disconnect()

    return unload_ok
