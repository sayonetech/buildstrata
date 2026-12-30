# Booking export API design

## Intent

Partners pull bookings as JSON.

Touches: API, data

## Requirement

PROJ-123: "Partners can export bookings for a date range."

## Acceptance criteria

1. AC-1: When a partner requests a date range, the system shall return the bookings in it as JSON.
2. AC-2: While the export runs, the system shall accept new bookings.
3. AC-3: If the range is longer than 31 days, then the system shall return 400 with the limit.

## Roles

One role: partner.

## Compliance

Bookings hold names and emails (G2 basic PII): partners get only their own.
