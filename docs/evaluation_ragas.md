# RAGAS evaluation of the assistant

Results to present: see the table below and the chart
[docs/figures/ragas_scores.png](figures/ragas_scores.png).

## What is RAGAS?

[RAGAS](https://docs.ragas.io) (*Retrieval-Augmented Generation Assessment*) is the reference
framework for evaluating a RAG system. Instead of comparing keywords, it uses a "judge" LLM that
reads the question, the retrieved excerpts, the answer and a reference answer, then gives 4 scores
between 0 and 1.

| Metric | Question asked by the judge | What it checks in our assistant |
|---|---|---|
| **Faithfulness** | Is every claim in the answer supported by the excerpts? | The assistant does not make anything up (no hallucination) |
| **Answer relevancy** | Does the answer actually address the question asked? | Answers are not off-topic or incomplete |
| **Context precision** | Are the useful excerpts ranked first? | Hybrid search puts the right article at the top |
| **Context recall** | Do the excerpts contain everything needed to answer? | The search does not miss any information |

The first two scores measure the **generation** (the LLM), and the last two measure the
**retrieval** (the search).

## Protocol

- **23 questions** from the test set whose answer is in the documents (normal, rephrased, trick,
  prompt injection, question in English). The 3 off-topic questions are not scored by RAGAS (no
  reference answer): they are checked separately (forwarded to the registrar's office, 3/3 in
  `evaluate.py`).
- **Reference answers** written from the official documents:
  [evaluation/references_ragas.json](../evaluation/references_ragas.json).
- **Judge: `openai/gpt-oss-20b`**, a different model from the assistant's (`gpt-oss-120b`), so that
  a model does not score its own answers.
- **Configuration evaluated**: hybrid search (E5 + BM25), splitting by article, question rewriting.

## Results

Evaluation of 27/11/2026, 23 questions, judge `openai/gpt-oss-20b` through Groq.

![RAGAS scores](figures/ragas_scores.png)

| Metric | Average | Lowest score | Interpretation |
|---|---|---|---|
| **Faithfulness** | **0.96** | 0.50 | Almost everything the assistant says is supported by the excerpts |
| **Answer relevancy** | **0.92** | 0.84 | The answers address the question asked |
| **Context precision** | **0.89** | 0.50 | The right article is almost always among the first excerpts |
| **Context recall** | **0.98** | 0.50 | The search almost always finds all the necessary information |

- 23 questions out of 23 received a direct answer (none was wrongly forwarded to the office).
- 18 questions out of 23 have a faithfulness and a recall of 1.00.
- One precision score could not be computed (last question, the judge's daily quota was reached):
  the average precision covers 22 questions.

### What the lowest scores reveal

| Question | Low score | Explanation |
|---|---|---|
| J'ai raté trop de TD en maths, est-ce que je peux quand même passer l'exam ? (*I missed too many maths tutorials, can I still take the exam?*) | Faithfulness 0.67 | **A real defect was detected.** The sentence "Vous ne pourrez le passer qu'en session de rattrapage" (*you can only take it in the resit session*) is accurate, but the article on resits was not among the 4 excerpts: the LLM added it **without a source**. Our validator did not block it, because it only checks that at least one citation is present. RAGAS detected what our own checks let through. |
| Le secrétariat est-il ouvert le vendredi après-midi ? (*Is the office open on Friday afternoon?*) | Faithfulness 0.50, recall 0.50 | **Correct** answer, but "n'est pas ouvert l'après-midi" (*is not open in the afternoon*) is a **deduction** from "le vendredi de 9h à 12h" (*Friday from 9 am to 12 pm*), not a sentence from the document: the judge is strict on this point. |
| Combien coûte l'inscription ? / Je suis boursier… / Poids du rapport écrit (*cost of registration / I have a scholarship… / weight of the written report*) | Precision 0.50 | The answer is right, but the right article comes in **2nd position**, behind a related excerpt (for example the FAQ question on cancelling registration). This is a **ranking** defect in the search, with no effect on the answer. |

### Improvements suggested by these results

1. **Require a citation for every sentence** (and not for the answer as a whole) in the validator:
   the unsourced sentence in the question on tutorials would have been blocked.
2. **Ask in the prompt that an alternative** (such as the resit) be mentioned only if it appears in
   the excerpts.
3. **Improve the ranking** (for example with a *reranker* model) to place the right article in 1st
   position.

## Limitations to present honestly

- **An LLM judging an LLM**: RAGAS is a recognized automatic measure, but it is not perfect; the
  judge can be wrong on some scores. Here, the judge is a smaller model than the assistant's.
- **23 questions written by ourselves**: a good score does not guarantee the same result on real
  student questions.
- **Fictional documents**: the rules evaluated are those of the demo documents.

## Reproducing the evaluation

```bash
pip install -r requirements-eval.txt
python -m evaluation.ragas_eval            # assistant's answers, then scoring (about 1 h)
python -m evaluation.ragas_eval --reuse    # resumes after an interruption
```

Files produced: `evaluation/ragas_resultats.csv` (scores per question),
`evaluation/ragas_resume.json` (averages), `docs/figures/ragas_scores.png` (chart).

## How to present it (1 minute)

1. **The problem**: "Our 26/26 in the keyword evaluation is not enough to prove that the assistant
   does not make anything up. We used RAGAS, the reference method."
2. **The chart**: 4 scores between 0.89 and 0.98; the faithfulness of 0.96 shows that the assistant
   sticks to the official documents.
3. **Honesty**: RAGAS found a real defect (an accurate but unsourced sentence) that our own checks
   let through, and we drew a concrete improvement from it.
4. **The limitation**: an LLM judging an LLM, on 23 questions we wrote ourselves.
