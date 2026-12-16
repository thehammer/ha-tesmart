"""Validation and normalisation for the TESmart options screen. Pure functions, no Home Assistant imports."""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

from .display_order import SORT_MODES, SORT_NAME, SORT_PORT

MAX_LABEL_LENGTH = 64  # the HomeKit ConfiguredName limit
MIN_POLLING_INTERVAL = 0.1
MAX_POLLING_INTERVAL = 60.0
LED_TIMEOUTS = ("never", "10s", "30s")


def normalize_inputs(inputs: list[dict] | None, model: str) -> list[dict]:
    """Return the inputs sorted by port, with a label and enabled flag on each.

    1.0.0 entries may lack ``label`` or ``enabled``; an empty or missing list yields the model's default ports. The argument is
    never mutated, and unknown keys are kept.
    """
    if not inputs:
        count = 8 if model == "8x1" else 16
        return [{"physicalInput": n, "enabled": True, "label": f"HDMI {n}"} for n in range(1, count + 1)]
    result = []
    for inp in sorted(inputs, key=lambda i: i["physicalInput"]):
        item = dict(inp)
        label = item.get("label")
        if not isinstance(label, str) or not label.strip():
            item["label"] = f"HDMI {item['physicalInput']}"
        if "enabled" not in item:
            item["enabled"] = True
        result.append(item)
    return result


def validate_inputs(labels: dict[int, str], enabled: dict[int, bool], sort_mode: str) -> dict[str, str]:
    """Return form errors keyed by field name; empty when the inputs are valid."""
    errors: dict[str, str] = {}
    trimmed = {port: label.strip() for port, label in labels.items()}

    for port, label in trimmed.items():
        if not label:
            errors[f"label_{port}"] = "label_empty"
        elif len(label) > MAX_LABEL_LENGTH:
            errors[f"label_{port}"] = "label_too_long"

    # Names only need to be unique among inputs that are listed.
    groups: dict[str, list[int]] = {}
    for port, label in trimmed.items():
        if enabled.get(port, True) and label:
            groups.setdefault(label.casefold(), []).append(port)
    for ports in groups.values():
        if len(ports) > 1:
            for port in ports:
                errors.setdefault(f"label_{port}", "label_duplicate")

    if not any(enabled.get(port, True) for port in trimmed):
        errors["base"] = "no_inputs_enabled"
    if sort_mode not in SORT_MODES:
        errors["sort_inputs"] = "invalid_sort"
    return errors


def validate_device_settings(polling_interval: Any, led_timeout: Any) -> dict[str, str]:
    """Return form errors for the device settings; empty when valid."""
    errors: dict[str, str] = {}
    ok = (
        isinstance(polling_interval, (int, float))
        and not isinstance(polling_interval, bool)
        and math.isfinite(polling_interval)
        and MIN_POLLING_INTERVAL <= polling_interval <= MAX_POLLING_INTERVAL
    )
    if not ok:
        errors["polling_interval"] = "invalid_polling_interval"
    if led_timeout not in LED_TIMEOUTS:
        errors["led_timeout"] = "invalid_led_timeout"
    return errors


def apply_inputs(inputs: list[dict], labels: dict[int, str], enabled: dict[int, bool]) -> list[dict]:
    """Return a new inputs list with trimmed labels and enabled flags applied; other keys are kept."""
    result = []
    for inp in inputs:
        item = dict(inp)
        port = item["physicalInput"]
        if port in labels:
            item["label"] = labels[port].strip()
        if port in enabled:
            item["enabled"] = bool(enabled[port])
        result.append(item)
    return result


def source_picture(data: Mapping) -> tuple:
    """Return what HomeKit sees: the sort mode and the ordered (port, label) pairs of enabled inputs."""
    sort_mode = data.get("sort_inputs", SORT_PORT)
    if sort_mode not in SORT_MODES:
        sort_mode = SORT_PORT
    inputs = normalize_inputs(data.get("inputs"), data.get("model", "16x1"))
    enabled = {i["physicalInput"]: i["label"] for i in inputs if i["enabled"]}
    if sort_mode == SORT_NAME:
        ports = sorted(enabled, key=lambda p: (enabled[p].casefold(), p))
    else:
        ports = sorted(enabled)
    return (sort_mode, tuple((p, enabled[p]) for p in ports))


def homekit_picture_changed(old_data: Mapping, new_data: Mapping) -> bool:
    """True when the source list HomeKit would build differs between the two entries."""
    return source_picture(old_data) != source_picture(new_data)
