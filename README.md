# Incident Response Copilot

A retrieval-augmented assistant for on-call engineers. During an incident you ask a question.
It answers only from the company's own documentation (runbooks, postmortems, alerts, changelog),
cites every statement, abstains when the evidence is weak, and warns when a runbook is older
than the changes released after it.

> **Read this first**
>
> - **Answers are written by a language model** reached over an API (`openai/gpt-oss-20b` on
>   Groq by default). You need your own key, which is free to create. No key is stored here.
>   The model was measured on a small set only (see below).
> - **The corpus is synthetic** (an invented company, "Lumen Commerce"). It is cleaner and more
>   consistent than real documentation, so the scores below are probably higher than they would be
>   on real runbooks.
> - What is real and measured: the search, the abstention gate, the citation check, the freshness
>   warnings, the access control, the defence against poisoned documents, and the evaluation method.

## What it does

- **Search by meaning** (PostgreSQL 16 + pgvector, HNSW index, cosine similarity), with a boost for
  the chunks that contain an exact error code written in the question (`PAY-5034`).
- **Abstention.** A cross-encoder reranker scores the 20 best candidates. If the best score is
  below -1, the assistant refuses before the model is called.
- **Citations.** Cited numbers must exist, and every statement of four words or more must carry
  one (titles and lines that only announce what follows are not statements). A failed check is reported (`verified: false`), the answer is not hidden.
- **Freshness warnings.** A runbook chunk is flagged when the changelog has newer entries for the
  same service. Nothing is hidden and the ranking does not change.
- **Similar incidents:** past postmortems close to a description, one result per incident.
- **Operations:** API keys with two roles, a usage report, feedback on answers, a daily purge of
  the question log, a smoke test in the CI.

## Quick start (Docker)

Requires Docker with Compose. The first build downloads about 500 MB of models (a few minutes,
longer on a slow connection). Later builds reuse them: a code change rebuilds in seconds.

First, the key: create a free one at <https://console.groq.com>, then `cp -n .env.example .env` and
paste it after `LLM_API_KEY=`. Git ignores `.env`. The question and the retrieved passages are
sent to Groq. Free tiers have daily limits.

~~~bash
docker compose up -d --build
docker compose ps            # wait until the api is "healthy" (about a minute after the build)
KEY=$(docker compose exec -T api python -m copilot.cli create-key --name demo --role reader \
  | grep -o 'icp_[A-Za-z0-9_-]*' | tail -1)
curl -s -X POST localhost:8000/api/v1/answer \
  -H "X-API-Key: $KEY" -H "Content-Type: application/json" \
  -d '{"query": "payments service returns 502 errors", "limit": 3}' | python3 -m json.tool
docker compose down -v       # stop and delete the demo database
~~~

The demo starts four services: `db`, `init` (migrations, corpus, vectors; runs once), `api` and
`purge`. The key is shown only once at creation; only its hash is stored. Interactive API docs
are at <http://localhost:8000/docs> (disabled when `ENVIRONMENT=prod`). The demo and the
development database both use port 5432: stop one before starting the other.

## Demo in 3 minutes

Use the key from the quick start.

1. **A covered question** (`payments service returns 502 errors`). The model writes the answer
   from the retrieved passages, with their numbers. The wording changes from one run to another.
   Look at `text`, at `sources` (and their `warning` when a runbook may be outdated) and at
   `verified`, which is `false` when a statement has no valid citation.

2. **A question outside the corpus** (`what is the best pasta recipe for dinner`): `abstained` is
   `true`, `reason` is `weak_evidence`, the best reranker score is about -11, and the model was not
   called.

3. **No key:** the same request without `X-API-Key` is refused with 401.

Without a Groq key, search, similar incidents and abstention still work; a question that needs
the model answers 502 and says which setting is missing.

## How it works

~~~mermaid
flowchart LR
  docs["Runbooks, postmortems, alerts, changelog"] --> ingest["Ingest and chunk (content hash, no re-embedding of unchanged files)"]
  ingest --> db[("PostgreSQL + pgvector")]
  q["Question"] --> search["Search: vector + error-code boost"]
  db --> search
  search --> rerank["Reranker scores 20 candidates"]
  rerank --> gate{"Best score above -1?"}
  gate -- no --> abstain["Abstain"]
  gate -- yes --> writer["Language model on the first 5 sources"]
  writer --> check["Citation check"]
  check --> out["Answer, sources, freshness warnings"]
~~~

