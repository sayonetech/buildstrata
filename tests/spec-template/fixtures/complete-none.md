# Fix the flaky deploy step

## Intent

The deploy job fails one run in ten on a timeout.

Touches: none

### Requirement

Bug fix for #45.

### Acceptance criteria

* **AC-1**: The system shall retry the health check three times before the deploy fails.

### Roles

One role.

### Compliance

None.
