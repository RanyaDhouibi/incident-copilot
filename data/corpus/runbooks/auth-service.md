---
title: "Runbook: auth-service"
doc_type: runbook
service: auth-service
owner_team: identity
max_severity: SEV1
last_reviewed: 2026-11-02
---
# Runbook: auth-service

## Overview
auth-service issues JWT access tokens (valid for 15 minutes) and refresh tokens. Signing keys are rotated every 90 days. Sessions are stored in the Redis cluster `auth-sessions`. The API gateway caches the public keys (JWKS) for 10 minutes. Error codes follow the format `AUTH-xxxx`.

## Dashboards and logs
- Grafana dashboard: "Auth Service Overview" (login success rate, 401 rate, session store health).
- Logs: Loki query `{app="auth-service"}`.
- On-call rotation: `identity-primary`. Incident channel: `#inc-identity`.

## Symptom: spike of 401 errors after a key rotation
### Diagnosis
1. Search the logs for `AUTH-4012` (unknown key id).
2. Open the JWKS endpoint `/.well-known/jwks.json` and check that it lists both the old and the new key.
3. Remember that the gateway caches the JWKS for 10 minutes, so recovery can take up to 10 minutes after a fix.

### Mitigation
1. Republish the old key: `authctl keys republish --kid <kid>`.
2. Wait 10 minutes for the gateway cache to expire.
3. Old signing keys must stay published for 48 hours after a rotation. Never delete them earlier.

## Symptom: login failures with AUTH-5003 (session store unavailable)
### Diagnosis
1. Check the health of the session store: `redisctl status auth-sessions`.
2. Check in the sentinel logs whether the primary node changed recently.

### Mitigation
1. Trigger a failover: `redisctl failover auth-sessions`.
2. Never flush the session store: flushing it logs out all users.
3. After the failover, confirm that the login success rate is above 99% within 5 minutes.

## Symptom: users locked out (AUTH-4290)
### Diagnosis
1. The lockout threshold is 5 failed attempts in 15 minutes.
2. Check whether a single IP range is responsible for many failures. This pattern suggests credential stuffing.

### Mitigation
1. For an isolated user, unlock the account with `authctl user unlock --email <email>` once support has verified the identity.
2. If many failures come from one IP range, contact the security on-call and do not unlock accounts in bulk.

## Escalation
- Page `identity-secondary` if login success stays below 95% for 10 minutes.
- Declare SEV1 if users cannot log in at all.
