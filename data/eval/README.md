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
