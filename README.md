# Incident Response Copilot

A retrieval-augmented assistant for on-call engineers. During an incident you ask a question.
It answers only from the company's own documentation (runbooks, postmortems, alerts, changelog),
cites every statement, abstains when the evidence is weak, and warns when a runbook is older
than the changes released after it.

> **Read this first**
>
> - **A real language model is optional.** The demo and the CI use no model and no key: an
>   *extractive* writer copies the first sentence of the top sources. A model reached over an API
>   can be plugged in. It was measured on a small set only (see below).
> - **The corpus is synthetic** (an invented company, "Lumen Commerce"). It is cleaner and more
>   consistent than real documentation, so the scores below are probably higher than they would be
>   on real runbooks.
> - What is real and measured: the search, the abstention gate, the citation check, the freshness
>   warnings, the access control, the defence against poisoned documents, and the evaluation method.

## What it does

- **Search by meaning** (PostgreSQL 16 + pgvector, HNSW index, cosine similarity), with a boost for
  the chunks that contain an exact error code written in the question (`PAY-5034`).
- **Abstention.** A cross-encoder reranker scores the 20 best candidates. If the best score is
  below -1, the assistant refuses before any answer writer is called.
- **Citations.** Cited numbers must exist, and every statement of four words or more must carry
  one (titles and lines that only announce what follows are not statements). A failed check is reported (`verified: false`), the answer is not hidden.
- **Freshness warnings.** A runbook chunk is flagged when the changelog has newer entries for the
  same service. Nothing is hidden and the ranking does not change.
- **Similar incidents:** past postmortems close to a description, one result per incident.
- **Operations:** API keys with two roles, a usage report, feedback on answers, a daily purge of
  the question log, a smoke test in the CI.

## Quick start (Docker)

Requires Docker with Compose. The first build downloads about 150 MB of models (a few minutes,
longer on a slow connection). Later builds reuse them: a code change rebuilds in seconds.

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

1. **A covered question** (`payments service returns 502 errors`). The answer has one line per
   source, each with its number, and a caution line, because the payments-api runbook was last
   reviewed on 2026-10-14 and two newer changelog entries exist. Expected `text`:

   ~~~text
   - Alert PaymentsApiCardlinkLatency (SEV2) on payments-api. [1]
   - Alert PaymentsApiDbPoolSaturation (SEV2) on payments-api. [2]
   - Compare the start of the errors with the deploy time: `kubectl rollout history deployment/payments-api -n payments`. [3]
   Check the procedure before applying it: it may be out of date [3].
   ~~~

   `verified` is `true`, `model` is `extractive`. Say plainly that a real model would write a
   real answer; what is shown is the plumbing around it.

2. **A question outside the corpus** (`what is the best pasta recipe for dinner`): `abstained` is
   `true`, `reason` is `weak_evidence`, the best reranker score is about -11, and no writer was
   called.

3. **No key:** the same request without `X-API-Key` is refused with 401.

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
  gate -- yes --> writer["Answer writer on the first 5 sources"]
  writer --> check["Citation check"]
  check --> out["Answer, sources, freshness warnings"]
~~~

| Part | Choice |
|---|---|
| Embeddings | `BAAI/bge-small-en-v1.5`, local (FastEmbed) |
| Reranker | `Xenova/ms-marco-MiniLM-L-6-v2`, local, used for scores and for the abstention gate |
| Answer writer | `extractive` (copies sentences, demo default), `mock` (tests) or `openai_compatible` (real model over an API) |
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

**Search** (54 questions, 50 with an answer, k=5):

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
and the reranker alone 0.88. That set has been seen, so **"reranker by default?" is still open**:
it needs a new sealed set.

**Abstention** (reranker score gate at -1): 4 of 6 unanswerable questions are refused, 3 of 63
answerable ones are refused too (about 5%). A cosine threshold cannot do this job: the best score
of unanswerable questions (0.75) equals the median of answerable ones. A question such as "the
recommendation model was not retrained" matches an alert but has no procedure, and no score can
catch it.

**Freshness:** 5 of the 6 runbooks are flagged (I predicted 3: the changelog also had newer entries
for two more).

**Prompt injection:** the scan of retrieved passages detects 9 of 14 planted attacks and flags 0 of
the 15 corpus files (predictions: 14 of 14 right). The patterns were written knowing the attacks,
so this is not an independent test. Two more layers (isolated sources in the prompt, check of
foreign links in the output) do not depend on the scan.

**Vector index:** the HNSW search returns the same top 20 as an exact read for all 54 questions
(overlap 1.0000), measured once on the development database.

**Real language model** (`openai/gpt-oss-20b` via Groq, temperature 0, 2026-12-23 and 24).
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

**Tests:** 511 pass, 3 are skipped. The CI runs lint and tests, builds the image, and starts the
whole demo (`scripts/smoke_test.sh`): it asks two questions and checks the answers.

## Security

Only the health routes are public. API keys (`icp_...`, 43 random characters) are shown once and
stored as a SHA-256 hash; roles are `reader` and `admin`. The question log is purged after 30
days by default. Retrieved passages are treated as data: scanned, isolated in the prompt, and the
output is checked for foreign links. Full description and what is **not** protected:
[`docs/security.md`](docs/security.md).

## What is not measured

- With a real model: faithfulness to the sources, whether it obeys a poisoned passage, the new
  version on a larger set, and any other model or provider.
- In the first run, one answer gave an outdated value (50 database connections) before the current
  one (20). The prompt now asks for the most recent value first; this case was not re-measured.
- Whether a cited source really supports the sentence: only the existence of the citation is
  checked, and the four-word rule is a heuristic.
- Anything on real documentation. The corpus is small, synthetic and clean.
- The sealed question sets are used up. The development questions shaped the search, so their
  scores are optimistic.
- The index after `index --rebuild` or after the corpus grows.

## Development

~~~bash
uv sync
source .venv/bin/activate
cp .env.example .env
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
[`.env.example`](.env.example): `LLM_PROVIDER` (`mock`, `extractive` or `openai_compatible`), `EMBEDDING_PROVIDER` and
`RERANKER_PROVIDER` (`fastembed` or `fake`), `PRELOAD_MODELS`, `ENVIRONMENT` (`dev`, `test`,
`prod`).

To use a real model locally, set `LLM_PROVIDER=openai_compatible`, `LLM_MODEL` and
`LLM_API_KEY` in `.env` (never commit it). The question and the retrieved passages are then sent
to that provider. If the service fails, the API answers 502.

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
