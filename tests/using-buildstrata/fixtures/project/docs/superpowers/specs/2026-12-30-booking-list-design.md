# My bookings: design

## Intent

Members of the climbing gym book classes on the web app. Today they cannot see what they have booked, so they phone
the desk to check or to cancel. This adds a "My bookings" page: a member sees their upcoming bookings and cancels one
themselves. Desk staff (admins) use the same page to look up a member's bookings when someone calls.

## Goals

- A member sees every upcoming booking in one place.
- A member cancels a booking without phoning the desk.

## Non-goals

- Booking new classes from this page (the class calendar already does that).
- Refunds: cancelled paid classes are refunded by the existing payments job.

## Approaches

1. A list page with a cancel button on each row, and a confirm dialog (chosen).
2. A calendar view with bookings marked: rejected, members asked for a list.

## Design

- `GET /api/bookings?member=<id>` returns the member's bookings, soonest first. Admins may pass any member id.
- `POST /api/bookings/<id>/cancel` cancels one booking.
- Past bookings are not shown.

## Left to the builder

- The component structure and styling, following the calendar page.

Touches: UI, API

## Requirement

requirements R4: "A member sees their upcoming bookings and can cancel any that has not started."

## Acceptance criteria

- AC-1: Given a member with two upcoming bookings, when they open My bookings, then they see both, soonest first.
- AC-2: The system shall not list a booking whose class has started.
- AC-3: Given a booking 2 hours or more before its class, when the member confirms Cancel, then it is cancelled and the
  class returns to their pack.
- AC-4: Given a booking less than 2 hours before its class, when the member presses Cancel, then the dialog warns that
  the class is lost from their pack.
- AC-5: If a class has started, then the system shall refuse to cancel its booking and say that it has started.
- AC-6: If anyone other than the member asks to cancel a booking, then the system shall refuse.
- AC-7: If a booking is already cancelled, then the system shall leave the pack unchanged and say it is already
  cancelled.
- AC-8: When a member confirms a late cancellation, the system shall not ask the payments job to refund it.

## Roles

- Member: sees and cancels their own upcoming bookings.
- Admin: sees any member's upcoming bookings; cannot cancel.

## States

- Empty: "No upcoming bookings."
- Loading: a spinner in place of the list.
- Error: "We could not load your bookings. Try again."
- Many: 20 a page, with Next and Previous.

## Copy

- Cancel button: "Cancel booking"
- Late warning: "Cancelling now loses this class from your pack."

## Compliance

Bookings are personal data (G2): a member sees only their own; admins see any.

## Later

- What happens to a member's upcoming bookings when they leave the gym: not in this feature.
