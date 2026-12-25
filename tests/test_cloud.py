"""Synthetic responses matching observed envelopes. No network or personal data."""

import asyncio
import json
from unittest.mock import AsyncMock, Mock

import pytest
from liangxin.api import (
    LiangxinAuthError,
    LiangxinClient,
    LiangxinConnectionError,
    LiangxinError,
    LiangxinVerificationRequired,
    as_bool,
    parse_device,
    parse_dps,
)
from tuya_mobile import (
    TuyaMobileAccountLocked,
    TuyaMobileCaptchaRequired,
    TuyaMobileInvalidAuth,
    TuyaMobileMFARequired,
)


@pytest.fixture
def cloud(monkeypatch):
    client = LiangxinClient(None, "demo", "fixture")
    sdk = Mock(_call=AsyncMock(), login_with_password=AsyncMock())
    monkeypatch.setattr(client, "_new_client", lambda: sdk)
    client._client = sdk
    client._logged_in = True
    return client


def result(data):
    return {"result": data, "success": True, "status": "ok"}


def test_discovered_routing_schema_and_cache(cloud):
    homes = result([{"gid": 21, "id": 1}, {"gid": 22}])
    devices = result(
        [
            {
                "devId": "child",
                "productId": "model",
                "deviceTopo": {"parentDevId": "bridge"},
                "cloudOnline": True,
                "dataPointInfo": {"dps": {"1": False, "2": 221}},
            }
        ]
    )
    schema = result(
        [
            {
                "id": "model",
                "schemaInfo": {
                    "schema": json.dumps(
                        [
                            {
                                "id": 1,
                                "code": "switch",
                                "type": "obj",
                                "property": {"type": "bool"},
                                "mode": "rw",
                            },
                            {
                                "id": 2,
                                "code": "temp_current",
                                "type": "obj",
                                "property": {"type": "value", "scale": 1},
                                "mode": "ro",
                            },
                        ]
                    )
                },
            }
        ]
    )
    sdk = cloud._client
    sdk._call.side_effect = [
        homes,
        result([]),
        devices,
        schema,
        homes,
        result([]),
        devices,
        result({"dps": {"1": False}}),
        result(True),
    ]

    async def run():
        for _ in range(2):
            (d,) = await cloud.get_all_devices()
            assert (
                d.online
                and d.gateway_id == "bridge"
                and d.schema["switch"].type == "bool"
            )
            assert d.value_for_code("temp_current") == 221
        assert await cloud.get_dps("child") == {"1": False}
        await cloud.publish_dps("child", {"1": True})

    asyncio.run(run())
    calls = sdk._call.await_args_list
    assert calls[1].args[1] == {"gid": 21} and calls[1].kwargs["version"] == "2.2"
    assert (
        calls[3].args[0] == "tuya.m.device.ref.info.my.list"
        and calls[3].kwargs["version"] == "2.0"
    )
    assert len(calls) == 9
    assert all(c.args[1]["gwId"] == "bridge" for c in calls[-2:])
    assert json.loads(calls[-1].args[1]["dps"]) == {"1": True}


@pytest.mark.parametrize(
    "bad",
    [
        {"success": True, "result": {"success": False}},
        {"success": True, "result": False},
        {"success": True, "result": "false"},
        {},
        None,
        {"errorCode": "DEVICE_OFFLINE"},
        RuntimeError("invalid parameter: private data"),
        TimeoutError(),
    ],
)
def test_failed_or_unacknowledged_write_never_replayed(cloud, bad):
    cloud._devices["test"] = parse_device(
        {
            "devId": "test",
            "online": True,
            "dps": {"1": False},
            "schema": [{"id": 1, "code": "switch", "type": "bool", "mode": "rw"}],
        }
    )
    sdk = cloud._client
    sdk._call.side_effect = [bad]
    with pytest.raises(LiangxinError) as exc:
        asyncio.run(cloud.publish_dps("test", {"1": True}))
    assert "private data" not in str(exc.value)
    sdk._call.assert_awaited_once()
    sdk.login_with_password.assert_not_awaited()


def test_two_expirations_stop_after_one_login(cloud):
    sdk = cloud._client
    sdk._call.side_effect = [
        RuntimeError("USER_SESSION_INVALID"),
        result({"errorCode": "SESSION_EXPIRED"}),
    ]
    with pytest.raises(LiangxinAuthError):
        asyncio.run(cloud.get_homes())
    sdk.login_with_password.assert_awaited_once()
    assert sdk._call.await_count == 2


@pytest.mark.parametrize(
    "cause,expected",
    [
        (TuyaMobileInvalidAuth, LiangxinAuthError),
        (TuyaMobileMFARequired, LiangxinVerificationRequired),
        (TuyaMobileCaptchaRequired, LiangxinVerificationRequired),
        (TuyaMobileAccountLocked, LiangxinVerificationRequired),
        (TimeoutError, LiangxinConnectionError),
    ],
)
def test_login_classification(cloud, cause, expected):
    cloud._logged_in = False
    cloud._client.login_with_password.side_effect = cause("sensitive")
    with pytest.raises(expected) as exc:
        asyncio.run(cloud.login())
    assert "sensitive" not in str(exc.value)


def test_direct_device_and_envelopes(cloud):
    assert parse_dps(result({"dps": '{"1": false}'})) == {"1": False}
    assert parse_dps({"dataPointInfo": {"dpMaxTime": 300}}) == {}
    assert (
        as_bool("false") is False
        and as_bool("0") is False
        and as_bool("unknown") is None
    )
    cloud._client._call.return_value = result({"devId": "other", "dps": {"1": True}})
    with pytest.raises(LiangxinError):
        asyncio.run(cloud.get_dps("direct"))
    assert cloud._client._call.await_args.args[1] == {
        "devId": "direct",
        "gwId": "direct",
    }


@pytest.mark.parametrize(
    "invalid", [result({}), result([{"key": "missing ID"}]), {"success": True}, None]
)
def test_invalid_discovery_is_not_empty(cloud, invalid):
    cloud._client._call.return_value = invalid
    with pytest.raises(LiangxinConnectionError):
        asyncio.run(cloud.get_devices("demo"))


@pytest.mark.parametrize("bad", [True, False, "NaN", "inf", "-inf"])
def test_invalid_temperature_is_not_a_reading(bad):
    from liangxin.api import scale_value

    assert scale_value(bad, 1) is None


def test_diagnostic_counts_are_private_and_use_normalized_ids():
    from tools.test_login import summarize

    sdk = AsyncMock()
    sdk.get_homes.return_value = [
        {"home_id": "demo-one", "name": "private-home"},
        {"home_id": "demo-two", "name": "other-home"},
    ]
    item = parse_device(
        {
            "devId": "device-hidden",
            "name": "private-room",
            "online": True,
            "dps": {"1": True},
            "schema": [{"id": 1, "code": "switch", "type": "bool"}],
        }
    )
    sdk.get_devices.side_effect = [[item], [item]]
    stats = asyncio.run(summarize(sdk))
    assert [c.args[0] for c in sdk.get_devices.await_args_list] == [
        "demo-one",
        "demo-two",
    ]
    assert stats == {
        "家庭": 2,
        "设备": 1,
        "在线": 1,
        "离线": 0,
        "在线状态未知": 0,
        "有功能定义": 1,
        "有状态数据": 1,
    }
    sdk.publish_dps.assert_not_awaited()
