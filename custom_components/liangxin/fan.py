"""Dedicated fresh-air fan, separate from the AC circuit."""

from homeassistant.components.fan import FanEntity, FanEntityFeature
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util.percentage import (
    ordered_list_item_to_percentage,
    percentage_to_ordered_list_item,
)

from .api import as_bool
from .controls import (
    SPEEDS,
    VENT_POWER,
    VENT_SPEED,
    has_ventilation,
    is_three_way_panel,
)
from .entity import LiangxinEntity, register

PARALLEL_UPDATES = 0


def build(coord, device):
    if has_ventilation(device):
        yield LiangxinVentilation(coord, device.dev_id)


async def async_setup_entry(hass, entry, async_add_entities):
    register(entry, async_add_entities, build)


class LiangxinVentilation(LiangxinEntity, FanEntity):
    _part_code = VENT_POWER
    _attr_translation_key = "ventilation"
    _attr_speed_count = len(SPEEDS)
    _attr_supported_features = (
        FanEntityFeature.TURN_ON
        | FanEntityFeature.TURN_OFF
        | FanEntityFeature.SET_SPEED
    )

    def __init__(self, coordinator, dev_id):
        super().__init__(coordinator, dev_id)
        self._attr_unique_id = f"{dev_id}_ventilation"
        if is_three_way_panel(self.device):
            self._attr_name = None

    @property
    def available(self):
        # Turning a running fan off must remain possible if the speed is missing.
        return (
            super().available
            and self.device.online is True
            and has_ventilation(self.device)
            and self.is_on is not None
        )

    @property
    def is_on(self):
        return as_bool(self.device.value_for_code(VENT_POWER)) if self.device else None

    @property
    def percentage(self):
        if self.is_on is False:
            return 0
        if self.is_on is None:
            return None
        speed = self.device.value_for_code(VENT_SPEED)
        if speed not in SPEEDS:
            return None
        return ordered_list_item_to_percentage(SPEEDS, speed)

    async def async_turn_on(self, percentage=None, preset_mode=None, **kwargs):
        if preset_mode is not None:
            raise HomeAssistantError("新风仅支持低风速和高风速")
        if percentage is None:
            await self.send({VENT_POWER: True})
        else:
            await self.async_set_percentage(percentage)

    async def async_turn_off(self, **kwargs):
        await self.send({VENT_POWER: False})

    async def async_set_percentage(self, percentage):
        if type(percentage) is not int or not 0 <= percentage <= 100:
            raise HomeAssistantError("请输入 0 至 100 的整数风速")
        if percentage == 0:
            await self.async_turn_off()
            return
        if not self.available or not self.device.has_reading(
            self.device.schema[VENT_SPEED]
        ):
            raise HomeAssistantError("尚未读取到新风风速")
        values = {VENT_SPEED: percentage_to_ordered_list_item(SPEEDS, percentage)}
        if not self.is_on:
            values[VENT_POWER] = True
        await self.send(values)
