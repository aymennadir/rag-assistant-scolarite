"""Avis des étudiants (pouce levé / baissé) sur chaque réponse, pour mesurer la satisfaction."""
import csv
from datetime import datetime
from pathlib import Path

from .config import FEEDBACK_FILE

FIELDS = ["date", "question", "reponse", "sources", "avis"]


def record_feedback(question: str, answer: str, sources: list[str], positive: bool,
                    path: Path = FEEDBACK_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    is_new = not path.exists()
    with path.open("a", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS, delimiter=";")
        if is_new:
            writer.writeheader()
        writer.writerow({
            "date": datetime.now().isoformat(timespec="seconds"),
            "question": question,
            "reponse": answer,
            "sources": " | ".join(sources),
            "avis": "positif" if positive else "negatif",
        })


def feedback_summary(path: Path = FEEDBACK_FILE) -> tuple[int, int]:
    """(nombre d'avis positifs, nombre d'avis négatifs)."""
    if not path.exists():
        return 0, 0
    with path.open(encoding="utf-8-sig", newline="") as f:
        votes = [row["avis"] for row in csv.DictReader(f, delimiter=";")]
    return votes.count("positif"), votes.count("negatif")
