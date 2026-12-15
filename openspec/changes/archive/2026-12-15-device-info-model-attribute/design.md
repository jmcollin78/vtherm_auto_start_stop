# Design

## Context

`async_attach_managers()` runs after a configuration entry is created while Home
Assistant is running, and walks every live climate entity to find the Versatile
Thermostats that must receive a manager without a restart. A live entity is a
thermostat when its device info declares `model = "versatile_thermostat"`.

That declaration is read today with `device_info.get("model")`. Home Assistant
2026.12 makes `DeviceInfo` a dataclass and deprecates its mapping accessors,
which are removed in 2027.12. Three shapes can be met on that walk:

1. the core's `DeviceInfo`, an object with a `model` attribute;
2. a mapping, from a third-party integration that still builds its device info
   as a dict, or from a test double;
3. a `ChildDeviceInfo`, published for a sub device, which has no model field.

## Goals / Non-Goals

**Goals**

- Identify thermostats without any deprecated access, so the walk keeps working
  after 2027.12.
- Keep tolerating the shapes that exist today, so the plugin does not break on
  an integration that has not migrated.
- Make the deprecated access impossible to reintroduce silently.

**Non-Goals**

- No change to the eligibility rule of a thermostat, to the attachment routine
  called on it, or to any other place in the plugin.
- No dependency on the core's own helper: the core's `read_device_model()` lives
  in `versatile_thermostat`, and the plugin cannot import from it. `vtherm_api`
  exposes no equivalent, so the shape tolerance stays in the plugin.

## Decisions

### D1 — One helper, called once, instead of an inline expression

`declared_model(entity)` owns the whole shape discrimination and returns the
declared model, or `None`.

Rationale: the same read is needed by the attachment walk and by any future
place that has to recognise a thermostat. Keeping it in one function means the
deprecated shape is handled once, and the tests can target it directly. The
alternative, inlining the three branches in the loop, would spread the
compatibility logic and make the guard hard to read.

### D2 — Attribute first, mapping only as a fallback

The helper returns the attribute when the device info is not a mapping, and
`device_info["model"]`-style access only when it **is** a `Mapping`.

Rationale: a `Mapping` check is exactly the test that tells the two live shapes
apart. `DeviceInfo` is a dataclass but is not registered as a
`collections.abc.Mapping`, so it takes the attribute branch; a plain dict takes
the mapping branch and still works. Checking the attribute first and falling
back would need a `hasattr()` probe and a second read, and would make a `dict`
visit a missing-attribute path instead of its natural one.

Trade-off: a third-party device info that behaves as a mapping *and* exposes a
`model` attribute is read as a mapping. That is acceptable: the value read is
the one it publishes as its model either way.

### D3 — An absent model is `None`, not an error

A missing device info, a `ChildDeviceInfo`, and a device info whose model was
never set all yield `None`, which compares unequal to `"versatile_thermostat"`
and skips the entity.

Rationale: the walk must tolerate anything the climate platform holds, since the
plugin shares the entity list with every other climate integration. A fresh
dataclass does not even report `None` for an unset field: it reports Home
Assistant's `Undefined` sentinel. Comparing against the expected model string
covers that case without importing the sentinel, which is what keeps the test
pure.

### D4 — The regression test uses a device info whose mapping access raises

A second test double exposes only `model` and raises from `get()` and
`__getitem__()`.

Rationale: the installed Home Assistant still publishes a mapping-shaped
`DeviceInfo`, so a test that merely uses `DeviceInfo(model=...)` would pass on
both the deprecated and the fixed implementation. The raising double is the only
way to prove the attribute path is taken, and it keeps proving it after the
dataclass lands.

## Risks / Trade-offs

- **A third-party shape not covered**: an integration could publish an object
  that is neither a mapping nor exposes `model`. It is skipped like any
  non-VTherm entity, which is the correct outcome for an entity that does not
  declare the core model.
- **Duplicated helper**: the core keeps its own `read_device_model()`. The two
  cannot be shared across repositories; a future `vtherm_api` helper could
  replace this one without changing the spec.
- **Silent regression**: reintroducing `.get()` would only warn until 2027.12.
  Mitigated by the raising test double and by the requirement forbidding the
  mapping access.

## Migration Plan

None: the behaviour is unchanged on the current Home Assistant, and the fix
removes a deprecation warning. No entity, entry or attribute is renamed.
