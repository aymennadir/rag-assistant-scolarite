"""Humain dans la boucle : demandes transmises au secrétariat (tickets) et base de connaissances.

1. escalate()               : l'assistant transmet une question et crée un ticket (ex. « A3F9KX »).
2. attach_email()           : l'étudiant peut laisser son e-mail pour être prévenu (facultatif).
3. answer_escalation()      : le secrétariat répond ; l'étudiant consulte la réponse avec son
                              ticket (onglet « Mes demandes ») ou la reçoit par e-mail.
4. add_to_knowledge_base()  : si le secrétariat le décide, la réponse est ajoutée à
                              data/raw/faq_secretariat.md : l'assistant saura répondre la prochaine fois.

L'e-mail de l'étudiant n'est jamais transmis à l'IA : il reste dans ce fichier.
"""
import csv
import os
import re
import secrets
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path

from .config import ESCALATION_FILE, KNOWLEDGE_FILE

# question : question telle que l'assistant l'a comprise (complétée grâce à la conversation),
#            utilisée pour la base de connaissances ; message_etudiant : texte exact de l'étudiant.
FIELDS = ["ticket", "date", "question", "raison", "brouillon_ia", "email_etudiant",
          "traite_par", "reponse_humaine", "date_reponse", "email_envoye", "message_etudiant"]
TICKET_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # sans 0/O ni 1/I, faciles à confondre
TICKET_LENGTH = 6
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")

# L'application des étudiants et celle du secrétariat sont deux processus distincts qui
# partagent ces fichiers : chaque lecture-modification-écriture est protégée par un verrou
# (entre threads ET entre processus), et l'écriture est atomique (pas de fichier à moitié écrit).
_THREAD_LOCK = threading.RLock()
_depth: dict[Path, int] = {}
LOCK_TIMEOUT_S = 10.0
STALE_LOCK_S = 30.0  # verrou laissé par un processus arrêté brutalement


class _Locked:
    """Verrou réentrant : threading.RLock + fichier « .lock » créé de façon exclusive."""

    def __init__(self, path: Path):
        self.lock_file = path.with_name(path.name + ".lock")

    def __enter__(self):
        _THREAD_LOCK.acquire()
        try:
            if _depth.get(self.lock_file, 0) == 0:
                self._acquire_file()
            _depth[self.lock_file] = _depth.get(self.lock_file, 0) + 1
        except BaseException:
            _THREAD_LOCK.release()
            raise
        return self

    def __exit__(self, *exc):
        try:
            _depth[self.lock_file] -= 1
            if _depth[self.lock_file] == 0:
                del _depth[self.lock_file]
                self.lock_file.unlink(missing_ok=True)
        finally:
            _THREAD_LOCK.release()

    def _acquire_file(self) -> None:
        self.lock_file.parent.mkdir(parents=True, exist_ok=True)
        deadline = time.monotonic() + LOCK_TIMEOUT_S
        while True:
            try:
                fd = os.open(self.lock_file, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, str(os.getpid()).encode())
                os.close(fd)
                return
            except FileExistsError:
                try:
                    if time.time() - self.lock_file.stat().st_mtime > STALE_LOCK_S:
                        self.lock_file.unlink(missing_ok=True)
                        continue
                except FileNotFoundError:
                    continue
                if time.monotonic() > deadline:
                    raise TimeoutError(f"Fichier occupé : {self.lock_file.name}. Réessayez.")
                time.sleep(0.05)


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def normalize_ticket(ticket: str) -> str:
    return ticket.strip().lstrip("#").upper()


def is_valid_email(email: str) -> bool:
    return bool(EMAIL_RE.match(email.strip()))


# ---------------------------------------------------------------------------
# Lecture / écriture du fichier
# ---------------------------------------------------------------------------
def load_escalations(path: Path = ESCALATION_FILE) -> list[dict]:
    """Toutes les demandes, avec toutes les colonnes (les anciens fichiers sont complétés)."""
    with _Locked(path):
        if not path.exists():
            return []
        with path.open(encoding="utf-8-sig", newline="") as f:
            rows = [{k: (row.get(k) or "") for k in FIELDS} for row in csv.DictReader(f, delimiter=";")]
        # Fichier créé avant l'ajout des tickets : chaque demande reçoit un ticket
        taken = {r["ticket"] for r in rows if r["ticket"]}
        changed = False
        for r in rows:
            if not r["ticket"]:
                r["ticket"] = _new_ticket(taken)
                taken.add(r["ticket"])
                changed = True
        if changed:
            _write(rows, path)
        return rows


