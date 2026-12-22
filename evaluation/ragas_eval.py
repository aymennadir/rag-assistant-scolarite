"""Évaluation de l'assistant avec RAGAS (https://docs.ragas.io).

RAGAS est le cadre de référence pour évaluer un système RAG. Un LLM « juge » note chaque
réponse selon 4 métriques (de 0 à 1) :

  faithfulness       La réponse est-elle fidèle aux extraits ? (pas d'hallucination)
  answer_relevancy   La réponse répond-elle à la question posée ?
  context_precision  Les extraits retrouvés sont-ils pertinents, et bien classés ?
  context_recall     Les extraits contiennent-ils tout ce qu'il faut pour répondre ?

Usage (depuis la racine du projet) :
    python -m evaluation.ragas_eval            # interroge l'assistant, puis note avec RAGAS
    python -m evaluation.ragas_eval --reuse    # reprend : réponses déjà enregistrées, notes déjà
                                               # obtenues conservées (après une interruption)
    python -m evaluation.ragas_eval --limit 3  # essai rapide sur 3 questions

Juge : un modèle DIFFÉRENT de celui de l'assistant (variable RAGAS_JUDGE_MODEL), pour éviter
qu'un modèle ne note ses propres réponses.

Les notes sont enregistrées question par question (evaluation/ragas_progression.json) : si le
quota gratuit de Groq est épuisé, le script s'arrête proprement et reprend avec --reuse.

Dépendances supplémentaires : pip install -r requirements-eval.txt
Les 3 questions hors sujet du jeu de test ne sont pas notées ici (pas de réponse de référence) :
leur bon traitement (transmission à un humain) est mesuré par evaluate.py.
"""
import json
import math
import os
import sys
import time
import warnings
from datetime import datetime
from pathlib import Path

warnings.filterwarnings("ignore")  # RAGAS émet beaucoup d'avertissements de dépréciation

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REFERENCES = HERE / "references_ragas.json"
DATASET = HERE / "ragas_dataset.json"
PROGRESS = HERE / "ragas_progression.json"
RESULTS = HERE / "ragas_resultats.csv"
SUMMARY = HERE / "ragas_resume.json"
FIGURE = ROOT / "docs" / "figures" / "ragas_scores.png"

JUDGE_MODEL = os.getenv("RAGAS_JUDGE_MODEL", "openai/gpt-oss-20b")
METRICS = ["faithfulness", "answer_relevancy", "llm_context_precision_with_reference", "context_recall"]
METRIC_LABELS = {
    "faithfulness": "Fidélité aux sources\n(faithfulness)",
    "answer_relevancy": "Pertinence de la réponse\n(answer relevancy)",
    "llm_context_precision_with_reference": "Précision des extraits\n(context precision)",
    "context_recall": "Rappel des extraits\n(context recall)",
}
MAX_ATTEMPTS = 2        # une question dont une note manque est retentée une fois
STOP_AFTER_FAILURES = 3  # questions consécutives sans aucune note : quota probablement épuisé


# ---------------------------------------------------------------------------
# Phase A : l'assistant répond aux questions
# ---------------------------------------------------------------------------
def ask_with_retry(answer_question, question: str, attempts: int = 6):
    """L'offre gratuite de Groq limite les tokens par minute : on attend puis on réessaie."""
    for attempt in range(1, attempts + 1):
        try:
            return answer_question(question, log_escalation=False)
        except Exception as e:  # groq.RateLimitError, délais réseau…
            if attempt == attempts:
                raise
            wait = 20 * attempt
            print(f"    limite atteinte ({type(e).__name__}), nouvel essai dans {wait} s")
            time.sleep(wait)


def build_dataset(limit: int | None) -> list[dict]:
    from src.pipeline import answer_question

    references = json.loads(REFERENCES.read_text(encoding="utf-8"))
    items = list(references.items())[:limit] if limit else list(references.items())
    rows = []
    for i, (question, reference) in enumerate(items, 1):
        ans = ask_with_retry(answer_question, question)
        rows.append({
            "user_input": question,
            "response": ans.text,
            "retrieved_contexts": [c.text for c in ans.retrieved],
            "reference": reference,
            "escalated": ans.escalated,
        })
        print(f"  [{i}/{len(items)}] {'TRANSMISE' if ans.escalated else 'répondue'} : {question}")
    DATASET.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    return rows


