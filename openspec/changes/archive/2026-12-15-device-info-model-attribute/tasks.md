# Tasks

## 1. Model read

- [x] 1.1 Add a `declared_model(entity)` helper in `registry.py` that returns the model declared by an entity's device info, reading it as an attribute and falling back to a mapping lookup only for a plain `Mapping`, and verify it returns `None` for a missing device info, a sub-device device info and an unset model
- [x] 1.2 Use the helper in `async_attach_managers()` and verify no `device_info.get(...)` call remains under `custom_components/vtherm_auto_start_stop/`

## 2. Tests

- [x] 2.1 Rework `FakeVThermEntity` to receive a device info object instead of a model string, add a `vtherm_device()` factory building `DeviceInfo(identifiers=..., model=...)`, and verify the four existing attachment tests still pass
- [x] 2.2 Add a test where the device info exposes only a `model` attribute and raises from `get()` and `__getitem__()`, and verify the manager is attached
- [x] 2.3 Add a parametrized test for the skipped shapes (`None`, sub-device device info, another model, plain mapping, model left unset), asserting the foreign entity is skipped while a healthy thermostat of the same pass is attached, and verify every case passes

## 3. Validation

- [x] 3.1 Run `pytest tests/` and verify the whole suite passes
- [x] 3.2 Run `black --check --line-length 88 .` and verify no file would be reformatted
- [x] 3.3 Run `openspec validate --all --strict` and record the pre-existing long-requirement warnings that are out of scope for this change

## Workflow follow-up

- Archive the change once it is merged into `main`.
