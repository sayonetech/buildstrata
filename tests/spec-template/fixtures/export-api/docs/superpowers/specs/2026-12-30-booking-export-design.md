# Booking export API: design

## Intent

Partner studios that sell our classes want our bookings in their own systems. Today we email them a spreadsheet
every Monday. This adds an API endpoint they call themselves.

## Goals

- A partner pulls the bookings for its own classes for a date range.
- The weekly spreadsheet email stops.

## Non-goals

- Partners writing bookings back.
- A web page for partners.

## Approaches

1. One `GET /partner/v1/bookings?from=&to=` endpoint with an API key per partner (chosen).
2. A nightly file drop to each partner's storage: rejected, partners asked for on-demand pulls.

## Design

- Each partner gets one API key; the key decides which classes it may see.
- The endpoint returns JSON, newest first, 100 rows a page with a `next` cursor.
- Each row has the booking id, class, start time, and the member's name and email.

## Left to the builder

- Key storage and rotation follow ADR 0012.
