"""One thermostat per independently controllable circuit."""

import math
from dataclasses import dataclass

from homeassistant.components.climate import ClimateEntity, HVACMode
from homeassistant.components.climate import ClimateEntityFeature as Feature
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.exceptions import HomeAssistantError

from .api import as_bool, scale_value, unscale_value
from .controls import is_three_way_panel
from .entity import LiangxinEntity, register

MODES = {
    "heat": HVACMode.HEAT,
    "hot": HVACMode.HEAT,
    "heating": HVACMode.HEAT,
    "cool": HVACMode.COOL,
    "cold": HVACMode.COOL,
    "cooling": HVACMode.COOL,
    "auto": HVACMode.AUTO,
    "dry": HVACMode.DRY,
    "wet": HVACMode.DRY,
    "fan": HVACMode.FAN_ONLY,
    "fan_only": HVACMode.FAN_ONLY,
    "wind": HVACMode.FAN_ONLY,
    "off": HVACMode.OFF,
}


@dataclass(frozen=True)
class Circuit:
    key: str
    name: str | None
    target: str
    current: str | None
    power: str | None
    mode: str | None
    fan: str | None


def circuits(device):
    defs = device.schema

    def find(t, *codes):
        return next((c for c in codes if c in defs and defs[c].type == t), None)

    for key, name in (
        ("aircond", "空调"),
        ("heater", "地暖"),
        ("heating", "地暖"),
        ("", ""),
    ):
        pre = key + "_" if key else ""
        target = find("value", pre + "temp_set")
        if not target or not defs[target].writable:
            continue
        current = find("value", pre + "temp_current", "temp_current")
        power = find(
            "bool", pre + "switch", pre + "switch_1", pre + "power", pre + "on_off"
        )
        mode = find("enum", pre + "mode", pre + "work_mode", pre + "hvac_mode")
        fan = find("enum", pre + "speed", pre + "fan_speed", pre + "level")
        if not power or not defs[power].writable:
            continue
        yield Circuit(key, name or None, target, current, power, mode, fan)


def consumed(device):
    return {
        key
        for c in circuits(device)
        for key in (c.power, c.target, c.current, c.mode, c.fan)
        if key
    }


async def async_setup_entry(hass, entry, async_add_entities):
    register(
        entry,
        async_add_entities,
        lambda coord, d: (LiangxinClimate(coord, d.dev_id, c) for c in circuits(d)),
    )


class LiangxinClimate(LiangxinEntity, ClimateEntity):
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS

    def __init__(self, coordinator, dev_id, circuit):
        super().__init__(coordinator, dev_id)
        self.c = circuit
        suffix = "_" + circuit.key if circuit.key else ""
        self._attr_unique_id = f"{dev_id}_climate{suffix}"
        self._part_code = circuit.key
        self._attr_name = None if is_three_way_panel(self.device) else circuit.name

    def _dp(self, code):
        return self.device.schema.get(code) if self.device and code else None

    def _raw(self, code):
        return self.device.value_for_code(code) if self.device and code else None

    def _temp(self, code):
        dp = self._dp(code)
        return scale_value(self._raw(code), dp.scale) if dp else None

    @property
    def available(self):
        return (
            super().available
            and self.device.online is True
            and self.c in circuits(self.device)
            and as_bool(self._raw(self.c.power)) is not None
            and self.native_target_temperature is not None
        )

    @property
    def supported_features(self):
        f = Feature(0)
        target = self._dp(self.c.target)
        power = self._dp(self.c.power)
        if target and target.writable:
            f |= Feature.TARGET_TEMPERATURE
        if power and power.writable:
            f |= Feature.TURN_ON | Feature.TURN_OFF
        if self.fan_modes:
            f |= Feature.FAN_MODE
        return f

    @property
    def native_current_temperature(self):
        return self._temp(self.c.current)

    @property
    def native_target_temperature(self):
        return self._temp(self.c.target)

    if not hasattr(ClimateEntity, "native_current_temperature"):
        _attr_temperature_unit = UnitOfTemperature.CELSIUS
        current_temperature = native_current_temperature
        target_temperature = native_target_temperature

    def _limit(self, field, default):
        dp = self._dp(self.c.target)
        value = scale_value(getattr(dp, field), dp.scale) if dp else None
        return default if value is None else value

    @property
    def min_temp(self):
        return self._limit("min", 5.0)

    @property
    def max_temp(self):
        return self._limit("max", 35.0)

    @property
    def target_temperature_step(self):
        dp = self._dp(self.c.target)
        return self._limit("step", 10 ** (-dp.scale) if dp else 1) or 1

    @property
    def fan_modes(self):
        dp = self._dp(self.c.fan)
        return dp.range if dp and dp.writable and dp.range else None

    @property
    def fan_mode(self):
        raw = self._raw(self.c.fan)
        return raw if raw in (self.fan_modes or []) else None

    @property
    def hvac_modes(self):
        modes = [HVACMode.OFF]
        dp = self._dp(self.c.mode)
        if dp and dp.writable:
            for raw in dp.range:
                mapped = MODES.get(raw.lower())
                if mapped and mapped not in modes:
                    modes.append(mapped)
        if len(modes) == 1:
            # Fixed-mode heating panels do not have a mode DP.
            fixed = (
                MODES.get(str(self._raw(self.c.mode)).lower()) if dp else HVACMode.HEAT
            )
            if fixed and fixed != HVACMode.OFF:
                modes.append(fixed)
        return modes

    @property
    def hvac_mode(self):
        on = as_bool(self._raw(self.c.power))
        if on is False:
            return HVACMode.OFF
        if on is None:
            return None
        if not self.c.mode:
            return HVACMode.HEAT
        return MODES.get(str(self._raw(self.c.mode)).lower())

    def _hvac_values(self, mode):
        if mode not in self.hvac_modes:
            raise HomeAssistantError("面板不支持该模式")
        if mode == HVACMode.OFF:
            return {self.c.power: False}
        values = {self.c.power: True}
        dp = self._dp(self.c.mode)
        if dp and dp.writable:
            raw = next((r for r in dp.range if MODES.get(r.lower()) == mode), None)
            if raw is None:
                raise HomeAssistantError("无法匹配设备模式")
            values[self.c.mode] = raw
        return values

    async def async_set_temperature(self, **kwargs):
        dp = self._dp(self.c.target)
        try:
            temp = float(kwargs[ATTR_TEMPERATURE])
        except (TypeError, ValueError, KeyError):
            raise HomeAssistantError("请输入有效温度") from None
        if (
            not dp
            or not math.isfinite(temp)
            or not self.min_temp <= temp <= self.max_temp
        ):
            raise HomeAssistantError("目标温度超出范围")
        raw = unscale_value(temp, dp.scale)
        if not math.isclose(
            scale_value(raw, dp.scale), temp, rel_tol=0, abs_tol=1e-6
        ) or not dp.accepts(raw):
            raise HomeAssistantError("目标温度不符合设备步长")
        values = {self.c.target: raw}
        if kwargs.get("hvac_mode") is not None:
            values.update(self._hvac_values(kwargs["hvac_mode"]))
        await self.send(values)

    async def async_set_hvac_mode(self, hvac_mode):
        await self.send(self._hvac_values(hvac_mode))

    async def async_turn_on(self):
        await self.send({self.c.power: True})

    async def async_turn_off(self):
        await self.send({self.c.power: False})

    async def async_set_fan_mode(self, fan_mode):
        if fan_mode not in (self.fan_modes or []):
            raise HomeAssistantError("不支持该风速")
        await self.send({self.c.fan: fan_mode})
