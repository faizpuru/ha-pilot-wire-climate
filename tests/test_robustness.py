"""Tests for the climate entity when the select entity misbehaves."""
import pytest
from homeassistant.const import EVENT_HOMEASSISTANT_START, STATE_UNAVAILABLE
from homeassistant.core import CoreState, State
from homeassistant.exceptions import ServiceValidationError
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import (MockConfigEntry,
                                                          async_mock_service,
                                                          mock_restore_cache)

from custom_components.pilot_wire_climate.const import CONF_PRESET, DOMAIN

SELECT = "select.radiateur"
CLIMATE = "climate.radiateur"
FOUR_ORDERS = ["off", "frost_protection", "eco", "comfort"]
SIX_ORDERS = FOUR_ORDERS + ["comfort_-1", "comfort_-2"]


async def setup_climate(hass, **config):
    """Set up the climate and return the calls made to the select entity."""
    assert await async_setup_component(hass, "climate", {"climate": [
        {"platform": DOMAIN, "name": "Radiateur", "presets": SELECT, **config}
    ]})
    await hass.async_block_till_done()
    # Mocked after setup, which loads the real select service
    return async_mock_service(hass, "select", "select_option")


async def call(hass, service, **data):
    await hass.services.async_call(
        "climate", service, {"entity_id": CLIMATE, **data}, blocking=True)


async def test_four_order_module_hides_additional_presets(hass):
    hass.states.async_set(SELECT, "off", {"options": FOUR_ORDERS})
    select_option = await setup_climate(
        hass, additional_modes=True, default_preset="comfort-1")

    state = hass.states.get(CLIMATE)
    assert state.attributes["preset_modes"] == ["comfort", "eco", "away", "none"]

    # The default preset is missing, so turning on falls back to Comfort
    await call(hass, "set_hvac_mode", hvac_mode="heat")
    assert select_option[-1].data["option"] == "comfort"


async def test_six_order_module(hass):
    hass.states.async_set(SELECT, "comfort_-2", {"options": SIX_ORDERS})
    select_option = await setup_climate(hass, default_preset="comfort-1")

    state = hass.states.get(CLIMATE)
    assert state.attributes["preset_modes"] == [
        "comfort", "comfort_1", "comfort_2", "eco", "away", "none"]
    assert state.attributes["preset_mode"] == "comfort_2"

    hass.states.async_set(SELECT, "off", {"options": SIX_ORDERS})
    await hass.async_block_till_done()
    await call(hass, "set_hvac_mode", hvac_mode="heat")
    assert select_option[-1].data["option"] == "comfort_-1"
    await call(hass, "set_preset_mode", preset_mode="away")
    assert select_option[-1].data["option"] == "frost_protection"
    await call(hass, "set_hvac_mode", hvac_mode="off")
    assert select_option[-1].data["option"] == "off"


async def test_missing_option_raises(hass):
    hass.states.async_set(SELECT, "comfort", {"options": ["comfort", "eco"]})
    select_option = await setup_climate(hass, additional_modes=False)

    with pytest.raises(ServiceValidationError):
        await call(hass, "set_hvac_mode", hvac_mode="off")
    assert select_option == []


async def test_follows_select_availability(hass):
    hass.states.async_set(SELECT, "eco", {"options": FOUR_ORDERS})
    await setup_climate(hass)
    assert hass.states.get(CLIMATE).attributes["preset_mode"] == "eco"

    hass.states.async_set(SELECT, STATE_UNAVAILABLE)
    await hass.async_block_till_done()
    assert hass.states.get(CLIMATE).state == STATE_UNAVAILABLE

    hass.states.async_set(SELECT, "off", {"options": FOUR_ORDERS})
    await hass.async_block_till_done()
    state = hass.states.get(CLIMATE)
    assert state.state == "off"
    assert state.attributes["preset_mode"] == "none"


async def test_select_without_options(hass):
    hass.states.async_set(SELECT, "comfort")
    await setup_climate(hass)
    assert hass.states.get(CLIMATE).state == "heat"


async def test_unknown_options_are_ignored(hass):
    hass.states.async_set(SELECT, "comfort", {"options": FOUR_ORDERS + ["bogus"]})
    await setup_climate(hass, additional_modes=False)
    assert hass.states.get(CLIMATE).attributes["preset_modes"] == [
        "comfort", "eco", "away", "none"]


