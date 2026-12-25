"""Exercise built-in sign-in, optional local overrides, and safe errors."""

import asyncio
import json
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from liangxin.api import LiangxinAuthError, LiangxinClient, LiangxinConnectionError
from liangxin.application import APPLICATION
from liangxin.profile import ProfileError, load_profile
from tuya_mobile import TuyaMobileInvalidAuth


def identity():
    return {
        "app_id": "a" * 20,
        "app_secret": "b" * 32,
        "cert_sha256_hex": "c" * 64,
        "app_key": "d" * 32,
    }


def test_ignored_private_file_and_blank_template(tmp_path):
    root = Path(__file__).resolve().parents[1]
    template = root / "liangxin_app.example.json"
    assert json.loads(template.read_text("utf8")) == dict.fromkeys(identity(), "")
    assert "liangxin_app.json" in (root / ".gitignore").read_text("utf8").splitlines()
    assert not (root / "custom_components/liangxin/liangxin_app.json").exists()
    for path in (tmp_path / "missing.json", template):
        with pytest.raises(ProfileError):
            load_profile(path)


@pytest.mark.parametrize(
    "data",
    [
        "not JSON",
        [],
        {"app_secret": "private-fixture"},
        {**identity(), "app_key": None},
        {**identity(), "app_id": " " * 20},
        {**identity(), "cert_sha256_hex": "z" * 64},
        {**identity(), "endpoints": ["https://example.invalid"]},
    ],
)
def test_bad_inputs_never_echo_values(tmp_path, data):
    path = tmp_path / "input.json"
    path.write_text(data if isinstance(data, str) else json.dumps(data), "utf8")
    with pytest.raises(ProfileError) as err:
        load_profile(path)
    assert "private-fixture" not in str(err.value)
    assert all(value not in str(err.value) for value in identity().values())


def test_client_requires_a_resolved_profile():
    client = LiangxinClient(None, "demo", "fixture")
    with patch("liangxin.api.TuyaPasswordClient") as sdk:
        with pytest.raises(LiangxinConnectionError):
            asyncio.run(client.login())
        sdk.assert_not_called()


@pytest.mark.parametrize("override", [True, False])
def test_profile_used_for_first_login_and_session_renewal(tmp_path, override):
    path = tmp_path / "input.json"
    if override:
        path.write_text(json.dumps(identity()), "utf-8-sig")
    profile = load_profile(path, optional=True)
    assert profile.endpoints == ("https://a1.tuyacn.com/api.json",)
    assert profile.package == "com.nader.smarthome"
    expected = identity() if override else APPLICATION
    assert all(getattr(profile, field) == expected[field] for field in identity())
    assert profile.app_secret not in repr(profile)
    client = LiangxinClient(None, "demo", "fixture", profile=profile)
    with patch("liangxin.api.TuyaPasswordClient") as constructor:
        first, second = AsyncMock(), AsyncMock()
        first._call.return_value = {"errorCode": "SESSION_EXPIRED"}
        second._call.return_value = {"result": []}
        constructor.side_effect = [first, second]
        assert asyncio.run(client.get_homes()) == []
        assert constructor.call_count == 2
        assert all(call.args[0] is profile for call in constructor.call_args_list)
        first.login_with_password.assert_awaited_once()
        second.login_with_password.assert_awaited_once()


def test_builtin_is_used_without_creating_files(tmp_path):
    path = tmp_path / "liangxin_app.json"
    profile = load_profile(path, optional=True)
    assert not path.exists()
    assert set(APPLICATION) == set(identity())
    assert profile.app_version == "1.4.1"
    assert all(getattr(profile, key) == value for key, value in APPLICATION.items())
    assert load_profile() == profile
    path.write_text(json.dumps(dict.fromkeys(identity(), "")), "utf8")
    assert load_profile(path, optional=True) == profile
    assert not any(json.loads(path.read_text("utf8")).values())


def test_broken_override_never_triggers_a_different_login(tmp_path):
    path = tmp_path / "liangxin_app.json"
    path.write_text(json.dumps({**identity(), "app_secret": ""}), "utf8")
    with pytest.raises(ProfileError):
        load_profile(path, optional=True)
    with patch.object(Path, "read_text", side_effect=PermissionError("private-value")):
        with pytest.raises(ProfileError) as err:
            load_profile(path, optional=True)
        assert "private-value" not in str(err.value)


def test_rejected_password_never_retries_with_another_profile(tmp_path):
    path = tmp_path / "liangxin_app.json"
    path.write_text(json.dumps(identity()), "utf8")
    selected = load_profile(path, optional=True)
    client = LiangxinClient(None, "demo", "fixture", profile=selected)
    with patch("liangxin.api.TuyaPasswordClient") as constructor:
        sdk = AsyncMock()
        sdk.login_with_password.side_effect = TuyaMobileInvalidAuth("private-value")
        constructor.return_value = sdk
        with pytest.raises(LiangxinAuthError) as err:
            asyncio.run(client.login())
        assert "private-value" not in str(err.value)
        constructor.assert_called_once_with(selected, None, username="demo")
        sdk.login_with_password.assert_awaited_once_with("fixture", "86")
