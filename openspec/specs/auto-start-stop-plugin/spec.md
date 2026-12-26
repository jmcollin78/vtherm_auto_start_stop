# auto-start-stop-plugin Specification

## Purpose

Defines the auto-start-stop plugin: which thermostats it may cover, the five controls it publishes for each of them (an enable switch, a stop-mode select, a level preset derived from two parameter entities, and those minimum-duration and error-threshold numbers), and how the attached manager accumulates the deviation between the current temperature and the target to ask the thermostat to stop when it stays beyond the threshold for longer than the minimum duration.

## Requirements

### Requirement: Thermostat eligibility

The plugin SHALL only attach to a thermostat that is `over_climate` **and** not regulated by a valve, which is exactly the eligibility of the core feature. Ineligibility SHALL be detected both when the configuration is entered, with an explicit error naming the reason, and again when managers are resolved on every load.

#### Scenario: A non over_climate thermostat is refused

- **WHEN** a user tries to configure a dedicated instance for a thermostat that is not `over_climate`
- **THEN** the configuration is refused with an error naming the thermostat type

#### Scenario: A central configuration thermostat is refused

- **WHEN** a user tries to configure a dedicated instance for a Versatile Thermostat central configuration entry
- **THEN** the configuration is refused because it is not an `over_climate` thermostat

#### Scenario: A valve-regulated over_climate thermostat is refused

- **WHEN** a user tries to configure a dedicated instance for an `over_climate` thermostat whose regulation is done by a valve
- **THEN** the configuration is refused with an error naming the valve regulation, matching the eligibility of the core feature

#### Scenario: A thermostat reclassified later is not attached

- **WHEN** a thermostat that had a dedicated instance is reconfigured into an ineligible state, either a different type or a valve regulation
- **THEN** the plugin attaches no manager to it on the next load and the installation keeps working

#### Scenario: An eligible thermostat gets a manager

- **WHEN** a thermostat is `over_climate`, is not valve-regulated, and has an effective configuration
- **THEN** the plugin attaches one manager to it

#### Scenario: Global defaults never include valve-regulated thermostats

- **WHEN** a global instance exists and an `over_climate` thermostat is valve-regulated
- **THEN** the plugin attaches no manager to that thermostat, regardless of the global enable state

### Requirement: Persistent per-thermostat control states

Each thermostat's enable switch and stop-mode select SHALL persist their own states across reloads and restarts. Their commands SHALL affect that thermostat only, without modifying global defaults or creating or requiring a dedicated entry. A disabled thermostat SHALL retain its manager, attributes and both controls, without accumulating error or requesting an automatic stop.

#### Scenario: Chambre is enabled without a dedicated configuration

- **WHEN** only the global configuration exists and the user turns Chambre's enable switch on
- **THEN** only Chambre is enabled and the choice survives restart
- **AND** no dedicated configuration entry is created and other thermostats' states are unchanged

#### Scenario: A thermostat is disabled independently

- **WHEN** the user turns one thermostat's enable switch off
- **THEN** only that thermostat is disabled and the choice survives restart
- **AND** global defaults and other thermostats' states are unchanged

#### Scenario: A mode is memorized without a dedicated configuration

- **WHEN** only the global configuration exists and the user selects a supported stop mode for one thermostat
- **THEN** only that select's mode changes and the choice survives restart
- **AND** no configuration entry is created and no enable state is changed

#### Scenario: A disabled thermostat retains its controls

- **WHEN** a covered thermostat's enable switch is off, with or without a dedicated parameter entry
- **THEN** its manager, auto-start/stop attribute section, enable switch and stop-mode select remain present
- **AND** the switch is off and the select displays the retained stop mode
- **AND** its configured flag is true, its enable state is false, and detection does not accumulate error or request an automatic stop

#### Scenario: Disabling releases a detected stop

- **WHEN** the effective enable state becomes false while an automatic stop is detected
- **THEN** the detection flag becomes false and the auto-start/stop stop request is released
- **AND** the thermostat resumes its requested operation subject to its other controls

### Requirement: Detection parameters as entities

