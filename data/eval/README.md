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
