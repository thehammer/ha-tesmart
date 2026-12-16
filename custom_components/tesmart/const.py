"""Constants for the TESmart integration."""

DOMAIN = "tesmart"

# Protocol constants
PROTOCOL_PREFIX = b"\xAA\xBB\x03"
PROTOCOL_SUFFIX = b"\xEE"
RESPONSE_PREFIX = b"\xAA\xBB\x03\x11"
DEFAULT_PORT = 5000

# Commands
CMD_SWITCH_INPUT = b"\x01"
CMD_MUTE_BUZZER = b"\x02\x00"
CMD_UNMUTE_BUZZER = b"\x02\x01"
CMD_LED_TIMEOUT_10S = b"\x03\x0A"
CMD_LED_TIMEOUT_30S = b"\x03\x1E"
CMD_LED_TIMEOUT_NEVER = b"\x03\x00"
CMD_REQUEST_ACTIVE_INPUT = b"\x10\x00"

# Input codes (0x01-0x10 for ports 1-16)
INPUT_CODES = bytes(range(0x01, 0x11))

# Defaults
DEFAULT_POLLING_INTERVAL = 1.0  # seconds
DEFAULT_MODEL = "16x1"

CONF_SWITCH_IP = "ip_address"
CONF_SWITCH_NAME = "name"
CONF_MODEL = "model"
CONF_POLLING_INTERVAL = "polling_interval"
CONF_MUTE_BUZZER = "mute_buzzer"
CONF_LED_TIMEOUT = "led_timeout"
CONF_INPUTS = "inputs"
CONF_SORT_INPUTS = "sort_inputs"

# hass.data[DOMAIN] key: set of entry ids whose HomeKit accessory should be reset after the next reload
HOMEKIT_RESET_PENDING = "homekit_reset_pending"

# Discovery
DISCOVERY_PORT = 5000
DISCOVERY_TIMEOUT = 2.0
DISCOVERY_RESPONSE_TIMEOUT = 1.5