Each covered thermostat SHALL expose its detection parameters as writable Home Assistant entities rather than configuration-entry values: a minimum duration, an error threshold, and a level preset. Their states SHALL persist across reloads and restarts independently of any configuration entry.

#### Scenario: A covered thermostat exposes three parameter entities

- **WHEN** a thermostat is covered by the plugin
- **THEN** it has one minimum-duration entity, one error-threshold entity and one level-preset entity, in addition to its enable switch and stop-mode select
- **AND** all of them attach to the thermostat's own device

#### Scenario: A parameter change takes effect without a reload

- **WHEN** a user writes a new value to a minimum-duration or error-threshold entity
- **THEN** the attached manager uses the new value from its next refresh
- **AND** no thermostat is reloaded and no configuration entry is written

#### Scenario: Parameter states survive a restart

- **WHEN** the integration restarts after a user changed a parameter entity
- **THEN** each entity restores the value the user set instead of the value seeded by the configuration entry

#### Scenario: An uncovered thermostat exposes no parameter entities

- **WHEN** neither the global nor a dedicated configuration covers a thermostat
- **THEN** no minimum-duration, error-threshold or level-preset entity is exposed for it

### Requirement: Level derived from the parameters

The level SHALL be a preset label derived from the two parameters, not a stored source of truth. It SHALL read as a named level when the pair equals that level's values, and as `personnalise` otherwise. Selecting a named level SHALL write both parameters as one coherent change.

#### Scenario: An unchanged pair reads as its named level

- **WHEN** the minimum duration and error threshold equal a named level's pair
- **THEN** the level preset reads as that named level

#### Scenario: An arbitrary pair reads as personnalise

- **WHEN** the minimum duration and error threshold do not equal any named level's pair
- **THEN** the level preset reads as `personnalise`

#### Scenario: Selecting a named level writes both parameters at once

- **WHEN** a user selects a named level
- **THEN** the minimum duration and error threshold are both set to that level's values
- **AND** the level preset reads as that level
- **AND** all five controls reflect the change together, with no intermediate state visible

#### Scenario: Writing one parameter reclassifies the level

- **WHEN** a user writes a single parameter that no longer matches the current named level
- **THEN** the level preset reads as `personnalise`
- **AND** all five controls reflect the change together, with no intermediate state visible

#### Scenario: Leaving personnalise discards the custom values

- **WHEN** the level preset reads as `personnalise` and the user selects a named level
- **THEN** the custom minimum duration and error threshold are replaced by that level's values
- **AND** the previous custom values are not retained anywhere

### Requirement: Configuration defaults initialize entities only

The global enable, stop-mode, level, minimum-duration and error-threshold values SHALL initialize the five control entities when they have no saved state. Later changes to those defaults SHALL NOT overwrite an existing entity state. Once initialized, a covered thermostat's detection parameters SHALL come from its own entities and SHALL NOT be inherited from a global or dedicated entry, which keeps a coverage role and a seed role only.

#### Scenario: New controls use current initialization defaults

- **WHEN** an eligible thermostat has no saved control states and is first covered by the global configuration
- **THEN** its switch, stop-mode select, level select and two parameter numbers start with the current initialization defaults, restricted to supported stop modes and known levels

#### Scenario: Changed defaults do not reset existing controls

- **WHEN** existing controls have saved states and the global defaults are changed
- **THEN** existing entity states are retained, including after reload and restart
- **AND** eligible thermostats added later without saved states use the new defaults

#### Scenario: Detection parameters are not inherited after initialization

- **WHEN** a global detection parameter is changed while a covered thermostat already has parameter entity states
- **THEN** the thermostat keeps its entity values
- **AND** neither its controls nor its parameter entities are reset from the entry

### Requirement: Parameter resolution from entities

The manager SHALL read the minimum duration and the error threshold from the thermostat's own entities and derive the level from that pair. The named-level table SHALL remain the single source of the pair written when a level is selected. An unknown level, or an unusable stored value, SHALL resolve to the default parameters without failing the refresh.

#### Scenario: A named level resolves to its table pair

- **WHEN** the level preset is one of the named levels
- **THEN** its minimum duration and error threshold are that level's table values
- **AND** the manager's algorithm uses exactly those values

