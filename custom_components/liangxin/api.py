"""Liangxin cloud client. Credentials and session objects stay out of logs."""

from __future__ import annotations

import asyncio
import json
import math
import re
import time
from dataclasses import dataclass, field
from typing import Any

from aiohttp import ClientError
from tuya_mobile import (
    TuyaMobileAccountLocked,
    TuyaMobileCaptchaRequired,
    TuyaMobileInvalidAuth,
    TuyaMobileMFARequired,
    TuyaMobileTransportError,
    TuyaPasswordClient,
)

from .const import COUNTRY_CODE

# Transport errors, upstream business errors and malformed payloads from the SDK.
_SDK_ERRORS = (
    ClientError,
    OSError,
    RuntimeError,
    ValueError,
    KeyError,
    TypeError,
    AttributeError,
    OverflowError,
)


class LiangxinError(Exception):
    """Redacted error safe to show to the caller."""


class LiangxinAuthError(LiangxinError):
    """Credentials must be updated or confirmed."""


class LiangxinVerificationRequired(LiangxinAuthError):
    """The app requires interactive verification."""


class LiangxinConnectionError(LiangxinError):
    """Connection, malformed response, or upstream outage."""


class _Expired(LiangxinError):
    """The current session was explicitly rejected."""


@dataclass
class DpSchema:
    code: str
    dp_id: str
    type: str = ""
    scale: int = 0
    min: float | None = None
    max: float | None = None
    step: float | None = None
    range: list[str] = field(default_factory=list)
    mode: str = ""
    name: str = ""
    unit: str = ""

    @property
    def writable(self) -> bool:
        return self.mode in {"rw", "wr", "wo", "write", "readwrite"}

    def readable_value(self, raw: Any) -> bool:
        """Treat only values of the declared type as a device reading."""
        if self.type == "bool":
            return as_bool(raw) is not None
        if self.type == "enum":
            return (
                isinstance(raw, str)
                and bool(raw)
                and (not self.range or raw in self.range)
            )
        if self.type in {"value", "bitmap"}:
            return scale_value(raw, self.scale) is not None
        return False

    def matches(self, raw: Any, expected: Any) -> bool:
        if not self.readable_value(raw):
            return False
        if self.type == "bool":
            return as_bool(raw) is expected
        if self.type == "value":
            return scale_value(raw, 0) == expected
        return raw == expected

    def accepts(self, raw: Any) -> bool:
        if not self.writable or any(
            token in self.code.lower()
            for token in ("reset", "factory", "restore_default", "erase")
        ):
            return False
        if self.type == "bool":
            return type(raw) is bool
        if self.type == "enum":
            return raw in self.range
        if self.type != "value" or type(raw) is not int:
            return False
        if self.min is not None and raw < self.min:
            return False
        if self.max is not None and raw > self.max:
            return False
        return not self.step or math.isclose(
            (raw - (self.min or 0)) % self.step, 0, abs_tol=1e-8
        )


@dataclass
class LiangxinDevice:
    dev_id: str
    name: str = ""
    product_id: str = ""
    online: bool | None = None
    dps: dict[str, Any] = field(default_factory=dict)
    schema: dict[str, DpSchema] = field(default_factory=dict)
    gateway_id: str = ""
    dp_names: dict[str, str] = field(default_factory=dict)
    state_read_failed: bool = False

    def schema_by_id(self):
        return {s.dp_id: s for s in self.schema.values()}

    def update_dps(self, dps: dict[str, Any]):
        # Field names and numeric IDs are both legal on the wire.
        mapped = {
            self.schema[k].dp_id if k in self.schema else k: v for k, v in dps.items()
        }
        self.dps.update(mapped)

    def value_for_code(self, code):
        schema = self.schema.get(code)
        return self.dps.get(schema.dp_id, self.dps.get(code)) if schema else None

    def has_reading(self, dp: DpSchema) -> bool:
        return dp.readable_value(self.value_for_code(dp.code))

    def can_write(self, dps):
        by_id = self.schema_by_id()
        return (
            self.online is True
            and not self.state_read_failed
            and bool(dps)
            and all(
                (dp := by_id.get(key)) is not None
                and dp.accepts(value)
                and self.has_reading(dp)
                for key, value in dps.items()
            )
        )

    def confirms(self, expected):
        by_id = self.schema_by_id()
        return all(
            (dp := by_id.get(key)) is not None
            and dp.matches(self.value_for_code(dp.code), value)
            for key, value in expected.items()
        )


