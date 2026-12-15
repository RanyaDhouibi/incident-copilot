---
title: "Runbook: orders-api"
doc_type: runbook
service: orders-api
owner_team: commerce
max_severity: SEV2
last_reviewed: 2026-10-27
---
# Runbook: orders-api

## Overview
orders-api creates orders and reserves inventory. It runs as 10 pods in the namespace `orders`. It uses the Postgres database `orders-db`, which accepts at most 400 connections, and publishes to the Kafka topic `orders.events` (12 partitions). Each pod uses `ORDERS_DB_POOL_MAX=30` connections. Error codes follow the format `ORD-xxxx`.

## Dashboards and logs
- Grafana dashboard: "Orders API Overview" (error rate, DB pool usage, Kafka consumer lag).
- Logs: Loki query `{app="orders-api"}`.
- On-call rotation: `commerce-primary`. Incident channel: `#inc-commerce`.

## Symptom: order creation fails with ORD-5102 (inventory lock timeout)
### Diagnosis
1. List the long-running transactions: `SELECT pid, now() - xact_start AS age, query FROM pg_stat_activity WHERE state != 'idle' ORDER BY age DESC LIMIT 10;`.
2. Check whether the nightly job `inv-sync` is running. It can hold inventory locks for up to 20 minutes.

### Mitigation
1. If `inv-sync` is running, wait for it or pause it with `jobctl pause inv-sync`.
2. Terminate other blocking sessions older than 60 seconds with `SELECT pg_terminate_backend(<pid>)`, after approval from the DBA on-call.

## Symptom: ORD-5101 database pool exhausted
### Diagnosis
1. Check the panel "DB pool usage".
2. Check the last deploy for pool configuration changes. With 10 pods and 30 connections each, orders-api uses at most 300 connections, and `orders-db` accepts 400.

### Mitigation
1. If the errors started after a deploy, roll back: `kubectl rollout undo deployment/orders-api -n orders`.
2. Do not scale out while `ORD-5101` is present.

## Symptom: consumer lag on orders.events above 10,000 (ORD-6001)
### Diagnosis
1. Check the lag per partition on the dashboard.
2. Check the number of running consumers.

### Mitigation
1. Scale the consumer group up to a maximum of 12 pods. The topic has 12 partitions, so extra consumers stay idle.
2. If only one partition lags, search the logs for a poison message.

## Escalation
- Page `commerce-secondary` if order creation success stays below 98% for 10 minutes.
- Declare SEV2 if customers cannot place orders.
