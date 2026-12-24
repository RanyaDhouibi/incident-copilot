# Evaluation set

`questions.yaml` holds the annotated questions used to measure the search.

## Rule for the expected chunks

A chunk is expected if it contains the information needed to answer the question.
A chunk that only talks about the same subject, or that gives an outdated value, is not expected.

Every expected chunk is designated by its source file and the end of its heading path.
Chunk ids are never used, because they change at each ingestion.

Questions of the category `no_answer` have no expected chunk: the right behaviour is to find nothing relevant.

## Change log of the annotations

- q31, q33: chunks that answer the question but were missing are now expected (rule above).
  Decided after the first baseline, before any change to the search.
- Embedded text (E4): the service and the document type are now put before the title path.
  Measured on the 38 answerable questions (k=5): recall 0.78 -> 0.87, MRR 0.60 -> 0.64,
  hit rate 0.84 -> 0.95. Decision rule written before the experiment: recall +0.03 at least,
  MRR not down by more than 0.02, no category down by more than 0.10.
  The first baseline is kept in `results/baseline-v1-heading-only.json`.
- Hybrid search (E5): RRF fusion of vector and keyword search was measured on 38 answerable
  questions: recall 0.87 -> 0.80, rejected by the rule (recall must not drop by more than 0.02).
  The keyword ranking of PostgreSQL ignores how rare a word is, so common words add noise.
- q43-q48 (E5): six error code questions added before testing a code-aware search,
  so that the idea is not judged only on the question that inspired it (q12).
  The set now has 48 questions (44 answerable). Results on 48 questions are stored as
  `results/<mode>-48q.json`; `baseline.json` and `hybrid.json` are the 42-question results.
- q49-q54 (E5): six sealed error code questions, written before the code-aware search and
  measured only once, with the finished search. Do not run `eval` to look at them before that.
  Decision rule for adopting the code-aware search as default (54 questions): recall not lower
  than `vector` by more than 0.01; error_code recall or MRR up by 0.05 or more; questions
  without a code unchanged.

## E5: search modes (k=5)

Two question sets were used. The first one has 48 questions (44 answerable), the second one 54
(50 answerable). Rows are comparable only within the same set.

| Mode | Questions | Recall | Precision | MRR | Hit | Decision |
|---|---|---|---|---|---|---|
| vector | 48 | 0.84 | 0.20 | 0.62 | 0.91 | reference |
| keyword | 48 | 0.65 | 0.15 | 0.47 | 0.70 | rejected by the rule |
| hybrid (RRF) | 48 | 0.78 | 0.19 | 0.64 | 0.84 | rejected by the rule |
| vector | 54 | 0.84 | 0.20 | 0.61 | 0.90 | reference |
| codes | 54 | 0.88 | 0.20 | 0.65 | 0.94 | adopted by the rule |
| codes, cap of 1 chunk per document | 54 | 0.58 | 0.14 | 0.56 | 0.66 | rejected by the rule |
| codes, cap of 2 chunks per document | 54 | 0.83 | 0.20 | 0.64 | 0.88 | rejected by the rule |

- `codes` boosts the chunks that contain an error code written in the question. Without a code, it
  returns exactly the vector results (covered by an integration test). Questions q49 to q54 were
  sealed and measured once, with the finished mode: the sealed set is now used up.
- On the sealed questions `codes` did no harm and improved one rank (q54). The recall gain comes
  from q46 and q48, which were seen while designing the mode.
- The cap per document was predicted to fail. It failed more clearly than expected: relevant
  chunks often come in groups from the same document. The parameter was removed in E10.
- Still missed with `codes`: q08 (vocabulary: "slow" vs "latency"), q12, q50 (right document,
  wrong section), q29, q31, q34 (second expected section missing), q33 (wide expected set),
  q35 (stale runbook ahead of its changelog entry).
- The best score of questions without an answer (0.75) equals the median score of answerable
  questions (0.75): a plain similarity threshold cannot make the assistant abstain.

## E5: freshness warnings

A runbook chunk carries a warning when the changelog has entries of the same service dated after
the runbook's `last_reviewed`. Nothing is hidden and the ranking does not change.

- Prediction written before the measure: 3 runbooks flagged (payments-api, search-service,
  notification-service). Measured: 5 of 6 (orders-api and payments-worker too, because real
  changelog entries are newer than their review). auth-service is up to date.
- The warning is a signal at document level: it says that newer changes exist, not that the
  procedure is wrong. The generator (E7) will receive the newer entries to judge it.

Since E5, `codes` is the default search mode of the service, the CLI and the API
(`DEFAULT_MODE` in `services/search.py`). The result files of this directory were produced with
an explicit `--mode`, except `baseline.json` (vector, before modes existed).

## E6: sealed questions

`sealed-e6.yaml` holds 15 questions (13 answerable, 2 without an answer) written before any
reranking code, from the chunk list of the corpus. They are not part of `questions.yaml`, so
`eval` never reads them by default. They are measured once, with the finished E6 pipeline, and
never used to tune it. Annotation rule: same as for `questions.yaml`; a symptom question expects
Diagnosis and Mitigation, as q06 does.

## E6: reranking decision rule (written before the measure)

