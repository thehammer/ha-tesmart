"""Config flow for TESmart HDMI Switch integration."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_HOST, CONF_NAME
from homeassistant.core import callback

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
    DEFAULT_PORT,
    DOMAIN,
    HOMEKIT_RESET_PENDING,
    PROTOCOL_PREFIX,
    PROTOCOL_SUFFIX,
    CMD_REQUEST_ACTIVE_INPUT,
    RESPONSE_PREFIX,
)
from .display_order import SORT_MODES, SORT_NAME, SORT_PORT
from .input_options import (
    LED_TIMEOUTS,
    apply_inputs,
    homekit_picture_changed,
    normalize_inputs,
    validate_device_settings,
    validate_inputs,
)

_LOGGER = logging.getLogger(__name__)

STEP_USER_DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_SWITCH_NAME, default="TESmart HDMI Switch"): str,
        vol.Required(CONF_SWITCH_IP): str,
        vol.Optional(CONF_MODEL, default=DEFAULT_MODEL): vol.In(["8x1", "16x1"]),
        vol.Optional(CONF_POLLING_INTERVAL, default=DEFAULT_POLLING_INTERVAL): vol.Coerce(float),
        vol.Optional(CONF_MUTE_BUZZER, default=False): bool,
        vol.Optional(CONF_LED_TIMEOUT, default="never"): vol.In(["never", "10s", "30s"]),
    }
)


async def _test_connection(host: str) -> bool:
    """Test if we can connect to the TESmart switch."""
    try:
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(host, DEFAULT_PORT), timeout=5.0
        )
        cmd = PROTOCOL_PREFIX + CMD_REQUEST_ACTIVE_INPUT + PROTOCOL_SUFFIX
        writer.write(cmd)
        await writer.drain()
        data = await asyncio.wait_for(reader.read(64), timeout=3.0)
        writer.close()
        return RESPONSE_PREFIX in data
    except (OSError, asyncio.TimeoutError):
        return False


class TESmartConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for TESmart HDMI Switch."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow (it reads the entry through self.config_entry)."""
        return TESmartOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            ip = user_input[CONF_SWITCH_IP]

            # Check for duplicate
            await self.async_set_unique_id(ip)
            self._abort_if_unique_id_configured()

            # Test connection
            if await _test_connection(ip):
                # Build default input labels
                num_inputs = 8 if user_input.get(CONF_MODEL) == "8x1" else 16
                inputs = [
                    {"physicalInput": i, "enabled": True, "label": f"HDMI {i}"}
                    for i in range(1, num_inputs + 1)
                ]
                data = {**user_input, CONF_INPUTS: inputs}

                return self.async_create_entry(
                    title=user_input[CONF_SWITCH_NAME],
                    data=data,
                )
            else:
                errors["base"] = "cannot_connect"

        return self.async_show_form(
            step_id="user",
            data_schema=STEP_USER_DATA_SCHEMA,
            errors=errors,
        )


class TESmartOptionsFlow(OptionsFlow):
    """Edit input names, visibility, order and device settings of an existing switch."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Pick what to edit."""
        return self.async_show_menu(step_id="init", menu_options=["inputs", "device"])

    async def async_step_inputs(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Rename, enable or disable each port, and choose the order."""
        data = dict(self.config_entry.data)
        inputs = normalize_inputs(data.get(CONF_INPUTS, []), data.get(CONF_MODEL, DEFAULT_MODEL))
        ports = [inp["physicalInput"] for inp in inputs]
        errors: dict[str, str] = {}

        if user_input is not None:
            labels = {n: str(user_input.get(f"label_{n}", "")) for n in ports}
            enabled = {n: bool(user_input.get(f"enabled_{n}", True)) for n in ports}
            sort_mode = user_input.get(CONF_SORT_INPUTS, SORT_PORT)
            errors = validate_inputs(labels, enabled, sort_mode)
            if not errors:
                new_data = {**data, CONF_INPUTS: apply_inputs(inputs, labels, enabled), CONF_SORT_INPUTS: sort_mode}
                return self._save(data, new_data)
            # Keep the user's edits in the re-shown form
            inputs = [{**inp, "label": labels[inp["physicalInput"]], "enabled": enabled[inp["physicalInput"]]} for inp in inputs]
            current_sort = sort_mode
        else:
            current_sort = data.get(CONF_SORT_INPUTS, SORT_PORT)
        if current_sort not in SORT_MODES:
            current_sort = SORT_PORT

        schema: dict[Any, Any] = {}
        for inp in inputs:
            n = inp["physicalInput"]
            schema[vol.Required(f"label_{n}", default=inp["label"])] = str
            schema[vol.Required(f"enabled_{n}", default=inp["enabled"])] = bool
        schema[vol.Required(CONF_SORT_INPUTS, default=current_sort)] = vol.In({SORT_PORT: "Port number", SORT_NAME: "Name"})
        return self.async_show_form(step_id="inputs", data_schema=vol.Schema(schema), errors=errors)

    async def async_step_device(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Edit buzzer, LED timeout and polling interval."""
        data = dict(self.config_entry.data)
        errors: dict[str, str] = {}
        defaults = {
            CONF_MUTE_BUZZER: data.get(CONF_MUTE_BUZZER, False),
            CONF_LED_TIMEOUT: data.get(CONF_LED_TIMEOUT, "never"),
            CONF_POLLING_INTERVAL: data.get(CONF_POLLING_INTERVAL, DEFAULT_POLLING_INTERVAL),
        }

        if user_input is not None:
            defaults = {key: user_input.get(key, value) for key, value in defaults.items()}
            errors = validate_device_settings(defaults[CONF_POLLING_INTERVAL], defaults[CONF_LED_TIMEOUT])
            if not errors:
                return self._save(data, {**data, **defaults})
            if defaults[CONF_LED_TIMEOUT] not in LED_TIMEOUTS:
                defaults[CONF_LED_TIMEOUT] = "never"

        schema = vol.Schema(
            {
                vol.Required(CONF_MUTE_BUZZER, default=defaults[CONF_MUTE_BUZZER]): bool,
                vol.Required(CONF_LED_TIMEOUT, default=defaults[CONF_LED_TIMEOUT]): vol.In(list(LED_TIMEOUTS)),
                vol.Required(CONF_POLLING_INTERVAL, default=defaults[CONF_POLLING_INTERVAL]): vol.Coerce(float),
            }
        )
        return self.async_show_form(step_id="device", data_schema=schema, errors=errors)

    def _save(self, old_data: dict[str, Any], new_data: dict[str, Any]) -> ConfigFlowResult:
        """Write the entry's data. The update listener reloads it, then resets HomeKit if the inputs changed."""
        if homekit_picture_changed(old_data, new_data):
            pending = self.hass.data.setdefault(DOMAIN, {}).setdefault(HOMEKIT_RESET_PENDING, set())
            pending.add(self.config_entry.entry_id)
        self.hass.config_entries.async_update_entry(self.config_entry, data=new_data)
        # Options stay as they were, so finishing the flow does not trigger a second update.
        return self.async_create_entry(data=dict(self.config_entry.options))
