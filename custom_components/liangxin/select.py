"""A named low/high selector for the stored ventilation speed."""

from homeassistant.components.select import SelectEntity
from homeassistant.exceptions import HomeAssistantError

from .controls import SPEEDS, VENT_SPEED, has_ventilation, is_three_way_panel
from .entity import LiangxinEntity, register

PARALLEL_UPDATES = 0


def build(coord, device):
    if has_ventilation(device):
        yield LiangxinVentilationSpeed(coord, device.dev_id)


async def async_setup_entry(hass, entry, async_add_entities):
    register(entry, async_add_entities, build)


class LiangxinVentilationSpeed(LiangxinEntity, SelectEntity):
    _part_code = VENT_SPEED
    _attr_translation_key = "ventilation_speed"
    _attr_options = SPEEDS

    def __init__(self, coordinator, dev_id):
        super().__init__(coordinator, dev_id)
        self._attr_unique_id = f"{dev_id}_ventilation_speed"
        if is_three_way_panel(self.device):
            self._attr_translation_key = "speed"

    @property
    def available(self):
        return (
            super().available
            and self.device.online is True
            and has_ventilation(self.device)
            and self.current_option is not None
        )

    @property
    def current_option(self):
        speed = self.device.value_for_code(VENT_SPEED) if self.device else None
        return speed if speed in SPEEDS else None

    async def async_select_option(self, option):
        if option not in SPEEDS:
            raise HomeAssistantError("不支持该新风档位")
        await self.send({VENT_SPEED: option})
