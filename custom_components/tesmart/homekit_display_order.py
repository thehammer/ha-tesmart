"""Make TESmart televisions show their inputs in order in Apple Home.

Home Assistant's HomeKit bridge gives every Television input an identifier equal to its position in the source list (0, 1, 2, ...)
and never sets ``DisplayOrder``, so the Home app is free to order the inputs however it likes. The Homebridge TESmart plugin set
``DisplayOrder`` and used the physical port (1-16) as the identifier, so identifier 0 never existed. This hook gives TESmart
televisions the same shape, for TESmart entities only:

* a ``DisplayOrder`` that mirrors the source list, and
* identifiers that start at 1 instead of 0. HomeKit uses ``ActiveIdentifier`` 0 for "no input", and the one input that was
  identifier 0 was the one Apple Home misplaced (it listed it last) or left out. The mapping to and from Home Assistant's own
  zero-based positions is kept inside this hook, so selecting an input still selects the right one.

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
CHAR_IDENTIFIER = "Identifier"
SERV_INPUT_SOURCE = "InputSource"
SERV_TELEVISION = "Television"
_INSTALLED = "_tesmart_display_order_installed"


class _OneBased:
    """Stands in for the ActiveIdentifier characteristic in Home Assistant's code: positions go out as identifiers (+1)."""

    def __init__(self, char: Any) -> None:
        self._char = char

    def set_value(self, value: int, *args: Any, **kwargs: Any) -> Any:
        return self._char.set_value(value + 1, *args, **kwargs)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._char, name)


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
            if not count:
                return
            # Identifiers 1..n instead of 0..n-1 (see the module docstring).
            inputs = [svc for svc in self.serv_tv.linked_services if svc.display_name == SERV_INPUT_SOURCE]
            for position, service in enumerate(inputs):
                service.configure_char(CHAR_IDENTIFIER, value=position + 1)
            self.serv_tv.configure_char(
                CHAR_DISPLAY_ORDER, value=base64.b64encode(encode_display_order(range(1, count + 1))).decode()
            )
            # Home sends the identifier it was given; Home Assistant's set_input_source wants the zero-based position.
            active = self.char_input_source
            home_assistant_setter = active.setter_callback
            active.setter_callback = lambda value: home_assistant_setter(value - 1) if value >= 1 else None
            # ...and what Home Assistant writes as the active position goes out as an identifier.
            self.char_input_source = _OneBased(active)
        except Exception:  # noqa: BLE001 - never let ordering break the accessory
            _LOGGER.warning("TESmart: could not set the HomeKit input order", exc_info=True)

    television_cls.add_preload_service = add_preload_service
    television_cls.__init__ = __init__
    setattr(television_cls, _INSTALLED, True)
    return True