def as_bool(value: Any) -> bool | None:
    if (
        value is True
        or value == 1
        or (isinstance(value, str) and value.lower() in {"true", "1", "on", "online"})
    ):
        return True
    if (
        value is False
        or value == 0
        or (
            isinstance(value, str) and value.lower() in {"false", "0", "off", "offline"}
        )
    ):
        return False
    return None


def _maybe_json(value: Any) -> Any:
    if isinstance(value, str):
        text = value.strip()
        if text.startswith(("{", "[")):
            try:
                return json.loads(text)
            except (ValueError, TypeError):
                return value
    return value


def _as_list(value: Any) -> list[Any]:
    value = _maybe_json(value)
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        for key in ("list", "data", "result", "devices", "homes", "items"):
            inner = value.get(key)
            if isinstance(inner, list):
                return inner
    return []


def _first_str(obj: dict[str, Any], keys: tuple[str, ...]) -> str:
    for key in keys:
        val = obj.get(key)
        if val not in (None, ""):
            return str(val)
    return ""


def parse_schema(raw: Any) -> dict[str, DpSchema]:
    """Parse a device schema in any of the known Tuya shapes.

    Accepted shapes:
    - JSON string / dict with "schema" or "schemaMap" or "dpCodes" key
    - list of DP entries: {id/code/type/property:{...}} or flat fields
    - dict mapping dpId -> entry, or code -> entry
    Each entry's numeric limits may live under "property" (dict or JSON
    string) with keys scale/min/max/step/range, or flat on the entry.
    """
    raw = _maybe_json(raw)
    entries: list[dict[str, Any]] = []

    if isinstance(raw, dict):
        for key in ("schema", "schemaInfo", "schemaMap", "dpCodes", "dps", "functions"):
            if key in raw:
                return parse_schema(raw[key])
        # mapping form: {dpId-or-code: entry, ...}
        for map_key, entry in raw.items():
            entry = _maybe_json(entry)
            if isinstance(entry, dict):
                merged = dict(entry)
                merged.setdefault("_map_key", str(map_key))
                entries.append(merged)
    elif isinstance(raw, list):
        entries = [e for e in (_maybe_json(e) for e in raw) if isinstance(e, dict)]

    result: dict[str, DpSchema] = {}
    for entry in entries:
        code = _first_str(entry, ("code", "dpCode", "name"))
        dp_id = _first_str(entry, ("id", "dpId", "dp_id"))
        map_key = str(entry.get("_map_key", ""))
        if not code and map_key and not map_key.isdigit():
            code = map_key
        if not dp_id and map_key.isdigit():
            dp_id = map_key
        if not code:
            code = dp_id
        if not code or not dp_id:
            continue
        prop = _maybe_json(entry.get("property")) or {}
        if not isinstance(prop, dict):
            prop = {}

        def num(*names: str, sources=(prop, entry)) -> float | None:
            for src in sources:
                for name in names:
                    if src.get(name) is not None:
                        try:
                            number = float(src[name])
                            if math.isfinite(number):
                                return number
                        except (TypeError, ValueError, OverflowError):
                            pass
            return None

        scale_val = num("scale")
        rng = prop.get("range", entry.get("range")) or []
        if isinstance(rng, str):
            rng = [p for p in rng.replace(";", ",").split(",") if p]
        result[code] = DpSchema(
            code=code,
            dp_id=str(dp_id),
            type=str(prop.get("type") or entry.get("type") or "").lower(),
            name=str(entry.get("name") or code),
            unit=str(prop.get("unit") or entry.get("unit") or ""),
            scale=int(scale_val)
            if scale_val is not None and 0 <= scale_val <= 9
            else 0,
            min=num("min"),
            max=num("max"),
            step=num("step"),
            range=[str(r) for r in rng] if isinstance(rng, list) else [],
            mode=str(entry.get("mode") or "").lower(),
        )
    return result


def _check_device_id(data: dict, expected: str | None) -> None:
    if expected is not None and any(
        key in data and str(data[key]) != expected for key in ("devId", "deviceId")
    ):
        raise LiangxinError("云端返回的设备不符")


def _check_readback(data, expected, require_online):
    _check_device_id(data, expected)
    if require_online and any(
        as_bool(data.get(key)) is False for key in ("online", "cloudOnline", "isOnline")
    ):
        raise LiangxinError("设备已离线，无法确认状态")