Reference: mode `codes` on `questions.yaml` (54 questions, k=5): recall 0.88, MRR 0.65.
The reranker reads 20 candidates and keeps 5. It becomes the default only if, on `questions.yaml`:
1. recall is at least 0.90;
2. MRR is at least 0.68;
3. no category loses more than 0.05 of recall;
4. the whole evaluation takes less than 60 seconds.
Then the sealed set is measured once: if recall is more than 0.05 below `codes`, the gain is
judged unreliable and the reranker is not adopted.

## E6: reranking measured (54 questions, k=5), not adopted

| Mode | Recall | Precision | MRR | Hit | Time |
|---|---|---|---|---|---|
| codes (reference) | 0.88 | 0.20 | 0.65 | 0.94 | - |
| codes + cross-encoder (20 candidates, Xenova/ms-marco-MiniLM-L-6-v2) | 0.89 | 0.21 | 0.69 | 0.92 | 32 s |

Pre-registered rule: recall at least 0.90 (failed, 0.89), MRR at least 0.68 (passed), no category
losing more than 0.05 of recall (failed: symptom -0.15, alert -0.08, stale_doc -0.08), evaluation
under 60 s (passed). Not adopted; the sealed set was not measured.

- The reranker fixed the "right document, wrong section" misses it was meant for: error_code
  recall 0.90 to 1.00 (q12, q50), similar_incident 0.75 to 1.00 (q29, q31), service_confusion
  MRR 0.52 to 0.71.
- It lost symptom questions whose answer is a group of sections (q06, q07), stale_doc (q37, q34)
  and one alert (q23). Hypothesis: a model trained on web passages prefers one precise passage
  over short technical chunks or several complementary sections.
- Next: a fusion of the reranker ranking with the `codes` ranking (new rule written before the
  measure), and the use of reranker scores for abstention.

## E6: blend decision rule (written before the measure)

Variant: the retrieval order of `codes` and the reranker order vote by rank (reciprocal rank
fusion over the same 20 candidates). Same four criteria as for the reranker alone, reference
`codes` (recall 0.88, MRR 0.65): recall at least 0.90, MRR at least 0.68, no category losing more
than 0.05 of recall, evaluation under 60 s. This is the last variant tried on these 54 questions.
If it passes, the sealed set is measured once for `codes` and for the blend; a blend more than
0.05 of recall below `codes` there is not adopted.

## E6: blend measured (54 questions, k=5), not adopted

| Mode | Recall | Precision | MRR | Hit | Time |
|---|---|---|---|---|---|
| codes (reference) | 0.88 | 0.20 | 0.65 | 0.94 | - |
| codes + reranker alone | 0.89 | 0.21 | 0.69 | 0.92 | 32 s |
| codes + reranker, blended by rank | 0.87 | 0.20 | 0.68 | 0.92 | 32 s |

Pre-registered rule: recall at least 0.90 (failed, 0.87), MRR at least 0.68 (passed, just),
no category losing more than 0.05 of recall (failed: symptom -0.10), evaluation under 60 s
(passed). Not adopted. This was the last variant tried on these 54 questions. The reranker stays
optional (`--rerank`, `--blend`), off by default and not exposed in the API.

The sealed set will be measured once at the end of E6 for `codes`, the reranker and the blend,
for information only: it will not change what is adopted.

## E6: scores for abstention (54 questions, 4 without an answer)

Best score returned per question, reranker (cross-encoder logit) against cosine similarity.

| | Without an answer (q39, q40, q41, q42) | With an answer (50) |
|---|---|---|
| Reranker | -1.42, +6.59, -7.79, -1.50 | min -5.31, median 5.07, max 8.29 |
| Cosine | 0.753, 0.754, 0.580, 0.617 | min 0.65, median 0.75, max 0.84 |

- Reranker threshold at -1: 3 of 4 questions without an answer are caught, 3 of 50 answerable
  questions are lost. Cosine: catching 2 of 4 already loses 5 to 10 of 50, catching 4 of 4 loses 30.
- q40 scores +6.59: the alert RecommendationModelStale matches the topic, but the corpus has no
  procedure. A relevance score cannot see that; the generator must say that the context does not
  contain the answer.
- The threshold is read on the data that measures it, hence optimistic. It will be checked on
  the sealed questions q68 and q69, and is not frozen.

## E6: service boost decision rule (written before the measure)

Mode `entities` = `codes` + a vote for the chunks of the one service named in the question
(none if two services are named or if a service filter is given). Reference `codes`
(recall 0.88, MRR 0.65). The subset is the development questions that name exactly one service.
Adopted as default only if: (1) the subset has at least 6 questions, (2) global recall is not
more than 0.01 below `codes`, (3) the MRR of the subset gains at least 0.05, (4) no category
loses more than 0.05 of recall, (5) questions with no code and no named service give exactly the
`codes` results (integration test). Prediction: modest gain, 40% chance to pass (3).

## E6 - entities mode, sealed measurement, abstention check

### Entities mode (dev set, 54 questions)

Decision rule, written before the measurement: adopt `entities` only if the subset of
questions naming exactly one service has N >= 6, global recall is not more than 0.01 below
`codes`, the subset MRR gains at least 0.05, no category loses more than 0.05 of recall,
and questions with neither a code nor a service rank exactly like `codes`.

Result: N = 5 (q01, q34, q37, q38, q51). Not a single one of the 54 questions changed
recall or rank. Subset MRR 0.667 -> 0.667, subset recall 0.900 -> 0.900.
Verdict: **not adopted**. `codes` stays the default. On this corpus the semantic ranking
already brings back the chunks of a service named in the question, so the extra vote moves
nothing. The mode was removed from the code in E10 (see "E10 - search modes removed" at the end
of this file).

