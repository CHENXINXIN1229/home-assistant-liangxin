"""The profile must come from a valid local file and never be logged."""

import asyncio
import json
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from liangxin.api import LiangxinClient, LiangxinConnectionError
from liangxin.profile import ProfileError, load_profile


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


def test_no_builtin_identity():
    client = LiangxinClient(None, "demo", "fixture")
    with patch("liangxin.api.TuyaPasswordClient") as sdk:
        with pytest.raises(LiangxinConnectionError):
            asyncio.run(client.login())
        sdk.assert_not_called()


def test_profile_used_for_first_login_and_session_renewal(tmp_path):
    path = tmp_path / "input.json"
    path.write_text(json.dumps(identity()), "utf-8-sig")
    profile = load_profile(path)
    assert profile.endpoints == ("https://a1.tuyacn.com/api.json",)
    assert profile.package == "com.nader.smarthome"
    assert profile.app_secret == identity()["app_secret"]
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
