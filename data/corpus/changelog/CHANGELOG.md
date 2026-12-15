---
title: "Release changelog"
doc_type: changelog
last_reviewed: 2026-11-30
---
# Release changelog

## 2026-11-26 payments-api v2.14.1
- Fix: retries on PAY-5034 now use exponential backoff with jitter.
- Change: the request timeout to Cardlink is raised from 3 seconds to 4 seconds.

## 2026-11-25 payments-worker v1.10.0
- Change: a message is moved to the dead-letter queue after 5 failed attempts instead of being retried without limit (PWK-3110).
- Add: validation of the currency field when a settlement message is read.

## 2026-11-24 orders-api v6.8.0
- Fix: inventory reservation transactions now use `lock_timeout=5s`, which reduces ORD-5102 errors.

## 2026-11-18 payments-api v2.14.0
- Change: the default `DB_POOL_MAX` is lowered from 50 to 20 connections per pod.
- Change: the autoscaler maximum is capped at 24 pods.
- Remove: the command `payctl flush-cache` is removed. Use `payctl cache purge --scope pricing` instead.

## 2026-11-14 orders-api v6.7.1
- Fix: reverts `ORDERS_DB_POOL_MAX` to 30 connections per pod (see PM-2026-033).

## 2026-11-14 orders-api v6.7.0
- Change: `ORDERS_DB_POOL_MAX` is raised from 30 to 60 connections per pod.
- Improve: faster order search by customer id.

## 2026-10-21 auth-service v4.3.0
- Add: rate limit headers on the login endpoint.

## 2026-10-02 payments-api v2.13.2
- Fix: the Cardlink request id is now logged with every PAY-5034 error.

## 2026-09-15 recommendation-service v1.4.0
- Change: new ranking model for the home page recommendations.

## 2026-09-09 search-service v5.1.0
- Improve: synonym dictionary for the catalog search.

## 2026-08-20 auth-service v4.2.0
- Change: old signing keys now stay published for 48 hours after a rotation (see PM-2026-027).
- Add: dry-run mode for the key rotation job.

## 2026-07-02 notification-service v3.2.1
- Fix: signature check of the PostPilot delivery webhooks.

## 2026-06-04 notification-service v3.2.0
- Change: the email provider is switched from MailForge to PostPilot.
- Remove: the MailForge webhook endpoints.

## 2026-03-12 search-service v5.0.0
- Change: the catalog is migrated to the index `catalog_v9`.
- Remove: the command `searchctl reindex`. Use the job `reindex-catalog` of the `search-ops` pipeline instead.