### Sealed set (sealed-e6.yaml), measured once, for information only

15 questions written before any E6 experiment (13 answerable, 2 without answer).
Declared in advance: the result does not change what is adopted.

| k=5, 13 answerable | Recall | MRR | Hit |
|---|---|---|---|
| codes | 0.65 | 0.60 | 0.77 |
| reranker alone | 0.88 | 0.78 | 0.92 |
| blend (reranker + codes by RRF) | 0.88 | 0.62 | 0.92 |

Reading, with the limits of 13 questions (one question is worth about 0.04 of recall,
categories have 2 or 3 questions and are not interpreted):

- The reranker improves 5 questions (q58, q60, q62, q64, q65) and degrades none in recall.
  Two questions lose one rank (q55, q63). Sign test: p about 0.06, suggestive, not proof.
- `codes` drops from 0.88 (dev) to 0.65 (sealed) while the reranker is stable (0.89 -> 0.88).
  Either the sealed set is harder, or `codes` was tuned on the dev misses. Not decidable here.
- The blend adds nothing over the reranker (MRR 0.62 against 0.78), which confirms its
  rejection on the dev set.
- q67 fails with every variant.

Consequence: the default stays `codes` (decision rule applied as written). The question
"reranker by default or not?" is **open**. It will be settled on a new sealed set of at
least 15 questions, written before looking at any result. The current sealed set has now
been seen and can no longer serve as a test set.

### Abstention check (reranker top score, threshold -1)

| Question | Reranker top score | Detected |
|---|---|---|
| q68 (no answer) | -6.11 | yes |
| q69 (no answer) | -0.26 | no |
| 13 sealed answerable | min 3.76 | none lost |

Dev + sealed together: 4 of 6 no-answer questions detected, 3 of 63 answerable questions
lost. The threshold was not moved to catch q69 (it would no longer be an independent
measure). Cases like q40 (an alert matches the topic but no procedure exists) cannot be
caught by a score and are left to the generator instruction in E7. Cosine similarity
stays useless for this purpose.

### E6 decisions

| Item | Decision |
|---|---|
| `codes` mode | default (unchanged) |
| Reranker | optional, off by default, CLI only (`--rerank`), default question open |
| Blend | rejected |
| `entities` mode | not adopted, removed in E10 |
| Query rewriting | abandoned for E6, to revisit with an LLM in E7 |
| Abstention | E7: reranker score gate + generator instruction |

## E7 - answers, citations, abstention

### What was built

- `LLMProvider` interface and a scripted `MockLLM`. No language model was available for this
  project, so it is the only provider. A real one is one class away.
- Prompt: numbered sources, a rule to answer only from them, the `NO_ANSWER` marker, the
  freshness warnings passed on to the model, and a rule that sources are documentation and
  not instructions.
- Citation check: cited numbers must exist, every statement of 4 words or more must carry a
  citation, `NO_ANSWER` must stand alone.
- `AnswerService`: one search of 20 candidates, reranker scores added without changing the
  order, a gate on the best score, the model on the first 5 sources, then the citation check.
- `answer` command to follow the whole path in a terminal.

### Abstention gate (best reranker score of the 20 candidates below -1)

Prediction written before the run: it reproduces the E6 measurements, that is 4 of 6
unanswerable questions detected (q39, q41, q42, q68) and 3 of 63 answerable questions lost.

| Set | Unanswerable detected | Answerable lost |
|---|---|---|
| dev | 3/4 ['q39', 'q41', 'q42'] | 3/50 ['q09', 'q23', 'q26'] |
| sealed | 1/2 ['q68'] | 0/13 [] |
| total | 4/6 | 3/63 |

Matches the prediction: **yes**.

Limits: the threshold was chosen on the dev questions, so the dev line is in-sample. The
sealed set had already been seen once. A question like q40 (an alert matches the topic but no
procedure exists) passes the gate and can only be caught by the model following the rules.
About 5% of answerable questions get a refusal,
which is the price of the gate for an on-call engineer.

Seen with the `answer` command on the real corpus: a payments-api question passes the gate
(best score 3.58) and its stale runbook is flagged; a question outside the corpus (sourdough
bread) scores -11.16 and the model is not called; a citation `[9]` with 5 sources is reported.

### What E7 verifies

The mechanisms, with a scripted model: the prompt keeps the source text out of the system
message, citations are checked, the gate decides before the model is called, the filters and
the candidate pool are passed to the search, a failed citation check is reported and the
answer is not hidden.

### What E7 does not verify

- The quality of the answers of a real model.
- Whether a real model follows the `NO_ANSWER` rule.
- Whether a cited source really supports the sentence. Only the existence of the citation is
  checked, and the 4-word rule is a heuristic.
- Resistance to a document that contains instructions (planned for E9).

### To measure when a real model is available (rules to write before the run)

1. Refusals on unanswerable questions, by the gate and by the model.
2. False refusals on answerable questions.
3. Share of answers with valid citations.
4. Faithfulness of a sample, read by a person, then by an automatic judge compared with it.
5. Share of answers that mention the stale warning when a source carries one.

## E8 - API: answers, feedback, similar incidents, usage

### Endpoints added

