# notification-service — API Specification

Base URL `http://notification-service:8006/api/v1` · Bearer JWT · shared error envelope.

## GET /notifications?unread_only=false — any role
Customers: their own IN_APP and EMAIL notifications. ADJUSTER/ADMIN: their own plus `STAFF_ALERT`s for the
`fraud-team` recipient. Newest first. 200 `NotificationOut[]`.

## POST /notifications/{notification_id}/read — recipient
200 `NotificationOut` with `read_at` set (idempotent) · 404 `NOTIFICATION_NOT_FOUND` (also for others' notifications).

## `NotificationOut`
```json
{"id": "uuid", "recipient_id": "uuid", "channel": "IN_APP", "event_type": "claim.status_changed",
 "subject": "Claim CLM-2026-AB12CD34 is now APPROVED", "body": "…", "status": "SENT",
 "read_at": null, "created_at": "…"}
```

## Consumed events
All events in the catalogue (`docs/event-flow.md`). No events are published.
