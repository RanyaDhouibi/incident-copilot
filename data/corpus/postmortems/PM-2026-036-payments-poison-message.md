---
title: "Postmortem PM-2026-036: payments-worker blocked by a poison message"
doc_type: postmortem
incident_id: PM-2026-036
service: payments-worker
severity: SEV2
incident_date: 2026-11-22
last_reviewed: 2026-11-26
---
# Postmortem PM-2026-036: payments-worker blocked by a poison message

## Summary
On 2026-11-22, a malformed settlement message crashed the handler of payments-worker again and again. The queue `payments.settle` stopped moving and the nightly settlement finished 2.5 hours late.

## Impact
The queue reached 48,000 messages. Nightly settlement was delayed by 2.5 hours and about 300 refunds stayed in PENDING until the morning. No money was lost. Error code `PWK-3110` (message handler crash) repeated in the logs.

## Timeline (UTC)
- 01:10: the poison message reaches the front of the queue and the handler crashes.
- 01:40: the alert `PaymentsWorkerQueueBacklog` fires. It only triggers after 10 minutes above 5,000 messages.
- 02:05: the on-call engineer finds the same message id in the `PWK-3110` logs.
- 02:15: the message is moved to the dead-letter queue with `mqctl dlq move`.
- 02:25: the backlog starts to decrease.
- 05:30: the queue is empty and settlement is complete.

## Root cause
The handler retried a failing message without limit and never skipped it. The upstream service produced a message with a missing currency field.

## Resolution
The poison message was moved to the dead-letter queue, then fixed and replayed with finance approval.

## Action items
- Route a message to the dead-letter queue after 5 failed attempts (done in payments-worker v1.10.0).
- Validate the currency field in the producer (done).
- Lower the backlog alert delay from 10 minutes to 5 minutes (open).
