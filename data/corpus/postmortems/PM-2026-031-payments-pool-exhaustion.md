---
title: "Postmortem PM-2026-031: payments-api database pool exhausted during a flash sale"
doc_type: postmortem
incident_id: PM-2026-031
service: payments-api
severity: SEV1
incident_date: 2026-11-09
last_reviewed: 2026-11-13
---
# Postmortem PM-2026-031: payments-api database pool exhausted during a flash sale

## Summary
On 2026-11-09, during a flash sale, the autoscaler grew payments-api from 12 to 20 pods. The pods together tried to open more database connections than `pay-db` accepts, and card payments failed for 22 minutes. There was no recent deploy, so a rollback was not an option.

## Impact
The payment success rate dropped to 71% for 22 minutes. About 9,400 payment attempts failed. Error code `PAY-5021` (database pool exhausted) filled the logs.

## Timeline (UTC)
- 14:02: the flash sale starts and the autoscaler adds pods.
- 14:09: `PAY-5021` appears in the logs.
- 14:12: the alert `PaymentsApiHighErrorRate` fires and the on-call engineer is paged.
- 14:15: the on-call engineer confirms `PAY-5021`. Following the runbook, they do not scale out manually, but the autoscaler keeps adding pods.
- 14:21: the autoscaler maximum is set to 12 and the pods are restarted one by one.
- 14:31: the success rate is back above 99%.

## Root cause
Each pod was configured with `DB_POOL_MAX=50`. With 20 pods the service could open up to 1000 connections, while `pay-db` accepts at most 600. The autoscaler maximum was 30 pods, so nothing prevented this.

## Resolution
The autoscaler maximum was lowered to 12 and the pods were restarted. Connections were freed progressively as old pods were replaced.

## Action items
- Lower `DB_POOL_MAX` from 50 to 20 per pod and cap the autoscaler at 24 pods (done in payments-api v2.14.0).
- Add an alert on pool saturation above 90% (done: `PaymentsApiDbPoolSaturation`).
- Update the payments-api runbook with the new pool values and the autoscaler cap (open).