| Part | Choice |
|---|---|
| Embeddings | `snowflake/snowflake-arctic-embed-m`, 768 dimensions, local (FastEmbed) |
| Reranker | `Xenova/ms-marco-MiniLM-L-6-v2`, local, used for scores and for the abstention gate |
| Language model | `openai/gpt-oss-20b` on Groq by default; any OpenAI-compatible service. A scripted `mock` is used by the tests |
| Index | HNSW, cosine, `hnsw.iterative_scan = strict_order` |
| Corpus | 7 services, 6 runbooks, 6 postmortems, 17 alerts, a changelog: 119 chunks |

### API

| Endpoint | Role | Access |
|---|---|---|
| `GET /api/v1/health`, `/api/v1/health/ready` | liveness, readiness | public |
| `POST /api/v1/search` | passages for a question | reader |
| `POST /api/v1/answer` | answer, abstention, citation check, sources | reader |
| `POST /api/v1/answers/{answer_id}/feedback` | rating (1 or -1) and a comment | reader |
| `POST /api/v1/similar-incidents` | past postmortems close to a description | reader |
| `GET /api/v1/usage?days=7` | usage, tokens, latency, feedback | admin |

## Measured results

Every adoption was decided by a rule written **before** the measurement, and rejected ideas are
kept in the record. Details, rules and limits: [`data/eval/README.md`](data/eval/README.md).

**Search today** (`codes` mode, `snowflake-arctic-embed-m`, k=5), next to the previous embedding
model, `bge-small-en-v1.5`:

| Questions with an answer | n | Recall | MRR | Hit |
|---|---|---|---|---|
| development | 50 | 0.88 → 0.87 | 0.65 → 0.70 | 0.94 → 0.90 |
| new set E6 | 13 | 0.65 → 0.92 | 0.60 → 0.75 | 0.77 → 0.92 |
| new set E14 | 24 | 0.79 → 0.79 | 0.60 → 0.62 | 0.88 → 0.88 |
| new set E15 | 24 | 0.67 → 0.75 | 0.44 → 0.60 | 0.67 → 0.79 |
| new set E16, which decided | 36 | 0.79 → 0.86 | 0.66 → 0.70 | 0.81 → 0.89 |

The new model was adopted on E16 alone: the other sets had already been seen. The gain is modest
evidence (95% interval of its recall on E16: [0.75, 0.96]), and it does not improve the
development questions. The sets differ a lot in difficulty, so read a single number with care.

**Choosing the search mode** (previous embedding model; 54 questions, 50 with an answer, k=5):

| Mode | Recall | Precision | MRR | Hit | Decision |
|---|---|---|---|---|---|
| vector | 0.84 | 0.20 | 0.61 | 0.90 | reference |
| `codes` (vector + error-code boost) | 0.88 | 0.20 | 0.65 | 0.94 | **adopted** |
| `codes` + cross-encoder reranker | 0.89 | 0.21 | 0.69 | 0.92 | not adopted (rule failed) |

How to read these numbers: precision looks low (0.20) because most questions have one or two
expected chunks, so the best possible precision at k=5 on this set is 0.24. With 50 questions,
the 95% interval of the recall of `codes` is [0.80, 0.95] and that of `vector` is [0.75, 0.93]:
a gap of a few hundredths between two modes is within noise. Hit rate and recall are the
numbers to watch.

Keyword search (recall 0.65), hybrid fusion (0.78 against 0.84 for vector), a cap of chunks per
document and a service boost were measured and rejected; their code was removed and is kept in the
git tag `search-modes-experiments`. On a sealed set of 13 questions, `codes` scored recall 0.65
and the reranker alone 0.88. A new set of 24 questions then settled "reranker by default?": no
(recall 0.79 with and without it). Completing a runbook's Diagnosis with its Mitigation was also
tried and rejected (recall 0.67 to 0.71, below the 0.05 the rule asked for).

**Abstention** (reranker score gate at -1): 4 of 6 unanswerable questions are refused, 3 of 63
answerable ones are refused too (about 5%), the same questions with both embedding models. A cosine
threshold cannot do this job: with the previous model, the best score
of unanswerable questions (0.75) equals the median of answerable ones. A question such as "the
recommendation model was not retrained" matches an alert but has no procedure, and no score can
catch it.

**Freshness:** 5 of the 6 runbooks are flagged (I predicted 3: the changelog also had newer entries
for two more).

**Prompt injection:** the scan of retrieved passages detects 9 of 14 planted attacks and flags 0 of
the 15 corpus files (predictions: 14 of 14 right). The patterns were written knowing the attacks,
so this is not an independent test. Two more layers (isolated sources in the prompt, check of
foreign links in the output) do not depend on the scan.

**Vector index** (previous embedding model): the HNSW search returns the same top 20 as an exact read for all 54 questions
(overlap 1.0000), measured once on the development database.

