"""Connectivity remains visible even when a device is offline."""

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.helpers.entity import EntityCategory

from .api import as_bool
from .entity import DpEntity, LiangxinEntity, register


def build(coord, d):
    yield Connectivity(coord, d.dev_id)
    for dp in d.schema.values():
        if dp.type == "bool" and not dp.writable and "reset" not in dp.code.lower():
            yield ReadOnlyState(coord, d.dev_id, dp)


async def async_setup_entry(hass, entry, async_add_entities):
    register(entry, async_add_entities, build)


class Connectivity(LiangxinEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_name = "在线"

    def __init__(self, coordinator, dev_id):
        super().__init__(coordinator, dev_id)
        self._attr_unique_id = f"{dev_id}_online"

    @property
    def available(self):
        return self.coordinator.last_update_success and self.device is not None

    @property
    def is_on(self):
        return self.device.online if self.device else None


class ReadOnlyState(DpEntity, BinarySensorEntity):
    @property
    def available(self):
        return super().available and not self.definition.writable

    @property
    def is_on(self):
        return as_bool(self.raw)
