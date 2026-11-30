# auto-start-stop-plugin Specification

## ADDED Requirements

### Requirement: Configurable temperature hysteresis

The detection SHALL compare the projected temperature with the target using a per-thermostat temperature hysteresis `h`, defaulting to 0.5 °C. In heat mode a stop SHALL require projected >= target + h and a restart SHALL require projected <= target - h; cool mode SHALL mirror both. A single margin cannot suit both slow rooms and devices with their own wide dead band, so it must be tunable while the default keeps the existing behaviour.

#### Scenario: The default keeps the existing margin

- **WHEN** a thermostat's temperature hysteresis has never been changed
- **THEN** it is 0.5 °C
- **AND** stops and restarts happen exactly as with the former fixed 0.5 °C margin

#### Scenario: A smaller hysteresis restarts heating closer to the target

- **WHEN** a heating thermostat stopped by the plugin has a temperature hysteresis of 0.2 °C and its minimum duration since the last decision has elapsed
- **THEN** heating restarts once the projected temperature is at or below the target minus 0.2 °C
- **AND** it does not restart while the projected temperature is only 0.1 °C below the target

#### Scenario: The hysteresis applies to the heating stop

- **WHEN** a heating thermostat has a temperature hysteresis of 0.2 °C and its accumulated deviation has reached the threshold
- **THEN** a stop may be requested once the projected temperature is at or above the target plus 0.2 °C

#### Scenario: Cooling mirrors heating

- **WHEN** a cooling thermostat has a temperature hysteresis of 0.2 °C
- **THEN** a stop requires the projected temperature at or below the target minus 0.2 °C
- **AND** a restart requires the projected temperature at or above the target plus 0.2 °C

### Requirement: Temperature hysteresis is independent of the level

The temperature hysteresis SHALL NOT be part of any level. The level derivation MUST NOT read it, selecting a level MUST NOT change it, and changing it MUST NOT reclassify the level. Changing it SHALL NOT reset the accumulated deviation, because it is a reading criterion applied to the observation, like the other parameters.

#### Scenario: Writing the hysteresis keeps the level

- **WHEN** a thermostat at a named level gets a new temperature hysteresis
- **THEN** its level preset still reads as that named level, not `personnalise`

#### Scenario: Selecting a level keeps the hysteresis

- **WHEN** a user selects a named level, or writes the minimum duration or error threshold
- **THEN** the temperature hysteresis keeps its value

#### Scenario: Writing the hysteresis keeps the accumulation

- **WHEN** a user writes the temperature hysteresis between two detection cycles
- **THEN** the accumulated deviation and the last switch date keep their values

### Requirement: Temperature hysteresis bounds

The temperature hysteresis entity SHALL accept a range of 0.0 to 1.0 °C in steps of 0.1 °C. A value outside these bounds SHALL be refused with an explicit validation error, leaving the previous value, the level and the accumulated deviation untouched, so a refused write never disturbs detection.

#### Scenario: An out-of-range hysteresis is refused

- **WHEN** a user writes a temperature hysteresis below 0.0 °C or above 1.0 °C
- **THEN** the write is refused with an explicit error and the entity keeps its previous value
- **AND** the entity stays available

#### Scenario: The bounds themselves are accepted

- **WHEN** a user writes 0.0 °C or 1.0 °C
- **THEN** the value is applied to the detection

### Requirement: Missing temperature hysteresis falls back to the default

A thermostat whose temperature hysteresis has no saved state SHALL use the default of 0.5 °C, without preventing its other controls from restoring and initialising. Installations created before the hysteresis existed must keep working with unchanged behaviour after an upgrade.

#### Scenario: An upgraded installation keeps its parameters

- **WHEN** a thermostat restores its enable state, stop mode, minimum duration and error threshold but has no saved temperature hysteresis
- **THEN** its controls initialise with the restored values
- **AND** its temperature hysteresis is 0.5 °C

#### Scenario: A written hysteresis survives a restart

- **WHEN** the integration restarts after a user wrote a temperature hysteresis
- **THEN** the entity restores the value the user set

