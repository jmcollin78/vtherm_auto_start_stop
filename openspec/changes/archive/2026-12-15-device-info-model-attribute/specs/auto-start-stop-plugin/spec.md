# Delta for auto-start-stop-plugin

## ADDED Requirements

### Requirement: Live thermostat identification

To attach managers without a restart, the plugin SHALL recognise a live
thermostat by the `model` its device info declares, and SHALL read that model as
an object attribute. It SHALL NOT use the mapping accessors of `DeviceInfo`,
which Home Assistant deprecates in 2026.12 and removes in 2027.12.

An entity that declares no model, or another model, SHALL be skipped without
failing the attachment pass.

#### Scenario: A live VTherm gets its manager

- **WHEN** a live climate entity declares the `versatile_thermostat` model in its device info
- **THEN** the plugin runs the core attachment routine on it

#### Scenario: The model is read without mapping access

- **WHEN** a live entity's device info exposes its model as an attribute and refuses mapping access
- **THEN** the plugin still recognises it as a thermostat and attaches its manager

#### Scenario: Another integration is skipped

- **WHEN** a live climate entity comes from another integration and declares another model
- **THEN** the plugin attaches no manager to it and the thermostats of the same pass are still attached

#### Scenario: An entity without a usable device info is skipped

- **WHEN** a live climate entity has no device info, a sub-device device info with no model, or a model that was never set
- **THEN** the plugin attaches no manager to it and raises no error

#### Scenario: A third-party mapping device info stays supported

- **WHEN** a live entity's device info is a plain mapping declaring the `versatile_thermostat` model
- **THEN** the plugin recognises it as a thermostat and attaches its manager
