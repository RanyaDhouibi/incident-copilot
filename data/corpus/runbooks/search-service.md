---
title: "Runbook: search-service"
doc_type: runbook
service: search-service
owner_team: discovery
max_severity: SEV2
last_reviewed: 2025-06-18
---
# Runbook: search-service

## Overview
search-service provides catalog search. It is backed by the Elasticsearch cluster `search-es` (3 data nodes). The active index is `catalog_v7`. Error codes follow the format `SRCH-xxxx`.

## Dashboards and logs
- Grafana dashboard: "Search Overview" (query latency, indexing lag, heap usage).
- Logs: Loki query `{app="search-service"}`.
- On-call rotation: `discovery-primary`. Incident channel: `#inc-discovery`.

## Symptom: stale search results (SRCH-2002 indexing lag)
### Diagnosis
1. Check the panel "Indexing lag". A lag above 10 minutes confirms the problem.
2. Check that the consumer `catalog-indexer` is running.

### Mitigation
1. Restart the indexer: `kubectl rollout restart deployment/catalog-indexer -n search`.
2. If the lag persists, rebuild the index with `searchctl reindex --index catalog_v7 --from-alias catalog`. The rebuild takes about 40 minutes.

## Symptom: p95 latency above 800 ms
### Diagnosis
1. Check the heap usage of the `search-es` nodes. Above 85% is a problem.
2. Check the query cache hit ratio.

### Mitigation
1. Clear the query cache: `searchctl cache clear`.
2. If heap usage stays high, ask the platform team to add a data node.

## Escalation
- Page `discovery-primary` again after 30 minutes without progress.
- Search is a tier 2 service: declare SEV3 unless checkout is impacted.
