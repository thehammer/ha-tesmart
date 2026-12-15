import base64
import logging

from tesmart_pure.display_order import encode_display_order
from tesmart_pure.homekit_display_order import CHAR_DISPLAY_ORDER, install_display_order_patch


class FakeService:
    def __init__(self, chars):
        self.chars = list(chars or [])
        self.values = {}

    def configure_char(self, name, value=None, **_):
        if name not in self.chars:
            raise ValueError(name)  # like pyhap: the characteristic must already be on the service
        self.values[name] = value


def make_television_class():
    class Television:
        def __init__(self, entity_id, sources):
            self.entity_id = entity_id
            self.sources = sources
            self.services = []
            self.serv_tv = self.add_preload_service("Television", ["RemoteKey"])

        def add_preload_service(self, service, chars=None, unique_id=None):
            names = [chars] if isinstance(chars, str) else list(chars or [])
            svc = FakeService(names)
            self.services.append((service, names))
            return svc

    return Television


def tesmart_only(acc):
    return acc.entity_id.startswith("media_player.tesmart")


def test_a_tesmart_tv_gets_a_display_order_that_mirrors_its_source_list():
    cls = make_television_class()
    assert install_display_order_patch(cls, tesmart_only) is True

    acc = cls("media_player.tesmart", ["Switch 2", "Alienware Alpha", "XBOX 360"])

    assert CHAR_DISPLAY_ORDER in acc.services[0][1]
    assert acc.serv_tv.values[CHAR_DISPLAY_ORDER] == base64.b64encode(encode_display_order(3)).decode()


def test_other_televisions_are_left_exactly_as_they_were():
    cls = make_television_class()
    install_display_order_patch(cls, tesmart_only)

    acc = cls("media_player.living_room_tv", ["HDMI 1", "HDMI 2"])

    assert acc.services[0][1] == ["RemoteKey"]
    assert acc.serv_tv.values == {}


def test_other_services_on_a_tesmart_accessory_are_not_touched():
    cls = make_television_class()
    install_display_order_patch(cls, tesmart_only)
    acc = cls("media_player.tesmart", ["A"])

    acc.add_preload_service("InputSource", ["Identifier"])

    assert acc.services[-1] == ("InputSource", ["Identifier"])


def test_a_tesmart_tv_without_sources_publishes_no_order():
    cls = make_television_class()
    install_display_order_patch(cls, tesmart_only)

    acc = cls("media_player.tesmart", [])

    assert acc.serv_tv.values == {}


def test_installing_twice_does_not_wrap_twice():
    cls = make_television_class()
    assert install_display_order_patch(cls, tesmart_only) is True
    init_after_first = cls.__init__
    assert install_display_order_patch(cls, tesmart_only) is True
    assert cls.__init__ is init_after_first

    acc = cls("media_player.tesmart", ["A", "B"])
    assert acc.services[0][1].count(CHAR_DISPLAY_ORDER) == 1


def test_an_unexpected_home_assistant_class_is_left_alone_with_a_warning(caplog):
    class Odd:
        pass

    with caplog.at_level(logging.WARNING):
        assert install_display_order_patch(Odd, tesmart_only) is False
    assert "no longer has" in caplog.text
    assert not hasattr(Odd, "_tesmart_display_order_installed")


def test_a_failure_while_setting_the_order_never_breaks_the_accessory(caplog):
    cls = make_television_class()
    install_display_order_patch(cls, tesmart_only)

    class Refusing(FakeService):
        def configure_char(self, *args, **kwargs):
            raise RuntimeError("pyhap says no")

    class RefusingTelevision(cls):
        def add_preload_service(self, service, chars=None, unique_id=None):
            return Refusing(chars)

    with caplog.at_level(logging.WARNING):
        RefusingTelevision("media_player.tesmart", ["A"])  # must not raise

    assert "could not set the HomeKit DisplayOrder" in caplog.text
