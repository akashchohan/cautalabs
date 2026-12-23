"""The Bluetooth side of core/remote.py. It runs in the Pi's own Python, which has D-Bus, as a program of its own.

The Pi shows itself to the iPhone as an accessory. Once paired, the iPhone lends it its media keys (Apple Media Service),
for whichever app plays: Safari, YouTube, a podcast. In: one JSON order a line. Out: one JSON line for each news.
"""

import json
import sys
import time

import dbus
import dbus.mainloop.glib
import dbus.service
from gi.repository import GLib

SERVICE = "89d3502b-0f36-433a-8ef4-c502ad55f8dc"
NOTICES = "7905f431-b5ce-4e99-a40f-4b1e122d00d0"  # iPhones list an accessory in Settings when it asks for this one. Never read
KEYS = "9b3c81d8-57b1-4a8a-b8df-0e56f7ca51c2"
NEWS = "2f7cabce-808d-411f-9a0c-bb92ba96c102"
PROPERTIES, OBJECTS = "org.freedesktop.DBus.Properties", "org.freedesktop.DBus.ObjectManager"
OPEN_SECONDS = 180  # how long a new phone may pair, after the owner asked for it
NAMES = {(0, 0): "app", (0, 1): "playing", (2, 0): "artist", (2, 2): "title"}


def say(**news) -> None:
    print(json.dumps(news), flush=True)


class Sign(dbus.service.Object):
    """What the Pi sends out so that the iPhone finds it."""

    @dbus.service.method(PROPERTIES, in_signature="s", out_signature="a{sv}")
    def GetAll(self, _):
        return {
            "Type": "peripheral",
            "LocalName": "Cauta",
            "SolicitUUIDs": dbus.Array([NOTICES], signature="s"),
            "Discoverable": dbus.Boolean(remote.is_open),
        }

    @dbus.service.method("org.bluez.LEAdvertisement1")
    def Release(self):
        remote.shown = False


class Agent(dbus.service.Object):
    """Answers the Pi's side of a pairing: yes only while the owner asked for it. No device may ever play its sound here."""

    def check(self) -> None:
        if not remote.is_open:
            raise dbus.DBusException("Not now", name="org.bluez.Error.Rejected")

    @dbus.service.method("org.bluez.Agent1", in_signature="ou")
    def RequestConfirmation(self, device, code):
        self.check()
        say(code=f"{code:06d}")

    @dbus.service.method("org.bluez.Agent1", in_signature="o")
    def RequestAuthorization(self, device):
        self.check()

    @dbus.service.method("org.bluez.Agent1", in_signature="os")
    def AuthorizeService(self, device, uuid):
        raise dbus.DBusException("Only the media keys", name="org.bluez.Error.Rejected")

    @dbus.service.method("org.bluez.Agent1")
    def Cancel(self):
        pass

    @dbus.service.method("org.bluez.Agent1")
    def Release(self):
        pass


