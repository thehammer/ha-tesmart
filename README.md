# ha-tesmart

A Home Assistant integration for **TESmart HDMI switches** (the 8x1 and 16x1 models with an Ethernet port). Each switch appears as a
`media_player` of device class `receiver`, with every enabled HDMI input as a selectable source. It follows the switch live over its
TCP control port (5000), so changing the input with the remote or the front buttons shows up in Home Assistant within a second.

It was written to replace the [homebridge-tesmart](https://github.com/thehammer/homebridge-tesmart) plugin when moving a home to Home
Assistant, and it keeps the behaviour that plugin had in Apple Home: the inputs appear in a fixed order (see below).

## Install

Copy `custom_components/tesmart` into your Home Assistant `custom_components` folder (or add this repository to HACS as a custom
repository), restart Home Assistant, then **Settings → Devices & services → Add integration → TESmart HDMI Switch** and enter the
switch's name and IP address, model, polling interval and whether to mute the buzzer and dim the LED.

By default every port is named `HDMI 1` … `HDMI 16`.

## Naming and hiding inputs

Inputs are stored in the config entry under `inputs`, one object per physical port:

```json
{ "physicalInput": 1, "enabled": true, "label": "Switch 2" }
```

A port with `"enabled": false` is left out of the source list. There is no screen for editing these yet: stop Home Assistant, edit the
`tesmart` entry in `.storage/core.config_entries`, and start it again. Renaming or hiding inputs changes their HomeKit identifiers (see
below), so reset the accessory afterwards.

## Order of the inputs

The source list is ordered by **port number** by default. Add `"sort_inputs": "name"` to the entry's data to list them
alphabetically (ignoring case, port number breaking ties).

### In Apple Home

Home Assistant's HomeKit bridge gives each TV input an identifier equal to its position in the source list (0, 1, 2, ...) and never
publishes a `DisplayOrder`, so the Home app orders the inputs however it likes. The Homebridge plugin this replaces published a
`DisplayOrder` and used the physical port (1-16) as the identifier. This integration gives **TESmart televisions only** the same shape:

* a `DisplayOrder` that mirrors the source list, and
* identifiers that start at **1**, not 0. HomeKit uses an `ActiveIdentifier` of 0 for "no input", and the input that was identifier 0 was
  the one Apple Home put last or left out of its list. (This is a diagnosis from observation, not documented Apple behaviour.) The
  mapping between Home Assistant's zero-based positions and the identifiers Home sees stays inside the hook, so picking an input in Home
  still selects that input.

How: on setup it wraps two methods of Home Assistant's HomeKit `TelevisionMediaPlayer` class (which `ReceiverMediaPlayer` inherits).
Other entities are untouched. If a Home Assistant upgrade changes that class, the hook logs a warning and does nothing: the switch keeps
working and only the ordering reverts.

Identifiers still follow positions in the source list, so adding, removing, renaming or re-sorting inputs shifts them, and Home may keep
its old picture until the accessory is reset (the `homekit.reset_accessory` service for the TESmart entity; in accessory mode this reloads
the accessory and keeps the pairing).

## Protocol notes

Frames are `AA BB 03 <command> … EE` over TCP port 5000. Select input *n*: `01 <n>` (n = 1…16). Ask for the active input: `10 00`;
the reply is `AA BB 03 11 <n-1> EE`. Buzzer: `02 00` mute, `02 01` unmute. LED timeout: `03 00` never, `03 0A` 10 s, `03 1E` 30 s.

## Development

```bash
python -m pip install pytest
python -m pytest
```

The ordering and encoding logic (`display_order.py`) and the HomeKit hook (`homekit_display_order.py`) are pure Python and are tested
without Home Assistant installed. The encoding is pinned to the bytes hap-nodejs produces for the same list.

## License

MIT
