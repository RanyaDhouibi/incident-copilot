---
title: "Postmortem PM-2026-027: login failures after a signing key rotation"
doc_type: postmortem
incident_id: PM-2026-027
service: auth-service
severity: SEV1
incident_date: 2026-08-04
last_reviewed: 2026-08-10
---
# Postmortem PM-2026-027: login failures after a signing key rotation

## Summary
On 2026-08-04, a scheduled rotation of the signing keys caused 38 minutes of failed requests. The old key was removed from the public key set (JWKS) immediately, so tokens signed with it were rejected.

## Impact
For 38 minutes, about 45% of authenticated requests returned 401 with error code `AUTH-4012` (unknown key id). Users who logged in before the rotation were logged out.

## Timeline (UTC)
- 09:00: the rotation job publishes the new key and removes the old one.
- 09:03: the 401 rate rises sharply and the alert `AuthServiceUnknownKidSpike` fires.
- 09:12: the on-call engineer finds `AUTH-4012` in the logs.
- 09:20: the old key is republished with `authctl keys republish`.
- 09:38: the gateway cache expires and the 401 rate returns to normal.

## Root cause
The rotation job removed the previous key as soon as the new key was published. Tokens signed with the previous key were still valid for up to 15 minutes. The gateway also caches the JWKS for 10 minutes, so it kept using stale data.

## Resolution
The old key was republished. Recovery took until the gateway cache expired.

## Action items
- Keep old signing keys published for 48 hours after a rotation (done in auth-service v4.2.0).
- Warn in the runbook that gateway recovery can take 10 minutes (done).
- Add a dry-run mode to the rotation job (done).
