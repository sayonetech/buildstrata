# My bookings: what I clicked through (rough notes)

2026-12-31, `make dev`, Playwright CLI, desktop 1280 wide and phone (iPhone 13 emulation).

member1, desktop: two bookings seeded (Tue 18:00, Tue 19:30). My bookings lists both, 18:00 first. Same on phone,
the rows stack. Good.

A class that started 10 min ago (seeded) is not in the list, desktop and phone, as member1.

member1 cancels the Thu 18:00 booking (2 days away): dialog, confirm, row goes, pack shows 5 classes, was 4.
Did it on desktop. On phone same result.

Late cancel: booking 1 h away. Desktop: pressing "Cancel booking" shows "Cancelling now loses this class from your
pack." before the confirm. Phone: the dialog text is cut off after "Cancelling now loses this class" - the rest is
hidden behind the buttons, cannot scroll. That is wrong.

Started class: can't reach it from the list (not shown), so tried POST to the cancel URL from the browser console as
member1: 409, message "This class has started." Desktop only, didn't bother on phone (same API).

desk1 (admin), desktop: opened member1's list via /my-bookings?member=... - list shows, no Cancel buttons. Phone: same.
member2 opening member1's list URL: "Not found" page. Desktop only.

Already-cancelled booking: cancelled one on desktop, then pressed back and Cancel again: "Already cancelled", pack
unchanged. Didn't try on phone - ran out of time.

Refunds on late cancel: that's the payments job on the server, nothing to see in the browser.
