---
title: "Runbook: notification-service"
doc_type: runbook
service: notification-service
owner_team: engagement
max_severity: SEV3
last_reviewed: 2025-02-10
---
# Runbook: notification-service

## Overview
notification-service sends emails through the provider MailForge and text messages through the provider TextBridge. Messages are read from the queue `notify.outbound`. The service runs as 4 pods in the namespace `engagement`. Error codes follow the format `NTF-xxxx`.

## Dashboards and logs
- Grafana dashboard: "Notifications" (queue depth, delivery rate, provider errors).
- Logs: Loki query `{app="notification-service"}`.
- On-call rotation: `engagement-primary`. Incident channel: `#inc-engagement`.

## Symptom: emails delayed or not delivered (NTF-4031)
### Diagnosis
1. Search the logs for `NTF-4031` (MailForge rate limited, HTTP 429).
2. Check the MailForge quota on its dashboard. The quota is 100 emails per second.

### Mitigation
1. Reduce the send rate: `notifyctl rate set email 60`.
2. After one hour, restore the normal rate: `notifyctl rate set email 100`.
3. Contact MailForge support if the 429 responses continue.

## Symptom: text messages failing (NTF-4502 TextBridge authentication)
### Diagnosis
1. Check the expiry date of the API key stored in the secrets manager under `notify/textbridge`.

### Mitigation
1. Rotate the key in the secrets manager.
2. Restart the service: `kubectl rollout restart deployment/notification-service -n engagement`.

## Symptom: backlog in notify.outbound
### Diagnosis
1. A queue depth above 50,000 messages confirms the backlog.

### Mitigation
1. Scale the workers up to 8 pods: `kubectl scale deployment/notification-service --replicas=8 -n engagement`.

## Escalation
- Page `engagement-secondary` if the backlog grows for 30 minutes after mitigation.
- Notifications are tier 2: declare SEV3 unless password reset emails are affected.