#### Scenario: An arbitrary pair resolves to personnalise

- **WHEN** the two parameter entities hold a pair that matches no named level
- **THEN** the level preset reads `personnalise`
- **AND** the manager's algorithm uses the entity pair as-is

#### Scenario: A stale or unknown parameter does not fail the refresh

- **WHEN** a stored level or parameter value cannot be interpreted
- **THEN** the resolution step falls back to the default parameters (Slow: 30 / 10)
- **AND** the refresh cycle does not fail

### Requirement: Detection and stop request

The attached manager SHALL accumulate the deviation between the current temperature and the target over time, and SHALL request that the thermostat stop when the deviation stays beyond the configured threshold for longer than the configured minimum duration.

#### Scenario: A sustained deviation triggers a stop

- **WHEN** the deviation stays beyond the threshold for longer than the minimum duration while the thermostat is heating
- **THEN** the manager flags the stop and the thermostat applies the configured stop mode

#### Scenario: A short deviation does not trigger a stop

- **WHEN** the deviation exceeds the threshold for less than the minimum duration
- **THEN** the manager does not flag a stop and the thermostat keeps its mode

#### Scenario: The deviation returns within tolerance

- **WHEN** the deviation comes back within tolerance before the minimum duration elapses
- **THEN** the accumulated deviation is cleared and no stop is requested

#### Scenario: The stop is reversed on its own

- **WHEN** the thermostat has been stopped by the plugin and the deviation comes back within tolerance for long enough
- **THEN** the manager releases the stop and the thermostat resumes its requested mode

#### Scenario: Detection is suspended while overpowering is active

- **WHEN** the thermostat reports `is_overpowering_detected` as true (power shedding lowering the target temperature to `power_temp`)
- **THEN** `refresh_state` pauses deviation accumulation, keeps the current stop flag unchanged, and emits neither an event nor a state refresh request
- **AND** when overpowering ends, the first resumed cycle does not multiply its deviation by the elapsed shedding duration

### Requirement: Accumulated deviation stays bounded by the threshold

The accumulated deviation SHALL remain bounded to the current error threshold, in both directions. The bound SHALL be re-applied with the current threshold on every detection cycle, so lowering the threshold bounds an existing accumulation and raising it leaves the accumulation where it is. Nothing SHALL be scaled or reconstructed from the previous threshold.

#### Scenario: The accumulation never exceeds the current threshold

- **WHEN** a detection cycle runs with a given error threshold
- **THEN** the accumulated deviation is bounded to that threshold in magnitude
- **AND** it is not scaled to preserve a ratio with the previous threshold

#### Scenario: Raising the threshold does not inflate the accumulation

- **WHEN** the error threshold is raised above the current accumulated deviation
- **THEN** the accumulation keeps its current magnitude
- **AND** it is not stretched toward the new threshold

### Requirement: Parameter changes preserve the accumulated deviation

Writing a detection parameter SHALL NOT reset the accumulated deviation. The deviation measures an observed temperature gap; the parameters are reading criteria applied to it, so changing a criterion SHALL NOT discard the measurement. Only an explicit user change of the target or the preset SHALL clear the delay.

#### Scenario: A parameter write leaves the accumulation intact

- **WHEN** a user writes the minimum duration or the error threshold between two detection cycles
- **THEN** the accumulated deviation keeps the value it had before the write
- **AND** the detection decision at the next cycle uses it

#### Scenario: Tuning a threshold does not restart the observation

- **WHEN** a user adjusts a parameter several times in a row while a stop is being approached
- **THEN** each write leaves the accumulated deviation intact
- **AND** the approach is not restarted by any of them

#### Scenario: A new level applies to the existing observation

- **WHEN** a user selects a named level whose values differ from the current parameters
- **THEN** the new criteria apply to the deviation already accumulated
- **AND** the deviation is not cleared

#### Scenario: A faster level can detect a stop on the next cycle

- **WHEN** a thermostat sits at a slow level with its deviation saturated at that level's threshold, and the user selects a faster level
- **THEN** the accumulation stays saturated, because the faster level's threshold is below the current accumulation
- **AND** the faster level's minimum duration is measured against the time elapsed since the last decision, not restarted
- **AND** a stop may therefore be detected on that cycle, without waiting for a new accumulation period

