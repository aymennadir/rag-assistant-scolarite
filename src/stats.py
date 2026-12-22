"""Journal des questions posées à l'assistant, pour les statistiques du secrétariat.

Une ligne par question : date, question, réponse directe ou transmise, raison, latence,
documents cités. Aucune donnée personnelle (l'e-mail éventuel reste dans escalations.csv).
Écrit par l'application des étudiants, lu (et nettoyé) par celle du secrétariat.

Nettoyage : les messages qui ne sont pas des questions (« votre réponse est mauvaise »,
« merci », « bonjour »…) sont repérés automatiquement et exclus des statistiques. Le
secrétariat peut corriger ce choix message par message (colonne « exclue » : oui / non ;
vide = choix automatique).
"""
import csv
import os
import re
import tempfile
import unicodedata
from datetime import datetime
from pathlib import Path

from .config import QUESTIONS_FILE
from .escalation import _Locked  # verrou commun aux deux applications
from .smalltalk import is_comment

FIELDS = ["date", "question", "question_comprise", "reponse_directe", "raison", "ticket",
          "latence_s", "documents_cites", "exclue"]

def _read(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return [{k: (row.get(k) or "") for k in FIELDS} for row in csv.DictReader(f, delimiter=";")]


def _header(path: Path) -> list[str]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return next(csv.reader(f, delimiter=";"), [])


def _write(rows: list[dict], path: Path) -> None:
    """Réécriture atomique (fichier temporaire puis remplacement)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS, delimiter=";")
            writer.writeheader()
            writer.writerows(rows)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def log_question(question: str, standalone: str | None, escalated: bool, reason: str | None,
                 ticket: str | None, latency_s: float, cited_sources: list[str],
                 path: Path = QUESTIONS_FILE) -> None:
    with _Locked(path):
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() and _header(path) != FIELDS:  # fichier d'une version précédente
            _write(_read(path), path)
        is_new = not path.exists()
        with path.open("a", newline="", encoding="utf-8-sig" if is_new else "utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS, delimiter=";")
            if is_new:
                writer.writeheader()
            writer.writerow({
                "date": datetime.now().isoformat(timespec="seconds"),
                "question": " ".join(question.split()),
                "question_comprise": " ".join((standalone or "").split()),
                "reponse_directe": "non" if escalated else "oui",
                "raison": reason or "",
                "ticket": ticket or "",
                "latence_s": f"{latency_s:.2f}",
                "documents_cites": " | ".join(dict.fromkeys(cited_sources)),
                "exclue": "",
            })


def load_questions(path: Path = QUESTIONS_FILE) -> list[dict]:
    if not path.exists():
        return []
    with _Locked(path):
        return _read(path)


def counts_in_stats(row: dict) -> bool:
    """Choix du secrétariat s'il existe, sinon choix automatique."""
    if row.get("exclue") == "oui":
        return False
    if row.get("exclue") == "non":
        return True
    return not is_comment(row["question"])


def set_exclusions(changes: list[tuple[int, str, str, bool]], path: Path = QUESTIONS_FILE) -> int:
    """Enregistre les choix du secrétariat : [(ligne, date, question, compter), ...].

    La date et la question servent de contrôle : si le fichier a changé entre-temps, la
    ligne n'est pas modifiée. Renvoie le nombre de lignes modifiées.
    """
    with _Locked(path):
        rows = _read(path)
        done = 0
        for i, date, question, counted in changes:
            if 0 <= i < len(rows) and rows[i]["date"] == date and rows[i]["question"] == question:
                rows[i]["exclue"] = "non" if counted else "oui"
                done += 1
        if done:
            _write(rows, path)
        return done


def question_key(question: str) -> str:
    """Clé de regroupement : « Combien coûte l'inscription ? » == « combien coute l inscription »."""
    text = unicodedata.normalize("NFKD", question.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(re.findall(r"[a-z0-9]+", text))
