# Proposal

## Why

Live attachment identifies the thermostats the plugin may cover by reading the
`model` of each live climate entity's device info. It currently does so with
`device_info.get("model")`, a mapping accessor on `DeviceInfo`.

Home Assistant 2026.12 turns `DeviceInfo` into a dataclass and deprecates its
mapping accessors; they are removed in 2027.12 (tracked in
`jmcollin78/versatile_thermostat#2307` and `jmcollin78/versatile_thermostat#2308`).
Once the mapping layer is gone, `device_info.get(...)` raises `AttributeError`
and the plugin stops attaching managers to thermostats that were covered after
startup; those thermostats keep unavailable controls until the next restart.

## What Changes

- Read the declared model as an object attribute instead of a mapping key,
  through one helper that also tolerates the two other shapes an entity may
  present: a third-party integration that still publishes a plain mapping, and a
  sub device whose `ChildDeviceInfo` has no model at all.
- Keep the existing guard so an entity without device info, or with another
  model, is skipped instead of failing the whole attachment pass.
- Cover the three shapes with tests, including a device info whose mapping
  accessors raise, so the deprecated path cannot come back unnoticed.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `auto-start-stop-plugin`: the live-attachment behaviour had no requirement;
  it gains one that states how thermostats are identified among live climate
  entities, and forbids the deprecated mapping access.

## Impact

- `custom_components/vtherm_auto_start_stop/registry.py`: new `declared_model()`
  helper used by `async_attach_managers()`.
- `tests/test_registry.py`: `FakeVThermEntity` now receives a device info
  object, plus one test for the attribute path and one parametrized test for the
  skipped shapes.
- No change to `vtherm_api`, to the core, to the configuration schema, to the
  UI, or to entity identities; no migration.
- Compatibility: works on the current Home Assistant (mapping-shaped
  `DeviceInfo`), on the 2026.12 dataclass, and on third-party mapping device
  infos.
