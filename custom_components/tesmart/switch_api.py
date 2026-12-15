"""TCP client for TESmart HDMI/KVM switches.

Protocol reference: https://support.tesmart.com/hc/en-us/article_attachments/27716770201369
"""

from __future__ import annotations

import asyncio
import logging
from typing import Callable

from .const import (
    CMD_LED_TIMEOUT_10S,
    CMD_LED_TIMEOUT_30S,
    CMD_LED_TIMEOUT_NEVER,
    CMD_MUTE_BUZZER,
    CMD_REQUEST_ACTIVE_INPUT,
    CMD_SWITCH_INPUT,
    CMD_UNMUTE_BUZZER,
    DEFAULT_PORT,
    INPUT_CODES,
    PROTOCOL_PREFIX,
    PROTOCOL_SUFFIX,
    RESPONSE_PREFIX,
)

_LOGGER = logging.getLogger(__name__)


class TESmartAPI:
    """Manages TCP connection and commands for a TESmart switch."""

    def __init__(
        self,
        host: str,
        port: int = DEFAULT_PORT,
        on_input_change: Callable[[int], None] | None = None,
    ) -> None:
        self._host = host
        self._port = port
        self._on_input_change = on_input_change

        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._active_input: int = 0
        self._connected: bool = False
        self._response_pending: bool = False

        self._reconnect_task: asyncio.Task | None = None
        self._listen_task: asyncio.Task | None = None
        self._reconnect_attempts: int = 0
        self._max_reconnect_attempts: int = 10
        self._initial_reconnect_delay: float = 1.0
        self._max_reconnect_delay: float = 60.0
        self._shutting_down: bool = False

    @property
    def host(self) -> str:
        return self._host

    @property
    def active_input(self) -> int:
        return self._active_input

    @property
    def connected(self) -> bool:
        return self._connected

    async def connect(self) -> bool:
        """Connect to the switch."""
        try:
            self._reader, self._writer = await asyncio.wait_for(
                asyncio.open_connection(self._host, self._port),
                timeout=5.0,
            )
            self._connected = True
            self._reconnect_attempts = 0
            self._shutting_down = False
            _LOGGER.info("Connected to TESmart switch at %s", self._host)

            # Start listening for responses
            self._listen_task = asyncio.ensure_future(self._listen())

            # Request current input
            await self.request_active_input()

            return True
        except (OSError, asyncio.TimeoutError) as err:
            _LOGGER.error("Failed to connect to TESmart switch at %s: %s", self._host, err)
            self._connected = False
            return False

    async def disconnect(self) -> None:
        """Disconnect from the switch."""
        self._shutting_down = True
        self._connected = False

        if self._listen_task and not self._listen_task.done():
            self._listen_task.cancel()
            try:
                await self._listen_task
            except asyncio.CancelledError:
                pass

        if self._reconnect_task and not self._reconnect_task.done():
            self._reconnect_task.cancel()
            try:
                await self._reconnect_task
            except asyncio.CancelledError:
                pass

        if self._writer:
            try:
                self._writer.close()
                await self._writer.wait_closed()
            except OSError:
                pass
            self._writer = None
        self._reader = None

    async def switch_to(self, input_num: int) -> bool:
        """Switch to a specific input (1-16)."""
        if not 1 <= input_num <= 16:
            _LOGGER.error("Invalid input number: %d (must be 1-16)", input_num)
            return False
        cmd = CMD_SWITCH_INPUT + bytes([INPUT_CODES[input_num - 1]])
        return await self._send(cmd)

    async def request_active_input(self) -> bool:
        """Request the currently active input."""
        return await self._send(CMD_REQUEST_ACTIVE_INPUT)

    async def mute_buzzer(self) -> bool:
        return await self._send(CMD_MUTE_BUZZER)

    async def unmute_buzzer(self) -> bool:
        return await self._send(CMD_UNMUTE_BUZZER)

    async def set_led_timeout(self, timeout: str) -> bool:
        """Set LED timeout: 'never', '10s', or '30s'."""
        cmd = {
            "never": CMD_LED_TIMEOUT_NEVER,
            "10s": CMD_LED_TIMEOUT_10S,
            "30s": CMD_LED_TIMEOUT_30S,
        }.get(timeout)
        if cmd is None:
            _LOGGER.error("Invalid LED timeout: %s", timeout)
            return False
        return await self._send(cmd)

    async def _send(self, command: bytes) -> bool:
        """Send a framed command to the switch."""
        if not self._connected or not self._writer:
            _LOGGER.warning("Cannot send command — not connected to %s", self._host)
            return False
        try:
            frame = PROTOCOL_PREFIX + command + PROTOCOL_SUFFIX
            self._writer.write(frame)
            await self._writer.drain()
            return True
        except OSError as err:
            _LOGGER.error("Error sending command to %s: %s", self._host, err)
            self._connected = False
            self._schedule_reconnect()
            return False

    async def _listen(self) -> None:
        """Listen for data from the switch."""
        buf = b""
        try:
            while self._connected and self._reader:
                data = await self._reader.read(256)
                if not data:
                    _LOGGER.warning("Connection closed by %s", self._host)
                    break

                buf += data

                # Process complete frames in the buffer
                while len(buf) >= 5:  # minimum frame: prefix(3) + response_type(1) + data(1)
                    # Look for response prefix
                    idx = buf.find(RESPONSE_PREFIX)
                    if idx == -1:
                        # No response prefix found, discard up to last 3 bytes
                        # (could be partial prefix)
                        buf = buf[-3:] if len(buf) > 3 else buf
                        break

                    # Need at least 1 byte after the prefix for the input value
                    end = idx + len(RESPONSE_PREFIX) + 1
                    if end > len(buf):
                        break  # wait for more data

                    # Extract active input (0-based byte -> 1-based)
                    input_byte = buf[idx + len(RESPONSE_PREFIX)]
                    new_input = input_byte + 1

                    if new_input != self._active_input:
                        self._active_input = new_input
                        _LOGGER.debug("Active input changed to %d on %s", new_input, self._host)
                        if self._on_input_change:
                            self._on_input_change(new_input)

                    elif self._active_input == 0:
                        # First read
                        self._active_input = new_input
                        if self._on_input_change:
                            self._on_input_change(new_input)

                    # Consume processed bytes
                    buf = buf[end:]

        except asyncio.CancelledError:
            return
        except OSError as err:
            _LOGGER.error("Listen error for %s: %s", self._host, err)

        # Connection lost
        self._connected = False
        if not self._shutting_down:
            self._schedule_reconnect()

    def _schedule_reconnect(self) -> None:
        """Schedule a reconnection with exponential backoff."""
        if self._shutting_down:
            return
        if self._reconnect_attempts >= self._max_reconnect_attempts:
            _LOGGER.error(
                "Max reconnect attempts reached for %s — giving up", self._host
            )
            return
        delay = min(
            self._initial_reconnect_delay * (2 ** self._reconnect_attempts),
            self._max_reconnect_delay,
        )
        self._reconnect_attempts += 1
        _LOGGER.info(
            "Reconnecting to %s in %.0fs (attempt %d/%d)",
            self._host, delay, self._reconnect_attempts, self._max_reconnect_attempts,
        )
        self._reconnect_task = asyncio.ensure_future(self._do_reconnect(delay))

    async def _do_reconnect(self, delay: float) -> None:
        """Wait then reconnect."""
        try:
            await asyncio.sleep(delay)
            await self.connect()
        except asyncio.CancelledError:
            pass


