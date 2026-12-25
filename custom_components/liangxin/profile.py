"""Read the application identity from a local file outside the integration."""

import json
import re
from pathlib import Path

from tuya_mobile import TuyaMobileAppProfile

from .const import PROFILE_FILE

_FIELDS = {
    "app_id": r"[A-Za-z0-9]{20}",
    "app_secret": r"[A-Za-z0-9]{32}",
    "cert_sha256_hex": r"[A-Fa-f0-9]{64}",
    "app_key": r"[A-Za-z0-9]{32}",
}


class ProfileError(ValueError):
    """Safe to display. Never include a value or the underlying JSON error."""


def load_profile(path: str | Path) -> TuyaMobileAppProfile:
    """Only accept the four identity fields for the supported Android build."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, RecursionError):
        raise ProfileError(
            f"请检查 {PROFILE_FILE} 是否存在、可读且为有效 JSON"
        ) from None
    if (
        not isinstance(data, dict)
        or data.keys() != _FIELDS.keys()
        or any(
            not isinstance(data[key], str) or not re.fullmatch(pattern, data[key])
            for key, pattern in _FIELDS.items()
        )
    ):
        raise ProfileError(f"请按模板检查 {PROFILE_FILE} 的四项应用参数")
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