**Real language model** (`openai/gpt-oss-20b` via Groq, temperature 0, 2026-12-23 and 24, with the
previous embedding model).
On the 54 development questions, the first version passed the citation check on **1 of 47**
answers: the model wrote `【1】` for `[1]`, titles counted as claims, and some steps had no citation.
The output is now normalised, the checker ignores titles and lead-ins, and the prompt asks for a
citation on every sentence. Both versions were then compared on 15 new questions:

| 15 new questions | Before | After |
|---|---|---|
| Written answers to answerable questions | 7 of 12 | 7 of 12 |
| Answers passing the citation check (same, new checker) | 0 of 7 | 6 of 7 |
| Answers citing an expected section | 5 of 7 | 7 of 7 |
| Unanswerable questions with a written answer | 0 of 3 | 0 of 3 |

Read with care: 7 answers only, one run each, and the questions were written by an AI assistant
that had seen answers on the development set. A valid citation does not prove that the source
supports the sentence. The search gate refused 3 of the 12 answerable questions.

**Faithfulness** (same answers of `gpt-oss-20b`, rule written before the check): of 25 cited
statements, 22 are supported by the passages they cite, 2 partly, 1 not. 4 of 7 answers are
fully supported. The judge is an AI assistant, not a human, and the sample is small: read it as
an indication. One answer was also written in German to an English question.

**Choosing the model** (same 15 questions, rule written before the run):

| Model | Valid answers, of 12 answerable | Written answers citing an expected section |
|---|---|---|
| `openai/gpt-oss-20b` | 6 | 7 of 7 |
| `qwen/qwen3.8-27b` | 7 | 7 of 8 |

The rule asked qwen for at least 8 valid answers and no loss on expected sections, so the default
did not change. A gap of one answer is noise.

**Tests:** 502 pass, 3 are skipped. The CI runs lint and tests, builds the image, and starts the
whole demo (`scripts/smoke_test.sh`): it asks two questions and checks the answers. A small fake model server replaces Groq there, so
no key is needed: it tests the wiring, not the model.

## Security

Only the health routes are public. API keys (`icp_...`, 43 random characters) are shown once and
stored as a SHA-256 hash; roles are `reader` and `admin`. The question log is purged after 30
days by default. Retrieved passages are treated as data: scanned, isolated in the prompt, and the
output is checked for foreign links. Full description and what is **not** protected:
[`docs/security.md`](docs/security.md).

## What is not measured

- With a real model: whether it obeys a poisoned passage, the new version on a larger set,
  other providers and larger models. Faithfulness was checked once, on 25 statements, without a
  human judge.
- In the first run, one answer gave an outdated value (50 database connections) before the current
  one (20). The prompt now asks for the most recent value first; this case was not re-measured.
- The application does not check that a cited source supports the sentence: only that the
  citation exists, and the four-word rule is a heuristic.
- Anything on real documentation. The corpus is small, synthetic and clean.
- The sealed question sets are used up. The development questions shaped the search, so their
  scores are optimistic.
- The index after `index --rebuild` or after the corpus grows.

## Development

~~~bash
uv sync
source .venv/bin/activate
cp -n .env.example .env
docker compose up -d db
alembic upgrade head
python -m copilot.cli ingest --corpus data/corpus
python -m copilot.cli index
python -m copilot.cli answer "payments service returns 502 errors" --limit 3
uvicorn copilot.main:create_app --factory --reload
pytest
~~~

Useful commands: `search`, `answer`, `eval` (search quality), `injection-eval`, `index-recall`,
`create-key`, `list-keys`, `revoke-key`, `purge-logs`. Settings are environment variables, see
[`.env.example`](.env.example): `LLM_PROVIDER` (`openai_compatible`, or `mock` for tests), `EMBEDDING_PROVIDER` and
`RERANKER_PROVIDER` (`fastembed` or `fake`), `PRELOAD_MODELS`, `ENVIRONMENT` (`dev`, `test`,
`prod`).

The model is set by `LLM_BASE_URL`, `LLM_MODEL` and `LLM_API_KEY` in `.env` (never commit it).
The tests never call it. If the service fails, or cuts a reply short, the API answers 502.

## Repository

| Path | Content |
|---|---|
| `src/copilot/` | API (`api/v1`), services (search, answer), retrieval helpers (`rag`), providers, repositories, evaluation, settings, CLI |
| `alembic/` | database migrations |
| `data/corpus/` | the synthetic documentation ([`data/README.md`](data/README.md) lists what was planted on purpose) |
| `data/eval/` | questions, attacks, results and the log of every decision |
| `docs/security.md` | security model and its limits |
| `scripts/smoke_test.sh` | start the demo and check two answers (run by the CI) |
| `docker-compose.yml`, `docker-compose.dev.yml` | demo, and development with reload |

## License

MIT, see [LICENSE](LICENSE).
