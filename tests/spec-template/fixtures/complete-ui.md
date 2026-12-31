# Booking list design

## Intent

Members see their upcoming bookings in one list and can cancel one.

## Approaches

1. A list page with a cancel button (chosen).
2. A calendar view.

Touches: UI, API

## Requirement

requirements R4: "A member sees their upcoming bookings and can cancel any that has not started."

## Roles

- Member: sees and cancels their own bookings.
- Admin: sees every booking, cancels none.

## Acceptance criteria

- AC-1: Given a member with two upcoming bookings, when they open Bookings, then they see both, soonest first.
- AC-2: The system shall hide bookings that ended more than 30 days ago.
- AC-3: If a booking has already started, then the system shall refuse to cancel it and say why.
- AC-4 (dropped: admins cancel through support): Given an admin, when they cancel a booking, then it is cancelled.

## States

- Empty: "No upcoming bookings."
- Loading: a skeleton list of three rows.
- Error: "We could not load your bookings. Try again."
- Many: 20 a page, with Next and Previous.

## Copy

- Cancel button: "Cancel booking"
- Confirm: "Cancel this booking? This cannot be undone."

## Compliance

None.