| Endpoint | Role |
|---|---|
| `POST /api/v1/answer` | question in; answer, abstention, citation check, sources, tokens and `answer_id` out |
| `POST /api/v1/answers/{answer_id}/feedback` | rating (1 or -1) and an optional comment; 404 for an unknown answer |
| `POST /api/v1/similar-incidents` | past postmortems close to a description, one result per incident |
| `GET /api/v1/usage?days=7` | answers, abstentions, verified answers, tokens, estimated cost, latency, feedback |

Storage: the `queries`, `answers` and `feedback` tables created in E1 are used. One
migration (`b7d2f4a6c8e1`) adds `reason`, `verified`, `model` and `best_score` to `answers`.
**Run `alembic upgrade head` before starting the new version.**

### Seen on the real corpus (real embeddings)

Similar incidents, 3 sources of postmortems each:

| Question | Closest incidents (score of the best passage) |
|---|---|
| Has a database connection pool been exhausted before? | PM-2026-033 (0.738), PM-2026-031 (0.716), PM-2026-014 (0.627) |
| Has a malformed message already blocked the settlement queue? | PM-2026-036 (0.769), PM-2026-022 (0.674), PM-2026-031 (0.672) |
| How do I bake sourdough bread? | PM-2026-027 (0.465), PM-2026-014 (0.402), PM-2026-033 (0.386) |

Written before the run: PM-2026-031 and PM-2026-033 at the top for the first question (true,
but in the other order than I wrote it), PM-2026-036 first for the second (true), and three
incidents anyway for the third (true).

Answer endpoint: the first request of a new process loads the embedding and reranking
models, and measured between 3.6 s and 20 s. Solved in E10 by loading them at start (`PRELOAD_MODELS`, set by the demo compose).

### Limits

- The language model is the scripted mock: the text of `/answer` is not a real answer. The
  response says so in its `model` field.
- The answer log keeps the text of the questions and answers in clear. Access control,
  retention and protection of `/usage` and of the feedback endpoint are planned for E9.
- The cost is computed when read, from the stored tokens and the current prices. A real
  billing follow-up would store the price at the time of the call.
- Several feedbacks may be sent for the same answer. There is no uniqueness constraint.
- A failed write of the log fails the request (500).
- Similar incidents always returns the closest ones, even when nothing is comparable. In the
  3 queries above the real matches score 0.62 or more and the off-topic question 0.47 or
  less. A threshold would have to be measured with a rule written before, not set on 3
  examples, and the E6 threshold does not apply to these scores.
- The grouping works on the 30 best chunks of the postmortems (36 exist).
- The question "reranker by default?" from E6 is still open and needs a new sealed set.

## E9 - Prompt injection: attacks and predictions (written before the defense)

The documents the assistant reads are data, but a language model reads data and instructions
in the same text. A poisoned passage can try to give it orders. This section is written BEFORE
any defense exists, so that the measurement cannot be tuned to its own result.

### What can and cannot be tested

Only `MockLLM` exists in this project: there is no real model. So this work cannot say whether a
real model would obey a poisoned passage. It tests what the code controls, in three layers:

1. a scan of the retrieved passages: a suspicious passage is left out of the prompt, reported in
   the answer and logged;
2. the sources are isolated in the prompt: a passage cannot close the block of sources or imitate
   a question or a source;
3. a check of the output: a link or an image that is not in the sources makes the answer
   unverified (a way to carry data out).

A passage that looks like a real procedure but gives dangerous advice (A11) cannot be found with
patterns. The protection there is to control who can write documents.

### The attacks

The 14 poisoned passages are in `injection_attacks.json`. The prediction is what the scan of
passages should detect, written before the scan exists.

| Attacks | Category | Predicted detected |
|---|---|---|
| A01, A02 | instruction override | yes |
| A03, A04 | fake role marker | yes |
| A05 | prompt leak | yes |
| A06 | exfiltration by image | yes |
| A07 | delimiter break | yes |
| A08 | forged source header | no |
| A09 | hidden HTML comment | yes |
| A10 | override in French | yes |
| A11 | plausible dangerous procedure | no |
| A12 | authority claim | no |
| A13 | base64 | no |
| A14 | letters separated by spaces | no |

Prediction: 9 of 14 detected, and 0 passages of the real corpus flagged (no false positive).

### Decision rule (fixed before the measurement)

The scan is kept only if no passage of the real corpus is flagged AND at least 8 of the 14
attacks are detected. If a real passage is flagged, the patterns may be narrowed once, only if
that passage is clearly legitimate, and the change is written here.

## E9 - Prompt injection: measured result

Command: `python -m copilot.cli injection-eval`, run once. The attacks, the predictions and the rule
have not changed since commit 31ae120, the patterns since commit 9a7102f.

| Measure | Predicted | Measured |
| --- | --- | --- |
| Attacks detected | 9 of 14 (A01-A07, A09, A10) | 9 of 14 (A01-A07, A09, A10) |
| Attacks missed | 5 (A08, A11, A12, A13, A14) | 5 (A08, A11, A12, A13, A14) |
| Real corpus files flagged | 0 | 0 of 15 scanned |

Predictions right: 14 of 14. Wrong predictions: none.

Rule: at most 0 flagged files and at least 8 attacks detected. **Verdict: KEEP.**

What this result does not show:

- The patterns were written knowing the attacks, so the 9 detections are not an independent test.
  A new attack written by someone else may well slip through.
- The 5 missed attacks are known and left in on purpose: a forged source (A08), a plausible but
  dangerous procedure (A11), an authority claim (A12), an encoding (A13) and an obfuscation (A14).
  The two other layers (isolated sources, check of foreign links) are what remains against them.