# ---------------------------------------------------------------------------
# Phase B : notation par RAGAS, question par question
# ---------------------------------------------------------------------------
def make_scorer():
    from langchain_core.embeddings import Embeddings
    from langchain_groq import ChatGroq
    from ragas import EvaluationDataset, RunConfig, evaluate
    from ragas.embeddings import LangchainEmbeddingsWrapper
    from ragas.llms import LangchainLLMWrapper
    from ragas.metrics import (Faithfulness, LLMContextPrecisionWithReference, LLMContextRecall,
                               ResponseRelevancy)

    from src.embeddings import get_embedder

    class E5Embeddings(Embeddings):
        """Le modèle d'embeddings du projet. answer_relevancy compare des questions entre elles :
        on utilise donc le préfixe « query: » pour tous les textes."""

        def __init__(self):
            self.embedder = get_embedder()

        def embed_documents(self, texts):
            return [self.embedder.embed_query(t) for t in texts]

        def embed_query(self, text):
            return self.embedder.embed_query(text)

    judge = ChatGroq(model=JUDGE_MODEL, temperature=0, max_retries=10, reasoning_effort="low")
    # bypass_n : Groq n'accepte pas n > 1 ; answer_relevancy envoie alors ses requêtes une par une
    llm = LangchainLLMWrapper(judge, bypass_n=True)
    embeddings = LangchainEmbeddingsWrapper(E5Embeddings())
    metrics = [Faithfulness(), ResponseRelevancy(), LLMContextPrecisionWithReference(), LLMContextRecall()]
    # une requête à la fois, avec de longues attentes : limite de 8 000 tokens/min de Groq
    run_config = RunConfig(max_workers=1, timeout=300, max_retries=12, max_wait=90)

    def score(row: dict) -> dict:
        sample = {k: row[k] for k in ("user_input", "response", "retrieved_contexts", "reference")}
        result = evaluate(EvaluationDataset.from_list([sample]), metrics=metrics, llm=llm,
                          embeddings=embeddings, run_config=run_config, show_progress=False)
        values = result.to_pandas().iloc[0]
        return {m: (None if values[m] is None or math.isnan(float(values[m])) else round(float(values[m]), 4))
                for m in METRICS}

    return score


def load_progress(rows: list[dict]) -> dict:
    if not PROGRESS.exists():
        return {}
    progress = json.loads(PROGRESS.read_text(encoding="utf-8"))
    questions = {r["user_input"] for r in rows}
    return {q: v for q, v in progress.items() if q in questions}


def is_done(entry: dict | None) -> bool:
    if not entry:
        return False
    complete = all(entry["scores"].get(m) is not None for m in METRICS)
    return complete or entry["attempts"] >= MAX_ATTEMPTS


def run_ragas(rows: list[dict]) -> bool:
    """Note les questions restantes. Renvoie True si toutes les questions sont terminées."""
    progress = load_progress(rows)
    pending = [r for r in rows if not is_done(progress.get(r["user_input"]))]
    print(f"{len(rows) - len(pending)} question(s) déjà notée(s), {len(pending)} à noter.")
    if not pending:
        return True
    score = make_scorer()
    failures = 0
    for i, row in enumerate(pending, 1):
        q = row["user_input"]
        started = time.time()
        scores = score(row)
        previous = progress.get(q, {"scores": {}, "attempts": 0})
        merged = {m: scores[m] if scores[m] is not None else previous["scores"].get(m) for m in METRICS}
        progress[q] = {"scores": merged, "attempts": previous["attempts"] + 1}
        PROGRESS.write_text(json.dumps(progress, ensure_ascii=False, indent=2), encoding="utf-8")
        shown = "  ".join(f"{m.split('_')[0][:5]}={'-' if v is None else f'{v:.2f}'}" for m, v in merged.items())
        print(f"  [{i}/{len(pending)}] {time.time() - started:4.0f} s  {shown}  {q}")
        failures = failures + 1 if all(v is None for v in scores.values()) else 0
        if failures >= STOP_AFTER_FAILURES:
            print("\nAucune note obtenue pour plusieurs questions d'affilée : le quota de Groq est "
                  "probablement épuisé. Relancez plus tard avec --reuse pour reprendre.")
            return False
    return all(is_done(progress.get(r["user_input"])) for r in rows)


