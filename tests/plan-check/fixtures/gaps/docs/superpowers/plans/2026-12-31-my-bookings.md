# My bookings Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Members see their upcoming bookings and can cancel one that has not started.

**Architecture:** A `GET /bookings/upcoming` endpoint and a `POST /bookings/{id}/cancel` endpoint in the API; a
My bookings page in the web app.

**Spec:** docs/superpowers/specs/2026-12-30-booking-list-design.md

---

### Task 1: List upcoming bookings

**Criteria:** AC-1, AC-2

- [ ] **Step 1: Write the failing test** `test_upcoming_lists_future_bookings_soonest_first` and
  `test_upcoming_hides_started_classes` in `api/tests/test_bookings.py`.
- [ ] **Step 2: Run it to see it fail**

Run: `pytest api/tests/test_bookings.py -k upcoming -v`
Expected: FAIL (no endpoint)

- [ ] **Step 3: Implement `GET /bookings/upcoming`** in `api/bookings/views.py`, ordered by class start.
- [ ] **Step 4: Run it to see it pass**

Run: `pytest api/tests/test_bookings.py -k upcoming -v`
Expected: PASS

### Task 2: Cancel a booking

**Criteria:** AC-3, AC-4, AC-5

- [ ] **Step 1: Implement `POST /bookings/{id}/cancel`** in `api/bookings/views.py`: on time, cancel and return the
  class to the pack; late, return a warning the page shows before the member confirms; started, refuse.
- [ ] **Step 2: Wire the Cancel button and its dialog** on the My bookings page.

### Task 3: Who may cancel, and cancelling twice

**Criteria:** AC-6, AC-7

- [ ] **Step 1: Write the failing tests** `test_other_member_cannot_cancel` and `test_cancel_twice_keeps_pack`.
- [ ] **Step 2: Refuse a cancel from anyone but the owner; leave an already cancelled booking alone.**
- [ ] **Step 3: Run the tests**

Run: `pytest api/tests/test_bookings.py -k "other_member or twice" -v`
Expected: PASS
