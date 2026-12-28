# 0036: The Django admin is off unless asked for

- Status: Accepted
- Date: 2026-12-28
- Issue: [#103](https://github.com/sayonetech/buildstrata/issues/103) (item 10), [#108](https://github.com/sayonetech/buildstrata/issues/108)

## Context

The Django pack turns on `django.contrib.admin` at `/admin/` in every generated backend. In the Django + Angular trial
the requirements put admin screens out of scope, yet the app shipped a login page for them. An admin route nobody uses
is more attack surface (a password form for staff accounts) and one more thing to keep patched.

## Decision

The Django pack generates no `/admin/` route by default. It adds the admin (the URL, the app in `INSTALLED_APPS`, and the
`create_dev_admin` command) only when the requirements list admin or back-office screens, or the person asks for it.
The maintainer decided this on 2026-12-28.

## Consequences

- A generated Django API has no staff login page unless the project needs one.
- The pack needs a switch for the admin, and tests for both sides of it.
- A team that wants the admin later adds it with Django's own steps; the stack conventions doc says how.