def parse_dps(
    raw: Any, *, expected_dev_id: str | None = None, require_online: bool = False
) -> dict[str, Any]:
    """Parse DPS values: dict {dpId: value}, JSON string, or list of
    {id/dpId, value} / {code, value} entries (code entries are kept as-is
    under their code key only when no numeric id is present)."""
    raw = _maybe_json(raw)
    result: dict[str, Any] = {}
    if isinstance(raw, dict):
        _check_readback(raw, expected_dev_id, require_online)
        for key in ("dps", "dp", "dataPointInfo", "result", "status", "data"):
            inner = _maybe_json(raw.get(key))
            if isinstance(inner, (dict, list)):
                return parse_dps(
                    inner,
                    expected_dev_id=expected_dev_id,
                    require_online=require_online,
                )
        for k, v in raw.items():
            if k in (
                "success",
                "errorCode",
                "errorMsg",
                "status",
                "t",
                "devId",
                "deviceId",
                "online",
                "cloudOnline",
                "isOnline",
                "gwId",
                "result",
                "code",
                "message",
                "dpMaxTime",
                "dpsTime",
                "dpName",
            ):
                continue
            if isinstance(v, dict) and "value" in v:
                _check_readback(v, expected_dev_id, require_online)
                result[str(k)] = v["value"]
            elif not isinstance(v, (dict, list)):
                result[str(k)] = v
    elif isinstance(raw, list):
        for entry in raw:
            entry = _maybe_json(entry)
            if isinstance(entry, dict):
                _check_readback(entry, expected_dev_id, require_online)
                dp_id = _first_str(entry, ("id", "dpId", "dp_id", "code"))
                if dp_id and "value" in entry:
                    result[dp_id] = entry["value"]
    return result


def parse_device(raw: Any) -> LiangxinDevice | None:
    """Normalise one device dict from a device-list response."""
    raw = _maybe_json(raw)
    if not isinstance(raw, dict):
        return None
    dev_id = _first_str(raw, ("devId", "deviceId", "id", "uuid"))
    if not dev_id:
        return None
    schema_raw = None
    for key in ("schema", "schemaInfo", "schemaMap", "dpCodes", "productSchema"):
        if raw.get(key) is not None:
            schema_raw = raw[key]
            break
    dps: dict[str, Any] = {}
    for key in ("dataPointInfo", "dps", "dpStatus", "dp", "status"):
        if raw.get(key) is not None:
            dps = parse_dps(raw[key], expected_dev_id=dev_id)
            if dps:
                break
    online_raw = raw.get("online", raw.get("isOnline", raw.get("cloudOnline")))
    topo = raw.get("deviceTopo")
    parent = topo.get("parentDevId") if isinstance(topo, dict) else None
    info = _maybe_json(raw.get("dataPointInfo"))
    labels = _maybe_json(info.get("dpName")) if isinstance(info, dict) else None
    names = (
        {
            str(k): v.strip()
            for k, v in labels.items()
            if isinstance(v, str) and v.strip()
        }
        if isinstance(labels, dict)
        else {}
    )
    device = LiangxinDevice(
        dev_id=dev_id,
        name=_first_str(raw, ("name", "devName", "deviceName")) or dev_id,
        product_id=_first_str(raw, ("productId", "pid", "product_id")),
        online=as_bool(online_raw),
        gateway_id=str(parent or raw.get("gwId") or dev_id),
        dp_names=names,
        schema=parse_schema(schema_raw) if schema_raw is not None else {},
    )
    device.update_dps(dps)
    return device


def _device_rows(payload: Any, strict: bool):
    """Collect sibling lists, including shared devices, without hiding API failures."""
    payload = _maybe_json(payload)
    if strict:
        _checked(payload)
    if isinstance(payload, list):
        yield from payload
        return
    if isinstance(payload, dict):
        found = False
        for key in (
            "devices",
            "deviceList",
            "sharedDevices",
            "groupDevices",
            "list",
            "items",
            "result",
            "data",
        ):
            if key not in payload:
                continue
            inner = _maybe_json(payload[key])
            if isinstance(inner, (list, dict)):
                found = True
                yield from _device_rows(inner, strict)
        if found:
            return
        if "devId" in payload or "deviceId" in payload:
            yield payload
            return
    if strict:
        raise LiangxinConnectionError("设备列表格式异常")


def parse_device_list(payload: Any, *, strict: bool = False) -> list[LiangxinDevice]:
    """Preserve the first route, preferring a record with a complete schema."""
    devices = {}
    for item in _device_rows(payload, strict):
        device = parse_device(item)
        if device is None:
            if strict:
                raise LiangxinConnectionError("设备列表格式异常")
            continue
        existing = devices.get(device.dev_id)
        if existing is None or (not existing.schema and device.schema):
            devices[device.dev_id] = device
    return list(devices.values())


