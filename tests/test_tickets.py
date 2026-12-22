import csv
from email import message_from_bytes, policy

import pytest

from src import notifier
from src.escalation import (TICKET_ALPHABET, TICKET_LENGTH, answer_escalation, attach_email, escalate,
                            find_by_ticket, is_valid_email, load_escalations, set_email_status)


def test_ticket_format_et_unicite(tmp_path):
    queue = tmp_path / "q.csv"
    tickets = [escalate(f"Question {i}", "raison", path=queue) for i in range(40)]
    assert len(set(tickets)) == 40
    assert all(len(t) == TICKET_LENGTH and set(t) <= set(TICKET_ALPHABET) for t in tickets)
    assert not set("".join(tickets)) & set("0O1I")  # pas de caractères ambigus


def test_recherche_par_ticket_tolerante(tmp_path):
    queue = tmp_path / "q.csv"
    t = escalate("Où est la salle B12 ?", "information absente", path=queue)
    assert find_by_ticket(f"  #{t.lower()} ", queue)["question"] == "Où est la salle B12 ?"
    assert find_by_ticket("ZZZZZZ", queue) is None


def test_email_valide_obligatoire(tmp_path):
    queue = tmp_path / "q.csv"
    t = escalate("Question", "raison", path=queue)
    with pytest.raises(ValueError):
        attach_email(t, "pas-un-email", queue)
    attach_email(t, " etudiant@exemple.com ", queue)
    assert find_by_ticket(t, queue)["email_etudiant"] == "etudiant@exemple.com"
    assert is_valid_email("a.b@c.fr") and not is_valid_email("a@b")


def test_ticket_inconnu(tmp_path):
    queue = tmp_path / "q.csv"
    escalate("Question", "raison", path=queue)
    with pytest.raises(KeyError):
        answer_escalation("ZZZZZZ", "Réponse", "Secrétariat", queue)
    with pytest.raises(ValueError):
        answer_escalation(find_by_ticket(load_escalations(queue)[0]["ticket"], queue)["ticket"], "  ", "X", queue)


def test_migration_ancien_fichier_sans_ticket(tmp_path):
    """Un fichier créé par l'ancienne version (sans colonne ticket) est complété automatiquement."""
    queue = tmp_path / "q.csv"
    with queue.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["date", "question", "raison", "brouillon_ia", "traite_par", "reponse_humaine"])
        w.writerow(["2026-11-20T10:00:00", "Ancienne question", "information absente", "", "", ""])
    rows = load_escalations(queue)
    assert rows[0]["ticket"] and rows[0]["question"] == "Ancienne question"
    t = escalate("Nouvelle question", "raison", path=queue)  # le fichier reste cohérent
    assert [r["question"] for r in load_escalations(queue)] == ["Ancienne question", "Nouvelle question"]
    assert find_by_ticket(t, queue)["date"]


def test_email_mode_demo(tmp_path, monkeypatch):
    monkeypatch.setattr(notifier, "smtp_configured", lambda: False)
    result = notifier.send_answer_email("etudiant@exemple.com", "A3F9KX", "Où est la salle B12 ?",
                                        "Au 1er étage du bâtiment B.", "Mme Dupont", outbox=tmp_path)
    assert result.ok and result.mode == "demo"
    msg = message_from_bytes((tmp_path / "A3F9KX.eml").read_bytes(), policy=policy.default)
    assert msg["To"] == "etudiant@exemple.com" and "A3F9KX" in msg["Subject"]
    assert "Au 1er étage du bâtiment B." in msg.get_body(("plain",)).get_content()


def test_statut_et_masquage(tmp_path):
    queue = tmp_path / "q.csv"
    t = escalate("Question", "raison", path=queue)
    set_email_status(t, "démo", queue)
    assert find_by_ticket(t, queue)["email_envoye"] == "démo"
    assert notifier.mask_email("aymen.nadir@exemple.com") == "a***@exemple.com"


def test_message_exact_de_l_etudiant(tmp_path):
    """Le secrétariat voit le message tapé par l'étudiant, pas seulement la question reformulée."""
    queue = tmp_path / "q.csv"
    t = escalate("Pourquoi la réponse sur la faute est-elle fausse ?", "information absente",
                 path=queue, message="votre reponse est mauvaise")
    row = find_by_ticket(t, queue)
    assert row["message_etudiant"] == "votre reponse est mauvaise"
    assert row["question"].startswith("Pourquoi")
    t2 = escalate("Où est la salle B12 ?", "raison", path=queue)
    assert find_by_ticket(t2, queue)["message_etudiant"] == "Où est la salle B12 ?"
