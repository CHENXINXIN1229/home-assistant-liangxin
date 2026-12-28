"""Entity base, dynamic device registration, and DP validation."""

from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .controls import is_three_way_panel, panel_part
from .coordinator import LiangxinCoordinator

PANEL_LABELS = {
    "aircond_sleep": "睡眠模式",
    "heater_frost": "防冻",
    "heating_frost": "防冻",
    "heater_valve_state": "阀门状态",
    "heating_valve_state": "阀门状态",
    "ventila_switch": "开关",
    "ventila_fan_speed": "风速反馈",
    "ventila_fault": "故障码",
    "aircond_fault": "故障码",
    "heater_fault": "故障码",
    "heating_fault": "故障码",
    "temp_correction": "温度校准",
    "pannel_type": "面板类型",
}


@callback
def register(entry, add, build):
    coordinator = entry.runtime_data
    known = set()
    schemas = {}

    @callback
    def discover():
        if not coordinator.last_update_success:
            return
        new = []
        for device in (coordinator.data or {}).values():
            # State-only refreshes must not construct a second set of HA entities.
            if schemas.get(device.dev_id) == device.schema:
                continue
            schemas[device.dev_id] = device.schema.copy()
            for entity in build(coordinator, device):
                if entity.unique_id not in known:
                    known.add(entity.unique_id)
                    new.append(entity)
        if new:
            add(new)

    entry.async_on_unload(coordinator.async_add_listener(discover))
    discover()


class LiangxinEntity(CoordinatorEntity[LiangxinCoordinator]):
    _attr_has_entity_name = True
    _part_code = ""

    def __init__(self, coordinator, dev_id):
        super().__init__(coordinator)
        self._dev_id = dev_id

    @property
    def device(self):
        return (self.coordinator.data or {}).get(self._dev_id)

    @property
    def available(self):
        return (
            super().available
            and self.device is not None
            and self.device.online is not False
            and not self.device.state_read_failed
        )

    @property
    def device_info(self):
        d = self.device
        identifier, name = (
            panel_part(d, self._part_code) if d else (self._dev_id, self._dev_id)
        )
        # Suggest the existing panel's room only at creation. HA preserves any
        # area the user later assigns to the independent devices.
        area = None
        if identifier != self._dev_id and self.hass is not None:
            registry = dr.async_get(self.hass)
            if hasattr(registry, "async_get_device_by_identifier"):
                panel = registry.async_get_device_by_identifier(
                    (DOMAIN, self._dev_id), self.coordinator.config_entry.entry_id
                )
            else:
                panel = registry.async_get_device(identifiers={(DOMAIN, self._dev_id)})
            if panel and panel.area_id:
                area = ar.async_get(self.hass).async_get_area(panel.area_id)
        return DeviceInfo(
            identifiers={(DOMAIN, identifier)},
            name=name,
            suggested_area=area.name if area else None,
            manufacturer="良信 (Nader)",
            model=(d.product_id or None) if d else None,
        )

    async def send(self, values):
        if not self.available or not self.device or not values:
            raise HomeAssistantError("设备不可用")
        dps = {}
        for code, v in values.items():
            dp = self.device.schema.get(code)
            if not dp or not dp.accepts(v):
                raise HomeAssistantError("设备不支持此操作")
            dps[dp.dp_id] = v
        await self.coordinator.send(self._dev_id, dps)


class DpEntity(LiangxinEntity):
    def __init__(self, coordinator, dev_id, schema):
        super().__init__(coordinator, dev_id)
        self._code = schema.code
        self._part_code = schema.code
        self._dp_id = schema.dp_id
        self._dtype = schema.type
        self._fallback_name = schema.name or schema.code
        self._attr_unique_id = f"{dev_id}_{schema.dp_id}"

    @property
    def name(self):
        device = self.device
        name = device.dp_names.get(self._dp_id) if device else None
        if not name and device and is_three_way_panel(device):
            name = PANEL_LABELS.get(self._code)
        if not name:
            name = (
                self.definition.name
                if self.definition and self.definition.name
                else self._fallback_name
            )
        if self._code in ("control", "control_2") and self._dtype == "enum":
            return f"{name} · 控制指令"
        return name

    @property
    def definition(self):
        if self.device:
            dp = self.device.schema.get(self._code)
            if dp and dp.dp_id == self._dp_id and dp.type == self._dtype:
                return dp
        return None

    @property
    def available(self):
        return super().available and self.definition is not None

    @property
    def raw(self):
        return (
            self.device.value_for_code(self._code)
            if self.device and self.definition
            else None
        )
