"""Deux applications (étudiants, secrétariat) partagent les mêmes fichiers."""
import os
import threading
import time

import pytest

from src import escalation, indexer
from src.escalation import answer_escalation, attach_email, escalate, find_by_ticket, load_escalations


def test_verrou_libere_apres_chaque_operation(tmp_path):
    queue = tmp_path / "q.csv"
    t = escalate("Question", "raison", path=queue)
    attach_email(t, "a@b.fr", queue)
    answer_escalation(t, "Réponse", "Secrétariat", queue)
    assert not (tmp_path / "q.csv.lock").exists()


def test_verrou_d_un_autre_processus_respecte(tmp_path, monkeypatch):
    """Tant que l'autre processus tient le verrou, on attend ; au-delà du délai : erreur claire."""
    queue = tmp_path / "q.csv"
    escalate("Question", "raison", path=queue)
    lock = tmp_path / "q.csv.lock"
    lock.write_text("12345")  # verrou tenu par « l'autre application »
    monkeypatch.setattr(escalation, "LOCK_TIMEOUT_S", 0.3)
    with pytest.raises(TimeoutError):
        escalate("Autre question", "raison", path=queue)
    lock.unlink()
    escalate("Autre question", "raison", path=queue)
    assert len(load_escalations(queue)) == 2


def test_verrou_abandonne_ignore(tmp_path):
    """Verrou laissé par une application arrêtée brutalement : il est ignoré après 30 s."""
    queue = tmp_path / "q.csv"
    lock = tmp_path / "q.csv.lock"
    lock.write_text("12345")
    old = time.time() - escalation.STALE_LOCK_S - 5
    os.utime(lock, (old, old))
    t = escalate("Question", "raison", path=queue)
    assert find_by_ticket(t, queue) and not lock.exists()


def test_pas_de_mise_a_jour_perdue(tmp_path):
    """Écritures simultanées (e-mail de l'étudiant + réponse du secrétariat) : rien n'est perdu."""
    queue = tmp_path / "q.csv"
    tickets = [escalate(f"Q{i}", "raison", path=queue) for i in range(10)]

    def student():
        for t in tickets:
            attach_email(t, f"{t.lower()}@exemple.com", queue)

    def staff():
        for t in tickets:
            answer_escalation(t, f"Réponse {t}", "Secrétariat", queue)

    threads = [threading.Thread(target=student), threading.Thread(target=staff)]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    for t in tickets:
        row = find_by_ticket(t, queue)
        assert row["email_etudiant"] == f"{t.lower()}@exemple.com"
        assert row["reponse_humaine"] == f"Réponse {t}"


def _student_process(queue, tickets):
    for t in tickets:
        attach_email(t, f"{t.lower()}@exemple.com", queue)


def _staff_process(queue, tickets):
    for t in tickets:
        answer_escalation(t, f"Réponse {t}", "Secrétariat", queue)


def test_deux_processus_sans_mise_a_jour_perdue(tmp_path):
    """Comme en vrai : deux processus Python distincts écrivent dans le même fichier."""
    import multiprocessing as mp
    queue = tmp_path / "q.csv"
    tickets = [escalate(f"Q{i}", "raison", path=queue) for i in range(15)]
    ctx = mp.get_context("spawn")
    procs = [ctx.Process(target=_student_process, args=(queue, tickets)),
             ctx.Process(target=_staff_process, args=(queue, tickets))]
    for p in procs:
        p.start()
    for p in procs:
        p.join(timeout=120)
        assert p.exitcode == 0
    for t in tickets:
        row = find_by_ticket(t, queue)
        assert row["email_etudiant"] == f"{t.lower()}@exemple.com"
        assert row["reponse_humaine"] == f"Réponse {t}"


def test_signature_change_quand_la_base_est_enrichie(tmp_path):
    (tmp_path / "reglement.md").write_text("# Règlement\nArticle 1\nTexte.", encoding="utf-8")
    before = indexer.documents_signature(tmp_path)
    assert indexer.documents_signature(tmp_path) == before  # stable si rien ne change
    (tmp_path / "faq_secretariat.md").write_text("Q. Question ?\nRéponse.", encoding="utf-8")
    assert indexer.documents_signature(tmp_path) != before
    (tmp_path / "notes.xyz").write_text("ignoré", encoding="utf-8")  # format non indexé
    after = indexer.documents_signature(tmp_path)
    (tmp_path / "autre.xyz").write_text("ignoré", encoding="utf-8")
    assert indexer.documents_signature(tmp_path) == after
