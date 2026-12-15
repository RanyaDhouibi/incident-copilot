---
title: "Runbook: payments-api"
doc_type: runbook
service: payments-api
owner_team: payments
max_severity: SEV1
last_reviewed: 2026-10-14
---
# Runbook: payments-api

## Overview
payments-api is the REST API that authorizes and captures card payments. It runs as 12 pods in the Kubernetes namespace `payments`. It depends on the Postgres cluster `pay-db`, the Redis cache `pay-cache` and the external card processor Cardlink. Error codes follow the format `PAY-xxxx`.

## Dashboards and logs
- Grafana dashboard: "Payments API Overview" (panels: 5xx by version, DB pool usage, Cardlink latency, cache hit ratio).
- Logs: Loki query `{app="payments-api"}`. Filter on an error code with `|= "PAY-5021"`.
- On-call rotation: `payments-primary`. Incident channel: `#inc-payments`.

## Symptom: elevated 5xx after a deploy
### Diagnosis
1. Compare the start of the errors with the deploy time: `kubectl rollout history deployment/payments-api -n payments`.
2. On the dashboard panel "5xx by version", check whether the errors come only from the new version.
3. Search the logs for `PAY-5021` (database pool exhausted). If you see `PAY-5034` instead, use the section "Symptom: PAY-5034 Cardlink timeouts".
4. Check pool usage: the service is configured with `DB_POOL_MAX=50` connections per pod, and `pay-db` accepts at most 600 connections in total.
5. Read the changelog for the last deploy of payments-api and look for configuration changes.

### Mitigation
1. If the errors started with the deploy, roll back: `kubectl rollout undo deployment/payments-api -n payments`.
2. Wait 5 minutes and confirm that the 5xx rate is below 1%.
3. Do not scale out while `PAY-5021` is present. Each extra pod can open up to 50 connections, and `pay-db` is limited to 600.
4. If the rollback does not help, escalate (see Escalation).

## Symptom: PAY-5034 Cardlink timeouts
### Diagnosis
1. Open the Cardlink status page and the panel "Cardlink latency". A p99 above 3 seconds confirms the problem.
2. Check that the errors are limited to card authorizations. Other endpoints should be healthy.

### Mitigation
1. Enable the secondary endpoint: `featurectl set cardlink_secondary true --service payments-api`.
2. Confirm that authorization success recovers within 5 minutes.
3. If the secondary endpoint is used for more than 30 minutes, notify the finance on-call, because settlement fees differ.

## Symptom: high latency without errors
### Diagnosis
1. Check the cache hit ratio of `pay-cache`. A ratio below 80% means the pricing cache is cold or corrupted.

### Mitigation
1. Purge the pricing cache with `payctl flush-cache`.
2. Watch the hit ratio recover over 10 minutes. Do not purge more than once per hour.

## Escalation
- Page `payments-secondary` if the incident is not mitigated after 15 minutes.
- Declare SEV1 if the payment success rate stays below 95% for 5 minutes.
- For database problems, also page the DBA on-call.