def parse_homes(payload: Any) -> list[dict[str, str]]:
    """Extract [{home_id, name}] from a home-space list response."""
    homes: list[dict[str, str]] = []
    for item in _as_list(payload):
        item = _maybe_json(item)
        if not isinstance(item, dict):
            continue
        home_id = _first_str(item, ("gid", "homeId", "groupId", "id", "spaceId"))
        if home_id:
            homes.append(
                {"home_id": home_id, "name": _first_str(item, ("name", "homeName"))}
            )
    if not homes and isinstance(payload, dict):
        for key in ("homes", "spaces", "groups", "result", "data"):
            if payload.get(key) is not None:
                homes = parse_homes(payload[key])
                if homes:
                    break
    return homes


def scale_value(raw_value: Any, scale: int) -> float | None:
    """Convert a raw DP integer to engineering units (value / 10**scale)."""
    try:
        if isinstance(raw_value, bool):
            return None
        number = float(raw_value) / (10**scale)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError, OverflowError):
        return None


def unscale_value(value: float, scale: int) -> int:
    """Convert engineering units back to the raw DP integer."""
    return round(float(value) * (10**scale))


_EXPIRED = re.compile(
    r"\b(?:USER_SESSION_INVALID|SESSION_INVALID|SESSION_EXPIRED|USER_SESSION_EXPIRED|TOKEN_EXPIRED|TOKEN_INVALID|INVALID_SESSION|INVALID_SID|SID_INVALID|SID_EXPIRED|LOGIN_EXPIRED|USER_NOT_LOGIN|SESSION_EXPIRE|SESSION (?:IS )?(?:EXPIRED|INVALID)|INVALID SESSION)\b",
    re.IGNORECASE,
)


def _checked(result):
    """_call can return a normal object for a rejected request."""
    cursor = result
    for _ in range(5):
        if cursor is False:
            raise LiangxinError("云端拒绝了请求")
        if not isinstance(cursor, dict):
            break
        error = cursor.get("errorCode")
        if (
            error not in (None, "", 0, "0")
            or as_bool(cursor.get("success")) is False
            or cursor.get("errorMsg")
            or str(cursor.get("status", "")).lower() in ("error", "fail", "failed")
        ):
            if _EXPIRED.search(
                " ".join(
                    str(cursor.get(k, ""))
                    for k in ("errorCode", "code", "errorMsg", "msg")
                )
            ):
                raise _Expired()
            raise LiangxinError("云端拒绝了请求")
        if "result" not in cursor and "data" not in cursor:
            break
        cursor = cursor.get("result", cursor.get("data"))
    return result


def _rows(payload, keys):
    value = _maybe_json(payload)
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        for k in keys:
            if k in value and isinstance(_maybe_json(value[k]), (dict, list)):
                return _rows(value[k], keys)
    raise LiangxinConnectionError("云端列表格式异常")


def _validate_ack(result, expected_dev_id=None):
    """Require an explicit acknowledgment, including nested device checks."""
    if result is True:
        return
    confirmed = False
    pending = [(result, 0)]
    while pending:
        envelope, depth = pending.pop()
        if not isinstance(envelope, dict) or depth >= 5:
            raise LiangxinError("云端未确认指令")
        _check_readback(envelope, expected_dev_id, True)
        if any(
            as_bool(envelope.get(key)) is False for key in ("success", "result", "data")
        ):
            raise LiangxinError("云端拒绝了请求")
        confirmed |= (
            as_bool(envelope.get("success")) is True or envelope.get("result") is True
        )
        for key in ("result", "data"):
            if isinstance(child := envelope.get(key), dict):
                pending.append((child, depth + 1))
    if not confirmed:
        raise LiangxinError("云端未确认指令")


