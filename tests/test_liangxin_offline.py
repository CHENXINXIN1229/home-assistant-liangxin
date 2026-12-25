"""良信互联的离线回归测试。放在原有 tests/ 目录，与 conftest.py 同级。

在项目根目录执行 python -m pytest -q tests/test_liangxin_offline.py
依赖 pytest 和项目指定的 tuya-mobile==1.2.0。无需 Home Assistant。
模拟响应只用于验证处理逻辑，不能证明真实设备一定返回这些字段。
测试按期望行为编写，未修复的版本会出现失败。
"""

import asyncio
from unittest.mock import AsyncMock, Mock

import pytest
from liangxin.api import (
    LiangxinClient,
    LiangxinConnectionError,
    LiangxinError,
    parse_device,
)
from tuya_mobile import TuyaPasswordClient


@pytest.fixture
def client(monkeypatch):
    """所有调用都交给内存中的替身。没有网络会话，也没有真实账号。"""
    fake = Mock(spec=TuyaPasswordClient)
    fake._call = AsyncMock()
    # 保留依赖本身对业务失败的判断，底层请求仍由替身处理。
    fake.publish_dps = TuyaPasswordClient.publish_dps.__get__(fake)
    fake.get_device_status = TuyaPasswordClient.get_device_status.__get__(fake)
    instance = LiangxinClient(None, "offline", "offline")
    monkeypatch.setattr(instance, "_new_client", lambda: fake)
    instance._client = fake
    instance._logged_in = True
    instance._devices["demo"] = parse_device(
        {
            "devId": "demo",
            "online": True,
            "dps": {"1": False},
            "schema": [{"id": 1, "code": "switch", "type": "bool", "mode": "rw"}],
        }
    )
    return instance


def test_rejected_write_raises(client):
    """设备离线且云端拒绝写入时，调用方应收到错误。"""
    client._client._call.return_value = {
        "success": False,
        "errorCode": "DEVICE_OFFLINE",
    }
    with pytest.raises(LiangxinError):
        asyncio.run(client.publish_dps("demo", {"1": True}))
    client._client._call.assert_awaited_once()


def test_expired_session_is_retried_once(client):
    """返回会话失效时应重新登录一次，读取重试后的状态。"""
    sdk = client._client
    sdk._call.side_effect = [
        {"success": False, "errorCode": "USER_SESSION_INVALID"},
        {"dps": {"1": True}},
    ]
    assert asyncio.run(client.get_dps("demo")) == {"1": True}
    sdk.login_with_password.assert_awaited_once()
    assert sdk._call.await_count == 2


def test_all_discovery_calls_failed(client):
    """所有查询均失败时，应向上报告失败，供首次加载重试。"""
    client.async_call = AsyncMock(side_effect=LiangxinConnectionError("offline"))
    with pytest.raises(LiangxinError):
        asyncio.run(client.get_devices("home"))


def test_empty_home_is_valid(client):
    """请求成功且家庭确实为空时，允许返回空列表。"""
    client.async_call = AsyncMock(return_value={"devices": []})
    assert asyncio.run(client.get_devices("home")) == []


@pytest.mark.parametrize(
    "state",
    [
        {"dps": {"2": 225}},
        {"status": [{"code": "temp_set", "value": 225}]},
    ],
    ids=["numeric-id", "named-code"],
)
def test_temperature_lookup_by_code(state):
    """同一温度按编号或功能码返回时，实体都应能读取原始值。"""
    device = parse_device(
        {
            "devId": "demo",
            "schema": [{"id": 2, "code": "temp_set", "type": "value", "scale": 1}],
            **state,
        }
    )
    assert device is not None
    assert device.value_for_code("temp_set") == 225
