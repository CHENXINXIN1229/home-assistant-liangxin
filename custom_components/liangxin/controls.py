"""Match known control channels by schema, never by the room name or DP number."""

import re
from dataclasses import dataclass

from .api import DpSchema, LiangxinDevice

VENT_POWER = "ventila_switch"
VENT_SPEED = "ventila_fan_speed"
SPEEDS = ["low", "high"]
CURTAIN_CODES = ("control", "control_2")
PANEL_PARTS = {"aircond": "空调", "heater": "地暖", "ventila": "新风"}


@dataclass(frozen=True)
class Circuit:
    key: str
    name: str | None
    target: str
    current: str | None
    power: str | None
    mode: str | None
    fan: str | None


def circuits(device):
    defs = device.schema

    def find(t, *codes):
        return next((c for c in codes if c in defs and defs[c].type == t), None)

    for key, name in (
        ("aircond", "空调"),
        ("heater", "地暖"),
        ("heating", "地暖"),
        ("", ""),
    ):
        pre = key + "_" if key else ""
        target = find("value", pre + "temp_set")
        if not target or not defs[target].writable:
            continue
        current = find("value", pre + "temp_current", "temp_current")
        power = find(
            "bool", pre + "switch", pre + "switch_1", pre + "power", pre + "on_off"
        )
        mode = find("enum", pre + "mode", pre + "work_mode", pre + "hvac_mode")
        fan = find("enum", pre + "speed", pre + "fan_speed", pre + "level")
        if not power or not defs[power].writable:
            continue
        yield Circuit(key, name or None, target, current, power, mode, fan)


def panel_parts(device: LiangxinDevice) -> tuple[str, ...]:
    """Use the same writable circuits as the climate entities, even when offline."""
    parts = []
    for circuit in circuits(device):
        if not circuit.key:
            continue
        part = "heater" if circuit.key == "heating" else circuit.key
        if part not in parts:
            parts.append(part)
    power = device.schema.get(VENT_POWER)
    if power and power.type == "bool" and power.writable:
        parts.append("ventila")
    return tuple(parts)


def is_split_panel(device: LiangxinDevice) -> bool:
    return len(panel_parts(device)) > 1


def panel_part(device: LiangxinDevice, code: str) -> tuple[str, str]:
    """Give each circuit its own HA device while routing writes to the same panel."""
    parts = panel_parts(device)
    if len(parts) < 2:
        return device.dev_id, device.name
    prefix = code.partition("_")[0]
    if prefix == "heating":
        prefix = "heater"
    # The first circuit (AC when present) keeps the physical ID and diagnostics.
    if prefix not in parts:
        prefix = parts[0]
    identifier = device.dev_id if prefix == parts[0] else f"{device.dev_id}:{prefix}"
    # The room can precede or follow the list of panel functions in the App.
    label = device.name if device.name != device.dev_id else ""
    pieces = re.split(
        r"中央空调|空调|地暖|新风|[二两三]合一|温控器?|多功能面板|面板",
        label,
    )
    labels = (piece.strip(" -_·（）()/、+&") for piece in pieces)
    room = next((s for s in labels if s not in {"", "和", "与", "及"}), "")
    return identifier, room + PANEL_PARTS[prefix]


def is_curtain(device: LiangxinDevice, dp: DpSchema | None) -> bool:
    """Recognize a two-channel panel or a motor with a percentage control."""
    if not dp or dp.code not in CURTAIN_CODES:
        return False
    schema = device.schema
    motor = schema.get("percent_control")
    panel = all(
        code in schema and schema[code].type == "enum" for code in CURTAIN_CODES
    )
    return (
        (
            panel
            or (dp.code == "control" and motor is not None and motor.type == "value")
        )
        and dp.type == "enum"
        and dp.writable
        and set(dp.range) == {"open", "stop", "close"}
        and sum(s.dp_id == dp.dp_id for s in schema.values()) == 1
    )


def has_ventilation(device: LiangxinDevice) -> bool:
    """Only expose the confirmed two-speed ventilation circuit on combo panels."""
    power = device.schema.get(VENT_POWER)
    speed = device.schema.get(VENT_SPEED)
    return (
        power is not None
        and power.type == "bool"
        and power.writable
        and speed is not None
        and speed.type == "enum"
        and speed.writable
        and set(speed.range) == set(SPEEDS)
        and power.dp_id != speed.dp_id
        and sum(s.dp_id in (power.dp_id, speed.dp_id) for s in device.schema.values())
        == 2
    )