async def test_unavailable_sensors_clear_their_values(hass):
    hass.states.async_set(SELECT, "comfort", {"options": FOUR_ORDERS})
    hass.states.async_set("sensor.t", "19.5")
    hass.states.async_set("sensor.h", "45")
    hass.states.async_set("sensor.p", "1500")
    await setup_climate(
        hass, temperature="sensor.t", humidity="sensor.h", power="sensor.p")

    state = hass.states.get(CLIMATE)
    assert state.attributes["current_temperature"] == 19.5
    assert state.attributes["current_humidity"] == 45
    assert state.attributes["hvac_action"] == "heating"

    for sensor in ("sensor.t", "sensor.h", "sensor.p"):
        hass.states.async_set(sensor, STATE_UNAVAILABLE)
    await hass.async_block_till_done()
    state = hass.states.get(CLIMATE)
    assert state.attributes["current_temperature"] is None
    # Home Assistant drops these attributes when they are None
    assert state.attributes.get("current_humidity") is None
    assert state.attributes.get("hvac_action") is None

    hass.states.async_set("sensor.p", "0")
    hass.states.async_set("sensor.t", "unknown")
    await hass.async_block_till_done()
    state = hass.states.get(CLIMATE)
    assert state.attributes["hvac_action"] == "idle"
    assert state.attributes["current_temperature"] is None


def start_listeners(hass):
    return hass.bus.async_listeners().get(EVENT_HOMEASSISTANT_START, 0)


async def test_startup_waits_for_home_assistant(hass):
    hass.set_state(CoreState.not_running)
    hass.states.async_set(SELECT, "eco", {"options": FOUR_ORDERS})
    entry = MockConfigEntry(
        domain=DOMAIN, title="Radiateur", version=1, minor_version=3,
        options={CONF_PRESET: SELECT})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.async_all("climate")[0].attributes["preset_mode"] is None

    hass.bus.async_fire(EVENT_HOMEASSISTANT_START)
    await hass.async_block_till_done()
    assert hass.states.async_all("climate")[0].attributes["preset_mode"] == "eco"


