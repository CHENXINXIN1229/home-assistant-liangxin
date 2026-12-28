"""Service and safety checks for curtains and two-speed fresh air."""

import asyncio
from collections import defaultdict
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, call

import pytest

pytest.importorskip("homeassistant")
from homeassistant.components.cover import CoverDeviceClass, CoverEntityFeature
from homeassistant.exceptions import HomeAssistantError

from custom_components.liangxin import cover, fan, select, sensor, switch
from custom_components.liangxin.api import (
    LiangxinError,
    _validate_ack,
    parse_device,
)
from custom_components.liangxin.coordinator import LiangxinCoordinator


def definition(number, code, kind, values=()):
    return {
        "id": number,
        "code": code,
        "type": kind,
        "mode": "rw",
        "range": list(values),
    }


def fixture(schema, dps):
    device = parse_device(
        {"devId": "fixture", "online": True, "schema": schema, "dps": dps}
    )
    coord = SimpleNamespace(
        data={"fixture": device},
        last_update_success=True,
        async_add_listener=Mock(),
        send=AsyncMock(),
    )
    return coord, device


def curtain(dual=True):
    commands = ("open", "stop", "close")
    return fixture(
        [
            definition(11, "control", "enum", commands),
            definition(14, "control_2", "enum", commands)
            if dual
            else definition(12, "percent_control", "value"),
            definition(15, "control_back", "bool"),
            definition(16, "reset", "bool"),
        ],
        {"11": "stop", "14": "close", "12": 100, "15": True, "16": False},
    )


def ventilation():
    return fixture(
        [
            definition(71, "ventila_switch", "bool"),
            definition(74, "ventila_fan_speed", "enum", ["high", "low"]),
            definition(75, "aircond_speed", "enum", ["low", "mid", "high"]),
            definition(76, "ventila_filter_reset", "bool"),
        ],
        {"71": False, "74": "high", "75": "mid", "76": False},
    )


def test_dual_curtain_separate_commands_and_original_sensors():
    c, d = curtain()
    d.dp_names = {"11": "A", "14": "B"}
    first, second = cover.build(c, d)
    assert first.unique_id != second.unique_id
    assert (first.name, second.name) == ("A", "B")
    assert len(list(sensor.build(c, d))) == 2
    for entity, key in ((first, "11"), (second, "14")):
        for cmd in ("open", "stop", "close"):
            asyncio.run(getattr(entity, f"async_{cmd}_cover")())
            c.send.assert_awaited_with("fixture", {key: cmd})
    assert c.send.await_count == 6


@pytest.mark.parametrize("position", [0, 50, 100, 101])
def test_target_percent_does_not_imply_curtain_position(position):
    c, d = curtain(False)
    d.dps["12"] = position
    (motor,) = cover.build(c, d)
    assert motor.device_class == CoverDeviceClass.CURTAIN
    assert motor.assumed_state and motor.is_closed is None
    assert motor.current_cover_position is None and motor.state is None
    assert motor.supported_features == (
        CoverEntityFeature.OPEN | CoverEntityFeature.CLOSE | CoverEntityFeature.STOP
    )
    asyncio.run(motor.async_close_cover())
    c.send.assert_awaited_once_with("fixture", {"11": "close"})


def test_ambiguous_or_readonly_channels_are_not_operable():
    c, d = curtain()
    first, second = cover.build(c, d)
    d.schema["control_2"].mode = "ro"
    assert first.available and not second.available
    d.schema["control"].range.remove("stop")
    assert not first.available and not list(cover.build(c, d))
    with pytest.raises(HomeAssistantError):
        asyncio.run(first.async_open_cover())
    c.send.assert_not_awaited()
    c, d = curtain(False)
    del d.schema["percent_control"]
    assert not list(cover.build(c, d))


def test_invalid_feedback_is_local_to_the_curtain_channel():
    c, d = curtain()
    first, second = cover.build(c, d)
    d.dps["11"] = None
    assert not first.available and second.available
    d.dps["11"] = "open"
    assert first.available
    d.online = False
    with pytest.raises(HomeAssistantError):
        asyncio.run(second.async_close_cover())
    c.send.assert_not_awaited()


