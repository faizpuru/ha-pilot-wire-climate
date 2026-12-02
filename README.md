# README - Pilot Wire Integration for Home Assistant

[![en](https://img.shields.io/badge/lang-en-red.svg)](https://github.com/faizpuru/ha-pilot-wire-climate/blob/master/README.md)
[![fr](https://img.shields.io/badge/lang-fr-blue.svg)](https://github.com/faizpuru/ha-pilot-wire-climate/blob/master/README-fr.md)

## Overview
This Home Assistant integration simplifies the setup of pilot wire modules for heating systems, providing seamless conversion of multiple entities (`select` and `power`) into a unified `climate` entity. An optional temperature `sensor` entity can also be added. This integration is ideal for controlling pilot wire heating modules, enabling streamlined control and monitoring of heating states.

### Key Features
- Converts `select` and `power` entities into a single `climate` entity.
- Utilizes a `select` or `input_select` entity to adjust the pilot wire preset modes.
- Uses the `power` entity to detect whether the heating is on or off.
- Configurable power threshold to determine heating state.
- Configurable default power on preset, or turn on in the last preset used.
- Optional support for temperature and humidity `sensor` entities.

### Compatibility
The integration is compatible with the following devices or any heater controlled by a `select` or `input_select` entity:
- **Equation**: SIN-4-FP-21_EQU
- **Legrand**: 064882
- **NodOn**: SIN-4-FP-20, SIN-4-FP-21

## Installation

> [!IMPORTANT]
> Requires Home Assistant 2026.8.0 or later.

### Option 1: Using HACS (Home Assistant Community Store)
[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=faizpuru&repository=ha-pilot-wire-climate&category=integration)

1. Use the button above or search for "Pilot Wire Climate" in HACS
2. Download the integration and restart Home Assistant

### Option 2: Manual Installation
1. Copy the integration files to your Home Assistant custom components directory.
2. Restart Home Assistant.
3. Add the integration through the Home Assistant UI or by modifying the `configuration.yaml` file.

## Configuration
To set up this integration, you can either add it through the Home Assistant UI or configure it manually. Below is a sample `configuration.yaml` setup.

> [!IMPORTANT]  
> This integration is implemented as a **Helper** in Home Assistant and is not a full-fledged custom integration. 
> 
> To initialize this helper, follow this path in your Home Assistant interface:
> 1. Settings
> 2. Devices and Services
> 3. Helpers
> 4. Create Helper
> 5. Pilot Wire Thermostat
>
> Once configured, the climate entity will appear in the Helpers tab. It will be automatically linked to the device of the select entity you chose during setup.


## YAML configuration

If you prefer to use `yaml`, you can, but it's not recommended as more and more integrations are moved to the UI. All the options are available in the UI.

| Key                | Type    | Required | Description                                                                                                               |
| :----------------- | :------ | :------- | :------------------------------------------------------------------------------------------------------------------------ |
| `platform`         | string  | yes      | pilot_wire_climate                                                                                                        |
| `presets`          | string  | yes      | `select` or `input_select` entity id to adjust the pilot wire preset modes                                                |
| `power`            | string  | no       | Power sensor to detect whether the heating is on or off                                                                   |
| `temperature`      | string  | no       | Temperature sensor id (for display)                                                                                       |
| `humidity`         | string  | no       | Humidity sensor id (for display)                                                                                          |
| `additional_modes` | boolean | no       | 6-order support (add Comfort -1 and Comfort -2 preset)                                                                    |
| `power_threshold`  | number  | no       | Power threshold (in watts, whatever the unit of the power sensor) above which the heater is considered to be heating      |
| `default_preset`   | string  | no       | Default 'power on' preset: `frost_protection`, `eco`, `comfort-2`, `comfort-1` or `comfort` (default)                       |
| `restore_last_preset` | boolean | no    | Turn on in the preset used before turning off, instead of `default_preset` (default: `false`). Kept across restarts        |
| `setpoints`        | map     | no       | Temperature (°C) set on the radiator for each preset: `comfort`, `comfort_1`, `comfort_2`, `eco`, `frost_protection`. See [Radiator setpoints](#radiator-setpoints) |
| `name`             | string  | no       | Name to use in the frontend                                                                                               |
| `unique_id`        | string  | no       | An ID that uniquely identifies this climate. If two climates have the same unique ID, Home Assistant will raise an error  |


The unique id is recommended to allow icon, entity_id or name changes from the UI.

```yaml
climate:
  - platform: pilot_wire_climate
    name: Living Room Heater
    unique_id: living_room_heater_climate
    presets: select.heater_preset
    power: sensor.heater_power
    power_threshold: 10
    temperature: sensor.living_room_temperature
    humidity: sensor.living_room_humidity
    default_preset: eco
    additional_modes: true
    setpoints:
      comfort: 20
      eco: 17
      frost_protection: 7.5
  ```

## Radiator setpoints

A pilot wire only sends an order (Comfort, Eco, Frost protection…): the radiator regulates on the temperatures set on the radiator itself, which this integration cannot read. To show them anyway, fill in the optional **Radiator setpoints** section (collapsed by default) with the temperature of each preset.

When at least one setpoint is set:
- the thermostat shows the setpoint of the active preset as its target temperature (none when off, or when the active preset has no setpoint);
- setting a temperature switches to the available preset whose setpoint is closest (the warmer one on a tie). Presets without a setpoint are never picked.

The setpoints are informative: they must match what is set on the radiator, and changing them here does not change the radiator.

## 🤝 Contributing

Contributions are welcome! Feel free to:
- 🐛 Report bugs
- 💡 Suggest improvements
- 🔀 Submit pull requests

## 📄 License

This project is licensed under the MIT License. See the [LICENSE](LICENSE) file for details.

---
If you find this integration helpful, please consider giving it a ⭐️ on GitHub!