async def discover_switches(
    subnet: str | None = None, timeout: float = 2.0
) -> list[str]:
    """Scan the local network for TESmart switches on port 5000.

    Returns a list of IP addresses that responded with the TESmart protocol.
    """
    import socket

    if subnet is None:
        # Auto-detect from local interfaces
        import netifaces  # type: ignore[import-untyped]

        subnets: set[str] = set()
        for iface in netifaces.interfaces():
            addrs = netifaces.ifaddresses(iface).get(netifaces.AF_INET, [])
            for addr in addrs:
                ip = addr.get("addr", "")
                if ip and not ip.startswith("127."):
                    parts = ip.split(".")
                    if len(parts) == 4:
                        subnets.add(f"{parts[0]}.{parts[1]}.{parts[2]}")
        subnet_list = list(subnets)
    else:
        subnet_list = [subnet]

    found: list[str] = []

    async def _probe(ip: str) -> str | None:
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(ip, DEFAULT_PORT), timeout=timeout
            )
            cmd = PROTOCOL_PREFIX + CMD_REQUEST_ACTIVE_INPUT + PROTOCOL_SUFFIX
            writer.write(cmd)
            await writer.drain()
            data = await asyncio.wait_for(reader.read(64), timeout=1.5)
            writer.close()
            if RESPONSE_PREFIX in data:
                return ip
        except (OSError, asyncio.TimeoutError):
            pass
        return None

    for sub in subnet_list:
        tasks = [_probe(f"{sub}.{i}") for i in range(1, 255)]
        results = await asyncio.gather(*tasks)
        found.extend(ip for ip in results if ip is not None)

    return found
