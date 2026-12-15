---
title: "Runbook: payments-worker"
doc_type: runbook
service: payments-worker
owner_team: payments
max_severity: SEV2
last_reviewed: 2026-09-30
---
# Runbook: payments-worker

## Overview
payments-worker consumes the RabbitMQ queue `payments.settle`. It settles captured payments every night and processes refunds. It runs as 6 pods in the namespace `payments`. Error codes follow the format `PWK-xxxx`. It is a different service from payments-api: the API handles customer requests, the worker handles background settlement and refunds.

## Dashboards and logs
- Grafana dashboard: "Payments Worker" (queue depth, consumer count, settlement job duration).
- Logs: Loki query `{app="payments-worker"}`.
- On-call rotation: `payments-primary`. Incident channel: `#inc-payments`.

## Symptom: queue backlog is growing
### Diagnosis
1. Check the queue depth of `payments.settle` and the number of active consumers on the dashboard.
2. Search the logs for `PWK-3110` (message handler crash). If the same message id appears repeatedly, a poison message is blocking the queue.
3. Check that all 6 pods are running: `kubectl get pods -n payments -l app=payments-worker`.

### Mitigation
1. Move the poison message to the dead-letter queue: `mqctl dlq move --queue payments.settle --count 1`.
2. Confirm that the queue depth starts to decrease within 5 minutes.
3. Never purge the queue: it contains settlement messages that cannot be recreated.
4. File a ticket for the payments team with the message id.

## Symptom: refunds stuck in PENDING
### Diagnosis
1. Search the logs for `PWK-3207` (idempotency key conflict).
2. Look up the refund in the ledger: `SELECT status FROM refunds WHERE id = '<refund_id>'`.

### Mitigation
1. If the ledger shows the refund as COMPLETED, mark the message as processed. Do not run the refund again.
2. If the ledger shows no refund, ask the finance on-call for approval before replaying it with `mqctl replay --message <id>`.

## Symptom: nightly settlement not finished by 03:00 UTC
### Diagnosis
1. Check the cron job `settle-nightly` in the namespace `payments` and the status of its last run.
2. Search the logs for `PWK-3301` (settlement batch failed).

### Mitigation
1. Resume the job with `settlectl run --resume`. The job is idempotent and continues from the last committed batch.
2. If settlement is still unfinished at 05:00 UTC, escalate to `payments-secondary` and warn the finance team.

## Escalation
- Page `payments-secondary` if the backlog keeps growing 20 minutes after mitigation.
- Declare SEV2 if refunds or settlement are delayed by more than 2 hours.
