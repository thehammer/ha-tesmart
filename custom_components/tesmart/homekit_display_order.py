"""Publish a HomeKit ``DisplayOrder`` for TESmart televisions.

Home Assistant's HomeKit bridge gives every Television input an identifier by position but never sets ``DisplayOrder``, so the
Home app is free to order the inputs however it likes. The Homebridge TESmart plugin set it, and the Home app then listed the
inputs in order. This hook adds the same characteristic to the TV accessory of TESmart entities only, mirroring the source list.

It wraps two methods of Home Assistant's ``TelevisionMediaPlayer`` (which ``ReceiverMediaPlayer`` inherits). It touches nothing
for other entities, and if the class does not look as expected after a Home Assistant upgrade it logs a warning and does nothing.
"""

from __future__ import annotations

import base64
import functools
import logging
from collections.abc import Callable
from typing import Any

from .display_order import encode_display_order

_LOGGER = logging.getLogger(__name__)

CHAR_DISPLAY_ORDER = "DisplayOrder"
SERV_TELEVISION = "Television"
_INSTALLED = "_tesmart_display_order_installed"


def install_display_order_patch(television_cls: type, is_tesmart: Callable[[Any], bool]) -> bool:
    """Wrap ``television_cls`` so TESmart accessories publish a DisplayOrder. Idempotent; returns whether the hook is active."""
    if getattr(television_cls, _INSTALLED, False):
        return True

    original_init = getattr(television_cls, "__init__", None)
    original_add = getattr(television_cls, "add_preload_service", None)
    if not callable(original_init) or not callable(original_add):
        _LOGGER.warning(
            "TESmart: HomeKit input order not applied: %s no longer has __init__/add_preload_service as expected "
            "(Home Assistant changed?)",
            getattr(television_cls, "__name__", television_cls),
        )
        return False

    @functools.wraps(original_add)
    def add_preload_service(self, service, chars=None, unique_id=None):  # noqa: ANN001
        if service == SERV_TELEVISION and is_tesmart(self):
            names = [chars] if isinstance(chars, str) else list(chars or [])
            if CHAR_DISPLAY_ORDER not in names:
                names.append(CHAR_DISPLAY_ORDER)
            chars = names
        return original_add(self, service, chars, unique_id)

    @functools.wraps(original_init)
    def __init__(self, *args, **kwargs):  # noqa: ANN001, N807
        original_init(self, *args, **kwargs)
        if not is_tesmart(self):
            return
        try:
            count = len(self.sources)
            if count:
                value = base64.b64encode(encode_display_order(count)).decode()
                self.serv_tv.configure_char(CHAR_DISPLAY_ORDER, value=value)
        except Exception:  # noqa: BLE001 - never let ordering break the accessory
            _LOGGER.warning("TESmart: could not set the HomeKit DisplayOrder", exc_info=True)

    television_cls.add_preload_service = add_preload_service
    television_cls.__init__ = __init__
    setattr(television_cls, _INSTALLED, True)
    return True
