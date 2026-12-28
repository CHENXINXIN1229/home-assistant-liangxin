"""Curtain commands. The last command is not a position sensor."""

from homeassistant.components.cover import (
    CoverDeviceClass,
    CoverEntity,
    CoverEntityFeature,
)

from .controls import CURTAIN_CODES, is_curtain
from .entity import DpEntity, register

PARALLEL_UPDATES = 0


def build(coord, device):
    for code in CURTAIN_CODES:
        dp = device.schema.get(code)
        if is_curtain(device, dp):
            yield LiangxinCurtain(coord, device.dev_id, dp)


async def async_setup_entry(hass, entry, async_add_entities):
    register(entry, async_add_entities, build)


class LiangxinCurtain(DpEntity, CoverEntity):
    _attr_device_class = CoverDeviceClass.CURTAIN
    _attr_assumed_state = True
    _attr_is_closed = None
    _attr_supported_features = (
        CoverEntityFeature.OPEN | CoverEntityFeature.CLOSE | CoverEntityFeature.STOP
    )

    @property
    def name(self):
        device = self.device
        if device and (label := device.dp_names.get(self._dp_id)):
            return label
        if device and "control_2" in device.schema:
            return "窗帘 2" if self._code == "control_2" else "窗帘 1"
        return None

    @property
    def available(self):
        return (
            super().available
            and self.device.online is True
            and is_curtain(self.device, self.definition)
            and self.device.has_reading(self.definition)
        )

    async def async_open_cover(self, **kwargs):
        await self.send({self._code: "open"})

    async def async_close_cover(self, **kwargs):
        await self.send({self._code: "close"})

    async def async_stop_cover(self, **kwargs):
        await self.send({self._code: "stop"})
