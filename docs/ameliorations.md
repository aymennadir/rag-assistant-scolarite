# Search improvements: before / after measurements

Material for step 6 of the report (*Self-evaluation & creativity*). All measurements are
reproducible: each improvement can be switched on or off in `.env`, and each evaluation run is
recorded in `evaluation/historique.csv`.

## The initial problem

With the initial configuration, 4 questions out of 26 failed. The LLM was not to blame:
**the right excerpt was not retrieved**, so it was never sent to the model. Examples:

| Question (translation) | Rank of the right excerpt (out of 10) |
|---|---|
| Combien coûte un duplicata de carte étudiante ? (*How much does a duplicate student card cost?*) | 8th |
| Quelle est la note maximale après le rattrapage ? (*What is the maximum grade after the resit?*) | 7th |
| What is the deadline for registration? | 9th |
| Quand ont lieu les examens du semestre 1 ? (*When are the semester 1 exams?*) | not found |

Only the first 4 excerpts are sent to the LLM, so the quality of the **search** limits the
quality of the **answer**.

## The four improvements

| # | Improvement | Principle | Type |
|---|---|---|---|
| 1 | **Hybrid search** | Semantic search (embeddings) is combined with keyword search (BM25). The two rankings are merged with *Reciprocal Rank Fusion*. | Deterministic |
| 2 | **Better embedding model** | `multilingual-e5-small`, trained specifically for search and multilingual, replaces `paraphrase-multilingual-MiniLM`. | Deterministic (local model) |
| 3 | **Splitting by article** | One excerpt = one logical unit (article, FAQ question, section), preceded by its context: `[Règlement des études > TITRE III > Article 6 - Session de rattrapage]`. | Deterministic |
| 4 | **Question rewriting** | The LLM translates the question into official vocabulary, in French, before the search: "J'ai raté trop de TD" (*I missed too many tutorials*) → "absences non justifiées TD étudiant défaillant examen". | Generative AI |

## Results

**Test set:** 26 questions (23 whose answer is in the documents, 3 off-topic), including rephrased
questions, a trick question, an injection attempt and a question in English.

**Metrics:**
- **Hit@4**: is the right excerpt among the 4 excerpts sent to the LLM?
- **MRR**: average rank of the right excerpt (1.00 = always in 1st position).
- **Final score**: correct answer, or forwarding to a human when expected.

| Configuration | Hit@4 | MRR | Final score |
|---|---|---|---|
| Start: MiniLM, fixed splitting (500 char.), semantic search | 19/23 (83%) | 0.70 | 22/26 (85%) |
| + 1. Hybrid search | 20/23 (87%) | 0.87 | |
| + 2. E5 embeddings | 22/23 (96%) | 0.89 | |
| + 3. Splitting by article | **23/23 (100%)** | 0.89 | |
| + 4. Question rewriting | **23/23 (100%)** | **0.96** | **26/26 (100%)** |

For comparison, E5 **without** hybrid search gives 20/23 and an MRR of 0.85: the two improvements
complement each other.

**What each step fixed:**
- **Hybrid search:** "duplicata" and "rattrapage", exact words that the embeddings miss.
- **E5:** the question in English and "semestre 1".
- **Splitting by article:** the last question ("arriver avant l'examen", *arriving before the exam*).
  Excerpts no longer mix several topics.
- **Rewriting:** the right excerpt moves to 1st position for 21 questions out of 23 (MRR from 0.89 to 0.96).

## Costs and trade-offs (to be discussed honestly)

| Aspect | Effect |
|---|---|
| **Latency** | Rewriting adds an LLM call, but the average latency stays at about 6 s per question. |
| **Relevance threshold** | With E5, scores are close together: 0.82 to 0.93 for valid questions, up to 0.86 for off-topic questions. The threshold (0.80) now only rejects very distant questions. The others are stopped by the 2nd barrier: the LLM replies "JE_NE_SAIS_PAS" (*I don't know*) and the validator forwards the question to a human. All 3 off-topic questions were indeed forwarded. |
| **Splitting by article** | It relies on recognizing headings ("Article N", "TITRE", "Q.", numbered sections). To transfer the project to another organization, these rules must be adapted (`src/chunking.py`). |
| **Rewriting** | It uses AI, so it can be wrong. This is why the search uses **the original question AND the rewritten one**, and then merges the results. A bad rewrite cannot make a good result disappear. |
| **Size of the test set** | 26 questions, written by ourselves: a 100% score does not guarantee 100% in real conditions. Questions asked by real students would be needed. |

## Reproducing the measurements

```bash
# Initial configuration
EMBEDDING_MODEL=paraphrase-multilingual-MiniLM-L12-v2 CHUNKING=fixed HYBRID_SEARCH=false QUERY_REWRITE=false SIMILARITY_THRESHOLD=0.35
python -m scripts.build_index
python -m evaluation.evaluate --recherche   # search only (fast)
python -m evaluation.evaluate               # full evaluation
```

Then enable the improvements one by one in `.env`. Rerun `build_index` after any change to
`EMBEDDING_MODEL` or `CHUNKING`.
