"""Entity and coordinator regression tests with real Home Assistant classes."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

pytest.importorskip("homeassistant")
from homeassistant.components.climate import HVACMode
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.update_coordinator import UpdateFailed

from custom_components.liangxin import (
    binary_sensor,
    climate,
    fan,
    select,
    sensor,
    switch,
)
from custom_components.liangxin.api import (
    LiangxinAuthError,
    LiangxinConnectionError,
    parse_device,
)
from custom_components.liangxin.config_flow import credentials
from custom_components.liangxin.coordinator import LiangxinCoordinator


def dp(i, c, t, mode="rw", **props):
    return {
        "id": i,
        "code": c,
        "type": "obj",
        "mode": mode,
        "property": {"type": t, **props},
    }


def panel(prefix="heating"):
    return parse_device(
        {
            "devId": "dev",
            "online": True,
            "dataPointInfo": {
                "dps": {
                    "101": False,
                    "102": 23,
                    "104": "hot",
                    "105": "low",
                    "111": True,
                    "117": 20,
                    "119": False,
                    "24": 218,
                }
            },
            "schema": [
                dp(101, "aircond_switch", "bool"),
                dp(102, "aircond_temp_set", "value", min=16, max=32, step=1),
                dp(104, "aircond_mode", "enum", range=["hot", "cold", "wet", "wind"]),
                dp(105, "aircond_speed", "enum", range=["low", "mid", "high"]),
                dp(111, prefix + "_switch", "bool"),
                dp(117, prefix + "_temp_set", "value", min=5, max=35, step=1),
                dp(119, prefix + "_valve_state", "bool", "ro"),
                dp(24, "temp_current", "value", "ro", scale=1),
                dp(150, "reset", "bool"),
                dp(140, "ventila_filter_reset", "bool"),
                dp(3, "switch_2", "bool"),
                dp(4, "unknown", "bool", ""),
            ],
        }
    )


def coordinator(d):
    c = SimpleNamespace(
        data={d.dev_id: d},
        last_update_success=True,
        send=AsyncMock(),
        client=AsyncMock(),
        async_add_listener=Mock(),
        async_refresh=AsyncMock(),
        config_entry=Mock(),
        _commands=asyncio.Lock(),
    )
    c._confirm = LiangxinCoordinator._confirm.__get__(c)
    c.async_set_updated_data = Mock(side_effect=lambda data: setattr(c, "data", data))
    return c


def climates(c):
    return [
        climate.LiangxinClimate(c, "dev", channel)
        for channel in climate.circuits(c.data["dev"])
    ]


@pytest.mark.parametrize("prefix", ["heater", "heating"])
def test_separate_channels(prefix):
    d = panel(prefix)
    c = coordinator(d)
    ac, heat = climates(c)
    assert (
        ac.unique_id != heat.unique_id
        and heat.hvac_mode == HVACMode.HEAT
        and ac.hvac_mode == HVACMode.OFF
    )
    assert heat.native_current_temperature == ac.native_current_temperature == 21.8
    assert heat.native_target_temperature == 20 and ac.native_target_temperature == 23
    assert heat.min_temp == 5 and ac.min_temp == 16
    asyncio.run(heat.async_set_temperature(temperature=19))
    c.send.assert_awaited_once_with("dev", {"117": 19})
    asyncio.run(ac.async_set_hvac_mode(HVACMode.COOL))
    c.send.assert_awaited_with("dev", {"101": True, "104": "cold"})
    asyncio.run(ac.async_set_fan_mode("high"))
    c.send.assert_awaited_with("dev", {"105": "high"})
    asyncio.run(heat.async_turn_off())
    c.send.assert_awaited_with("dev", {"111": False})


@pytest.mark.parametrize("temp", [4, 36, 17.3, float("nan"), float("inf"), None])
def test_invalid_temperature(temp):
    c = coordinator(panel())
    heat = climates(c)[1]
    with pytest.raises(HomeAssistantError):
        asyncio.run(heat.async_set_temperature(temperature=temp))
    c.send.assert_not_awaited()


def test_switch_safety_and_offline():
    d = panel()
    c = coordinator(d)
    (sw,) = switch.build(c, d)
    assert sw._code == "switch_2"
    assert d.schema["reset"].accepts(True) is False
    assert d.schema["ventila_filter_reset"].accepts(True) is False
    online, valve, other = binary_sensor.build(c, d)
    assert online.is_on and valve.is_on is False and other.is_on is None
    d.online = False
    assert online.available and online.is_on is False
    assert not sw.available and not valve.available and not climates(c)[1].available
    with pytest.raises(HomeAssistantError):
        asyncio.run(sw.async_turn_on())
    c.send.assert_not_awaited()


def test_current_temp_only_is_not_a_thermostat():
    d = parse_device(
        {
            "devId": "dev",
            "online": True,
            "schema": [dp(1, "temp_current", "value", "ro", scale=1)],
            "dps": {"1": 219},
        }
    )
    c = coordinator(d)
    assert not climates(c)
    (current,) = sensor.build(c, d)
    assert current.native_value == 21.9


def test_dynamic_registration():
    d = panel()
    c = coordinator(d)
    c.data = {}
    entry = SimpleNamespace(runtime_data=c, async_on_unload=Mock())
    entities = []
    asyncio.run(climate.async_setup_entry(None, entry, entities.extend))
    assert not entities
    c.data = {"dev": d}
    update = c.async_add_listener.call_args.args[0]
    update()
    update()
    assert len(entities) == 2
    c.data = {}
    assert all(not e.available for e in entities)
    entry.async_on_unload.assert_called_once()


@pytest.mark.parametrize(
    "cause,error",
    [
        (LiangxinConnectionError, UpdateFailed),
        (LiangxinAuthError, ConfigEntryAuthFailed),
    ],
)
def test_poll_failure(cause, error):
    c = coordinator(panel())
    c.client.get_all_devices.side_effect = cause()
    with pytest.raises(error):
        asyncio.run(LiangxinCoordinator._async_update_data(c))


@pytest.mark.parametrize("match", [True, False])
def test_read_after_write(monkeypatch, match):
    c = coordinator(panel())
    monkeypatch.setattr(asyncio, "sleep", AsyncMock())
    c.client.get_dps.side_effect = [
        {"117": 20},
        {"117": 19 if match else 20},
        {"117": 20},
    ]
    call = LiangxinCoordinator.send(c, "dev", {"117": 19})
    if match:
        asyncio.run(call)
        assert c.data["dev"].dps["117"] == 19 and c.data["dev"].dps["102"] == 23
    else:
        with pytest.raises(HomeAssistantError):
            asyncio.run(call)
        assert c.data["dev"].dps["117"] == 20
    c.client.publish_dps.assert_awaited_once_with("dev", {"117": 19})


def test_reauth_and_invalid_dp():
    c = coordinator(panel())
    for command in ({"119": True}, {"150": True}, {"117": 39}, {"999": 1}):
        with pytest.raises(HomeAssistantError):
            asyncio.run(LiangxinCoordinator.send(c, "dev", command))
    c.client.publish_dps.assert_not_awaited()
    c.hass = Mock()
    c.client.publish_dps.side_effect = LiangxinAuthError()
    with pytest.raises(HomeAssistantError):
        asyncio.run(LiangxinCoordinator.send(c, "dev", {"117": 19}))
    c.config_entry.async_start_reauth.assert_called_once()
    assert credentials(True)({"password": "sample"}) == {"password": "sample"}


def test_custom_labels_and_ambiguous_switch():
    d = panel()
    c = coordinator(d)
    d.dp_names = {"3": "通道 A"}
    (sw,) = switch.build(c, d)
    assert sw.name == "通道 A"
    d.dp_names["3"] = "通道 B"
    assert sw.name == "通道 B"
    combo = parse_device(
        {
            "devId": "dev",
            "schema": [dp(191, "switch", "bool"), dp(101, "aircond_switch", "bool")],
            "dataPointInfo": {"dpName": {"191": "面板"}},
        }
    )
    assert combo.dp_names == {"191": "面板"}
    assert not list(switch.build(c, combo))


def test_two_curtain_control_sensors_are_not_position():
    d = parse_device(
        {
            "devId": "dev",
            "online": True,
            "schema": [dp(1, "control", "enum"), dp(4, "control_2", "enum")],
            "dataPointInfo": {
                "dps": {"1": "close", "4": "stop"},
                "dpName": {"1": "A", "4": "B"},
            },
        }
    )
    a, b = sensor.build(coordinator(d), d)
    assert a.name == "A · 控制指令" and b.name == "B · 控制指令"
    assert a.native_value == "close" and b.native_value == "stop"


def test_breaker_cycle_preserves_entity_and_never_queues_commands():
    def light(online, state):
        return parse_device(
            {
                "devId": "lamp",
                "cloudOnline": online,
                "schema": [dp(1, "switch_1", "bool")],
                "dataPointInfo": {"dpName": {"1": "A"}, "dps": {"1": state}},
            }
        )

    d = light(True, True)
    c = coordinator(d)
    entities = []
    entry = SimpleNamespace(runtime_data=c, async_on_unload=Mock())
    asyncio.run(switch.async_setup_entry(None, entry, entities.extend))
    (sw,) = entities
    update = c.async_add_listener.call_args.args[0]
    assert sw.available and sw.is_on
    uid = sw.unique_id
    for snapshot in ({"lamp": light(False, True)}, {}, {"lamp": light(False, False)}):
        c.data = snapshot
        update()
        assert not sw.available
        with pytest.raises(HomeAssistantError):
            asyncio.run(sw.async_turn_on())
    c.data = {"lamp": light(True, False)}
    update()
    assert entities == [sw] and sw.available and sw.is_on is False
    assert sw.unique_id == uid and sw.name == "A"
    c.send.assert_not_awaited()


def test_one_device_read_failure_does_not_break_other_devices():
    first = panel()
    first.dps = {}
    other = panel()
    other.dev_id = "other"
    c = coordinator(first)
    c.client.get_all_devices.return_value = [first, other]
    c.client.get_dps.side_effect = [LiangxinConnectionError(), {"117": 19, "111": True}]
    c.data = asyncio.run(LiangxinCoordinator._async_update_data(c))
    heat = climates(c)[1]
    assert not heat.available
    assert binary_sensor.Connectivity(c, first.dev_id).is_on
    assert climate.LiangxinClimate(c, "other", heat.c).available
    with pytest.raises(HomeAssistantError):
        asyncio.run(LiangxinCoordinator.send(c, first.dev_id, {"117": 21}))
    c.client.publish_dps.assert_not_awaited()
    c.data = asyncio.run(LiangxinCoordinator._async_update_data(c))
    assert heat.available and heat.native_target_temperature == 19


def test_status_auth_failure_is_account_wide():
    d = panel()
    d.dps = {}
    c = coordinator(d)
    c.client.get_all_devices.return_value = [d]
    c.client.get_dps.side_effect = LiangxinAuthError()
    with pytest.raises(ConfigEntryAuthFailed):
        asyncio.run(LiangxinCoordinator._async_update_data(c))


def test_only_build_entities_when_schema_changes():
    d = panel()
    c = coordinator(d)
    entry = SimpleNamespace(runtime_data=c, async_on_unload=Mock())
    create = Mock(wraps=switch.build)
    entities = []
    switch.register(entry, entities.extend, create)
    update = c.async_add_listener.call_args.args[0]
    d.dps["3"] = True
    update()
    assert create.call_count == 1 and entities[0].is_on
    d.schema["switch_3"] = parse_device(
        {"devId": "dev", "schema": [dp(8, "switch_3", "bool")]}
    ).schema["switch_3"]
    update()
    assert create.call_count == 2 and len(entities) == 2


@pytest.mark.parametrize("prefix", ["heater", "heating"])
def test_three_way_panel_routes_all_entities_by_circuit(prefix):
    d = panel(prefix)
    d.name = "客厅地暖 空调 新风"
    c = coordinator(d)
    assert all(e.device_info.name == d.name for e in climates(c))
    extra = parse_device(
        {
            "devId": "dev",
            "schema": [
                dp(110, "aircond_sleep", "bool"),
                dp(115, "heater_frost", "bool"),
                dp(131, "ventila_switch", "bool"),
                dp(134, "ventila_fan_speed", "enum", range=["low", "high"]),
                dp(142, "ventila_fault", "value", "ro"),
            ],
        }
    )
    d.schema.update(extra.schema)
    d.dps.update({"110": False, "115": False, "131": True, "134": "high", "142": 0})
    ac, heat = climates(c)
    (vent,) = fan.build(c, d)
    (speed,) = select.build(c, d)
    channels = {
        e.unique_id: e
        for platform in (sensor, switch, binary_sensor)
        for e in platform.build(c, d)
    }
    for identifier, name, entities in [
        ("dev", "客厅空调", [ac, channels["dev_110"], channels["dev_online"]]),
        ("dev:heater", "客厅地暖", [heat, channels["dev_115"], channels["dev_119"]]),
        (
            "dev:ventila",
            "客厅新风",
            [
                vent,
                speed,
                channels["dev_131"],
                channels["dev_134"],
                channels["dev_142"],
            ],
        ),
    ]:
        for entity in entities:
            assert entity.device_info.identifiers == {("liangxin", identifier)}
            assert entity.device_info.name == name
    assert channels["dev_134"].name == "风速反馈"
    assert channels["dev_119"].name == "阀门状态"
    d.dp_names["131"] = "自定义"
    assert channels["dev_131"].name == "自定义"
    assert ac.name is heat.name is vent.name is None
    assert heat.unique_id == "dev_climate_" + prefix
    assert ac.unique_id == "dev_climate_aircond"
    for entity, key in ((heat, "111"), (ac, "101"), (vent, "131")):
        asyncio.run(entity.async_turn_off())
        c.send.assert_awaited_with("dev", {key: False})
    assert c.send.await_count == 3
