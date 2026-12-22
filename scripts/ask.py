"""Pose une question en ligne de commande.

Usage :
    python -m scripts.ask "Quelle est la date limite d'inscription ?"
    python -m scripts.ask            (mode interactif)
"""
import sys

from src.pipeline import answer_question


def show(question: str) -> None:
    ans = answer_question(question)
    print(f"\n{ans.text}\n")
    if ans.escalated:
        print(f"-> Transmis à un humain (raison : {ans.reason})")
    else:
        print("Sources :")
        for i, s in enumerate(ans.sources, 1):
            print(f"  - {s.reference} (similarité {s.score:.2f})")
    print(f"[{ans.latency_s} s]")


def main() -> None:
    if len(sys.argv) > 1:
        show(" ".join(sys.argv[1:]))
        return
    print("Posez votre question (ligne vide pour quitter).")
    while question := input("\n> ").strip():
        show(question)


if __name__ == "__main__":
    main()
