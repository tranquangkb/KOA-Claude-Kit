# Plan

<!-- Project layer: drafted by Claude on 2026-12-30 from kb/ (cpk_init.py start); yours to edit.
     Tasks are drafts until the approver (Sam Lee) sets status: approved in each brief. -->

## Milestones

| Milestone | Goal | Requirements | Exit criteria | Tasks |
|---|---|---|---|---|
| M1 Book a slot | A patient can see free slots and book one; the front desk sees the day. | REQ-001, REQ-002, REQ-004 | A booking made on a phone shows on the front desk day view; all gates pass. | T001, T002, T003, T004 |
| M2 Change and remind | Patients cancel or move bookings; reminders go out. | REQ-003, REQ-005 | Cancel and move respect the 24-hour rule; a reminder is queued 24 hours ahead. | later |

## Tasks drafted

| Task | Title | Owner | Milestone | Depends on |
|---|---|---|---|---|
| T001 | Slot model and free-slot API | backend-python | M1 | - |
| T002 | Booking API | backend-python | M1 | T001 |
| T003 | Booking page | frontend-react | M1 | T002 |
| T004 | Front desk day view | frontend-react | M1 | T002 |

## Requirement coverage

| Requirement | Priority | Milestone | Tasks |
|---|---|---|---|
| REQ-001 See free slots | must | M1 | T001, T003 |
| REQ-002 Book a slot | must | M1 | T002, T003 |
| REQ-003 Cancel or move | should | M2 | - |
| REQ-004 Front desk day view | must | M1 | T004 |
| REQ-005 Reminder text | should | M2 | - |
| REQ-006 Desk stays signed in | should | **none** | - |

## Risks

- The SMS provider is unknown, so reminders may slip to after M2.
- Health data rules may require an encryption review.

## Questions for the approver

- Who signs in at the front desk, one shared account or one per person? Suggested: One account per person, kept signed in for the shift.

## Corrected by the script

- task 4: backend/src/ outside what frontend-react may edit (frontend/**); the hook will block it, fix the brief before approving
