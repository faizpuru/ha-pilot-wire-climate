"""Config flow for Pilot Wire thermostat."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.components.select import DOMAIN as SELECT_DOMAIN
from homeassistant.components.input_select import DOMAIN as INPUT_SELECT_DOMAIN

from homeassistant.components.sensor import DOMAIN as SENSOR_DOMAIN
from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.data_entry_flow import section
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import selector
from homeassistant.helpers.schema_config_entry_flow import (
    SchemaConfigFlowHandler, SchemaFlowFormStep,
    wrapped_entity_config_entry_title)
from .const import (DOMAIN,
                    CONF_ADDITIONAL_MODES,
                    CONF_POWER,
                    CONF_PRESET,
                    CONF_TEMP,
                    CONF_HUMIDITY,
                    CONF_POWER_THRESHOLD,
                    CONF_DEFAULT_PRESET,
                    CONF_RESTORE_LAST_PRESET,
                    CONF_SETPOINTS,
                    DEFAULT_DEFAULT_PRESET,
                    SETPOINT_KEYS,
                    SETPOINT_MAX,
                    SETPOINT_MIN,
                    SETPOINT_STEP,
                    VALUE_COMFORT,
                    VALUE_COMFORT_1,
                    VALUE_COMFORT_2,
                    VALUE_ECO,
                    VALUE_FROST)

SETPOINT_SELECTOR = selector.NumberSelector(
    selector.NumberSelectorConfig(
        min=SETPOINT_MIN,
        max=SETPOINT_MAX,
        step=SETPOINT_STEP,
        unit_of_measurement="°C",
        mode=selector.NumberSelectorMode.BOX,
    )
)

OPTIONS_SCHEMA = {
    vol.Optional(CONF_TEMP): selector.EntitySelector(
        selector.EntitySelectorConfig(
            domain=SENSOR_DOMAIN,
            device_class=SensorDeviceClass.TEMPERATURE
        )
    ),
    vol.Optional(CONF_HUMIDITY): selector.EntitySelector(
        selector.EntitySelectorConfig(
            domain=SENSOR_DOMAIN,
            device_class=SensorDeviceClass.HUMIDITY
        )
    ),
    vol.Optional(CONF_POWER): selector.EntitySelector(
        selector.EntitySelectorConfig(
            domain=SENSOR_DOMAIN,
            device_class=SensorDeviceClass.POWER
        )
    ),
    vol.Optional(CONF_ADDITIONAL_MODES, default=True): selector.BooleanSelector(),
    vol.Optional(CONF_POWER_THRESHOLD, default=0): selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=0,
            step=1,
            unit_of_measurement="W",
            mode=selector.NumberSelectorMode.BOX
        )
    ),
    vol.Optional(CONF_DEFAULT_PRESET, default=DEFAULT_DEFAULT_PRESET): selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=[VALUE_COMFORT,  VALUE_COMFORT_1,
                     VALUE_COMFORT_2, VALUE_ECO, VALUE_FROST],
            mode=selector.SelectSelectorMode.DROPDOWN,
            translation_key=CONF_DEFAULT_PRESET,
        )
    ),
    vol.Optional(CONF_RESTORE_LAST_PRESET, default=False): selector.BooleanSelector(),
    # Collapsed and empty by default: without setpoints the entity has no
    # target temperature, as before
    vol.Optional(CONF_SETPOINTS): section(
        vol.Schema({
            vol.Optional(key): SETPOINT_SELECTOR
            for key in SETPOINT_KEYS.values()
        }),
        {"collapsed": True},
    ),
}

CONFIG_SCHEMA = {
    vol.Required(CONF_PRESET): selector.EntitySelector(
        selector.EntitySelectorConfig(
            domain=[SELECT_DOMAIN, INPUT_SELECT_DOMAIN])
    ),
    **OPTIONS_SCHEMA,
}


CONFIG_FLOW = {
    "user": SchemaFlowFormStep(vol.Schema(CONFIG_SCHEMA)),
}

OPTIONS_FLOW = {
    "init": SchemaFlowFormStep(vol.Schema(OPTIONS_SCHEMA)),
}


class ConfigFlowHandler(SchemaConfigFlowHandler, domain=DOMAIN):
    """Handle a config or options flow."""
    VERSION = 1
    MINOR_VERSION = 3

    config_flow = CONFIG_FLOW
    options_flow = OPTIONS_FLOW

    def async_config_entry_title(self, options: Mapping[str, Any]) -> str:
        """Return config entry title and hide the wrapped entity if registered."""
        # Hide the wrapped entry if registered
        registry = er.async_get(self.hass)
        entity_entry = registry.async_get(options[CONF_PRESET])
        if entity_entry is not None and not entity_entry.hidden:
            registry.async_update_entity(
                options[CONF_PRESET], hidden_by=er.RegistryEntryHider.INTEGRATION
            )

        return wrapped_entity_config_entry_title(self.hass, options[CONF_PRESET])
