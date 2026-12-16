import base64
import logging

from tesmart_pure.display_order import encode_display_order
from tesmart_pure.homekit_display_order import (
    CHAR_DISPLAY_ORDER,
    CHAR_IDENTIFIER,
    SERV_INPUT_SOURCE,
    install_display_order_patch,
)


class FakeChar:
    def __init__(self, value=0, setter_callback=None):
        self.value = value
        self.setter_callback = setter_callback

    def set_value(self, value, should_notify=True):
        self.value = value


class FakeService:
    """A HAP service: optional characteristics must be requested when it is created, like pyhap."""

    def __init__(self, display_name, chars):
        self.display_name = display_name
        self.chars = {name: FakeChar() for name in (chars or [])}
        self.linked_services = []

    def configure_char(self, name, value=None, setter_callback=None, **_):
        if name not in self.chars:
            self.chars[name] = FakeChar()  # mandatory characteristics are always there
        char = self.chars[name]
        if value is not None:
            char.value = value
        if setter_callback is not None:
            char.setter_callback = setter_callback
        return char

    def add_linked_service(self, service):
        self.linked_services.append(service)


def make_television_class():
    """Behaves like Home Assistant's RemoteInputSelectAccessory/TelevisionMediaPlayer for the parts the hook touches."""

    class Television:
        def __init__(self, entity_id, sources):
            self.entity_id = entity_id
            self.sources = sources
            self.created = []
            self.selected = []
            self.serv_tv = self.add_preload_service("Television", ["RemoteKey"])
            self.char_input_source = self.serv_tv.configure_char("ActiveIdentifier", setter_callback=self.set_input_source)
            for index, source in enumerate(self.sources):
                serv_input = self.add_preload_service(SERV_INPUT_SOURCE, [CHAR_IDENTIFIER, "Name"], unique_id=source)
                self.serv_tv.add_linked_service(serv_input)
                serv_input.configure_char(CHAR_IDENTIFIER, value=index)  # Home Assistant: identifier = position, from 0

        def add_preload_service(self, service, chars=None, unique_id=None):
            names = [chars] if isinstance(chars, str) else list(chars or [])
            self.created.append((service, names))
            return FakeService(service, names)

        def set_input_source(self, value):  # Home -> Home Assistant
            self.selected.append(self.sources[value])

        def show_active(self, source):  # Home Assistant -> Home
            self.char_input_source.set_value(self.sources.index(source))

    return Television


def tesmart_only(acc):
    return acc.entity_id.startswith("media_player.tesmart")


SOURCES = ["Alienware Alpha", "Apple TV", "Switch", "Switch 2"]


def installed():
    cls = make_television_class()
    assert install_display_order_patch(cls, tesmart_only) is True
    return cls


def identifiers(acc):
    return [svc.chars[CHAR_IDENTIFIER].value for svc in acc.serv_tv.linked_services]


def test_inputs_are_identified_from_one_never_zero():
    acc = installed()("media_player.tesmart", SOURCES)
    assert identifiers(acc) == [1, 2, 3, 4]


def test_display_order_lists_every_identifier_in_source_list_order():
    acc = installed()("media_player.tesmart", SOURCES)
    value = acc.serv_tv.chars[CHAR_DISPLAY_ORDER].value
    assert value == base64.b64encode(encode_display_order([1, 2, 3, 4])).decode()


def test_picking_an_input_in_home_selects_that_source():
    acc = installed()("media_player.tesmart", SOURCES)
    for index, source in enumerate(SOURCES):
        acc.char_input_source.setter_callback(index + 1)  # Home sends the identifier it was given
        assert acc.selected[-1] == source


def test_home_sending_no_input_selects_nothing():
    acc = installed()("media_player.tesmart", SOURCES)
    acc.char_input_source.setter_callback(0)
    assert acc.selected == []


def test_the_active_input_is_reported_to_home_as_its_identifier():
    acc = installed()("media_player.tesmart", SOURCES)
    acc.show_active("Switch 2")
    assert acc.serv_tv.chars["ActiveIdentifier"].value == 4  # identifier of the fourth source
    acc.show_active("Alienware Alpha")
    assert acc.serv_tv.chars["ActiveIdentifier"].value == 1  # never 0 for a real input


def test_other_televisions_are_left_exactly_as_home_assistant_builds_them():
    acc = installed()("media_player.living_room_tv", SOURCES)
    assert identifiers(acc) == [0, 1, 2, 3]
    assert CHAR_DISPLAY_ORDER not in acc.serv_tv.chars
    acc.char_input_source.setter_callback(2)
    assert acc.selected == ["Switch"]  # no shift for anyone else


def test_other_services_on_a_tesmart_accessory_are_not_touched():
    acc = installed()("media_player.tesmart", SOURCES)
    assert ("Television", ["RemoteKey", CHAR_DISPLAY_ORDER]) in acc.created
    assert (SERV_INPUT_SOURCE, [CHAR_IDENTIFIER, "Name"]) in acc.created


def test_a_tesmart_tv_without_sources_publishes_no_order():
    acc = installed()("media_player.tesmart", [])
    assert CHAR_DISPLAY_ORDER not in acc.serv_tv.chars or acc.serv_tv.chars[CHAR_DISPLAY_ORDER].value == 0


def test_installing_twice_does_not_wrap_twice():
    cls = make_television_class()
    assert install_display_order_patch(cls, tesmart_only) is True
    init_after_first = cls.__init__
    assert install_display_order_patch(cls, tesmart_only) is True
    assert cls.__init__ is init_after_first

    acc = cls("media_player.tesmart", SOURCES)
    assert acc.created[0][1].count(CHAR_DISPLAY_ORDER) == 1
    assert identifiers(acc) == [1, 2, 3, 4]


def test_an_unexpected_home_assistant_class_is_left_alone_with_a_warning(caplog):
    class Odd:
        pass

    with caplog.at_level(logging.WARNING):
        assert install_display_order_patch(Odd, tesmart_only) is False
    assert "no longer has" in caplog.text
    assert not hasattr(Odd, "_tesmart_display_order_installed")


def test_a_failure_while_reshaping_never_breaks_the_accessory(caplog, monkeypatch):
    import tesmart_pure.homekit_display_order as hook

    cls = installed()

    def boom(_identifiers):
        raise RuntimeError("pyhap says no")

    monkeypatch.setattr(hook, "encode_display_order", boom)

    with caplog.at_level(logging.WARNING):
        acc = cls("media_player.tesmart", SOURCES)  # must not raise

    assert acc.sources == SOURCES
    assert "could not set the HomeKit input order" in caplog.text
