# Spec Delta

## ADDED Requirements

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