## MODIFIED Requirements

### Requirement: Detection parameters as entities

Each covered thermostat SHALL expose its detection parameters as writable Home Assistant entities rather than configuration-entry values: a minimum duration, an error threshold, a temperature hysteresis, and a level preset. Their states SHALL persist across reloads and restarts independently of any configuration entry.

#### Scenario: A covered thermostat exposes three parameter entities

- **WHEN** a thermostat is covered by the plugin
- **THEN** it has one minimum-duration entity, one error-threshold entity, one temperature-hysteresis entity and one level-preset entity, in addition to its enable switch and stop-mode select
- **AND** all of them attach to the thermostat's own device

#### Scenario: A parameter change takes effect without a reload

- **WHEN** a user writes a new value to a minimum-duration, error-threshold or temperature-hysteresis entity
- **THEN** the attached manager uses the new value from its next refresh
- **AND** no thermostat is reloaded and no configuration entry is written

#### Scenario: Parameter states survive a restart

- **WHEN** the integration restarts after a user changed a parameter entity
- **THEN** each entity restores the value the user set instead of the value seeded by the configuration entry

#### Scenario: An uncovered thermostat exposes no parameter entities

- **WHEN** neither the global nor a dedicated configuration covers a thermostat
- **THEN** no minimum-duration, error-threshold, temperature-hysteresis or level-preset entity is exposed for it

### Requirement: Level derived from the parameters

The level SHALL be a preset label derived from the minimum duration and the error threshold, not a stored source of truth. It SHALL read as a named level when the pair equals that level's values, and as `personnalise` otherwise. Selecting a named level SHALL write both parameters as one coherent change. The temperature hysteresis MUST NOT take part in the derivation.

#### Scenario: An unchanged pair reads as its named level

- **WHEN** the minimum duration and error threshold equal a named level's pair
- **THEN** the level preset reads as that named level, whatever the temperature hysteresis

#### Scenario: An arbitrary pair reads as personnalise

- **WHEN** the minimum duration and error threshold do not equal any named level's pair
- **THEN** the level preset reads as `personnalise`

#### Scenario: Selecting a named level writes both parameters at once

- **WHEN** a user selects a named level
- **THEN** the minimum duration and error threshold are both set to that level's values
- **AND** the level preset reads as that level
- **AND** the level select and both numbers reflect the change together, with no intermediate state visible

#### Scenario: Writing one parameter reclassifies the level

- **WHEN** a user writes a minimum duration or error threshold that no longer matches the current named level
- **THEN** the level preset reads as `personnalise`
- **AND** the level select and both numbers reflect the change together, with no intermediate state visible

#### Scenario: Leaving personnalise discards the custom values

- **WHEN** the level preset reads as `personnalise` and the user selects a named level
- **THEN** the custom minimum duration and error threshold are replaced by that level's values
- **AND** the previous custom values are not retained anywhere

### Requirement: Configuration defaults initialize entities only

The global enable, stop-mode, level, minimum-duration, error-threshold and temperature-hysteresis values SHALL initialize the six control entities when they have no saved state. Later changes to those defaults SHALL NOT overwrite an existing entity state. Once initialized, a covered thermostat's detection parameters SHALL come from its own entities and SHALL NOT be inherited from a global or dedicated entry, which keeps a coverage role and a seed role only.

#### Scenario: New controls use current initialization defaults

- **WHEN** an eligible thermostat has no saved control states and is first covered by the global configuration
- **THEN** its switch, stop-mode select, level select and three parameter numbers start with the current initialization defaults, restricted to supported stop modes and known levels
- **AND** its temperature hysteresis starts at 0.5 °C unless a seed provides another usable value

#### Scenario: Changed defaults do not reset existing controls

- **WHEN** existing controls have saved states and the global defaults are changed
- **THEN** existing entity states are retained, including after reload and restart
- **AND** eligible thermostats added later without saved states use the new defaults

#### Scenario: Detection parameters are not inherited after initialization

