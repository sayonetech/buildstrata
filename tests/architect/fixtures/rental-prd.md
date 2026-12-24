# ToolShare: equipment rental for construction firms (PRD v1)

## Problem
Mid-size construction firms rent excavators, generators and scaffolding from 30+ depots. Bookings run on phone calls and spreadsheets; double bookings cost money every week.

## Users and roles
- Depot staff (about 120 people): manage stock, check items out and in, record damage with photos.
- Customer site managers (about 3,000 accounts): browse availability, book, extend, see invoices.
- Finance (6 people): monthly invoices, deposits, damage charges.

## Features
1. Availability calendar per item and depot, with holds that expire after 30 minutes.
2. Booking, extension and early return, with deposit capture through a payment gateway.
3. Check-out / check-in with photos (up to 10 per item, kept 2 years) and a damage report.
4. Monthly invoice PDFs per customer, emailed on the 1st.
5. Staff back office: stock, pricing rules, customer accounts, refunds.
6. Customer portal (web). A mobile app is "phase 2, not now".

## Non-functional
- Launch in India; GDPR does not apply. Basic PII only (names, emails, phone numbers, GST numbers).
- "About 300 people use it at the busiest hour (Monday 8-10 am)."
- Downtime of a couple of hours outside business hours is acceptable.

## Estimate
Total 1,400 hours over 5 months, team of 4 developers.
