# Design

## Context

The manager and algorithm restore state in separate phases. Control entities publish their values after manager construction, while temperature properties can also remain unavailable during startup. The existing restore path used control readiness as a proxy for saved enable state and reset the algorithm decision to running when data was missing.

See `proposal.md` for motivation and the scope of this change.

## Goals / Non-Goals

**Goals:**

- Restore an enabled stopped state without waiting for control entities.
- Restore the last algorithm decision alongside accumulated error and last switch date.
- Keep a restored decision stable while target or current temperature is unavailable.
- Clear the temporary startup safeguard once control initialization completes.

**Non-Goals:**

- Change legacy core-level migration behavior.
- Change parameter value seeding.
- Change normal stop/start verdicts once valid runtime data is available.

## Decisions

### Restore saved detection from published attributes

The manager will read saved enable state and saved stop state from the restored attribute section. Saved enable remains independent from `_controls_ready`, because control readiness indicates initialization timing rather than whether detection was enabled before restart.

### Represent startup stop protection explicitly

The manager will hold a temporary restored-stop pending flag. It is consulted before normal detection readiness and cleared after control state initialization. This prevents core arbitration from observing a false running state during startup.

### Restore the algorithm's latest decision

The algorithm restore operation will accept the latest `should_be_turned_off` decision and restore it together with accumulated error and last switch date. A missing target or current temperature will no longer set the decision to running; only an unavailable HVAC mode will reset it to running.

### Resume normal detection with complete data

Once controls are ready and valid temperature values are present, existing accumulation, reset and hysteresis logic determines the next stop/start decision normally.

## Risks / Trade-offs

- [Risk] A stale restored stop could remain active longer if Home Assistant never provides valid temperatures.
  **Mitigation:** Normal data availability and control initialization clear startup-only handling; once complete runtime data arrives, normal verdicts apply.

- [Risk] A restored running state could appear stopped due to a stale accumulated value.
  **Mitigation:** Restore both the latest explicit decision and the accumulated measurement, and preserve the explicit running decision while startup temperatures are missing.

- [Risk] Regressions in normal target or preset changes.
  **Mitigation:** Startup handling is temporary and remains separate from the existing reset-switch-delay arbitration.

## Migration Plan

No configuration migration or storage format change is required. Existing published attributes and entity restore state provide all required values.

Rollback is limited to reverting the manager and algorithm restore changes. No persistent data format migration has to be undone.