#### Scenario: A slower level cannot detect a stop on the next cycle

- **WHEN** a thermostat sits at a fast level with its deviation saturated at that level's threshold, and the user selects a slower level
- **THEN** the accumulation is no longer saturated, because the slower level's threshold is above it
- **AND** no stop is detected on that cycle on account of the level change alone
- **AND** detection resumes only once the accumulation reaches the new threshold again

#### Scenario: An explicit target change still clears the delay

- **WHEN** the thermostat's target temperature or preset changes
- **THEN** the switch delay is cleared as before
- **AND** the accumulated deviation is still not reset

### Requirement: A user change keeps a decision the new target still justifies

Clearing the switch delay SHALL NOT by itself release an applied stop. On the cycle following a target or preset change, when neither verdict fires because the projection stays within the hysteresis band of the new target, the algorithm SHALL keep the previous decision when the new target still justifies it, and release it otherwise. Keeping the stop SHALL be limited to a previously stopped thermostat: a running thermostat SHALL never be stopped by the cycle following a reset.

Releasing the stop without that arbitration answers "running" whenever neither verdict fires, which the thermostat applies as a start: lowering the target of an already stopped thermostat would then restart it for the couple of cycles needed by the deviation to cross the threshold again.

#### Scenario: Lowering the target of a stopped thermostat keeps it stopped

- **WHEN** a thermostat is stopped and the user selects a lower preset or target, and the next cycle falls in the hysteresis band
- **THEN** the stop is kept
- **AND** the thermostat stays stopped until a verdict changes the decision

#### Scenario: Raising the target releases the stop at once

- **WHEN** a thermostat is stopped and the user selects a higher preset or target, and the next cycle falls in the hysteresis band
- **THEN** the stop is released immediately, because the projection is below the new target in heating mode
- **AND** the thermostat restarts without waiting for the minimum duration

#### Scenario: A running thermostat is not stopped by the arbitration

- **WHEN** a thermostat is running with a deviation saturated below the threshold and a target change makes the next cycle fall in the hysteresis band
- **THEN** the running state is kept
- **AND** no stop is decided without a verdict

#### Scenario: The arbitration is one-shot

- **WHEN** the cycle following a target or preset change has been arbitrated
- **THEN** the following cycles are decided by the normal verdicts only

### Requirement: Elapsed time from the thermostat clock

The manager SHALL measure elapsed time using the thermostat clock, so that two refreshes within the same control cycle count as simultaneous and cannot double the accumulated deviation.

#### Scenario: Two refreshes in one cycle accumulate once

- **WHEN** the manager is refreshed twice during one control cycle
- **THEN** the accumulated deviation grows as if it had been refreshed once

#### Scenario: A normal cycle accumulates normally

- **WHEN** the manager is refreshed after a full control cycle
- **THEN** the accumulated deviation grows by the elapsed time since the previous refresh

### Requirement: Immediate effect of the decision

When the manager changes its detection state, it SHALL request an immediate state refresh from the thermostat so the new effective mode is applied in the same cycle rather than at the next one.

#### Scenario: A detected stop is applied immediately

- **WHEN** the manager flags a stop during a refresh
- **THEN** it requests an immediate state refresh and the thermostat publishes the stopped mode before the cycle ends

#### Scenario: A released stop is applied immediately

- **WHEN** the manager releases a stop during a refresh
- **THEN** it requests an immediate state refresh and the thermostat republishes its requested mode before the cycle ends

#### Scenario: No change requests nothing

- **WHEN** the manager's detection state is unchanged by a refresh
- **THEN** it does not request a state refresh

### Requirement: Published attributes and off-reason

The plugin SHALL publish the same auto-start/stop attribute section as the core feature and SHALL use the same off-reason vocabulary, so existing cards and summaries keep working. The published level SHALL be the derived preset, not a separately stored value.

#### Scenario: The attribute section is present

- **WHEN** a thermostat managed by the plugin exposes its custom attributes
- **THEN** the auto-start/stop section contains the detection flag, the level, the minimum duration, the accumulated deviation, its threshold, the last switch date, the stop mode and the enable state

