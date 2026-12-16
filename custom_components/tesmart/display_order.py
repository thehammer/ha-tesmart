"""Ordering of the TESmart inputs, and HomeKit's DisplayOrder encoding. Pure functions, no Home Assistant imports."""

from __future__ import annotations

from collections.abc import Iterable

SORT_PORT = "port"
SORT_NAME = "name"
SORT_MODES = (SORT_PORT, SORT_NAME)


def ordered_labels(enabled_inputs: dict[int, str], mode: str = SORT_PORT) -> list[str]:
    """Return the enabled input labels in the order they should be listed.

    ``enabled_inputs`` maps a physical port (1-16) to its label. ``port`` lists them by port number; ``name`` lists them
    alphabetically, ignoring case, with the port number breaking ties so the result is stable. Anything else falls back to port
    order.
    """
    if mode == SORT_NAME:
        return [label for _port, label in sorted(enabled_inputs.items(), key=lambda kv: (kv[1].casefold(), kv[0]))]
    return [enabled_inputs[port] for port in sorted(enabled_inputs)]


def encode_display_order(identifiers: Iterable[int]) -> bytes:
    """Encode HomeKit's Television ``DisplayOrder`` for the given input identifiers, in the order they should be shown.

    The value is a TLV8: each identifier is one entry (type 0x01, length 1, the identifier), and entries are separated by a
    zero-type, zero-length delimiter (``00 00``). This is the same encoding hap-nodejs produces for ``encode(1, [ids])``,
    which is what the Homebridge TESmart plugin sent.
    """
    ids = list(identifiers)
    if any(not 0 <= i <= 255 for i in ids):
        raise ValueError(f"DisplayOrder identifiers are one byte each; got {ids}")
    out = bytearray()
    for position, identifier in enumerate(ids):
        if position:
            out += b"\x00\x00"
        out += bytes((0x01, 0x01, identifier))
    return bytes(out)
