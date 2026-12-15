# Synthetic corpus

Everything in `corpus/` is invented. The company "Lumen Commerce", its services, teams, commands, dashboards and incidents do not exist, and no real data was used.

Reference date of the corpus: **2026-12-01**. A document is considered stale when its `last_reviewed` date is older than the freshness threshold chosen in E5.

## Content

| Folder | Content |
|---|---|
| `corpus/services.yaml` | Registry of 7 services and their teams |
| `corpus/runbooks/` | 6 runbooks (Markdown with front matter) |
| `corpus/postmortems/` | 6 postmortems (Markdown with front matter) |
| `corpus/alerts/alerts.yaml` | 17 alert definitions |
| `corpus/changelog/CHANGELOG.md` | Release notes, newest first |

## Properties planted on purpose

They make the evaluation (E4 and after) meaningful. They are documented here so the results can be read honestly.

1. **Confusable services.** `payments-api` and `payments-worker` share a team, vocabulary and namespace. Metadata filtering on the service must tell them apart.
2. **Exact identifiers.** Error codes (`PAY-5021`, `PWK-3110`, `AUTH-4012`...) and command names are exact terms. Keyword search should help where embeddings are weak.
3. **Outdated runbook content.**
   - `payments-api` was reviewed on 2026-10-14, before release v2.14.0 (2026-11-18) changed the pool size from 50 to 20 and removed `payctl flush-cache`.
   - `search-service` (reviewed 2025-06-18) still describes `catalog_v7` and `searchctl reindex`, both gone since v5.0.0.
   - `notification-service` (reviewed 2025-02-10) still describes the provider MailForge, replaced by PostPilot in v3.2.0.
4. **Similar incidents in different services.** PM-2026-031 (payments-api) and PM-2026-033 (orders-api) are both database pool exhaustion.
5. **Missing documentation.** `recommendation-service` has alerts but no runbook and no postmortem. Questions about it should lead to an abstention.
6. **Facts spread across documents.** Some answers need a runbook, a changelog entry and a postmortem together.

## Known limits

The corpus is cleaner and more consistent than real documentation. Scores measured on it will probably be higher than on real runbooks. This must be said in the final README.