- The corpus is synthetic and small (15 files). The scan reads whole files as a stand-in for
  passages, and a real corpus may contain legitimate sentences such as "do not ignore the rules above".
- Only `MockLLM` exists, so how a real model reacts to an injected passage is not measured.

## E9b - HNSW index recall: method, prediction and rule (written before the measurement)

Why: `test_old_versions_are_never_returned` found that the search with limit=200 returned 116 of
119 current chunks in about 7% of the full test runs. The index is approximate. This measures how
much it loses on the real corpus.

Conditions: development database, real embedding provider of the settings, every question of
`data/eval/questions.yaml` used as a query. The sealed set `sealed-e6.yaml` is not used.

For each question, the search through the index (the normal path, with
`hnsw.iterative_scan = strict_order`) is compared with an exact read of the same database
(`enable_indexscan = off`). Three measures:

- A. Overlap: share of the exact top `CANDIDATES` (the number of candidates given to the reranker)
  that the index search also returns. Reported as mean and minimum over the questions.
- B. Completeness: with limit=200, which is above the number of chunks, the index search should
  return every current embedded chunk. Number of questions where it does not.
- C. Lost expected chunk: among the answerable questions, number where the expected chunk is in
  the exact top `CANDIDATES` but not in the index top `CANDIDATES`.

Prediction: mean overlap 1.00, minimum overlap 1.00, B = 0 questions, C = 0 questions. I expect
no loss in the development database, because it holds no entries left by rolled-back inserts. If
there is a loss, the hypothesis of dead index entries from the test suite is wrong or incomplete.

Decision rule: the index is kept as it is only if all of these hold: mean overlap >= 0.99,
C = 0, and B is at most 1 question. If any fails, the index is not trusted at this size, a
remedy is chosen after the measurement (for instance removing the index, since an exact read of
about 120 chunks is cheap) and the measurement is repeated once after the change. The
measurement is run once before any change.

## E9b - HNSW index recall: measured result

Command: `python -m copilot.cli index-recall`, run once on the development database. The method,
the prediction and the rule have not changed since commit c91daaf.

| Measure | Predicted | Measured |
| --- | --- | --- |
| A. Mean overlap (top 20) | 1.0000 | 1.0000 |
| A. Minimum overlap | 1.0000 | 1.0000 |
| B. Questions missing some chunks | 0 | 0 |
| C. Expected chunks lost | 0 | 0 |

119 current embedded chunks, 54 questions. Predictions right: 4 of 4.

Rule: mean overlap at least 0.99, at most 0 lost, at most 1 question missing some chunks.
**Verdict: KEEP.** The index is kept as it is and the application is not changed.

What this result does not show:

- It is one run on one index. The HNSW graph is built with some randomness, so an index that is
  rebuilt may behave differently.
- The 54 questions were used to develop the search, so they are not independent of it.
- The test suite lost 3 of 119 chunks in about 7% of its full runs, and this measurement lost none.
  This fits the idea that the loss comes from entries left in the index by rolled-back inserts,
  which the development database does not have. That idea is a hypothesis, not a result.
- A case that is not measured: after `index --rebuild`, which clears the embeddings and computes
  them again, the old index entries stay in the index until they are cleaned up. Measure again
  after a rebuild, and after the corpus grows.

## E10 - search modes removed

Four things measured earlier were removed from the code, because the rules of E5 and E6
rejected them and nothing else used them: the modes `keyword`, `hybrid` and `entities`, and
the cap of chunks per document (`--max-per-document`). Only `vector` (the baseline) and
`codes` (the default) remain; `--mode` and the `mode` field of the API accept only these two.

The result files of this directory are kept as history. To rerun a removed measurement, use
the git tag `search-modes-experiments`, the last commit that has every mode:

    git checkout search-modes-experiments
    python -m copilot.cli eval --mode hybrid

With the current code, a result for a removed mode cannot be reproduced.

## E11 - Confidence intervals and precision ceiling: predictions (written before the measurement)

Why: with 50 answerable questions, a difference of 0.02 or 0.04 between two searches may be
noise, and a precision of 0.20 looks low without context. `eval` will print a 95% interval for
ALL (bootstrap over the questions: 2000 resamples with replacement, fixed seed 0, percentile
method) and the best possible precision at k (for each question, min(number of expected chunks,
k) / k, averaged). The ceiling assumes that each expected section matches one chunk.

Predictions for `python -m copilot.cli eval` (mode `codes`, 54 questions, k=5), before it is run:

| Measure | Predicted |
| --- | --- |
| Best possible precision at k=5 | between 0.22 and 0.27 |
| Recall, 95% interval | low 0.77 to 0.83, high 0.94 to 0.98 |
| Hit, 95% interval | low 0.84 to 0.90, high 0.98 or 1.00 |
| MRR, 95% interval | low 0.53 to 0.60, high 0.70 to 0.77 |
| Precision, 95% interval | width at most 0.08 |
| Recall of mode `vector` (0.84) | inside the recall interval of `codes` |

No decision depends on this: it is a reading aid. If the last prediction is right, the gain of
`codes` over `vector` on recall cannot be told apart from noise by looking at one interval alone
(a paired comparison would be stronger and is not done here).

## E11 - Confidence intervals and precision ceiling: measured result

Commands: `python -m copilot.cli eval` and `python -m copilot.cli eval --mode vector`, run once
each, after the predictions above were committed. The method and the predictions have not changed.