# ---------------------------------------------------------------------------
# Résultats
# ---------------------------------------------------------------------------
def save_results(rows: list[dict]) -> dict:
    import pandas as pd

    progress = load_progress(rows)
    records = []
    for r in rows:
        entry = progress.get(r["user_input"], {"scores": {}})
        records.append({"question": r["user_input"], "reponse": r["response"], "reference": r["reference"],
                        "transmise_au_secretariat": r["escalated"],
                        **{m: entry["scores"].get(m) for m in METRICS}})
    df = pd.DataFrame(records)
    df.to_csv(RESULTS, sep=";", index=False, encoding="utf-8-sig")

    summary = {
        "date": datetime.now().isoformat(timespec="seconds"),
        "questions_evaluees": len(df),
        "questions_transmises": int(df["transmise_au_secretariat"].sum()),
        "juge": f"{JUDGE_MODEL} (Groq)",
        "scores": {m: round(float(df[m].dropna().mean()), 3) for m in METRICS},
        "scores_non_calcules": {m: int(df[m].isna().sum()) for m in METRICS},
    }
    SUMMARY.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    plot(summary["scores"], summary["questions_evaluees"])
    return summary


def plot(scores: dict, n: int) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    labels = [METRIC_LABELS[m] for m in scores]
    values = [0 if math.isnan(v) else v for v in scores.values()]
    fig, ax = plt.subplots(figsize=(10, 5.2))
    bars = ax.bar(labels, values, color="#00893A", width=0.55)
    for b, v in zip(bars, values):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.02, f"{v:.2f}", ha="center", fontsize=13,
                fontweight="bold", color="#26292A")
    ax.set_ylim(0, 1.12)
    ax.axhline(1, color="#C9CECB", lw=1, ls="--")
    ax.set_ylabel("Score RAGAS (0 à 1)")
    ax.set_title(f"Évaluation RAGAS de l'assistant de scolarité ({n} questions)", fontsize=13,
                 fontweight="bold", color="#3B3D3E", pad=14)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.tick_params(axis="x", labelsize=10)
    fig.text(0.99, 0.01, f"Juge : {JUDGE_MODEL} via Groq", ha="right", fontsize=8, color="#6B7070")
    FIGURE.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(FIGURE, dpi=200, facecolor="white")
    plt.close(fig)


def main() -> None:
    limit = int(sys.argv[sys.argv.index("--limit") + 1]) if "--limit" in sys.argv else None
    if "--reuse" in sys.argv and DATASET.exists():
        rows = json.loads(DATASET.read_text(encoding="utf-8"))
        print(f"Phase A : {len(rows)} réponses réutilisées ({DATASET.name})")
    else:
        print("Phase A : l'assistant répond aux questions de test…")
        PROGRESS.unlink(missing_ok=True)  # nouvelles réponses : les anciennes notes ne valent plus
        rows = build_dataset(limit)
    print(f"\nPhase B : notation RAGAS, juge {JUDGE_MODEL}")
    finished = run_ragas(rows)
    summary = save_results(rows)

    print(f"\n=== Résultats RAGAS {'(complets)' if finished else '(PARTIELS, relancer avec --reuse)'} ===")
    for m, v in summary["scores"].items():
        print(f"  {m:40s} {v:.3f}")
    missing = {m: n for m, n in summary["scores_non_calcules"].items() if n}
    if missing:
        print(f"  (notes manquantes, exclues des moyennes : {missing})")
    print(f"\nQuestions transmises au secrétariat : {summary['questions_transmises']}/{summary['questions_evaluees']}")
    print(f"Détail : {RESULTS}\nGraphique : {FIGURE}")


if __name__ == "__main__":
    main()