def test_stop_does_not_wait_for_other_device_confirmation():
    c, d = curtain()
    c._commands = asyncio.Lock()
    c._curtain_locks = defaultdict(asyncio.Lock)
    c.client = AsyncMock()
    c.hass = Mock()
    c.async_request_refresh = AsyncMock()
    c.config_entry = SimpleNamespace(
        async_create_task=lambda hass, coro, name: asyncio.create_task(coro)
    )
    c._confirm = AsyncMock()

    async def run():
        async with c._commands:
            await asyncio.wait_for(
                LiangxinCoordinator.send(c, "fixture", {"14": "stop"}), timeout=1
            )
        await asyncio.sleep(0)
        c.client.publish_dps.assert_awaited_once_with("fixture", {"14": "stop"})
        c._confirm.assert_not_awaited()
        c.async_request_refresh.assert_awaited_once()
        assert d.dps["14"] == "close"
        c.client.publish_dps.side_effect = LiangxinError("rejected")
        with pytest.raises(HomeAssistantError):
            await LiangxinCoordinator.send(c, "fixture", {"11": "open"})
        assert c.async_request_refresh.await_count == 1

    asyncio.run(run())


@pytest.mark.parametrize(
    "result", [{"devId": "other"}, {"deviceId": "other"}, {"online": False}]
)
def test_wrong_or_offline_acknowledgment_is_not_success(result):
    with pytest.raises(LiangxinError):
        _validate_ack({"success": True, "result": result}, "fixture")


@pytest.mark.parametrize(
    "reply",
    [
        {"data": True},
        {"success": False, "result": True},
        {"success": True, "data": {"result": False}},
        {"result": True, "data": {"deviceId": "other"}},
    ],
)
def test_missing_or_contradictory_acknowledgment_is_not_success(reply):
    with pytest.raises(LiangxinError):
        _validate_ack(reply, "fixture")


@pytest.mark.parametrize("level", ["low", "high"])
def test_speed_selector_only_sets_the_ventilation_speed(level):
    c, d = ventilation()
    (selector,) = select.build(c, d)
    assert selector.options == ["low", "high"]
    assert selector.current_option == "high"
    asyncio.run(selector.async_select_option(level))
    c.send.assert_awaited_once_with("fixture", {"74": level})
    assert [e.unique_id for e in switch.build(c, d)] == ["fixture_71"]
    assert "fixture_74" in [e.unique_id for e in sensor.build(c, d)]
    assert d.dps["75"] == "mid" and not d.dps["71"]


@pytest.mark.parametrize(
    "percent,speed", [(1, "low"), (50, "low"), (51, "high"), (100, "high")]
)
def test_native_fan_starts_and_changes_only_its_own_speed(percent, speed):
    c, d = ventilation()
    (entity,) = fan.build(c, d)
    assert entity.speed_count == 2 and entity.percentage == 0
    asyncio.run(entity.async_turn_on(percentage=percent))
    c.send.assert_awaited_once_with("fixture", {"74": speed, "71": True})
    d.dps["71"] = True
    d.dps["74"] = speed
    assert entity.percentage == (50 if speed == "low" else 100)
    asyncio.run(entity.async_set_percentage(percent))
    asyncio.run(entity.async_set_percentage(0))
    assert c.send.await_args_list[-2:] == [
        call("fixture", {"74": speed}),
        call("fixture", {"71": False}),
    ]


def test_missing_or_invalid_speed_still_allows_power_off():
    c, d = ventilation()
    (entity,) = fan.build(c, d)
    (selector,) = select.build(c, d)
    d.dps.update({"71": True, "74": "unknown"})
    assert entity.available and entity.percentage is None and not selector.available
    with pytest.raises(HomeAssistantError):
        asyncio.run(entity.async_set_percentage(50))
    with pytest.raises(HomeAssistantError):
        asyncio.run(selector.async_select_option("low"))
    asyncio.run(entity.async_turn_off())
    c.send.assert_awaited_once_with("fixture", {"71": False})


def test_offline_and_unknown_ventilation_modes_never_send_commands():
    c, d = ventilation()
    (entity,) = fan.build(c, d)
    (selector,) = select.build(c, d)
    for value in (-1, 101, True, 1.5):
        with pytest.raises(HomeAssistantError):
            asyncio.run(entity.async_set_percentage(value))
    with pytest.raises(HomeAssistantError):
        asyncio.run(selector.async_select_option("auto"))
    d.online = False
    assert not entity.available and not selector.available
    with pytest.raises(HomeAssistantError):
        asyncio.run(entity.async_turn_on())
    d.online = True
    d.schema["ventila_fan_speed"].range.append("mid")
    assert not entity.available and not selector.available
    assert not list(fan.build(c, d)) and not list(select.build(c, d))
    c.send.assert_not_awaited()
