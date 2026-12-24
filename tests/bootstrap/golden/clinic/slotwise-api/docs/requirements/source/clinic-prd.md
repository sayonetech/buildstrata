# SlotWise: appointment booking for a small clinic chain (PRD v1)

*An invented example used for tests.*

## 1. Problem
A chain of 12 small family clinics in southern India books patients by phone and a shared spreadsheet. Front desks double-book doctors, patients wait on hold, and about one visit in six is a no-show because nobody reminds the patient.

## 2. Users and roles
- Patients (about 40,000 registered in year one): find a doctor, book, reschedule, cancel, see past visits.
- Front-desk staff (about 45 people): see every doctor's day, book on behalf of walk-ins and callers, mark arrivals.
- Doctors (about 60): see their own day, block time, add a short visit note.
- Clinic admin (one per clinic): doctors' timetables, fees, holidays, monthly report.

## 3. Features
3.1 Patient web portal and a patient mobile app (iOS and Android) with the same booking features.
3.2 Staff web dashboard for front desk, doctors and admins.
3.3 Booking: pick clinic, doctor and slot; slots are held for 5 minutes while the patient confirms.
3.4 Reminders by SMS and push 24 hours and 2 hours before the visit; one-tap reschedule from the reminder.
3.5 Visit notes: the doctor adds a short note and may attach one photo or PDF (lab report) per visit.
3.6 Monthly report per clinic: bookings, no-shows, doctor utilisation.

## 4. Non-functional
4.1 Launch in India only, in English and Malayalam (both left-to-right).
4.2 Visit notes and lab reports are health data. Patient records must stay in India. DPDP Act applies; GDPR does not.
4.3 "Around 400 people use the system at the busiest hour, Monday 8 to 10 am." Traffic is otherwise steady.
4.4 Staff must be able to see and book appointments during a power or network cut at a clinic, "even if only for the day".
4.5 The system may be down for a couple of hours a month, outside clinic hours.
4.6 Patients must be able to use the portal with a screen reader.

## 5. Payments
5.1 Phase 1 takes no online payment; the fee is paid at the clinic.
5.2 A refundable booking deposit is planned for phase 2 "if no-shows stay high".

## 6. Out of scope for the MVP
Video consultations, prescriptions, insurance claims, pharmacy.

## 7. Estimate
See the estimate sheet: 1,100 hours, a team of 4.
