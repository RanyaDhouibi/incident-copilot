---
title: "Postmortem PM-2026-022: delayed emails after the provider switch"
doc_type: postmortem
incident_id: PM-2026-022
service: notification-service
severity: SEV3
incident_date: 2026-06-17
last_reviewed: 2026-06-22
---
# Postmortem PM-2026-022: delayed emails after the provider switch

## Summary
On 2026-06-17, transactional emails were delayed by up to 3 hours during the evening peak. The email provider PostPilot, introduced in notification-service v3.2.0, enforces a lower rate limit than the previous provider.

## Impact
About 120,000 emails were delayed, including order confirmations. No email was lost. Password reset emails were delayed by up to 40 minutes.

## Timeline (UTC)
- 17:30: the evening peak starts and the queue `notify.outbound` grows.
- 17:45: error code `NTF-4031` (provider rate limited, HTTP 429) appears in the logs.
- 18:20: the on-call engineer sets the email rate to 60 per second, following the runbook.
- 18:50: the backlog is still growing, because the PostPilot limit is 40 emails per second.
- 19:10: the rate is set to 40 per second and the backlog starts to shrink.
- 20:30: the queue is empty.

## Root cause
The notification-service runbook still described the old provider MailForge, with a quota of 100 emails per second. The new provider PostPilot allows 40 emails per second. The default send rate was not lowered when the provider was switched.

## Resolution
The send rate was set to 40 emails per second with `notifyctl rate set email 40`.

## Action items
- Set the default email rate to 40 per second in the configuration (done).
- Add an alert on provider rate limiting `NTF-4031` (done: `NotificationEmailRateLimited`).
- Update the notification-service runbook for PostPilot (open).