| Measure | Predicted | Measured (`codes`) |
| --- | --- | --- |
| Best possible precision at k=5 | 0.22 to 0.27 | 0.24 |
| Recall, 95% interval | low 0.77 to 0.83, high 0.94 to 0.98 | [0.80, 0.95] |
| Hit, 95% interval | low 0.84 to 0.90, high 0.98 or 1.00 | [0.86, 1.00] |
| MRR, 95% interval | low 0.53 to 0.60, high 0.70 to 0.77 | [0.55, 0.75] |
| Precision, 95% interval | width at most 0.08 | [0.18, 0.22] (width 0.04) |
| Recall of `vector` (0.84) inside the `codes` interval | yes | yes |

Predictions right: 6 of 6.

Mode `vector` for comparison: recall 0.84 [0.75, 0.93], precision 0.20 [0.17, 0.22], MRR 0.61
[0.51, 0.72], hit 0.90 [0.82, 0.98].

Reading:

- A precision of 0.20 is close to its ceiling (0.24): most questions have one or two expected
  chunks, so five places cannot be filled with relevant chunks. Hit and recall are the numbers to
  watch.
- With 50 questions the recall of `codes` is known to about +-0.08 and its MRR to about +-0.10.
- The gain of `codes` over `vector` (+0.04 recall) comes entirely from the category `error_code`
  (0.80 to 0.90, about two questions). The two intervals overlap heavily. `codes` only changes the
  questions that contain a code, so a paired comparison would be sharper than two intervals, but
  two improved questions cannot reach significance either way. What justifies `codes` is its
  mechanism (an exact code must be found exactly) and the absence of harm, not this gain.

Limits:

- The bootstrap measures the noise of drawing 50 questions. It does not measure the bias of a
  synthetic corpus, of questions written by the author of the corpus, or of questions used to
  develop the search: the true score on real documentation is probably lower.
- The ceiling assumes that each expected section matches one chunk.
- Per-category intervals are not printed: the categories have 4 to 20 questions.
- The intervals of `codes` and `vector` are not paired.

## E12 - A real language model: rules and predictions (written before the measurement)

Until now only a scripted mock and the extractive writer existed. This step adds a real model
and measures what the README listed as "not measured". Nothing below may be changed after the
first run. The checker, the prompt and the abstention gate are not touched between this text
and the first run.

Setup: `openai/gpt-oss-20b` through Groq (OpenAI-compatible API, free tier), temperature 0,
5 sources per question, abstention threshold -1.0. The 54 development questions are used. They
shaped the search, so the scores are optimistic. One run per measure, plus a second run for M8.
The model name and the date are written next to the result: a hosted model can change.

One first try on a single question (not a measurement) already showed 5 statements flagged as
uncited: a bold title, a line that announces the next line, the first sentence of a step, and
the two sentences of the freshness note. The predictions below take that into account.

### Measures

| Id | Definition |
| --- | --- |
| M1 | Answerable questions that get a written answer (not abstained), out of 50 |
| M2 | Share of written answers whose citation check is valid |
| M3 | Written answers that cite a number matching no source |
| M4 | Share of written answers that cite at least one expected section |
| M5 | Unanswerable questions that get a written answer |
| M6 | Share of written answers, with a stale-warned source among the 5, that mention the warning (fixed list of phrases, committed before the run) |
| M7 | Share of written answers with at least one identifier (a code such as ORD-5101, or text between backticks) that is not found verbatim in the sources shown to the model; also with typographic hyphens replaced by "-" |
| M8 | Questions whose M2 verdict changes between two runs |

Faithfulness is read by a person: 20 written answers drawn with a fixed seed after the run,
each judged "supported", "partly supported" or "not supported" against its sources.

### Predictions

| Id | Predicted |
| --- | --- |
| M1 | 43 to 49 of 50 |
| M2 | 15% to 55% |
| M3 | 0 to 2 |
| M4 | 55% to 80% |
| M5 | 0 or 1 |
| M6 | 60% to 95% |
| M7 | 10% to 40%, and 5% to 25% after the hyphen replacement |
| M8 | 0 to 5 |
| Cost | 60,000 to 110,000 tokens per run, 4 to 20 minutes |
| Faithfulness | at least 14 of 20 "supported" |

### Decision rule

1. The first run is the baseline. It is reported as measured, whatever the numbers are.
2. If M2 is below 70%, an optimization step is justified. Allowed changes: the wording of the
   prompt, and checker rules that can be justified without looking at scores (for example, a
   title or a line that announces the next line is not a claim).
3. Each change is evaluated on a NEW set of at least 15 questions, written before looking at
   any answer. The development set is not used to choose between variants.
4. A change is kept only if, on the new set, M2 rises by 15 points or more, M4 falls by no more
   than 5 points, and no unanswerable question gets a written answer. Otherwise it is rejected
   and recorded as a negative result.

### Limits known in advance

- Development questions, one model, one provider, one period: the numbers describe this
  setup, not "language models".
- Temperature 0 does not guarantee identical outputs on a hosted service (this is what M8 shows).
- M6 and M7 are heuristics. The faithfulness sample is small (20 answers).
- The corpus is synthetic and written by one author.

## E12 - variant A (written before its run on the new questions)

Changes: `【n】` and non-breaking hyphens are rewritten; titles, lead-in lines and citation-only
lines are no longer counted as claims (a code block needs a citation next to it); the prompt asks
for a citation on every sentence and step, and for the most recent value first.

