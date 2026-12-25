"""Use the bundled application identity, with an optional legacy override."""

import json
import re
from pathlib import Path

from tuya_mobile import TuyaMobileAppProfile

from .application import APPLICATION
from .const import PROFILE_FILE

_FIELDS = {
    "app_id": r"[A-Za-z0-9]{20}",
    "app_secret": r"[A-Za-z0-9]{32}",
    "cert_sha256_hex": r"[A-Fa-f0-9]{64}",
    "app_key": r"[A-Za-z0-9]{32}",
}


class ProfileError(ValueError):
    """Safe to display. Never include a value or the underlying JSON error."""


def _read_override(path: str | Path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise
    except (OSError, ValueError, RecursionError):
        raise ProfileError(
            f"请修复本地 {PROFILE_FILE}，或将其移出配置目录以使用内置配置"
        ) from None


def load_profile(
    path: str | Path | None = None, *, optional: bool = False
) -> TuyaMobileAppProfile:
    """An explicit CLI path is required to exist. HA's legacy override is optional."""
    data = APPLICATION
    if path is not None:
        try:
            override = _read_override(path)
        except FileNotFoundError:
            if not optional:
                raise ProfileError("找不到指定的应用配置文件") from None
        else:
            # Some users copied the unfilled template from 0.3.x during setup.
            # Preserve a complete override and flag partially filled ones.
            if not optional or override != dict.fromkeys(_FIELDS, ""):
                data = override
    if (
        not isinstance(data, dict)
        or data.keys() != _FIELDS.keys()
        or any(
            not isinstance(data[key], str) or not re.fullmatch(pattern, data[key])
            for key, pattern in _FIELDS.items()
        )
    ):
        raise ProfileError(
            f"请检查 {PROFILE_FILE} 的四项参数，或移走该文件以使用内置配置"
        )
    return TuyaMobileAppProfile(
        name="Liangxin",
        package="com.nader.smarthome",
        app_version="1.4.1",
        ttid="nadersmarthome",
        sdk_version="6.7.0",
        device_core_version="6.7.0",
        endpoints=("https://a1.tuyacn.com/api.json",),
        **data,
    )
