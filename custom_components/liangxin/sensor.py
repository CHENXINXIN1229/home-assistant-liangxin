"""Unconsumed numeric, enum, and fault DPs are read-only."""

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import UnitOfTemperature
from homeassistant.helpers.entity import EntityCategory

from .api import scale_value
from .climate import consumed
from .entity import DpEntity, register


def build(coord, d):
    reserved = consumed(d)
    for dp in d.schema.values():
        if dp.type in ("value", "enum", "bitmap") and dp.code not in reserved:
            yield LiangxinSensor(coord, d.dev_id, dp)


async def async_setup_entry(hass, entry, async_add_entities):
    register(entry, async_add_entities, build)


class LiangxinSensor(DpEntity, SensorEntity):
    def __init__(self, coord, dev_id, dp):
        super().__init__(coord, dev_id, dp)
        if dp.type == "value" and dp.unit in ("℃", "°C", "C"):
            self._attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
            self._attr_device_class = SensorDeviceClass.TEMPERATURE
        elif dp.type == "value" and dp.unit:
            self._attr_native_unit_of_measurement = {"秒": "s", "分钟": "min"}.get(
                dp.unit, dp.unit
            )
        if "fault" in dp.code:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
        if dp.code.startswith(
            (
                "scene_",
                "countdown",
                "relay_status",
                "light_mode",
                "temp_correction",
                "pannel_type",
            )
        ) or (dp.code.startswith("aircond_") and dp.code.endswith("_temp_set")):
            self._attr_entity_registry_enabled_default = False

    @property
    def available(self):
        return super().available and self._code not in consumed(self.device)

    @property
    def native_value(self):
        dp = self.definition
        if dp is None or self.raw is None:
            return None
        if dp.type in ("value", "bitmap"):
            return scale_value(self.raw, dp.scale)
        return str(self.raw)