class Remote:
    def __init__(self):
        self.until = 0.0  # a new phone may pair until then
        self.shown = False  # the sign is out
        self.phone, self.keys, self.taking, self.keys_path = "", None, "", ""

    @property
    def is_open(self) -> bool:
        return time.monotonic() < self.until

    def start(self) -> None:
        self.bus = dbus.SystemBus()
        self.sign, self.agent = Sign(self.bus, "/cauta/sign"), Agent(self.bus, "/cauta/agent")
        self.bus.add_signal_receiver(self.changed, "PropertiesChanged", PROPERTIES, "org.bluez", path_keyword="path")
        self.bus.add_signal_receiver(lambda *_: self.look(), "InterfacesAdded", OBJECTS, "org.bluez")
        adapters = [path for path, parts in self.objects().items() if "org.bluez.LEAdvertisingManager1" in parts]
        if not adapters:
            say(problem="The Pi has no Bluetooth")
            raise SystemExit(1)
        self.adapter = self.bus.get_object("org.bluez", adapters[0])
        self.agents = dbus.Interface(self.bus.get_object("org.bluez", "/org/bluez"), "org.bluez.AgentManager1")
        self.agents.RegisterAgent("/cauta/agent", "DisplayYesNo")
        self.look()
        GLib.timeout_add_seconds(20, lambda: self.look() or True)

    def objects(self) -> dict:
        return dbus.Interface(self.bus.get_object("org.bluez", "/"), OBJECTS).GetManagedObjects()

    def look(self) -> None:
        """Find the iPhone and its keys, and show or hide the sign."""
        found = self.objects()
        phones = {
            path: parts["org.bluez.Device1"]
            for path, parts in found.items()
            if "org.bluez.Device1" in parts and SERVICE in [str(uuid).lower() for uuid in parts["org.bluez.Device1"].get("UUIDs", [])]
        }
        paired = any(phone.get("Paired") for phone in phones.values())
        here = next((path for path, phone in phones.items() if phone.get("Connected") and phone.get("ServicesResolved")), "")
        keys = next((path for path, parts in found.items() if here and path.startswith(here) and parts.get("org.bluez.GattCharacteristic1", {}).get("UUID") == KEYS), "")
        news = next((path for path, parts in found.items() if here and path.startswith(here) and parts.get("org.bluez.GattCharacteristic1", {}).get("UUID") == NEWS), "")
        if not keys or not news:
            self.phone, self.keys = "", None
        elif here not in (self.phone, self.taking) and (phones[here].get("Paired") or self.is_open):
            self.take(here, keys, news)
        battery = found.get(here, {}).get("org.bluez.Battery1", {}).get("Percentage")
        self.show(self.is_open or (paired and not self.phone))
        say(battery=None if battery is None else int(battery), paired=bool(paired), connected=bool(self.phone), open=self.is_open and not self.phone)

    def take(self, phone: str, keys: str, news: str) -> None:
        """Ask the iPhone to tell what plays. The first time, this is what makes it ask its owner to pair, so nothing here may wait."""
        part = {path: dbus.Interface(self.bus.get_object("org.bluez", path), "org.bluez.GattCharacteristic1") for path in (keys, news)}
        steps = [("StartNotify", keys), ("StartNotify", news), ("WriteValue", news, [0, 0, 1]), ("WriteValue", news, [2, 0, 2])]
        self.taking, self.keys_path = phone, keys

        def failed(error) -> None:
            self.taking = ""
            say(problem=str(error)[:200])

        def step(*_) -> None:
            if not steps:
                self.taking, self.phone, self.keys, self.until = "", phone, part[keys], 0.0
                return self.look()
            what, path, *wish = steps.pop(0)
            more = (dbus.Array(wish[0], signature="y"), {"type": "request"}) if wish else ()
            getattr(part[path], what)(*more, reply_handler=step, error_handler=failed, timeout=60)

        step()

    def show(self, on: bool) -> None:
        if on == self.shown:
            return
        self.shown = on
        signs = dbus.Interface(self.adapter, "org.bluez.LEAdvertisingManager1")

        def failed(error) -> None:
            self.shown = False
            say(problem=str(error)[:200])

        if on:
            signs.RegisterAdvertisement("/cauta/sign", {}, reply_handler=lambda: None, error_handler=failed)
        else:
            signs.UnregisterAdvertisement("/cauta/sign", reply_handler=lambda: None, error_handler=lambda error: None)

    def changed(self, what, values, _, path) -> None:
        if what == "org.bluez.Device1" and {"Connected", "ServicesResolved", "Paired", "UUIDs"} & set(values):
            self.look()
        elif what == "org.bluez.Battery1":
            self.look()
        elif what == "org.bluez.GattCharacteristic1" and "Value" in values and (mine := self.phone or self.taking) and path.startswith(mine):
            value = bytes(values["Value"])
            if path == self.keys_path:
                say(can=list(value))
            elif len(value) >= 3 and (name := NAMES.get((value[0], value[1]))):
                words = value[3:].decode("utf-8", "ignore")
                say(**{name: words.startswith("1") if name == "playing" else words})

    def order(self, wish: dict) -> None:
        if wish.get("pair"):
            self.until = time.monotonic() + OPEN_SECONDS
            self.agents.RequestDefaultAgent("/cauta/agent")
            self.show(False)  # a new sign, which every phone can see now
            GLib.timeout_add(300, lambda: self.look())
            GLib.timeout_add_seconds(OPEN_SECONDS + 1, lambda: self.show(False) or self.look())
        elif "key" in wish and self.keys:
            try:
                self.keys.WriteValue(dbus.Array([wish["key"]], signature="y"), {"type": "request"}, timeout=5)
                say(pressed=wish["key"])
            except dbus.DBusException as error:
                say(problem=str(error)[:200])


def read(source, condition) -> bool:
    line = sys.stdin.readline()
    if not line:
        loop.quit()  # Cauta has ended
        return False
    remote.order(json.loads(line))
    return True


if __name__ == "__main__":
    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    loop, remote = GLib.MainLoop(), Remote()
    remote.start()
    GLib.io_add_watch(sys.stdin.fileno(), GLib.IO_IN | GLib.IO_HUP, read)
    loop.run()
