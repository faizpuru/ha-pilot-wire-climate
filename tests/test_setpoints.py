"""Tests for the optional per-preset setpoints."""
import pytest
from homeassistant import config_entries
from homeassistant.components.climate import ClimateEntityFeature
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import ServiceValidationError
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import (MockConfigEntry,
                                                          async_mock_service)

from custom_components.pilot_wire_climate.const import (CONF_PRESET,
                                                        CONF_SETPOINTS, DOMAIN)

SELECT = "select.radiateur"
CLIMATE = "climate.radiateur"
FOUR_ORDERS = ["off", "frost_protection", "eco", "comfort"]
SIX_ORDERS = FOUR_ORDERS + ["comfort_-1", "comfort_-2"]
SETPOINTS = {"comfort": 20, "eco": 17, "frost_protection": 7.5}


async def setup_climate(hass, **config):
    """Set up the climate from YAML and return the select_option calls."""
    assert await async_setup_component(hass, "climate", {"climate": [
        {"platform": DOMAIN, "name": "Radiateur", "presets": SELECT, **config}
    ]})
    await hass.async_block_till_done()
    return async_mock_service(hass, "select", "select_option")


async def set_temperature(hass, **data):
    await hass.services.async_call(
        "climate", "set_temperature", {"entity_id": CLIMATE, **data},
        blocking=True)


async def test_without_setpoints_no_target_temperature(hass):
    hass.states.async_set(SELECT, "comfort", {"options": FOUR_ORDERS})
    await setup_climate(hass)

    state = hass.states.get(CLIMATE)
    assert not (state.attributes["supported_features"]
                & ClimateEntityFeature.TARGET_TEMPERATURE)
    assert state.attributes.get("temperature") is None


async def test_target_follows_active_preset(hass):
    hass.states.async_set(SELECT, "comfort", {"options": FOUR_ORDERS})
    await setup_climate(hass, setpoints=SETPOINTS)

    state = hass.states.get(CLIMATE)
    assert state.attributes["supported_features"] \
        & ClimateEntityFeature.TARGET_TEMPERATURE
    assert state.attributes["temperature"] == 20

    hass.states.async_set(SELECT, "eco", {"options": FOUR_ORDERS})
    await hass.async_block_till_done()
    assert hass.states.get(CLIMATE).attributes["temperature"] == 17

    hass.states.async_set(SELECT, "frost_protection", {"options": FOUR_ORDERS})
    await hass.async_block_till_done()
    assert hass.states.get(CLIMATE).attributes["temperature"] == 7.5

    hass.states.async_set(SELECT, "off", {"options": FOUR_ORDERS})
    await hass.async_block_till_done()
    assert hass.states.get(CLIMATE).attributes["temperature"] is None


async def test_preset_without_setpoint_has_no_target(hass):
    hass.states.async_set(SELECT, "eco", {"options": FOUR_ORDERS})
    await setup_climate(hass, setpoints={"comfort": 20})
    assert hass.states.get(CLIMATE).attributes["temperature"] is None


@pytest.mark.parametrize(
    ("temperature", "option"),
    [
        (21, "comfort"),
        (18, "eco"),
        (12, "frost_protection"),
        # Halfway between Eco and Frost protection: the warmer one wins
        (12.25, "eco"),
    ],
)
async def test_set_temperature_picks_closest_preset(hass, temperature, option):
    hass.states.async_set(SELECT, "comfort", {"options": FOUR_ORDERS})
    select_option = await setup_climate(hass, setpoints=SETPOINTS)

    await set_temperature(hass, temperature=temperature)
    assert select_option[-1].data["option"] == option


async def test_set_temperature_uses_available_presets_only(hass):
    # Comfort -1 has a setpoint but the module only has four orders
    hass.states.async_set(SELECT, "comfort", {"options": FOUR_ORDERS})
    select_option = await setup_climate(
        hass, setpoints={**SETPOINTS, "comfort_1": 19})

    await set_temperature(hass, temperature=19)
    assert select_option[-1].data["option"] == "comfort"


async def test_set_temperature_additional_modes(hass):
    hass.states.async_set(SELECT, "comfort", {"options": SIX_ORDERS})
    select_option = await setup_climate(
        hass, setpoints={**SETPOINTS, "comfort_1": 19, "comfort_2": 18})

    await set_temperature(hass, temperature=19)
    assert select_option[-1].data["option"] == "comfort_-1"

    hass.states.async_set(SELECT, "comfort_-2", {"options": SIX_ORDERS})
    await hass.async_block_till_done()
    assert hass.states.get(CLIMATE).attributes["temperature"] == 18


async def test_set_temperature_with_hvac_mode_off(hass):
    hass.states.async_set(SELECT, "comfort", {"options": FOUR_ORDERS})
    select_option = await setup_climate(hass, setpoints=SETPOINTS)

    await set_temperature(hass, temperature=20, hvac_mode="off")
    assert select_option[-1].data["option"] == "off"


async def test_set_temperature_without_usable_setpoint_raises(hass):
    # Only Comfort -1 has a setpoint, and the module cannot select it
    hass.states.async_set(SELECT, "comfort", {"options": FOUR_ORDERS})
    select_option = await setup_climate(hass, setpoints={"comfort_1": 19})

    with pytest.raises(ServiceValidationError):
        await set_temperature(hass, temperature=19)
    assert select_option == []


async def test_config_entry_setpoints(hass):
    hass.states.async_set(SELECT, "eco", {"options": FOUR_ORDERS})
    entry = MockConfigEntry(
        domain=DOMAIN, title="Radiateur", version=1, minor_version=3,
        options={CONF_PRESET: SELECT, CONF_SETPOINTS: {"eco": 16.5}},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    states = hass.states.async_all("climate")
    assert len(states) == 1
    assert states[0].attributes["temperature"] == 16.5


async def test_options_flow_saves_setpoints(hass):
    hass.states.async_set(SELECT, "comfort", {"options": FOUR_ORDERS})
    entry = MockConfigEntry(
        domain=DOMAIN, title="Radiateur", version=1, minor_version=3,
        options={CONF_PRESET: SELECT},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        user_input={CONF_SETPOINTS: {"comfort": 19.5, "eco": 16}},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_SETPOINTS] == {"comfort": 19.5, "eco": 16}
    await hass.async_block_till_done()

    states = hass.states.async_all("climate")
    assert states[0].attributes["temperature"] == 19.5


async def test_config_flow_without_setpoints(hass):
    hass.states.async_set(SELECT, "comfort", {"options": FOUR_ORDERS})
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_PRESET: SELECT})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    states = hass.states.async_all("climate")
    assert len(states) == 1
    assert states[0].attributes.get("temperature") is None


async def test_yaml_setpoint_out_of_range_is_rejected(hass):
    hass.states.async_set(SELECT, "comfort", {"options": FOUR_ORDERS})
    await setup_climate(hass, setpoints={"comfort": 50})
    assert hass.states.get(CLIMATE) is None
