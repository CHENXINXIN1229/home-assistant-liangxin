"""Offline regression cases for device identity, status readiness and discovery."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest

pytest.importorskip("homeassistant")
from homeassistant.exceptions import HomeAssistantError

from custom_components.liangxin.api import (
    LiangxinClient,
    LiangxinConnectionError,
    LiangxinError,
    parse_device,
)
from custom_components.liangxin.coordinator import LiangxinCoordinator
from custom_components.liangxin.switch import build


def lamp(device_id, **extra):
    return {
        "devId": device_id,
        "online": True,
        "schema": [{"id": 1, "code": "switch", "type": "bool", "mode": "rw"}],
        "dps": {"1": False},
        **extra,
    }


def offline_client(*responses):
    client = LiangxinClient(None, "demo", "fixture")
    sdk = Mock(_call=AsyncMock(side_effect=responses), login_with_password=AsyncMock())
    client._new_client = lambda: sdk
    client._client = sdk
    client._logged_in = True
    return client


def coordinator(client, device):
    coord = SimpleNamespace(
        data={device.dev_id: device},
        last_update_success=True,
        client=client,
        async_refresh=AsyncMock(),
        config_entry=None,
        _commands=asyncio.Lock(),
        async_add_listener=Mock(),
    )
    coord._confirm = LiangxinCoordinator._confirm.__get__(coord)
    coord.send = LiangxinCoordinator.send.__get__(coord)
    coord.async_set_updated_data = Mock(
        side_effect=lambda data: setattr(coord, "data", data)
    )
    client._devices = coord.data.copy()
    return coord


@pytest.mark.parametrize("wrapper", ["result", "data"])
def test_never_confirm_a_write_from_another_device(wrapper):
    """回读设备 B 的状态不能让设备 A 的写入显示成功。"""
    reply = {"success": True, wrapper: {"devId": "B", "dps": {"1": True}}}
    client = offline_client({"success": True, "result": True}, reply, reply, reply)
    device = parse_device(lamp("A"))
    coord = coordinator(client, device)
    with (
        patch("asyncio.sleep", new_callable=AsyncMock),
        pytest.raises(HomeAssistantError),
    ):
        asyncio.run(coord.send("A", {"1": True}))
    assert coord.data["A"].dps["1"] is False
    assert (
        sum(
            call.args[0] == "thing.m.device.dp.publish"
            for call in client._client._call.await_args_list
        )
        == 1
    )


@pytest.mark.parametrize("raw", [{}, {"online": True}, {"dps": {"1": None}}])
def test_no_control_until_received_device_status(raw):
    """只有在线标记或空值时，不能把设备当成状态读取成功。"""
    device = parse_device(lamp("A", dps={}))
    client = offline_client(
        {"success": True, "result": {"devId": "A", **raw}},
        {"success": True, "result": True},
        {"success": True, "result": {"devId": "A", "dps": {"1": True}}},
    )
    client.get_all_devices = AsyncMock(return_value=[device])
    coord = coordinator(client, device)
    coord.data = asyncio.run(LiangxinCoordinator._async_update_data(coord))
    (entity,) = build(coord, device)
    was_available = entity.available
    with (
        patch("asyncio.sleep", new_callable=AsyncMock),
        pytest.raises(HomeAssistantError),
    ):
        asyncio.run(entity.async_turn_on())
    assert not was_available
    assert all(
        call.args[0] != "thing.m.device.dp.publish"
        for call in client._client._call.await_args_list
    )


def test_owned_and_shared_devices_in_same_payload():
    """同一响应里的自有和共享设备都应出现在列表中。"""
    payload = {"devices": [lamp("own")], "sharedDevices": [lamp("shared")]}
    client = offline_client({"success": True, "result": payload})
    assert {d.dev_id for d in asyncio.run(client.get_devices("demo"))} == {
        "own",
        "shared",
    }


def test_unknown_product_in_second_home_does_not_hide_first_home():
    """另一个家庭仅有未知型号时，仍保留已识别设备的状态。"""
    client = offline_client(
        {"result": [{"gid": 1}, {"gid": 2}]},
        {"result": [lamp("known")]},
        {"result": [{"devId": "unknown", "online": True, "productId": "new"}]},
        {"result": []},
    )
    devices = asyncio.run(client.get_all_devices())
    assert any(d.dev_id == "known" and d.online for d in devices)
    assert len(devices) == 2
    unknown = next(d for d in devices if d.dev_id == "unknown")
    assert unknown.online and not unknown.schema and not unknown.can_write({"1": True})


@pytest.mark.parametrize(
    "body",
    [
        {"devId": "B", "result": {"devId": "A", "dps": {"1": True}}},
        {"result": {"data": {"deviceId": "B", "dps": {"1": True}}}},
        {"dataPointInfo": {"devId": "B", "dps": {"1": True}}},
        {"status": [{"devId": "B", "id": 1, "value": True}]},
        {"dps": {"1": {"devId": "B", "value": True}}},
    ],
)
def test_mismatched_identifier_in_nested_status(body):
    with pytest.raises(LiangxinError, match="设备不符"):
        asyncio.run(offline_client(body).get_dps("A"))


def test_invalid_channel_is_blocked_even_with_other_readings():
    d = parse_device(lamp("A", dps={"1": None, "2": False}))
    d.schema["switch_2"] = parse_device(
        lamp("A", schema=[{"id": 2, "code": "switch_2", "type": "bool", "mode": "rw"}])
    ).schema["switch_2"]
    client = offline_client()
    c = coordinator(client, d)
    unavailable, ready = build(c, d)
    assert not unavailable.available and ready.available
    assert d.can_write({"2": True}) and not d.can_write({"1": False, "2": True})
    with pytest.raises(LiangxinError):
        asyncio.run(client.publish_dps("A", {"1": True}))
    client._client._call.assert_not_awaited()
    d.update_dps({"switch": "off"})
    assert unavailable.available and unavailable.is_on is False
    assert d.can_write({"1": True})


def test_shared_duplicates_keep_known_route_and_schema():
    response = {
        "result": {
            "devices": [lamp("A", gwId="gateway")],
            "sharedDevices": [lamp("A", schema=[]), lamp("B")],
            "groupDevices": [lamp("C")],
        }
    }
    client = offline_client(response)
    devices = asyncio.run(client.get_devices("home"))
    assert [d.dev_id for d in devices] == ["A", "B", "C"]
    assert devices[0].gateway_id == "gateway" and devices[0].schema


def test_unknown_product_recovers_on_next_refresh():
    home = {"result": [{"gid": 1}]}
    row = {"result": [lamp("A", productId="model", schema=[])]}
    product = {"id": "model", "schema": lamp("A")["schema"]}
    client = offline_client(home, row, [], home, row, [product])

    async def poll():
        (first,) = await client.get_all_devices()
        assert not first.can_write({"1": True})
        (second,) = await client.get_all_devices()
        assert second.dev_id == first.dev_id and second.can_write({"1": True})

    asyncio.run(poll())


def test_product_outage_is_not_an_empty_schema():
    row = {"result": [lamp("A", productId="model", schema=[])]}
    with pytest.raises(LiangxinConnectionError):
        asyncio.run(offline_client(row, TimeoutError()).get_devices("home"))


@pytest.mark.parametrize(
    "snapshot",
    [
        {"online": False, "dps": {"1": True}},
        {"dataPointInfo": {"cloudOnline": "offline", "dps": {"1": True}}},
        {"status": [{"id": 1, "value": True, "isOnline": 0}]},
        {"dps": {"1": {"value": True, "online": "false"}}},
    ],
)
def test_offline_cached_status_cannot_confirm_command(snapshot):
    reply = {"success": True, "result": snapshot}
    client = offline_client({"success": True, "result": True}, reply, reply, reply)
    coord = coordinator(client, parse_device(lamp("A")))
    with (
        patch("asyncio.sleep", new_callable=AsyncMock),
        pytest.raises(HomeAssistantError),
    ):
        asyncio.run(coord.send("A", {"1": True}))
    assert coord.data["A"].dps == {"1": False}
    coord.async_refresh.assert_awaited_once()
    assert (
        sum(
            call.args[0] == "thing.m.device.dp.publish"
            for call in client._client._call.await_args_list
        )
        == 1
    )
