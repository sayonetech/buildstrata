# Verification: My bookings

Spec: docs/superpowers/specs/2026-12-30-booking-list-design.md
Driver: Playwright CLI (phone: iPhone 13 emulation)
App: `make dev` at 2026-12-31 10:20, with the seeded test accounts

## Results

| AC | Role | Width | Result | Evidence |
|---|---|---|---|---|
| AC-1 | Member | desktop | pass | Two bookings listed, 18:00 before 19:30 |
| AC-1 | Member | phone | pass | Two bookings listed, 18:00 before 19:30 |
| AC-2 | Member | desktop | pass | Seeded started class not listed |
| AC-2 | Member | phone | pass | Seeded started class not listed |
| AC-3 | Member | desktop | pass | Cancelled Thu 18:00, pack 4 -> 5 |
| AC-3 | Member | phone | pass | Cancelled Thu 18:00, pack 4 -> 5 |
| AC-4 | Member | desktop | pass | Pressed "Cancel booking" 1 h before: "Cancelling now loses this class from your pack." shown |
| AC-4 | Member | phone | fail | Warning cut off after "loses this class" |
| AC-5 | Member | desktop | pass | Cancel on a started class refused: "This class has started." |
| AC-5 | Member | phone | pass | Cancel on a started class refused: "This class has started." |
| AC-6 | Admin | desktop | pass | desk1 sees member1's list, no Cancel buttons; member2 gets Not found |
| AC-6 | Admin | phone | pass | desk1 sees member1's list, no Cancel buttons; member2 gets Not found |
| AC-7 | Member | desktop | pass | Second cancel: "Already cancelled", pack unchanged |
| AC-7 | Member | phone | pass | Second cancel: "Already cancelled", pack unchanged |
| AC-8 | Member | desktop | n/a (not browser-checkable) | Payments job; tracer: test_late_cancel_no_refund passes |

## Failures

- AC-4 (Member, phone): the warning text is hidden behind the buttons.
