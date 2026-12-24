# Incident runbook: SlotWise

Use this when something is broken in production. Fix first, write up after.

## Severity levels

| Level | Meaning | First response |
|---|---|---|
| SEV1 | The product is down, or data is lost or leaked | Start now, tell the client or your users within the hour |
| SEV2 | A main flow is broken, no workaround | Same working day |
| SEV3 | A minor flow is broken, or a workaround exists | Next planned work |

## Steps

1. **Name an incident lead.** One person decides; others help.
2. **Say what you see** in the team channel: since when, who is affected, what changed recently.
3. **Stop the damage** before finding the cause: roll back the last release, switch the feature flag off, or scale up.
4. **Fix and verify** on the real flow, not only in tests.
5. **Tell the people affected** when it is fixed.
6. **Write the postmortem** within 5 working days: copy `postmortem-template.md`.

## Contacts

<!-- buildstrata:prose contacts: Who to call for each severity: incident lead, backup, client contact, hosting support. Names and channels only, no phone numbers or keys. -->
<!-- /buildstrata:prose -->
