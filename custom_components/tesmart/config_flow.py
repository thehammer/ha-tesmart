"""Config flow for TESmart HDMI Switch integration."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_NAME

from .const import (
    CONF_INPUTS,
    CONF_LED_TIMEOUT,
    CONF_MODEL,
    CONF_MUTE_BUZZER,
    CONF_POLLING_INTERVAL,
    CONF_SWITCH_IP,
    CONF_SWITCH_NAME,
    DEFAULT_MODEL,
    DEFAULT_POLLING_INTERVAL,
    DEFAULT_PORT,
    DOMAIN,
    PROTOCOL_PREFIX,
    PROTOCOL_SUFFIX,
    CMD_REQUEST_ACTIVE_INPUT,
    RESPONSE_PREFIX,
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
