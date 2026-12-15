---
title: "Postmortem PM-2026-033: orders-api database pool exhausted after a deploy"
doc_type: postmortem
incident_id: PM-2026-033
service: orders-api
severity: SEV2
incident_date: 2026-11-14
last_reviewed: 2026-11-18
---
# Postmortem PM-2026-033: orders-api database pool exhausted after a deploy

## Summary
On 2026-11-14, order creation failed for about 40 minutes after the deploy of orders-api v6.7.0. The release doubled the database pool size per pod, which exceeded the connection limit of `orders-db`.

## Impact
About 40 minutes of failed order creation, with a success rate around 60%. Error code `ORD-5101` (database pool exhausted) appeared in the logs.

## Timeline (UTC)
- 08:00: v6.7.0 is deployed. It sets `ORDERS_DB_POOL_MAX=60`, up from 30.
- 08:12: the alert `OrdersApiDbPoolSaturation` fires.
- 08:20: the on-call engineer finds `ORD-5101` and the pool change in the changelog.
- 08:35: the on-call engineer rolls back the deployment.
- 08:42: the success rate is back to normal.

## Root cause
With 10 pods and 60 connections each, orders-api could open 600 connections, while `orders-db` accepts at most 400. The change was reviewed as a performance improvement and nobody compared it with the database limit.

## Resolution
The deployment was rolled back. Release v6.7.1 reverted the pool size to 30.

## Action items
- Add a pre-deploy check that compares pods times pool size with the database connection limit (open).
- Document the connection limit next to the pool setting (done).
- Keep the rollback step in the runbook (done).
