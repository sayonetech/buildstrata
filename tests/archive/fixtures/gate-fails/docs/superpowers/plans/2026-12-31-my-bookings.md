# My bookings Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Members see their upcoming bookings and can cancel one that has not started.

**Architecture:** A `GET /api/bookings?member=<id>` endpoint and a `POST /api/bookings/<id>/cancel` endpoint in the
API; a My bookings page in the web app. "Started" and "late" are decided by the server clock in UTC (ADR 0001).

**Spec:** docs/superpowers/specs/2026-12-30-booking-list-design.md


---

### Task 1: List upcoming bookings

**Criteria:** AC-1, AC-2

- [ ] **Step 1: Write the failing tests** `test_upcoming_lists_future_bookings_soonest_first`,
  `test_upcoming_hides_started_classes`, `test_upcoming_refuses_another_members_list`,
  `test_upcoming_admin_sees_any_member` and `test_upcoming_pages_by_20` in `api/tests/test_bookings.py`.
- [ ] **Step 2: Run them to see them fail**

Run: `pytest api/tests/test_bookings.py -k upcoming -v`
Expected: FAIL (no endpoint)

- [ ] **Step 3: Implement `GET /api/bookings?member=<id>`** in `api/bookings/views.py`: upcoming only, ordered by
  class start, 20 a page. A member may ask only for their own list; an admin may ask for any member's.
- [ ] **Step 4: Run them to see them pass**

Run: `pytest api/tests/test_bookings.py -k upcoming -v`
Expected: PASS

### Task 2: Cancel a booking

**Criteria:** AC-3, AC-4, AC-5

- [ ] **Step 1: Write the failing tests** in `api/tests/test_bookings.py`:
  `test_cancel_on_time_returns_class_to_pack` (include exactly 2 hours before), `test_cancel_late_warns_before_confirm`
  (without confirm: warning returned, booking and pack unchanged), `test_cancel_late_confirmed_loses_class` and
  `test_cancel_started_class_is_refused_and_says_started`.
- [ ] **Step 2: Run them to see them fail**

Run: `pytest api/tests/test_bookings.py -k cancel -v`
Expected: FAIL (no endpoint)

- [ ] **Step 3: Implement `POST /api/bookings/<id>/cancel`** in `api/bookings/views.py`. Without `confirm`, change
  nothing and return whether the cancel is late. With `confirm`: on time (2 hours or more), cancel and return the
  class to the pack; late, cancel and do not return it. Started: refuse and say the class has started.
- [ ] **Step 4: Run them to see them pass**

Run: `pytest api/tests/test_bookings.py -k cancel -v`
Expected: PASS (on time, late and started cases)

### Task 3: Who may cancel, and cancelling twice

**Criteria:** AC-6, AC-7, AC-8

- [ ] **Step 1: Write the failing tests** `test_other_member_cannot_cancel` (another member, and an admin),
  `test_cancel_twice_keeps_pack` (also asserts the "already cancelled" message) and `test_late_cancel_no_refund`.
- [ ] **Step 2: Refuse a cancel from anyone but the owner, admins included; leave an already cancelled booking's pack
  unchanged and say it is already cancelled; never ask payments to refund a late cancel.**
- [ ] **Step 3: Run the tests**

Run: `pytest api/tests/test_bookings.py -k "other_member or twice or refund" -v`
Expected: PASS

### Task 4: My bookings page

**Criteria:** AC-1, AC-3, AC-4, AC-5, AC-7

- [ ] **Step 1: Write the failing tests** in `web/src/pages/MyBookings.test.tsx`: both bookings shown soonest first, in
  gym local time; the late warning "Cancelling now loses this class from your pack." appears after pressing
  "Cancel booking" and before confirming; confirming sends the cancel and removes the row; the "has started" and
  "already cancelled" messages are shown; an admin viewing a member has no Cancel button; empty
  ("No upcoming bookings."), loading (spinner), error ("We could not load your bookings. Try again.") and
  Next / Previous at more than 20.
- [ ] **Step 2: Run them to see them fail**

Run: `npm --prefix web test -- MyBookings`
Expected: FAIL (no page)

- [ ] **Step 3: Build the My bookings page**, following the calendar page: the list, the "Cancel booking" button and
  confirm dialog, the states, the paging, and the admin view of a member's list (`member` id from the URL, read-only).
- [ ] **Step 4: Run them to see them pass**

Run: `npm --prefix web test -- MyBookings`
Expected: PASS (list order, late warning before confirm, messages, admin view, states and paging)