#### Scenario: The published level follows the parameters

- **WHEN** the two parameter entities no longer match a named level's pair
- **THEN** the published level attribute reads `personnalise`

#### Scenario: The off-reason is unchanged

- **WHEN** the thermostat is stopped by the plugin
- **THEN** its off-reason is the auto-start/stop reason already used by the core feature

### Requirement: Plugin entities

The plugin SHALL create exactly five controls for each eligible thermostat covered by a global or dedicated configuration: an enable switch, a stop-mode select, a level select and two parameter numbers, all on the thermostat's own device. A global configuration alone SHALL suffice. The stop-mode select SHALL offer off and supported fan_only/dry, never disabled or heat/cool/auto. The level select SHALL offer only the named levels and `personnalise`.

#### Scenario: Global configuration alone creates two controls per thermostat

- **WHEN** only the global configuration exists and several non-valve-regulated over_climate thermostats are present
- **THEN** every such thermostat has exactly one enable switch and one stop-mode select, plus one level select and two parameter numbers, five controls in total
- **AND** no dedicated configuration is required or automatically created

#### Scenario: Disabled initialization defaults do not suppress entities

- **WHEN** only the global configuration exists, its enable default is false and eligible thermostats have no saved states
- **THEN** every eligible thermostat has an off enable switch, a stop-mode select showing its supported initial stop mode, a level select and two parameter numbers
- **AND** their managers and attributes remain configured

#### Scenario: A dedicated instance has two controls

- **WHEN** an eligible thermostat has its own dedicated parameter instance, with or without a global instance
- **THEN** it has exactly one enable switch and one stop-mode select, never a second pair
- **AND** it has a single level select and a single pair of parameter numbers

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
- **THEN** the switch, both selects, both numbers and supported stop-mode labels use the selected language

#### Scenario: An eligible thermostat is added after the global configuration

- **WHEN** another eligible thermostat is added while the global configuration exists
- **THEN** the plugin creates its own five controls without requiring a dedicated configuration

#### Scenario: Ineligible thermostats have no controls

- **WHEN** a thermostat is not over_climate or is valve-regulated
- **THEN** the plugin creates none of the five controls for it, regardless of the global defaults

#### Scenario: No configuration means no controls

- **WHEN** neither a global configuration nor a dedicated parameter configuration covers a thermostat
- **THEN** no plugin manager or plugin control is exposed for it

### Requirement: Restart preserves the latest detection decision

The plugin SHALL restore the latest auto-start/stop decision independently of control readiness and SHALL not replace a restored stop or running state with an uninitialized answer while required runtime temperatures are unavailable.

#### Scenario: A stopped thermostat stays stopped before startup data is ready

- **WHEN** the manager restores an enabled auto-start/stop state with a previous stop decision and the control entities or runtime temperatures are not ready yet
- **THEN** the detection state remains stopped and the thermostat is not restarted by the core arbitration

#### Scenario: A running thermostat stays running when startup temperatures are missing

- **WHEN** the manager restores an enabled auto-start/stop state with a previous running decision and the target or current temperature is unavailable
- **THEN** the detection state remains running instead of forcing a different startup decision

#### Scenario: Detection resumes after startup data becomes available

- **WHEN** control entities are ready and valid target and current temperatures are available
- **THEN** the manager resumes normal accumulation and the normal stop/start verdicts determine the next decision

### Requirement: Independent activation and stop-mode controls

The switch SHALL reflect and control its thermostat's enable state without changing its saved stop mode. The select SHALL reflect and control its stop mode without changing the enable state. Valid persisted entity states SHALL take precedence over initialization defaults after reloads, restarts and parameter edits.

#### Scenario: Turning the switch off releases a stop and preserves the mode

- **WHEN** the user turns the switch off while an automatic stop is detected
- **THEN** the feature is disabled, accumulation stops and the stop request is released
- **AND** the select still displays the last configured stop mode

#### Scenario: Turning the switch on uses the saved mode

- **WHEN** the user turns the switch on
- **THEN** detection is enabled without changing the saved stop mode