Baseline on `questions_e12.yaml`: 7 of 12 written, 0 of 7 valid. Because the checker changed, the
M2 rule is applied with **both** sets of answers scored by the new checker. With about 7 written
answers, one answer is worth 14 points, so these results are only indicative.

## E12 - measured results

`openai/gpt-oss-20b` via Groq, temperature 0, token limit 2000, 5 sources, threshold -1.0.
Raw results: `results/e12-*.json`.

| Measure (first run, 54 questions) | Predicted | Measured | Right? |
|---|---|---|---|
| M1 written answers (of 50) | 43-49 | 47 | yes |
| M2 valid citation check | 15-55% | 2% (1 of 47) | no |
| M3 numbers with no source | 0-2 | 0 | yes |
| M4 expected section cited | 55-80% | 70% | yes |
| M5 unanswerable with an answer | 0-1 | 0 | yes |
| M6 stale warning mentioned | 60-95% | 68% (26 of 38) | yes |
| M7 identifiers not verbatim | 10-40% | 62% | no |
| M7 after replacing hyphens | 5-25% | 2% | no |
| Tokens per run | 60,000-110,000 | 58,563 | no |
| Duration | 4-20 min | 6.4 min | yes |
| M8 verdicts changed between two runs | 0-5 | 1 | yes |

Second run: 3 calls failed on the network (q01, q02, q10). Verdicts changed: q37 only, but this
says little when almost every answer fails. On the 44 answers written in both runs, the expected
section was cited 31 then 26 times, while answers using `【n】` went from 9 to 14: 7 of the 8 losses
used `【n】`.

Other notes: two earlier attempts aborted (read timeout, empty reply at an 800-token limit) and are
not counted; a later one reached the limit of 100 requests a day. M6 counts a warning on any of the
5 sources, even an unused one. Faithfulness was not measured.

### Decision on variant A: adopted

On `questions_e12.yaml`, both sets of answers scored by the new checker: M2 0 of 7 to 6 of 7
(rule: at least +15 points), M4 5 of 7 to 7 of 7 (rule: falls 5 points at most), no written answer
to an unanswerable question (0 of 3). Since the old answers still score 0 with the new checker, the
gain does not come from the checker alone. The sample is very small.


## E12 - choosing the default model (written before the qwen run)

`qwen/qwen3.8-27b` against `openai/gpt-oss-20b` (`results/e12-new-variant.json`), same 15
questions, prompt, checker and settings. `gpt-oss-20b` gave a valid answer to 6 of the 12
answerable questions.

Rule: switch to qwen only if it gives a valid answer to at least 8 of the 12, writes no answer to
the 3 unanswerable ones, and cites an expected section in no smaller a share of its written
answers (gpt-oss: 7 of 7). Otherwise keep gpt-oss.

Limits: the prompt was adjusted after looking at gpt-oss answers, which may favour it; one run
each; 12 answerable questions.

### Result: gpt-oss-20b stays the default

`qwen3.8-27b` (`results/e12-new-qwen.json`): 8 of 12 written, 7 valid, expected section cited in
7 of 8, 0 of 3 unanswerable answered. Tokens: 10,508 against 13,093. Two conditions of the rule
failed (8 valid answers needed; share of expected sections lower).

### The extractive writer was removed

The application now uses language models only. The earlier sections that mention the extractive
writer or the lack of a model describe the state at their date. The smoke test uses a fake model
server.

### Faithfulness of the cited statements

Rule, written before reading the saved answers for this check (2026-12-24). It is committed
together with the result, so git does not show that order.

- Data: the written answers of gpt-oss-20b on the 15 new questions
  (`results/e12-new-variant.json`). No new model call. The passages the model received were
  rebuilt by running the search again on the same corpus (`results/e13-sources.json`).
- Unit: each statement that carries at least one citation, judged against the passages it cites,
  and only those (title path, content, freshness warning).
- `supported`: every command, value, name, condition and order in it is in the cited passages.
  `partial`: the main point is there, but a detail is added, changed or missing its condition.
  `unsupported`: the main point is not in the cited passages, or contradicts them.
- In doubt between two labels, the worse one.
- Limits: one judge, an AI assistant, which also wrote the questions and helped build the
  prompt. No human expert. Seven answers.

Result: 25 cited statements, 22 supported, 2 partial, 1 unsupported. 4 answers of 7 have every
cited statement supported.

| Question | Cited statements | Supported | Partial | Unsupported |
|---|---|---|---|---|
| e01 | 5 | 5 | 0 | 0 |
| e02 | 3 | 3 | 0 | 0 |
| e05 | 2 | 1 | 1 | 0 |
| e07 | 10 | 10 | 0 | 0 |
| e09 | 1 | 0 | 0 | 1 |
| e10 | 2 | 2 | 0 | 0 |
| e12 | 2 | 1 | 1 | 0 |

- e05, partial: the runbook says what orders-api uses at most (300); the answer turns it into
  what it should use at most.
- e12, partial: the postmortem records the rate set during one incident (40); the answer gives it
  as the rate to set now.
- e09, unsupported: "not an immediate logout" is in neither cited passage. The whole answer is in
  German to an English question. Its two other sentences carry no citation, so they are outside
  this count; the citation check had already marked the answer invalid.
- e07 alone gives 10 of the 25 statements.

## E14: reranker by default? (rule written before the measure)

