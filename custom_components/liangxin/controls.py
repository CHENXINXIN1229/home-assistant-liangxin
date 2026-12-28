"""Match known control channels by schema, never by the room name or DP number."""

import re

from .api import DpSchema, LiangxinDevice

VENT_POWER = "ventila_switch"
VENT_SPEED = "ventila_fan_speed"
SPEEDS = ["low", "high"]
CURTAIN_CODES = ("control", "control_2")
PANEL_PARTS = {"aircond": "空调", "heater": "地暖", "ventila": "新风"}


def is_three_way_panel(device: LiangxinDevice) -> bool:
    """Leave single and dual thermostats in their existing registry devices."""
    codes = device.schema.keys()
    return {"aircond_switch", "aircond_temp_set", VENT_POWER} <= codes and (
        {"heater_switch", "heater_temp_set"} <= codes
        or {"heating_switch", "heating_temp_set"} <= codes
    )


def panel_part(device: LiangxinDevice, code: str) -> tuple[str, str]:
    """Keep the original registry device for AC and shared panel diagnostics."""
    if not is_three_way_panel(device):
        return device.dev_id, device.name
    prefix = code.partition("_")[0]
    if prefix == "heating":
        prefix = "heater"
    if prefix not in PANEL_PARTS:
        prefix = "aircond"
    identifier = device.dev_id
    if prefix != "aircond":
        identifier = f"{identifier}:{prefix}"
    # Strip the combined function list while retaining the App's room prefix.
    base = re.split(
        r"中央空调|空调|地暖|新风|三合一|温控|多功能面板",
        device.name if device.name != device.dev_id else "",
        maxsplit=1,
    )[0].rstrip(" -_·（(/、+")
    return identifier, base + PANEL_PARTS[prefix]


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
