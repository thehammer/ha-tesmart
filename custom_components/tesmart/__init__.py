"""TESmart HDMI Switch integration for Home Assistant."""

from __future__ import annotations

import importlib
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .const import CONF_SWITCH_IP, DOMAIN
from .homekit_display_order import install_display_order_patch
from .switch_api import TESmartAPI

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.MEDIA_PLAYER]

_HOMEKIT_HOOK = "homekit_hook_installed"


async def _async_install_homekit_hook(hass: HomeAssistant) -> None:
    """Make Home Assistant's HomeKit bridge publish the TESmart's inputs in order (see homekit_display_order)."""
    store = hass.data.setdefault(DOMAIN, {})
    if store.get(_HOMEKIT_HOOK):
        return
    try:
        module = await hass.async_add_import_executor_job(
            importlib.import_module, "homeassistant.components.homekit.type_media_players"
        )
        television_cls = module.TelevisionMediaPlayer
    except Exception:  # noqa: BLE001 - HomeKit may be absent or restructured; the switch itself still works
        _LOGGER.warning("TESmart: HomeKit input order not applied: could not load the HomeKit TV accessory", exc_info=True)
        return

    def is_tesmart(accessory) -> bool:  # noqa: ANN001
        entity_id = getattr(accessory, "entity_id", None)
        entry = er.async_get(hass).async_get(entity_id) if entity_id else None
        return entry is not None and entry.platform == DOMAIN

    store[_HOMEKIT_HOOK] = install_display_order_patch(television_cls, is_tesmart)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up TESmart from a config entry."""
    hass.data.setdefault(DOMAIN, {})
    await _async_install_homekit_hook(hass)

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
