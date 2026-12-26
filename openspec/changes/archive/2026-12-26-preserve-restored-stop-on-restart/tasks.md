# Tasks

## 1. Restore the latest detection decision

- [x] 1.1 Restore the saved stop state independently from control readiness and verify the manager reports the stopped state before entities finish initializing.
- [x] 1.2 Restore `_last_should_be_off` with accumulated error and last switch date and verify the algorithm keeps the restored stop or running state.

## 2. Handle unavailable startup temperatures

- [x] 2.1 Preserve the latest decision when target or current temperature is unavailable and verify stopped and running regression cases.
- [x] 2.2 Clear the temporary startup restore state after control initialization and verify normal detection resumes once valid data is available.

## 3. Regression and integration verification

- [x] 3.1 Add issue #15 manager-level and algorithm-level tests and verify the focused suite passes.
- [x] 3.2 Run the complete Python test suite and verify no existing behavior regressed.

## Workflow follow-up

- Review and sync this change into the main `auto-start-stop-plugin` specification.
- Archive the change after review.
