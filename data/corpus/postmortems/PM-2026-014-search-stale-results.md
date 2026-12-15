---
title: "Postmortem PM-2026-014: stale search results after node replacement"
doc_type: postmortem
incident_id: PM-2026-014
service: search-service
severity: SEV2
incident_date: 2026-03-21
last_reviewed: 2026-03-26
---
# Postmortem PM-2026-014: stale search results after node replacement

## Summary
On 2026-03-21, new and updated products did not appear in search results for about 3 hours. The cause was a slow shard recovery after a data node of `search-es` was replaced.

## Impact
About 3 hours of stale catalog search results. Checkout was not affected. Error code `SRCH-2002` (indexing lag) was logged throughout.

## Timeline (UTC)
- 08:10: the platform team replaces a data node of `search-es`.
- 08:40: the indexing lag passes 10 minutes. No alert fires, because no alert exists on indexing lag.
- 10:55: a merchant reports missing products. The on-call engineer starts investigating.
- 11:20: the on-call engineer restarts `catalog-indexer`, but the lag remains.
- 11:50: the index is rebuilt with the job `reindex-catalog` of the `search-ops` pipeline.
- 11:58: search results are fresh again.

## Root cause
During the node replacement, shard recovery was limited to 2 concurrent recoveries. The indexer retried with a backoff that grew up to 15 minutes, so it kept falling behind while shards were relocating.

## Resolution
The index was rebuilt with the `reindex-catalog` job. After the migration to `catalog_v9` in search-service v5.0.0, the command `searchctl reindex` no longer exists.

## Action items
- Add an alert on indexing lag above 10 minutes (done: `SearchIndexingLag`).
- Cap the indexer backoff at 2 minutes (done).
- Update the search-service runbook with the new reindex procedure (open).