class LiangxinClient:
    """One session per config entry, one explicit session retry, no blind write retry."""

    def __init__(self, session, phone, password, *, profile=None):
        self._session = session
        self._phone = phone.strip()
        self._password = password
        self._profile = profile
        self._client = None
        self._logged_in = False
        self._lock = asyncio.Lock()
        self._schemas = {}
        self._devices = {}

    def _new_client(self):
        if self._profile is None:
            raise LiangxinConnectionError("未配置良信应用参数")
        return TuyaPasswordClient(self._profile, self._session, username=self._phone)

    async def login(self):
        await self._ensure_session()

    async def _ensure_session(self, obsolete=None):
        async with self._lock:
            if (
                self._logged_in
                and self._client is not None
                and self._client is not obsolete
            ):
                return self._client
            self._logged_in = False
            try:
                sdk = self._new_client()
                await sdk.login_with_password(self._password, COUNTRY_CODE)
            except (
                TuyaMobileMFARequired,
                TuyaMobileCaptchaRequired,
                TuyaMobileAccountLocked,
            ):
                raise LiangxinVerificationRequired(
                    "请先在良信互联 App 中完成验证或解除限制"
                ) from None
            except TuyaMobileInvalidAuth:
                raise LiangxinAuthError("请检查账号和密码") from None
            except _SDK_ERRORS:
                raise LiangxinConnectionError("无法连接良信登录服务") from None
            self._client = sdk
            self._logged_in = True
            return sdk

    async def async_call(self, action, version, payload):
        sdk = await self._ensure_session()
        for attempt in (0, 1):
            try:
                return _checked(await sdk._call(action, payload, version=version))
            except _Expired:
                pass
            except LiangxinError:
                raise
            except (TuyaMobileTransportError, OSError, TimeoutError):
                raise LiangxinConnectionError("连接良信服务失败") from None
            except _SDK_ERRORS as exc:
                if not _EXPIRED.search(str(exc)):
                    raise LiangxinConnectionError("良信请求失败") from None
            if attempt:
                if self._client is sdk:
                    self._logged_in = False
                raise LiangxinAuthError("会话已失效，请重新认证")
            sdk = await self._ensure_session(sdk)
        raise AssertionError("unreachable")

    async def get_homes(self):
        payload = await self.async_call("m.life.home.space.list", "1.0", {})
        rows = _rows(
            payload, ("homes", "spaces", "groups", "list", "result", "data", "items")
        )
        homes = parse_homes(rows)
        if len(homes) != len(rows):
            raise LiangxinConnectionError("家庭数据不完整")
        return homes

    async def _get_schemas(self, gid, needed):
        cached = self._schemas.get(gid)
        if cached and time.monotonic() < cached[0] and needed <= cached[1].keys():
            return cached[1]
        result = await self.async_call(
            "tuya.m.device.ref.info.my.list", "2.0", {"gid": gid, "zigbeeGroup": True}
        )
        products = {}
        for row in _rows(result, ("result", "data", "list", "products", "items")):
            if not isinstance(row, dict):
                continue
            pid = _first_str(row, ("id", "productId", "pid"))
            schemas = parse_schema(row.get("schemaInfo") or row.get("schema"))
            if pid and schemas:
                products[pid] = schemas
        # Unknown models retain connectivity only. Fetch their schema on a later poll.
        self._schemas[gid] = (time.monotonic() + 3600, products)
        return products

    async def get_devices(self, home_id):
        gid = int(home_id) if home_id.isdecimal() else home_id
        result = await self.async_call(
            "m.life.my.group.device.list", "2.2", {"gid": gid}
        )
        devices = parse_device_list(result, strict=True)
        missing = {d.product_id for d in devices if not d.schema and d.product_id}
        if missing:
            products = await self._get_schemas(gid, missing)
            for d in devices:
                if not d.schema:
                    d.schema = products.get(d.product_id, {})
                    d.update_dps(d.dps)
        return devices

    async def get_all_devices(self):
        merged = {}
        for home in await self.get_homes():
            for d in await self.get_devices(home["home_id"]):
                if d.dev_id not in merged or not merged[d.dev_id].schema:
                    merged[d.dev_id] = d
        self._devices = merged
        return list(merged.values())

    def _address(self, dev_id):
        d = self._devices.get(dev_id)
        return {"devId": dev_id, "gwId": (d.gateway_id if d else None) or dev_id}

    async def get_dps(self, dev_id):
        result = await self.async_call("s.m.dev.dp.get", "1.0", self._address(dev_id))
        # A disconnected device may still have cached values in the cloud.
        return parse_dps(result, expected_dev_id=dev_id, require_online=True)

    async def publish_dps(self, dev_id, dps):
        device = self._devices.get(dev_id)
        if device is None:
            raise LiangxinError("未找到设备")
        if not device.can_write(dps):
            raise LiangxinError("设备离线或不支持此操作")
        result = await self.async_call(
            "thing.m.device.dp.publish",
            "1.0",
            {**self._address(dev_id), "dps": json.dumps(dps, separators=(",", ":"))},
        )
        _validate_ack(result, dev_id)
