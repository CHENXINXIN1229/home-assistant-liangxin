"""Check onboarding and aggregate diagnostics without contacting the cloud."""

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

pytest.importorskip("homeassistant")
from custom_components.liangxin.api import LiangxinDevice
from custom_components.liangxin.config_flow import LiangxinConfigFlow
from custom_components.liangxin.diagnostics import async_get_config_entry_diagnostics


@pytest.mark.parametrize(
    ("source", "expected"), [("user", "user"), ("reauth", "reauth_confirm")]
)
def test_profile_before_login(tmp_path, source, expected):
    path = tmp_path / "liangxin_app.json"
    flow = LiangxinConfigFlow()
    flow.context = {"source": source}
    flow.flow_id = "fixture"
    flow.hass = Mock(async_add_executor_job=asyncio.to_thread)
    flow.hass.config.path.return_value = path

    async def start():
        return (
            await flow.async_step_user()
            if source == "user"
            else await flow.async_step_reauth({})
        )

    async def run():
        ready = await start()
        assert ready["step_id"] == expected
        assert set(map(str, ready["data_schema"].schema)) == (
            {"phone", "password"} if source == "user" else {"password"}
        )
        assert not path.exists()
        path.write_text('{"invalid": "private-value"}', "utf8")
        initial = await start()
        assert initial["step_id"] == "profile"
        assert not initial["data_schema"].schema and not initial["errors"]
        assert initial["description_placeholders"]["setup_url"].startswith("https://")
        retry = await flow.async_step_profile({})
        assert retry["errors"] == {"base": "invalid_profile"}
        assert "private-value" not in str(retry)
        profile = {
            "app_id": "a" * 20,
            "app_secret": "b" * 32,
            "cert_sha256_hex": "c" * 64,
            "app_key": "d" * 32,
        }
        path.write_text(json.dumps(profile), "utf8")
        ready = await flow.async_step_profile({})
        assert ready["step_id"] == expected
        assert "password" in ready["data_schema"].schema
        assert ("phone" in ready["data_schema"].schema) == (source == "user")
        path.unlink()
        assert (await flow.async_step_profile({}))["step_id"] == expected

    with (
        patch.object(flow, "_get_reauth_entry", return_value=Mock()),
        patch("custom_components.liangxin.config_flow.async_create_client") as create,
    ):
        asyncio.run(run())
        create.assert_not_called()


def test_diagnostics_are_counts_only():
    devices = {
        "hidden": LiangxinDevice(
            "hidden", name="private", online=True, state_read_failed=True
        ),
        "other": LiangxinDevice("other", online=False),
        "unknown": LiangxinDevice("unknown"),
    }
    coord = SimpleNamespace(last_update_success=True, data=devices)
    entry = SimpleNamespace(runtime_data=coord, data={"password": "private-value"})
    assert asyncio.run(async_get_config_entry_diagnostics(None, entry)) == {
        "last_update_success": True,
        "devices": 3,
        "online": 1,
        "offline": 1,
        "unknown_connection": 1,
        "without_schema": 3,
        "state_read_failed": 1,
    }


def test_setup_links_and_translations():
    root = Path(__file__).resolve().parents[1] / "custom_components" / "liangxin"
    for file in [root / "strings.json", *(root / "translations").glob("*.json")]:
        config = json.loads(file.read_text("utf8"))["config"]
        assert "{setup_url}" in config["step"]["profile"]["description"]
        assert "invalid_profile" in config["error"]
