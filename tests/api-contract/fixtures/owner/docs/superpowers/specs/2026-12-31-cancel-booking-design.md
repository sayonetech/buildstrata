# Cancel a booking: design

Requirement: R4

Touches: UI, API

## Intent

Members cancel a booking from My bookings on the web app and the mobile app, instead of
phoning the desk. Desk staff (admins) can cancel any member's booking.

## Design

A new endpoint `POST /v1/bookings/{id}/cancel`. Cancelling less than 2 hours before the class
is a late cancel: the response says so, and the class credit is not returned.

## Roles

- Member: cancels their own bookings.
- Admin: cancels any booking.

## Acceptance criteria

AC-1: WHEN a member cancels their own booking more than 2 hours before the class THE SYSTEM SHALL mark it
cancelled and return the class credit.

AC-2: WHEN a member cancels within 2 hours of the class THE SYSTEM SHALL mark it cancelled, keep the credit
and report a late cancel.

AC-3: IF a member tries to cancel someone else's booking THEN THE SYSTEM SHALL refuse with 403.

## Compliance

None.