- **WHEN** a global detection parameter is changed while a covered thermostat already has parameter entity states
- **THEN** the thermostat keeps its entity values
- **AND** neither its controls nor its parameter entities are reset from the entry

### Requirement: Published attributes and off-reason

The plugin SHALL publish the same auto-start/stop attribute section as the core feature, extended with the temperature hysteresis, and SHALL use the same off-reason vocabulary, so existing cards and summaries keep working. The published level SHALL be the derived preset, not a separately stored value.

#### Scenario: The attribute section is present

- **WHEN** a thermostat managed by the plugin exposes its custom attributes
- **THEN** the auto-start/stop section contains the detection flag, the level, the minimum duration, the temperature hysteresis, the accumulated deviation, its threshold, the last switch date, the stop mode and the enable state

#### Scenario: The published level follows the parameters

- **WHEN** the two level parameter entities no longer match a named level's pair
- **THEN** the published level attribute reads `personnalise`

#### Scenario: The off-reason is unchanged

- **WHEN** the thermostat is stopped by the plugin
- **THEN** its off-reason is the auto-start/stop reason already used by the core feature

### Requirement: Plugin entities

The plugin SHALL create exactly six controls for each eligible thermostat covered by a global or dedicated configuration: an enable switch, a stop-mode select, a level select and three parameter numbers, all on the thermostat's own device. A global configuration alone SHALL suffice. The stop-mode select SHALL offer off and supported fan_only/dry, never disabled or heat/cool/auto. The level select SHALL offer only the named levels and `personnalise`.

#### Scenario: Global configuration alone creates two controls per thermostat

- **WHEN** only the global configuration exists and several non-valve-regulated over_climate thermostats are present
- **THEN** every such thermostat has exactly one enable switch and one stop-mode select, plus one level select and three parameter numbers, six controls in total
- **AND** no dedicated configuration is required or automatically created

#### Scenario: Disabled initialization defaults do not suppress entities

- **WHEN** only the global configuration exists, its enable default is false and eligible thermostats have no saved states
- **THEN** every eligible thermostat has an off enable switch, a stop-mode select showing its supported initial stop mode, a level select and three parameter numbers
- **AND** their managers and attributes remain configured

#### Scenario: A dedicated instance has two controls

- **WHEN** an eligible thermostat has its own dedicated parameter instance, with or without a global instance
- **THEN** it has exactly one enable switch and one stop-mode select, never a second pair
- **AND** it has a single level select and a single set of three parameter numbers

#### Scenario: Options only contain compatible stop modes

- **WHEN** a thermostat supports off, heat and fan_only but not dry
- **THEN** the select options are off and fan_only in that order
- **AND** disabled, heat and dry are not offered

#### Scenario: The level select offers only named levels and personnalise

- **WHEN** the level select is displayed
- **THEN** its options are the named levels and `personnalise`
- **AND** no `none` option is offered

#### Scenario: Stop-mode options update once the accepted hvac modes settle

- **WHEN** a manager was registered before the underlying climate of an over_climate attached, so the select initially exposes only the fallback options
- **AND** the underlying later attaches and exposes more accepted hvac modes such as fan_only or dry
- **THEN** the plugin re-publishes the select state so it gains the newly supported stop modes
- **AND** the user does not need to restart or interact with the control to see the updated options

#### Scenario: Controls and stop modes are localized

- **WHEN** the controls are displayed with French or English translations
- **THEN** the switch, both selects, the three numbers and supported stop-mode labels use the selected language

#### Scenario: An eligible thermostat is added after the global configuration

- **WHEN** another eligible thermostat is added while the global configuration exists
- **THEN** the plugin creates its own six controls without requiring a dedicated configuration

#### Scenario: Ineligible thermostats have no controls

- **WHEN** a thermostat is not over_climate or is valve-regulated
- **THEN** the plugin creates none of the six controls for it, regardless of the global defaults

#### Scenario: No configuration means no controls

- **WHEN** neither a global configuration nor a dedicated parameter configuration covers a thermostat
- **THEN** no plugin manager or plugin control is exposed for it