def _write(rows: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        # utf-8-sig : le fichier s'ouvre correctement dans Excel (accents)
        with os.fdopen(fd, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS, delimiter=";")
            writer.writeheader()
            writer.writerows(rows)
        os.replace(tmp, path)  # remplacement atomique
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _new_ticket(taken: set[str]) -> str:
    while True:
        ticket = "".join(secrets.choice(TICKET_ALPHABET) for _ in range(TICKET_LENGTH))
        if ticket not in taken:
            return ticket


def _update(ticket: str, changes: dict, path: Path) -> dict:
    with _Locked(path):
        rows = load_escalations(path)
        ticket = normalize_ticket(ticket)
        for row in rows:
            if row["ticket"] == ticket:
                row.update(changes)
                _write(rows, path)
                return row
        raise KeyError(f"Demande #{ticket} introuvable.")


# ---------------------------------------------------------------------------
# Opérations
# ---------------------------------------------------------------------------
def escalate(question: str, reason: str, draft: str = "", path: Path = ESCALATION_FILE,
             message: str = "") -> str:
    """Transmet une question au secrétariat. Renvoie le numéro de ticket.

    message : texte exact de l'étudiant, s'il diffère de la question comprise."""
    with _Locked(path):
        rows = load_escalations(path)
        ticket = _new_ticket({r["ticket"] for r in rows})
        rows.append({**{k: "" for k in FIELDS}, "ticket": ticket, "date": _now(),
                     "question": question, "raison": reason, "brouillon_ia": draft,
                     "message_etudiant": message or question})
        _write(rows, path)
        return ticket


def find_by_ticket(ticket: str, path: Path = ESCALATION_FILE) -> dict | None:
    ticket = normalize_ticket(ticket)
    return next((r for r in load_escalations(path) if r["ticket"] == ticket), None)


def attach_email(ticket: str, email: str, path: Path = ESCALATION_FILE) -> dict:
    """L'étudiant demande à être prévenu par e-mail (avec son consentement)."""
    email = email.strip()
    if not is_valid_email(email):
        raise ValueError("Adresse e-mail invalide.")
    return _update(ticket, {"email_etudiant": email}, path)


def answer_escalation(ticket: str, response: str, handled_by: str, path: Path = ESCALATION_FILE) -> dict:
    """Enregistre la réponse du secrétariat pour une demande."""
    if not response.strip():
        raise ValueError("La réponse est vide.")
    return _update(ticket, {"reponse_humaine": response.strip(),
                            "traite_par": handled_by.strip() or "Secrétariat",
                            "date_reponse": _now()}, path)


def set_email_status(ticket: str, status: str, path: Path = ESCALATION_FILE) -> dict:
    return _update(ticket, {"email_envoye": status}, path)


def add_to_knowledge_base(question: str, response: str, handled_by: str,
                          path: Path = KNOWLEDGE_FILE) -> None:
    """Ajoute une question / réponse validée par un humain, au format reconnu par le découpage
    par sections (une ligne « Q. … » = un extrait)."""
    with _Locked(path):
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_text(
                "# FAQ complémentaire du secrétariat\n"
                "Réponses rédigées et validées par le secrétariat pédagogique,\n"
                "à partir des questions que l'assistant n'avait pas pu traiter seul.\n",
                encoding="utf-8",
            )
        one_line = " ".join(question.split())
        if not one_line.endswith("?"):
            one_line += " ?"
        entry = (f"\nQ. {one_line}\n{response.strip()}\n"
                 f"(Réponse validée par {handled_by.strip() or 'le secrétariat'} "
                 f"le {datetime.now():%d/%m/%Y}.)\n")
        with path.open("a", encoding="utf-8") as f:
            f.write(entry)
