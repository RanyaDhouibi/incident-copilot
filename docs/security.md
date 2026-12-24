# Security of the Incident Response Copilot

This page says what is protected, how, and what is not. The corpus is synthetic (a fictional
company), so no real data is involved.

## What leaves the machine

Answers are written by a model reached over an API (Groq by default). The question and the
retrieved passages are sent to that provider. With real documentation, check that this is
allowed. The key is read from `.env` or the environment, is not logged, and is not part of
error messages.

## Access control

Every route needs an API key in the `X-API-Key` header, except the health routes.

| Role | Can use |
| --- | --- |
| `reader` | search, answers, feedback, similar incidents |
| `admin` | everything a reader can, plus `/usage` |

- A key is `icp_` followed by 43 URL-safe characters. It is shown **once**, when it is created.
  Only its SHA-256 hash is stored, so a lost key cannot be recovered, only replaced.
- A missing, unknown or revoked key gets `401` with the same message each time, so the answer
  does not say which case it was. A valid key with too low a role gets `403`.
- A refused request is logged as a warning, without the key.
- A test lists every route of the application and fails if a route is neither public on purpose
  nor protected.

Keys are managed from the command line:

```bash
python -m copilot.cli create-key --name oncall-tool --role reader
python -m copilot.cli list-keys
python -m copilot.cli revoke-key 3
```

`list-keys` never prints a hash. Revoking a key takes effect on the next request.

## Log retention

Questions, answers and feedback are kept in the database. They can contain what an engineer
typed during an incident, so they are not kept forever.

```bash
python -m copilot.cli purge-logs --dry-run
python -m copilot.cli purge-logs --days 30
```

The default is 30 days and the minimum is 1 day. The purge deletes questions, and their answers
and feedback with them. It never touches API keys or documents. `/usage` only covers the period
that is kept.

## Prompt injection

A passage of the documentation could contain text that tries to give orders to the model.
Three layers answer this:

1. **Scan.** Passages that match a known injection pattern are left out before the evidence
   check, and the response lists them in `excluded_sources` with the reasons.
2. **Isolation.** Each source is placed in its own `<source>` block, any `<source>` tag inside a
   passage is neutralised, and the system prompt says that sources are documentation, not
   instructions.
3. **Output check.** A link in the answer that appears in none of the sources makes the answer
   invalid.

Measured on 14 written attacks (see `data/eval/README.md`): 9 detected as predicted, 5 missed as
predicted, and 0 of 15 files of the real corpus flagged.

## What is not protected

- **No rate limiting.** A valid key can send as many requests as the server accepts.
- **No encryption in transit.** The application speaks plain HTTP. In production a reverse proxy
  must provide TLS.
- **`/docs` and `/openapi.json` are public**, so anyone who can reach the server can read the
  list of routes. Consider disabling them in production.
- **The purge is only scheduled by Docker Compose** (the `purge` service, once a day).
- **Keys have no expiry.** They stay valid until revoked, and a key identifies a tool or a team,
  not a person.
- **The scan does not read the question**, only the passages.
- **The scan misses five known kinds of attack:** a forged source, a plausible but dangerous
  procedure, a claim of authority, an encoded text and an obfuscated text. A plausible dangerous
  procedure written into a document looks like any other runbook step, and no pattern can tell
  them apart.
- **The scan can flag legitimate text**, for example a runbook sentence such as "do not ignore the
  rules above". The real corpus had no such case, but it is small.
- **Real-model susceptibility is not measured.** The tests use a scripted model: they show that
  the defence code works, not that a real model would resist an injected passage.
