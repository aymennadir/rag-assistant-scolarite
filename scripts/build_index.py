"""Construit l'index vectoriel à partir des documents de data/raw/.

Usage (depuis la racine du projet) :
    python -m scripts.build_index
À relancer chaque fois qu'un document est ajouté ou modifié.
"""
from src.indexer import rebuild_index


def main() -> None:
    try:
        report = rebuild_index()
    except RuntimeError as e:
        raise SystemExit(str(e))
    print(f"{len(report.sources)} fichier(s) chargé(s) : {', '.join(report.sources)}")
    print(f"{report.chunks} extrait(s) créé(s).")
    print(f"Index prêt : {report.indexed} extrait(s) indexé(s).")


if __name__ == "__main__":
    main()