async def test_startup_listener_removed_with_entity(hass):
    hass.set_state(CoreState.not_running)
    hass.states.async_set(SELECT, "eco", {"options": FOUR_ORDERS})
    entry = MockConfigEntry(
        domain=DOMAIN, title="Radiateur", version=1, minor_version=3,
        options={CONF_PRESET: SELECT})
    entry.add_to_hass(hass)
    before = start_listeners(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert start_listeners(hass) == before + 1

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert start_listeners(hass) == before


async def test_input_select_is_driven(hass):
    assert await async_setup_component(hass, "input_select", {"input_select": {
        "radiateur": {"options": FOUR_ORDERS, "initial": "comfort"}}})
    assert await async_setup_component(hass, "climate", {"climate": [
        {"platform": DOMAIN, "name": "Radiateur",
         "presets": "input_select.radiateur"}
    ]})
    await hass.async_block_till_done()
    assert hass.states.get(CLIMATE).attributes["preset_mode"] == "comfort"

    await call(hass, "set_preset_mode", preset_mode="eco")
    await hass.async_block_till_done()
    assert hass.states.get("input_select.radiateur").state == "eco"
    assert hass.states.get(CLIMATE).attributes["preset_mode"] == "eco"


async def test_unrecognized_select_state_is_not_comfort(hass):
    hass.states.async_set(SELECT, "comfort", {"options": FOUR_ORDERS})
    await setup_climate(hass)
    assert hass.states.get(CLIMATE).state == "heat"

    hass.states.async_set(SELECT, "bogus", {"options": FOUR_ORDERS + ["bogus"]})
    await hass.async_block_till_done()
    state = hass.states.get(CLIMATE)
    assert state.state == "unknown"
    assert state.attributes["preset_mode"] is None


@pytest.mark.parametrize(
    ("value", "unit", "expected"),
    [("68", "°F", 20), ("293.15", "K", 20), ("19.5", "°C", 19.5), ("19.5", None, 19.5)],
)
async def test_temperature_sensor_unit_is_converted(hass, value, unit, expected):
    hass.states.async_set(SELECT, "comfort", {"options": FOUR_ORDERS})
    attributes = {"unit_of_measurement": unit} if unit else {}
    hass.states.async_set("sensor.t", value, attributes)
    await setup_climate(hass, temperature="sensor.t")
    assert hass.states.get(CLIMATE).attributes["current_temperature"] \
        == pytest.approx(expected)


@pytest.mark.parametrize(
    ("value", "unit", "action"),
    [("1.5", "kW", "heating"), ("0.04", "kW", "idle"), ("1500", "W", "heating"),
     ("40", "W", "idle"), ("40", None, "idle"), ("60", None, "heating")],
)
async def test_power_sensor_unit_is_converted(hass, value, unit, action):
    hass.states.async_set(SELECT, "comfort", {"options": FOUR_ORDERS})
    attributes = {"unit_of_measurement": unit} if unit else {}
    hass.states.async_set("sensor.p", value, attributes)
    # The threshold is in W
    await setup_climate(hass, power="sensor.p", power_threshold=50)
    assert hass.states.get(CLIMATE).attributes["hvac_action"] == action


async def test_power_threshold_reports_off_when_off(hass):
    hass.states.async_set(SELECT, "off", {"options": FOUR_ORDERS})
    hass.states.async_set("sensor.p", "2", {"unit_of_measurement": "W"})
    await setup_climate(hass, power="sensor.p", power_threshold=5)
    assert hass.states.get(CLIMATE).attributes["hvac_action"] == "off"


async def turn_off_then_on(hass, select_option):
    """Turn the select off as the module would, then turn the climate on."""
    hass.states.async_set(SELECT, "off", {"options": FOUR_ORDERS})
    await hass.async_block_till_done()
    await call(hass, "turn_on")
    return select_option[-1].data["option"]


async def test_turn_on_uses_default_preset(hass):
    hass.states.async_set(SELECT, "eco", {"options": FOUR_ORDERS})
    select_option = await setup_climate(hass)
    assert await turn_off_then_on(hass, select_option) == "comfort"


async def test_turn_on_restores_last_preset(hass):
    hass.states.async_set(SELECT, "eco", {"options": FOUR_ORDERS})
    select_option = await setup_climate(hass, restore_last_preset=True)
    assert await turn_off_then_on(hass, select_option) == "eco"


async def test_turn_on_without_last_preset_uses_default(hass):
    hass.states.async_set(SELECT, "off", {"options": FOUR_ORDERS})
    select_option = await setup_climate(
        hass, restore_last_preset=True, default_preset="frost_protection")
    assert await turn_off_then_on(hass, select_option) == "frost_protection"


async def test_last_preset_survives_restart(hass):
    mock_restore_cache(hass, [State(CLIMATE, "heat", {"preset_mode": "eco"})])
    hass.states.async_set(SELECT, "off", {"options": FOUR_ORDERS})
    select_option = await setup_climate(hass, restore_last_preset=True)
    assert await turn_off_then_on(hass, select_option) == "eco"


async def test_restored_off_state_is_ignored(hass):
    mock_restore_cache(hass, [State(CLIMATE, "off", {"preset_mode": "none"})])
    hass.states.async_set(SELECT, "off", {"options": FOUR_ORDERS})
    select_option = await setup_climate(hass, restore_last_preset=True)
    assert await turn_off_then_on(hass, select_option) == "comfort"


@pytest.mark.parametrize("service", ["turn_on", "set_hvac_mode"])
async def test_turn_on_when_heating_keeps_preset(hass, service):
    hass.states.async_set(SELECT, "eco", {"options": FOUR_ORDERS})
    select_option = await setup_climate(hass)
    data = {"hvac_mode": "heat"} if service == "set_hvac_mode" else {}
    await call(hass, service, **data)
    assert select_option == []


async def test_turn_off_then_heat_uses_default_preset(hass):
    hass.states.async_set(SELECT, "off", {"options": FOUR_ORDERS})
    select_option = await setup_climate(hass)
    await call(hass, "set_hvac_mode", hvac_mode="heat")
    assert select_option[-1].data["option"] == "comfort"
