# Proposal

## Why

Home Assistant can arbitrate a Versatile Thermostat before the plugin controls and temperature values have finished restoring. A thermostat stopped by auto-start/stop can consequently lose its restored stop decision and be restarted unnecessarily.

## What Changes

- Preserve the manager's restored stop decision while control entities are not ready.
- Restore the algorithm's previous `should_be_turned_off` decision from the published stop state.
- Keep a restored stop or running state unchanged while required runtime temperatures are unavailable.
- Resume normal detection as soon as controls and valid temperatures are available.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `auto-start-stop-plugin`: Extend restart and restoration behavior so the last detection decision survives startup gaps.

## Impact

- `custom_components/vtherm_auto_start_stop/manager.py`
- `custom_components/vtherm_auto_start_stop/algorithm.py`
- Manager and algorithm unit tests
- The `auto-start-stop-plugin` OpenSpec specification
