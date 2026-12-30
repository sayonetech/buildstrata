# My bookings: design

## Intent

Members of the climbing gym book classes on the web app. Today they cannot see what they have booked, so they phone
the desk to check or to cancel. This adds a "My bookings" page: a member sees their upcoming bookings and cancels one
themselves. Desk staff (admins) use the same page to look up a member's bookings when someone calls.

## Goals

- A member sees every upcoming booking in one place.
- A member cancels a booking without phoning the desk.
- Fewer calls to the desk about bookings.

## Non-goals

- Booking new classes from this page (the class calendar already does that).
- Refunds: cancelled paid classes are refunded by the existing payments job.

## Approaches

1. A list page with a cancel button on each row, and a confirm dialog (chosen: smallest change, matches the
   calendar's style).
2. A calendar view with bookings marked: rejected, members asked for a list.

## Design

- `GET /api/bookings?member=<id>` returns the member's bookings, soonest first. Admins may pass any member id.
- `POST /api/bookings/<id>/cancel` cancels one booking.
- The page lists the bookings with the class name, date and time, and a Cancel button.
- Past bookings are not shown.

## Left to the builder

- The component structure and styling, following the calendar page.
