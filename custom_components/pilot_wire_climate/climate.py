"""Platform for Pilot Wire."""

import logging
import math

import homeassistant.helpers.config_validation as cv
import voluptuous as vol
from homeassistant.components.climate import \
    PLATFORM_SCHEMA as CLIMATE_PLATFORM_SCHEMA
from homeassistant.components.climate import (ATTR_HVAC_MODE, PRESET_AWAY,
                                              PRESET_COMFORT, PRESET_ECO,
                                              PRESET_NONE, ClimateEntity,
                                              ClimateEntityFeature, HVACAction,
                                              HVACMode)
from homeassistant.components.select import SERVICE_SELECT_OPTION
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (ATTR_ENTITY_ID, ATTR_TEMPERATURE,
                                 ATTR_UNIT_OF_MEASUREMENT, CONF_NAME,
                                 CONF_UNIQUE_ID, STATE_UNAVAILABLE,
                                 STATE_UNKNOWN, UnitOfPower,
                                 UnitOfTemperature)
from homeassistant.core import (Event, EventStateChangedData, HomeAssistant,
                                State, callback, split_entity_id)
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device import async_entity_id_to_device
from homeassistant.helpers.device_registry import AnyDeviceEntry
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.reload import async_setup_reload_service
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.helpers.start import async_at_start
from homeassistant.helpers.typing import ConfigType, DiscoveryInfoType
from homeassistant.util.unit_conversion import (PowerConverter,
                                                 TemperatureConverter)

from . import DOMAIN, PLATFORMS
from .util import get_value_key
from .const import (CONF_ADDITIONAL_MODES,
                    CONF_POWER,
                    CONF_POWER_THRESHOLD,
                    CONF_PRESET,
                    CONF_TEMP,
                    CONF_HUMIDITY,
                    DEFAULT_NAME,
                    PRESET_COMFORT_1,
                    PRESET_COMFORT_2,
                    CONF_DEFAULT_PRESET,
                    CONF_RESTORE_LAST_PRESET,
                    CONF_SETPOINTS,
                    SETPOINT_KEYS,
                    SETPOINT_MAX,
                    SETPOINT_MIN,
                    SETPOINT_STEP,
                    DEFAULT_DEFAULT_PRESET, VALUE_COMFORT, VALUE_COMFORT_1, VALUE_COMFORT_2, VALUE_ECO, VALUE_FROST, VALUE_OFF)

_LOGGER = logging.getLogger(__name__)

# Recent Home Assistant versions deprecate temperature_unit/current_temperature
# (removed in 2027.11) in favor of native_temperature_unit/
# native_current_temperature. Keep the legacy names for older versions.
_HAS_NATIVE_TEMPERATURE = hasattr(ClimateEntity, "native_current_temperature")

PRESET_VALUES = {
    PRESET_COMFORT: VALUE_COMFORT,
    PRESET_COMFORT_1: VALUE_COMFORT_1,
    PRESET_COMFORT_2: VALUE_COMFORT_2,
    PRESET_ECO: VALUE_ECO,
    PRESET_AWAY: VALUE_FROST,
    PRESET_NONE: VALUE_OFF,
}
ADDITIONAL_VALUES = (VALUE_COMFORT_1, VALUE_COMFORT_2)


def _is_missing(state: State | None) -> bool:
    """Return whether an entity has no usable state."""
    return state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN)


PLATFORM_SCHEMA_COMMON = vol.Schema(
    {
        vol.Required(CONF_PRESET): cv.entity_id,
        vol.Optional(CONF_TEMP): cv.entity_id,
        vol.Optional(CONF_HUMIDITY): cv.entity_id,
        vol.Optional(CONF_POWER): cv.entity_id,
        vol.Optional(CONF_ADDITIONAL_MODES, default=True): cv.boolean,
        vol.Optional(CONF_NAME): cv.string,
        vol.Optional(CONF_UNIQUE_ID): cv.string,
        vol.Optional(CONF_POWER_THRESHOLD): cv.positive_float,
        vol.Optional(CONF_DEFAULT_PRESET, default=DEFAULT_DEFAULT_PRESET): vol.In([VALUE_COMFORT, VALUE_COMFORT_1, VALUE_COMFORT_2, VALUE_ECO, VALUE_FROST]),
        vol.Optional(CONF_RESTORE_LAST_PRESET, default=False): cv.boolean,
        vol.Optional(CONF_SETPOINTS, default={}): {
            # Same bounds as the config flow
            vol.Optional(key): vol.All(
                vol.Coerce(float),
                vol.Range(min=SETPOINT_MIN, max=SETPOINT_MAX))
            for key in SETPOINT_KEYS.values()
        },
    }
)

