"""Évalue l'assistant sur un jeu de questions test (étape 6 du rapport).

Usage :
    python -m evaluation.evaluate              évaluation complète (recherche + réponse du LLM)
    python -m evaluation.evaluate --recherche  évaluation de la recherche seule (rapide, sans rédaction)

Chaque exécution ajoute une ligne dans evaluation/historique.csv (configuration + score), ce
qui permet de construire le tableau « avant / après » des améliorations.

Format de questions_test.csv (séparateur ;) :
    question ; mots_cles_attendus (tous requis, séparés par | ; variantes acceptées séparées par ~,
    ex. « 12~midi ») ; doit_escalader (oui/non) ; categorie ;
    extrait_attendu (passage qui doit se trouver dans les extraits retrouvés)
"""
import csv
import re
import statistics
import sys
from datetime import datetime
from pathlib import Path

from src import config

HERE = Path(__file__).resolve().parent
QUESTIONS = HERE / "questions_test.csv"
RESULTS = HERE / "resultats.csv"
HISTORY = HERE / "historique.csv"


def normalize(text: str) -> str:
    """Minuscules, espaces insécables et tirets spéciaux remplacés, espaces regroupés."""
    for special, plain in {" ": " ", " ": " ", " ": " ", "‑": "-", "’": "'"}.items():
        text = text.replace(special, plain)
    return re.sub(r"\s+", " ", text).lower()


def config_label() -> str:
    return (f"embeddings={config.EMBEDDING_MODEL.split('/')[-1]} | decoupage={config.CHUNKING} | "
            f"hybride={'oui' if config.HYBRID_SEARCH else 'non'} | "
            f"reformulation={'oui' if config.QUERY_REWRITE else 'non'} | seuil={config.SIMILARITY_THRESHOLD}")


def save_history(mode: str, score: str, details: str) -> None:
    is_new = not HISTORY.exists()
    with HISTORY.open("a", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        if is_new:
            w.writerow(["date", "mode", "configuration", "score", "details"])
        w.writerow([datetime.now().isoformat(timespec="seconds"), mode, config_label(), score, details])


def load_rows() -> list[dict]:
    with QUESTIONS.open(encoding="utf-8") as f:
        return list(csv.DictReader(f, delimiter=";"))


# ---------------------------------------------------------------------------
# Évaluation de la recherche seule
# ---------------------------------------------------------------------------
def evaluate_search() -> None:
    from src.generator import rewrite_query
    from src.retriever import retrieve

    rows = load_rows()
    hits, ranks, in_scores, out_scores = 0, [], [], []
    answerable = [r for r in rows if r["doit_escalader"].strip().lower() != "oui"]
    print(config_label(), "\n")
    for row in rows:
        q = row["question"]
        rewritten = rewrite_query(q) if config.QUERY_REWRITE else None
        queries = [q] + ([rewritten] if rewritten and rewritten.lower() != q.lower() else [])
        chunks = retrieve(q, k=10, queries=queries)
        best = max(c.score for c in chunks[: config.TOP_K])
        if row["doit_escalader"].strip().lower() == "oui":
            out_scores.append(best)
            print(f"[hors corpus] meilleur score {best:.2f}  {q}")
            continue
        in_scores.append(best)
        needle = normalize(row["extrait_attendu"])
        rank = next((i for i, c in enumerate(chunks, 1) if needle in normalize(c.text)), None)
        hit = rank is not None and rank <= config.TOP_K
        hits += hit
        ranks.append(rank)
        extra = f"  -> « {rewritten} »" if rewritten else ""
        print(f"[{'OK ' if hit else 'KO '}] rang {rank or '>10':>3}  score {best:.2f}  {q}{extra}")

    n = len(answerable)
    mrr = sum(1 / r for r in ranks if r) / n
    print(f"\nHit@{config.TOP_K} (bon extrait parmi ceux envoyés au LLM) : {hits}/{n} ({hits / n:.0%})")
    print(f"MRR@10 (1 = toujours premier) : {mrr:.2f}")
    print(f"Meilleur score - questions du corpus   : min {min(in_scores):.2f} | médiane "
          f"{statistics.median(in_scores):.2f}")
    print(f"Meilleur score - questions hors corpus : max {max(out_scores):.2f}")
    filtered = sum(s < config.SIMILARITY_THRESHOLD for s in out_scores)
    wrongly = sum(s < config.SIMILARITY_THRESHOLD for s in in_scores)
    print(f"Seuil {config.SIMILARITY_THRESHOLD} : {filtered}/{len(out_scores)} hors corpus filtrées avant l'IA, "
          f"{wrongly}/{len(in_scores)} questions valides bloquées à tort")
    save_history("recherche", f"Hit@{config.TOP_K} {hits}/{n}", f"MRR {mrr:.2f}")


# ---------------------------------------------------------------------------
# Évaluation complète
# ---------------------------------------------------------------------------
def evaluate_full() -> None:
    from src.pipeline import answer_question

    rows = load_rows()
    print(config_label(), "\n")
    results = []
    for row in rows:
        expected_escalation = row["doit_escalader"].strip().lower() == "oui"
        keywords = [k.strip().lower() for k in row["mots_cles_attendus"].split("|") if k.strip()]
        ans = answer_question(row["question"], log_escalation=False)

        if expected_escalation:
            correct = ans.escalated
        else:
            text = normalize(ans.text)
            correct = not ans.escalated and all(any(v in text for v in k.split("~")) for k in keywords)

        results.append({
            "categorie": row["categorie"],
            "question": row["question"],
            "requete_reformulee": ans.search_query or "",
            "attendu": "escalade" if expected_escalation else " + ".join(keywords),
            "obtenu": f"ESCALADE ({ans.reason})" if ans.escalated else ans.text,
            "correct": "oui" if correct else "non",
            "appel_llm": "oui" if ans.llm_called else "non",
            "latence_s": ans.latency_s,
        })
        print(f"[{'OK ' if correct else 'KO '}] {row['question']}")

    with RESULTS.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(results[0]), delimiter=";")
        writer.writeheader()
        writer.writerows(results)

    n = len(results)
    ok = sum(r["correct"] == "oui" for r in results)
    avg = sum(r["latence_s"] for r in results) / n
    print(f"\nRésultat : {ok}/{n} correct ({ok / n:.0%})")
    print(f"Temps moyen par question : {avg:.1f} s")
    for cat in sorted({r["categorie"] for r in results}):
        sub = [r for r in results if r["categorie"] == cat]
        print(f"  - {cat} : {sum(r['correct'] == 'oui' for r in sub)}/{len(sub)}")
    print(f"Détail : {RESULTS}")
    save_history("complete", f"{ok}/{n} ({ok / n:.0%})", f"latence moyenne {avg:.1f} s")


if __name__ == "__main__":
    evaluate_search() if "--recherche" in sys.argv else evaluate_full()