#### Scenario: A mode change does not enable a disabled feature

- **WHEN** the user selects a supported stop mode while the switch is off
- **THEN** that mode is saved and the switch remains off

#### Scenario: Off is an automatic stop mode

- **WHEN** the user selects off while the switch is on
- **THEN** the feature remains enabled and subsequent automatic stops request the off HVAC mode

#### Scenario: Unsupported modes are refused

- **WHEN** a user attempts to select a mode not offered for that thermostat
- **THEN** the selection is refused explicitly and neither the enable state nor the saved stop mode changes

#### Scenario: Parameter edits and restart preserve entity states

- **WHEN** detection parameters change or the integration restarts
- **THEN** each switch and select retains its own saved state rather than being reset from configuration defaults

#### Scenario: Restoration does not briefly enable detection with the wrong mode

- **WHEN** the controls and manager are being restored or reattached
- **THEN** the saved stop mode is applied before the saved enable state becomes active
- **AND** detection does not run with an uninitialized or stale control state

### Requirement: Controls survive parameter-configuration changes

Adding or removing a dedicated parameter configuration SHALL NOT duplicate, rename or reset an existing set of controls while a global configuration still covers the thermostat. Removing global coverage SHALL retain controls for thermostats still covered by dedicated parameter entries.

#### Scenario: A dedicated parameter entry is added

- **WHEN** a globally covered thermostat already has its controls and a dedicated parameter entry is added
- **THEN** the same entities retain their IDs and saved states

#### Scenario: A dedicated parameter entry is removed

- **WHEN** a dedicated parameter entry is removed while global coverage remains
- **THEN** the same controls retain their IDs and states
- **AND** their parameter values are unchanged, since they are no longer inherited from the entry

#### Scenario: The global configuration is removed

- **WHEN** the global configuration is removed
- **THEN** thermostats with dedicated parameter entries retain their controls and saved states
- **AND** thermostats without remaining coverage expose neither plugin manager nor plugin controls

### Requirement: Historical entity-id compatibility

Historical core switch and select entity IDs SHALL be reused exactly for globally or individually covered thermostats, including custom IDs, when available. Upon core entity cleanup, every adopted historical control and every companion plugin control SHALL have a live state object in Home Assistant regardless of entity-registry listener registration order or queued removal notifications. If the covering plugin entry is unloaded before deferred post-removal control creation executes, pending creation SHALL be cancelled without creating orphan controls. Later user renames SHALL be retained. Unrelated entries SHALL NOT be overwritten, and a conflict SHALL produce an explicit error rather than a silently suffixed replacement.

#### Scenario: Existing core references remain valid

- **WHEN** a thermostat used switch.thermostat_chambre_enable_auto_start_stop and select.chambre_thermostat_chambre_auto_start_stop_stop_mode before delegation
- **THEN** its plugin controls reuse those exact entity IDs even when only the global configuration exists
- **AND** existing card settings and automation targets require no edits

#### Scenario: Global-only delegation adopts the remembered identities

- **WHEN** core delegation removes the old controls and only the global configuration exists
- **THEN** their plugin replacements reuse the identities remembered by the core migration without waiting for a dedicated entry

#### Scenario: A user renames a plugin control

- **WHEN** a migrated plugin control is renamed and the entry reloads
- **THEN** the new user-selected entity ID is retained

#### Scenario: A historical identity belongs to an unrelated entity

- **WHEN** an unrelated entity already owns the historical entity ID
- **THEN** setup reports an explicit identity conflict without modifying that entity
- **AND** it does not silently create an entity with a suffixed ID

#### Scenario: Adopted historical controls retain live state after core cleanup regardless of listener order

- **WHEN** a covered thermostat's legacy core switch and stop-mode select are removed from the entity registry during handover
- **AND** Home Assistant's internal entity-registry tracker is registered either before or after the plugin's entity-registry listener
- **THEN** all five plugin controls exist in the entity registry with historical IDs adopted for the enable switch and stop-mode select
- **AND** all five controls have live state objects in Home Assistant (none are missing from the state machine)

#### Scenario: Back-to-back or queued core removals do not strip adopted control states