PLATFORM_SCHEMA = CLIMATE_PLATFORM_SCHEMA.extend(PLATFORM_SCHEMA_COMMON.schema)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Initialize config entry."""
    await _async_setup_config(
        hass,
        PLATFORM_SCHEMA_COMMON(dict(config_entry.options)),
        config_entry.entry_id,
        async_add_entities,
        device=async_entity_id_to_device(
            hass, config_entry.options[CONF_PRESET]),
        # Without a device to prefix it, "Thermostat" would name every helper
        fallback_name=config_entry.title,
    )


async def async_setup_platform(
    hass: HomeAssistant,
    config: ConfigType,
    async_add_entities: AddEntitiesCallback,
    discovery_info: DiscoveryInfoType | None = None,
) -> None:
    """Set up the generic thermostat platform."""

    await async_setup_reload_service(hass, DOMAIN, PLATFORMS)
    await _async_setup_config(
        hass, config, config.get(CONF_UNIQUE_ID), async_add_entities
    )


async def _async_setup_config(
    hass: HomeAssistant,
    config: ConfigType,
    unique_id: str | None,
    async_add_entities: AddEntitiesCallback,
    device: AnyDeviceEntry | None = None,
    fallback_name: str = DEFAULT_NAME,
) -> None:
    """Set up the pilot wire climate platform."""
    name: str | None = config.get(CONF_NAME)
    preset_entity_id: str = config.get(CONF_PRESET)
    temp_entity_id: str | None = config.get(CONF_TEMP)
    humidity_entity_id: str | None = config.get(CONF_HUMIDITY)
    power_entity_id: str | None = config.get(CONF_POWER)
    additional_modes: bool = config.get(CONF_ADDITIONAL_MODES)
    power_threshold: float = config.get(CONF_POWER_THRESHOLD)
    default_preset: str | None = config.get(CONF_DEFAULT_PRESET)
    restore_last_preset: bool = config.get(CONF_RESTORE_LAST_PRESET, False)
    configured_setpoints: dict[str, float] = config.get(CONF_SETPOINTS) or {}
    # Key the setpoints by pilot wire order, like the select options
    setpoints = {
        value: configured_setpoints[key]
        for value, key in SETPOINT_KEYS.items()
        if configured_setpoints.get(key) is not None
    }

    async_add_entities(
        [
            PilotWireClimate(
                hass,
                name,
                preset_entity_id,
                temp_entity_id,
                humidity_entity_id,
                power_entity_id,
                additional_modes,
                power_threshold,
                default_preset,
                unique_id,
                device,
                setpoints,
                fallback_name,
                restore_last_preset,
            )
        ]
    )


class PilotWireClimate(ClimateEntity, RestoreEntity):
    """Representation of a Pilot Wire device."""

    _attr_should_poll = False
    _attr_translation_key: str = "pilot_wire"
    _enable_turn_on_off_backwards_compatibility = False

    def __init__(
        self,
        hass: HomeAssistant,
        name: str | None,
        preset_entity_id: str,
        temp_entity_id: str | None,
        humidity_entity_id: str | None,
        power_entity_id: str | None,
        additional_modes: bool,
        power_threshold: float,
        default_preset: str,
        unique_id: str | None,
        device: AnyDeviceEntry | None = None,
        setpoints: dict[str, float] | None = None,
        fallback_name: str = DEFAULT_NAME,
        restore_last_preset: bool = False,
    ) -> None:
        """Initialize the climate device."""

        registry = er.async_get(hass)
        preset_entity = registry.async_get(preset_entity_id)
        self.options_dict: dict[str, str] = {}
        # The entity name is only prefixed by a device name when it has one
        has_entity_name = bool(
            preset_entity and preset_entity.has_entity_name and device)

        self.device_entry = device

        if name:
            self._attr_name = name
        elif not has_entity_name:
            self._attr_name = fallback_name or DEFAULT_NAME
        # Otherwise the translated name follows the device name

        self.preset_entity_id = preset_entity_id
        self.temp_entity_id = temp_entity_id
        self.humidity_entity_id = humidity_entity_id
        self.power_entity_id = power_entity_id
        self.additional_modes = additional_modes
        self._power_threshold = power_threshold
        self._cur_temperature = None
        self._cur_humidity = None
        self._cur_power = None
        self._cur_mode = None
        self._default_preset = default_preset
        self._restore_last_preset = restore_last_preset
        # Last pilot wire order other than off, to turn on in it
        self._last_on_value: str | None = None
        # Setpoint (°C) of each pilot wire order that has one
        self._setpoints = setpoints or {}
        self._attr_target_temperature_step = SETPOINT_STEP

        self._attr_has_entity_name = has_entity_name
        self._attr_unique_id = (
            unique_id if unique_id else "pilot_wire_" + preset_entity_id
        )

    async def async_added_to_hass(self) -> None:
        """Run when entity about to be added."""
        await super().async_added_to_hass()

        if self._restore_last_preset and (
                last_state := await self.async_get_last_state()):
            last_value = PRESET_VALUES.get(
                last_state.attributes.get("preset_mode"))
            if last_value not in (None, VALUE_OFF):
                self._last_on_value = last_value

        # Add listener
        if self.temp_entity_id is not None:
            self.async_on_remove(
                async_track_state_change_event(
                    self.hass, [
                        self.temp_entity_id], self._async_temp_changed
                )
            )

        if self.humidity_entity_id is not None:
            self.async_on_remove(
                async_track_state_change_event(
                    self.hass, [
                        self.humidity_entity_id], self._async_humidity_changed
                )
            )

        if self.power_entity_id is not None:
            self.async_on_remove(
                async_track_state_change_event(
                    self.hass, [
                        self.power_entity_id], self._async_power_changed
                )
            )

        self.async_on_remove(
            async_track_state_change_event(
                self.hass, [self.preset_entity_id], self._async_mode_changed
            )
        )

        @callback
        def _async_startup(_: HomeAssistant) -> None:
            """Init on startup."""
            mode_state = self.hass.states.get(self.preset_entity_id)
            if not _is_missing(mode_state):
                self._async_update_mode(mode_state)
            for entity_id, update in (
                (self.temp_entity_id, self._async_update_temp),
                (self.humidity_entity_id, self._async_update_humidity),
                (self.power_entity_id, self._async_update_power),
            ):
                if entity_id is None:
                    continue
                state = self.hass.states.get(entity_id)
                if not _is_missing(state):
                    update(state)
            self.async_write_ha_state()

        # Runs now if Home Assistant is starting or running. The listener is
        # dropped if the entity is removed before Home Assistant starts.
        self.async_on_remove(async_at_start(self.hass, _async_startup))

    @property
    def available(self) -> bool:
        """Return whether the select entity is available."""
        return not _is_missing(self.hass.states.get(self.preset_entity_id))

    @property
    def supported_features(self) -> ClimateEntityFeature:
        """Return the list of supported features."""
        features = (
            ClimateEntityFeature.PRESET_MODE
            | ClimateEntityFeature.TURN_OFF
            | ClimateEntityFeature.TURN_ON
        )
        if self._setpoints:
            features |= ClimateEntityFeature.TARGET_TEMPERATURE
        return features

    @property
    def hvac_action(self) -> HVACAction | None:
        """Return the current heating action from the power sensor."""
        value = None
        if self._cur_power is not None:
            if self._cur_power > self.power_threshold:
                value = HVACAction.HEATING
            elif self.preset_mode == PRESET_NONE:
                value = HVACAction.OFF
            else:
                value = HVACAction.IDLE
        return value

    @property
    def power_threshold(self) -> float:
        """Return the power above which the heater is heating."""
        return 0 if self._power_threshold is None else self._power_threshold

    if _HAS_NATIVE_TEMPERATURE:
        @property
        def native_temperature_unit(self) -> str:
            """Return the unit of measurement."""
            return UnitOfTemperature.CELSIUS

        @property
        def native_current_temperature(self) -> float | None:
            """Return the sensor temperature."""
            return self._cur_temperature

        @property
        def native_target_temperature(self) -> float | None:
            """Return the setpoint of the active preset."""
            return self._preset_setpoint()
    else:
        # Home Assistant versions before the native_* temperature API
        @property
        def temperature_unit(self) -> str:
            """Return the unit of measurement."""
            return UnitOfTemperature.CELSIUS

        @property
        def current_temperature(self) -> float | None:
            """Return the sensor temperature."""
            return self._cur_temperature

        @property
        def target_temperature(self) -> float | None:
            """Return the setpoint of the active preset."""
            return self._preset_setpoint()

    def _preset_setpoint(self) -> float | None:
        """Return the setpoint of the active preset, None when off."""
        preset = self.preset_mode
        if preset is None or preset == PRESET_NONE:
            return None
        return self._setpoints.get(PRESET_VALUES[preset])

    async def async_set_temperature(self, **kwargs) -> None:
        """Switch to the preset whose setpoint is closest to the temperature.

        The radiator regulates on its own setpoints, so a temperature can
        only select one of the presets.
        """
        if kwargs.get(ATTR_HVAC_MODE) == HVACMode.OFF:
            await self.async_set_hvac_mode(HVACMode.OFF)
            return
        temperature = kwargs.get(ATTR_TEMPERATURE)
        if temperature is None:
            if ATTR_HVAC_MODE in kwargs:
                await self.async_set_hvac_mode(kwargs[ATTR_HVAC_MODE])
            return
        await self.async_set_preset_mode(
            self._preset_for_temperature(temperature))

    def _preset_for_temperature(self, temperature: float) -> str:
        """Return the available preset whose setpoint is closest."""
        candidates = {
            preset: self._setpoints[PRESET_VALUES[preset]]
            for preset in self.preset_modes or []
            if preset != PRESET_NONE and PRESET_VALUES[preset] in self._setpoints
        }
        if not candidates:
            raise ServiceValidationError(
                f"{self.entity_id} has no setpoint for its available presets")
        # On a tie, prefer the warmer preset
        return min(
            candidates,
            key=lambda preset: (
                abs(candidates[preset] - temperature), -candidates[preset]),
        )

    @property
    def current_humidity(self) -> float | None:
        """Return the sensor humidity."""
        return self._cur_humidity

    # Presets

    @property
    def preset_modes(self) -> list[str] | None:
        """List the presets the select entity has an option for."""
        presets = [
            preset for preset, value in PRESET_VALUES.items()
            if self.additional_modes or value not in ADDITIONAL_VALUES
        ]
        if not self.options_dict:
            # Options are not known until the select entity is available
            return presets
        return [
            preset for preset in presets
            if PRESET_VALUES[preset] in self.options_dict
        ]

    @property
    def preset_mode(self) -> str | None:
        """Preset current mode."""
        if self._cur_mode is None:
            return None
        value = get_value_key(self._cur_mode)
        if value is None:
            # Not a pilot wire order: report no preset rather than Comfort
            return None
        if value in ADDITIONAL_VALUES and not self.additional_modes:
            return PRESET_COMFORT
        return next(
            preset for preset, v in PRESET_VALUES.items() if v == value)

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        """Set preset mode."""
        value = self.get_preset_value(preset_mode)
        await self._async_set_mode_value(value)

    def get_preset_value(self, preset_mode) -> str:
        """Return the select option for a preset."""
        return self._get_option(PRESET_VALUES.get(preset_mode))

    def _get_option(self, value: str | None) -> str:
        """Return the select option for a pilot wire order."""
        if value not in self.options_dict:
            raise ServiceValidationError(
                f"{self.preset_entity_id} has no option for {value}")
        return self.options_dict[value]
    # Modes

    @property
    def hvac_modes(self) -> list[HVACMode]:
        """List of available operation modes."""
        return [HVACMode.HEAT, HVACMode.OFF]

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        """Set new target hvac mode."""
        if hvac_mode == HVACMode.HEAT:
            if self.hvac_mode == HVACMode.HEAT:
                # Already heating: keep the current preset
                return
            default = self._default_preset
            if (self._restore_last_preset
                    and self._last_on_value in self.options_dict):
                default = self._last_on_value
            # Fall back to Comfort when the select has no default preset option
            if default not in self.options_dict:
                default = VALUE_COMFORT
            value = self._get_option(default)
        else:
            value = self._get_option(VALUE_OFF)
        await self._async_set_mode_value(value)

    @property
    def hvac_mode(self) -> HVACMode | None:
        """Return hvac operation ie. heat, off mode."""
        if self.preset_mode is not None:
            return HVACMode.OFF if self.preset_mode == PRESET_NONE else HVACMode.HEAT
        return None

    @callback
    def _async_temp_changed(self, event: Event[EventStateChangedData]) -> None:
        """Handle temperature changes."""
        new_state = event.data["new_state"]
        if _is_missing(new_state):
            # Don't keep showing a temperature the sensor no longer reports
            self._cur_temperature = None
        else:
            self._async_update_temp(new_state)
        self.async_write_ha_state()

    @callback
    def _async_power_changed(self, event: Event[EventStateChangedData]) -> None:
        """Handle power changes."""
        new_state = event.data["new_state"]
        if _is_missing(new_state):
            # A stale power would keep reporting the heater as heating
            self._cur_power = None
        else:
            self._async_update_power(new_state)
        self.async_write_ha_state()

    @callback
    def _async_mode_changed(self, event: Event[EventStateChangedData]) -> None:
        """Handle preset switch state changes."""

        new_state = event.data["new_state"]
        # Also write the state when the select goes away, to report unavailable
        if not _is_missing(new_state):
            self._async_update_mode(new_state)
        self.async_write_ha_state()

    @callback
    def _async_update_mode(self, state: State):
        self._cur_mode = state.state
        value = get_value_key(state.state)
        if value is not None and value != VALUE_OFF:
            self._last_on_value = value
        self.options_dict = {
            value: option
            for option in state.attributes.get("options") or []
            if (value := get_value_key(option)) is not None
        }

    @callback
    def _async_update_temp(self, state: State):
        try:
            cur_temp = float(state.state)
            if not math.isfinite(cur_temp):
                raise ValueError(f"Sensor has illegal state {state.state}")
            # The entity works in °C: convert a sensor in °F or K
            unit = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT)
            if unit in (UnitOfTemperature.FAHRENHEIT, UnitOfTemperature.KELVIN):
                cur_temp = TemperatureConverter.convert(
                    cur_temp, unit, UnitOfTemperature.CELSIUS)
            self._cur_temperature = cur_temp
        except ValueError as ex:
            _LOGGER.error("Unable to update from temperature sensor: %s", ex)

    @callback
    def _async_humidity_changed(self, event: Event[EventStateChangedData]) -> None:
        """Handle humidity changes."""
        new_state = event.data["new_state"]
        if _is_missing(new_state):
            self._cur_humidity = None
        else:
            self._async_update_humidity(new_state)
        self.async_write_ha_state()

    @callback
    def _async_update_humidity(self, state: State):
        try:
            cur_humidity = float(state.state)
            if not math.isfinite(cur_humidity):
                raise ValueError(f"Sensor has illegal state {state.state}")
            self._cur_humidity = cur_humidity
        except ValueError as ex:
            _LOGGER.error("Unable to update from humidity sensor: %s", ex)

    @callback
    def _async_update_power(self, state: State):
        try:
            cur_power = float(state.state)
            if not math.isfinite(cur_power):
                raise ValueError(f"Sensor has illegal state {state.state}")
            # The threshold is in W: convert a sensor in kW, mW, BTU/h...
            unit = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT)
            if unit != UnitOfPower.WATT and unit in PowerConverter.VALID_UNITS:
                cur_power = PowerConverter.convert(
                    cur_power, unit, UnitOfPower.WATT)
            self._cur_power = cur_power
        except ValueError as ex:
            _LOGGER.error("Unable to update from power sensor: %s", ex)

    async def _async_set_mode_value(self, value: str) -> None:
        data = {
            ATTR_ENTITY_ID: self.preset_entity_id,
            "option": value,
        }
        # select and input_select both have a select_option service, but each
        # only targets its own entities
        domain = split_entity_id(self.preset_entity_id)[0]
        await self.hass.services.async_call(domain, SERVICE_SELECT_OPTION, data)