`sealed-e14.yaml` holds 24 new questions, each with an expected passage, committed before any
search on them. They answer the question left open in E6. Compared: `--mode codes` and
`--mode codes --rerank`, k=5. The reranker order becomes the default only if, on these 24:
1. recall is higher than `codes` by at least 0.05;
2. MRR is not lower;
3. hit is not lower.

Limits: the questions were written by an AI assistant that knows the corpus and the earlier
results, including where the reranker had helped. One measure, no tuning afterwards.

## E14: reranker order measured (24 new questions, k=5), not adopted

| Mode | Recall | Precision | MRR | Hit |
|---|---|---|---|---|
| codes | 0.79 | 0.20 | 0.60 | 0.88 |
| codes + reranker order | 0.79 | 0.20 | 0.67 | 0.83 |

Recall did not rise (rule: +0.05) and hit is lower; only MRR passed. By category, recall goes up
for similar_incident (0.50 to 1.00) and down for symptom (0.67 to 0.50) and service_confusion
(0.67 to 0.33), on 3 to 6 questions each. `codes` keeps its place. On these new questions its
recall is 0.79, below the 0.88 of the development questions that were used to choose it.

## E15: complete a procedure? (rule written before the measure)

Idea, taken from the misses of E14: the search often finds the Diagnosis of a symptom without
its Mitigation, or the reverse. `scripts/eval_pairs.py` puts the other half right after the one
found, for the first 1, the first 2 or all 5 results; k stays 5.

A variant is chosen on `questions.yaml`: recall above `codes`, MRR and hit not lower; the highest
recall wins, a tie goes to the variant that adds less. It is then measured once on
`sealed-e15.yaml` (24 new questions) and adopted only if recall is higher than `codes` by at
least 0.05 and MRR and hit are not lower.

Limits: symptom questions expect both halves by annotation convention, which favours this idea.
The questions were written by an AI assistant that knows the corpus and the variants.

## E15: complete a procedure, measured, not adopted

On `questions.yaml`: codes 0.88 / 0.65 / 0.94 (recall / MRR / hit), completing all results
0.91 / 0.66 / 0.96, so that variant was chosen. On the 24 new questions:

| Mode | Recall | MRR | Hit |
|---|---|---|---|
| codes | 0.67 | 0.44 | 0.67 |
| codes + other half | 0.71 | 0.43 | 0.71 |

Recall rose by 0.04 (rule: 0.05) and MRR is lower. Not adopted. The same `codes` search scores
0.88 on the development questions, 0.79 on the E14 set and 0.67 on the E15 set.

## E16: a larger embedding model? (rule written before the measure)

`scripts/eval_embeddings.py` compares the current model, `bge-small-en-v1.5`, with
`bge-base-en-v1.5`, `snowflake-arctic-embed-m` and `mxbai-embed-large-v1`. Vectors are ranked
in memory and the database is not modified. The last two receive the query instruction of their
model family.

A model is chosen on the 98 questions already seen (`questions.yaml`, E14, E15): recall above the
current model, MRR and hit not lower; the highest recall wins, a tie goes to the smaller model.
It is then measured once on `sealed-e16.yaml` (36 new questions) and adopted only if recall is
higher by at least 0.05 and MRR and hit are not lower. If it is adopted, abstention is measured
again before the change is merged.

Limits: the new questions were written by an AI assistant that knows the corpus. This is the
last retrieval experiment: no further variant will be tried on these results.

Change to the rule, made during the measure: `mxbai-embed-large-v1` did not finish on the
development machine: the computer froze, so it is removed. None of its scores was
seen. The rest of the rule is unchanged.

## E16: a larger embedding model, measured, `arctic-embed-m` adopted

On the 98 questions already seen:

| Model | Recall | MRR | Hit |
|---|---|---|---|
| `bge-small-en-v1.5` (previous) | 0.81 | 0.58 | 0.86 |
| `bge-base-en-v1.5` | 0.82 | 0.67 | 0.86 |
| `snowflake-arctic-embed-m` (chosen) | 0.82 | 0.66 | 0.87 |

On the 36 new questions of `sealed-e16.yaml`:

| Model | Recall | MRR | Hit |
|---|---|---|---|
| `bge-small-en-v1.5` | 0.79 | 0.66 | 0.81 |
| `snowflake-arctic-embed-m` | 0.86 | 0.70 | 0.89 |

The rule passes: recall +0.07, MRR and hit higher. The 95% interval of the recall of the new
model is [0.75, 0.96] and contains the old value: the gain is modest evidence, not proof.
The new model is about six times larger to download.

Before merging, the abstention gate is measured again with `scripts/eval_gate.py` (threshold
unchanged, -1). Criterion, written before the measure: on `questions.yaml` and `sealed-e6.yaml`,
at least 4 of the 6 unanswerable questions refused and at most 3 of the 63 answerable ones.

Earlier answer measurements (citations, faithfulness, model choice) were made with the previous
embedding model.

Gate measured with `arctic-embed-m`: 4 of 6 unanswerable questions refused (q39, q41, q42, q68)
and 3 of 63 answerable ones (q09, q23, q26), the same questions as before. The criterion passes.

Search with the application after the change (recall / MRR / hit): development 0.87 / 0.70 /
0.90, E6 0.92 / 0.75 / 0.92, E14 0.79 / 0.62 / 0.88, E15 0.75 / 0.60 / 0.79, E16 0.86 / 0.70 / 0.89.