- **WHEN** both legacy core entities are removed back-to-back with queued removal notifications
- **THEN** both adopted historical controls and all three companion controls remain present in both the entity registry and Home Assistant's live state machine
- **AND** no duplicate controls are created

#### Scenario: Unloading the plugin entry cancels pending post-removal control creation

- **WHEN** legacy core entity removal schedules deferred plugin control creation
- **AND** the covering plugin configuration entry is unloaded before that deferred creation executes
- **THEN** pending control creation is cancelled or skipped cleanly
- **AND** no controls or errors are produced for the unloaded entry

### Requirement: Unmodified VTherm UI Card compatibility

Compatibility SHALL be implemented in the plugin and coordinated core, without requiring changes to VTherm UI Card source or existing dashboard bindings. Read-only inspection of the card source is permitted. Existing switch/select service calls, options and attribute consumers SHALL continue to work under global-only coverage as well as dedicated parameter configurations.

#### Scenario: Existing card controls a globally covered thermostat

- **WHEN** only the global configuration exists and the unchanged production card targets the historical switch/select IDs
- **THEN** activation, deactivation and mode selection work for that thermostat with no card or dashboard edits
- **AND** individual choices survive restart without creating configuration entries

#### Scenario: Card source is consulted during development

- **WHEN** card behavior is investigated to verify compatibility
- **THEN** its source may be read but neither its code nor existing dashboard bindings are modified to make the plugin work

### Requirement: Upgrade from the combined test-version select

Upgrade SHALL preserve existing control choices, restore any missing enable switch and expose stop-mode-only selects. Prior plugin configuration-backed control choices SHALL migrate once into persistent entity state, without subsequent configuration reapplication. Global-only thermostats SHALL gain their pair without dedicated entries. Repeated setup SHALL preserve identities and avoid duplicates.

#### Scenario: A disabled entry retains its settings

- **WHEN** an existing combined-select entry has enabled=false and stop mode dry
- **THEN** upgrade creates an off enable switch and the select displays dry
- **AND** the entry retains enabled=false and stop mode dry

#### Scenario: Old configuration-backed choices are migrated only once

- **WHEN** an older plugin configuration explicitly saved disabled and dry but obsolete restored UI state disagrees
- **THEN** upgrade initializes the new persistent controls as disabled and dry
- **AND** later switch/select changes survive restart instead of being reset from those legacy fields

#### Scenario: An earlier plugin switch still exists

- **WHEN** an entry still has its switch from the earlier two-control plugin version
- **THEN** upgrade reuses it instead of deleting it or creating a duplicate

#### Scenario: Upgrade is idempotent

- **WHEN** the same global or dedicated configuration is loaded repeatedly
- **THEN** every covered eligible thermostat still has one switch and one select with stable identities

### Requirement: Migration from the core configuration

When the plugin starts covering a thermostat, the level found in the thermostat entry or in the plugin entry SHALL seed the parameter entities once, and SHALL NOT overwrite a value already restored from an entity state.

#### Scenario: The core level is adopted

- **WHEN** a thermostat entry carries a legacy auto-start/stop level and the plugin starts covering it with no restored parameter state
- **THEN** the parameter entities are seeded from that level's table values

#### Scenario: A restored entity state wins over the seed

- **WHEN** a parameter entity restores a saved state
- **THEN** the configured seed value does not overwrite it

#### Scenario: The legacy level is not reused twice

- **WHEN** the plugin already covered the thermostat and its parameter entities have states
- **THEN** a subsequent configuration does not reset them from the legacy value

### Requirement: Personnalise level parameter bounds

The minimum-duration entity SHALL accept a range of 5 to 120 minutes and the error-threshold entity a range of 1 to 50. A value outside these bounds SHALL be refused with an explicit validation error, leaving the previous value and the accumulated deviation untouched.

#### Scenario: Out-of-range values are refused or clamped

- **WHEN** a user writes a minimum duration below 5 minutes or above 120 minutes
- **THEN** the write is refused with an explicit error and the entity keeps its previous value
- **AND** the same applies to an error threshold below 1 or above 50

#### Scenario: A refused value does not disturb detection

