"""Only expose ordinary, reversible switches."""

import re

from homeassistant.components.switch import SwitchEntity

from .api import as_bool
from .climate import consumed
from .entity import DpEntity, register


def is_switch(d, dp):
    # Combo panels can also expose an ambiguous master switch in addition to
    # distinct air conditioning, heating and ventilation switches.
    if dp.code == "switch" and "aircond_switch" in d.schema:
        return False
    return safe_switch(dp)


def safe_switch(dp):
    return (
        dp.type == "bool"
        and dp.writable
        and (
            re.fullmatch(r"switch(?:_\d+)?", dp.code) is not None
            or dp.code
            in {
                "power",
                "on_off",
                "switch_backlight",
                "aircond_sleep",
                "sleep",
                "ventila_switch",
                "heater_frost",
            }
        )
    )


def build(coord, d):
    reserved = consumed(d)
    for dp in d.schema.values():
        if dp.code not in reserved and is_switch(d, dp):
            yield LiangxinSwitch(coord, d.dev_id, dp)


async def async_setup_entry(hass, entry, async_add_entities):
    register(entry, async_add_entities, build)


class LiangxinSwitch(DpEntity, SwitchEntity):
    @property
    def available(self):
        return (
            super().available
            and self.device.online is True
            and self.is_on is not None
            and is_switch(self.device, self.definition)
            and self._code not in consumed(self.device)
        )

    @property
    def is_on(self):
        return as_bool(self.raw)

    async def async_turn_on(self, **kwargs):
        await self.send({self._code: True})

    async def async_turn_off(self, **kwargs):
        await self.send({self._code: False})
