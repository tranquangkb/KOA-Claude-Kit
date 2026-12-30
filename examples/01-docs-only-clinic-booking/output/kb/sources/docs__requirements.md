---
source: "docs/requirements.md"
source_url: ""
sha256: d4ce8339e6be81d7c29e1bf0c1581082b179289fc0e9360b4d4be51934879eb5
converted_at: 2026-12-30T09:07:40+00:00
engine: plain
---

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