- **WHEN** an out-of-bounds write is refused
- **THEN** the accumulated deviation and the current level are unchanged

### Requirement: Configuration section card parity

The configuration section SHALL draw its own card, because the dashboard renders
a `thermostat_config` contribution bare and, with `save_actions: "component"`,
draws neither a frame nor a footer beneath it. The card SHALL be visually
indistinguishable from a native configuration tab of `vtherm_dashboard`.

The card SHALL consist of a `ha-card` carrying the contribution title in its
`header`, wrapping the section body in a `.card-content` container.

#### Scenario: The section draws a card at parity with a native tab

- **WHEN** the configuration section of a covered thermostat is displayed in the
  thermostat configuration menu
- **THEN** it is framed by a `ha-card` whose geometry, inset and maximum width
  match a native configuration tab
- **AND** its body sits in a `.card-content` container with a `16px` horizontal
  inset and a `16px` bottom inset

#### Scenario: The title of the contribution is displayed

- **WHEN** the configuration section is displayed
- **THEN** the title declared by the contribution's `title` key is visible in the
  card header, in the language currently selected in the dashboard

### Requirement: Card geometry

The card SHALL use the geometry of the native configuration tabs: `16px` padding
around the section, a `16px` horizontal inset plus a `16px` bottom inset on the
card content, and a maximum width of `1240px`.

#### Scenario: The card matches the native geometry

- **WHEN** the card of the configuration section is measured against the card of
  a native configuration tab
- **THEN** their padding, their content inset and their maximum width are equal

### Requirement: Card fallback without ha-card

When `ha-card` is not defined, the section SHALL fall back to a plain container
that draws its own border, background and radius, and that displays the title
itself.

#### Scenario: The card falls back when ha-card is not defined

- **WHEN** the section is displayed in an environment where the `ha-card`
  element is not defined
- **THEN** the section is still framed, by a plain container that draws the
  `--card-background-color` background, a `1px solid var(--divider-color)` border
  and a `var(--ha-card-border-radius, 12px)` radius, and that displays the title
  itself

### Requirement: No proprietary color

The card SHALL introduce no color of its own: it SHALL reference Home Assistant
CSS variables only, and SHALL never supply a literal fallback value for a color.

#### Scenario: No color of its own is introduced

- **WHEN** the styles of the configuration section are inspected
- **THEN** every color is a `var(--…)` reference to a Home Assistant variable
- **AND** no color literal is used as a fallback for a variable

### Requirement: Configuration section has no action footer

Because the section writes each change immediately through `hass.callService`
and has no draft, it SHALL NOT display any save or discard action, and it SHALL
NOT delegate its actions to the dashboard. Its write errors SHALL remain reported
inline, next to the control that failed.

#### Scenario: The section displays no save or discard action

- **WHEN** the configuration section is displayed
- **THEN** it shows neither a save action nor a discard action beneath the card
- **AND** the dashboard draws none either, since the contribution declares
  `save_actions: "component"`

#### Scenario: A failed write is reported inline

- **WHEN** a change made through the section is refused by Home Assistant
- **THEN** the error is displayed inside the card, next to the control that
  produced it, and no footer action appears

### Requirement: Thermostat widget draws no frame

The thermostat widget SHALL NOT draw its own card. `vtherm_dashboard` already
wraps every `thermostat_widget` contribution in a `ha-card` that carries the
background, border and radius, so a second card inside it would show a frame
within a frame. The widget SHALL render only its internal content, and SHALL
leave the padding that its former card provided applied to its host.

#### Scenario: The widget shows a single frame

- **WHEN** the widget of a covered thermostat is displayed in the overview
- **THEN** it is framed once, by the container drawn by the dashboard
- **AND** no second border appears inside that frame

#### Scenario: The widget content keeps its layout

- **WHEN** the widget is displayed after its own card is removed
- **THEN** its header, its rows and its values keep the same spacing as before,
  the padding being applied to the widget host instead of an inner card

#### Scenario: The widget still hides itself when the thermostat is not covered

- **WHEN** the thermostat is not covered, is inactive, or its detection summary
  cannot be read
- **THEN** the widget renders nothing, and the removal of its card does not
  change that behaviour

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
