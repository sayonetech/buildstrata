# Class calendar: design

## Intent

Members book classes from a calendar of the week's classes.

Touches: UI, API

## Requirement

requirements R2: "A member books a class from the week's calendar."

## Acceptance criteria

- AC-1: Given a class with free places, when a member presses Book, then the class is booked and one class leaves
  their pack.
- AC-2: If a class is full, then the system shall show it as full and not offer Book.

## Roles

- Member: books classes.

## States

- Empty: "No classes this week."

## Copy

- Book button: "Book"

## Compliance

Bookings are personal data (G2).
