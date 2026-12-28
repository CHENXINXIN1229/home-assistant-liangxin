"""Refresh complete household snapshots and serialize writes."""

import asyncio
import logging
from collections import defaultdict
from dataclasses import replace
from datetime import timedelta

from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    LiangxinAuthError,
    LiangxinClient,
    LiangxinDevice,
    LiangxinError,
)
from .const import CONF_INTERVAL, DOMAIN, UPDATE_INTERVAL_SECONDS
from .controls import is_curtain


class LiangxinCoordinator(DataUpdateCoordinator[dict[str, LiangxinDevice]]):
    def __init__(self, hass, client: LiangxinClient, entry):
        seconds = max(
            30, min(600, int(entry.options.get(CONF_INTERVAL, UPDATE_INTERVAL_SECONDS)))
        )
        super().__init__(
            hass,
            logging.getLogger(__name__),
            name=DOMAIN,
            config_entry=entry,
            update_interval=timedelta(seconds=seconds),
            always_update=False,
        )
        self.client = client
        self._commands = asyncio.Lock()
        self._curtain_locks = defaultdict(asyncio.Lock)

    async def _async_update_data(self):
        try:
            devices = await self.client.get_all_devices()
            for d in devices:
                if (
                    d.online is False
                    or any(d.has_reading(dp) for dp in d.schema.values())
                    or not any(
                        s.type in ("bool", "value", "enum", "bitmap")
                        for s in d.schema.values()
                    )
                ):
                    continue
                try:
                    d.update_dps(await self.client.get_dps(d.dev_id))
                except LiangxinAuthError:
                    raise
                except LiangxinError:
                    # A just-powered device can be online before it reports state.
                    # Keep connectivity visible without failing the whole account.
                    d.state_read_failed = True
                else:
                    d.state_read_failed = not any(
                        d.has_reading(dp) for dp in d.schema.values()
                    )
            return {d.dev_id: d for d in devices}
        except LiangxinAuthError as exc:
            raise ConfigEntryAuthFailed(str(exc)) from exc
        except LiangxinError as exc:
            raise UpdateFailed(str(exc)) from exc

    async def send(self, dev_id, dps):
        # A stop command must not wait for a thermostat's multi-second readback.
        # Serialize only the cloud submission for each curtain channel.
        before = (self.data or {}).get(dev_id)
        channel = next(iter(dps)) if len(dps) == 1 else None
        original = before.schema_by_id().get(channel) if before and channel else None
        curtain = original and is_curtain(before, original)
        lock = self._curtain_locks[dev_id, channel] if curtain else self._commands
        async with lock:
            device = (self.data or {}).get(dev_id)
            if (
                not self.last_update_success
                or not device
                or device.online is not True
                or device.state_read_failed
            ):
                raise HomeAssistantError("设备离线或状态不可用")
            if not device.can_write(dps):
                raise HomeAssistantError("未读到有效状态、功能只读或指令超出设备范围")
            if curtain:
                current = device.schema_by_id().get(channel)
                if not is_curtain(device, current) or current.code != original.code:
                    raise HomeAssistantError("窗帘通道已变化，请刷新后重试")
            try:
                await self.client.publish_dps(dev_id, dps)
                if curtain:
                    # A motor can report stop before the first read. Acknowledgment
                    # confirms receipt only. Refresh the reported command separately.
                    self.config_entry.async_create_task(
                        self.hass,
                        self.async_request_refresh(),
                        "liangxin curtain refresh",
                    )
                    return
                await self._confirm(dev_id, dps)
            except LiangxinAuthError as exc:
                if self.config_entry:
                    self.config_entry.async_start_reauth(self.hass)
                raise HomeAssistantError("请重新认证良信账号") from exc
            except LiangxinError as exc:
                raise HomeAssistantError(str(exc)) from exc

    async def _confirm(self, dev_id, expected):
        """Retry reads only. Do not resend a command when the outcome is uncertain."""
        for delay in (0.6, 1.2, 2.0):
            await asyncio.sleep(delay)
            try:
                observed = await self.client.get_dps(dev_id)
            except LiangxinAuthError:
                raise
            except LiangxinError:
                continue
            device = (self.data or {}).get(dev_id)
            if (
                not self.last_update_success
                or not device
                or device.online is not True
                or device.state_read_failed
            ):
                break
            fresh = replace(device, dps={})
            fresh.update_dps(observed)
            if fresh.confirms(expected):
                fresh.dps = {**device.dps, **fresh.dps}
                self.async_set_updated_data({**self.data, dev_id: fresh})
                return
        await self.async_refresh()
        current = (self.data or {}).get(dev_id)
        if (
            self.last_update_success
            and current
            and current.online is True
            and not current.state_read_failed
            and current.confirms(expected)
        ):
            return
        raise LiangxinError("云端已受理，但未确认设备状态。请检查设备后再操作。")
