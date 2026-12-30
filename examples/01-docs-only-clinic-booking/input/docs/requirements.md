# Clinic booking: requirements (v1)

## Goal
Patients book, move and cancel appointments at a small clinic online, without phoning the front desk.

## Functional requirements
- A patient must be able to see free slots for each doctor for the next 14 days.
- A patient must be able to book a slot with their name, phone number and reason for the visit.
- A patient can cancel or move an appointment up to 24 hours before it starts.
- The front desk must see all appointments for a day on one screen.
- The system sends a reminder text message 24 hours before each appointment.

## Constraints
- Patient data must stay in the clinic's own database; no third-party analytics.
- The booking page must work on a phone screen.
- Slots are 20 minutes long.
