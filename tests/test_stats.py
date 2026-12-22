"""Journal des questions (statistiques du secrétariat)."""
from src.stats import load_questions, log_question, question_key


def test_journal_des_questions(tmp_path):
    f = tmp_path / "questions.csv"
    log_question("Combien coûte  l'inscription ?", None, False, None, None, 3.456,
                 ["faq_scolarite.pdf", "faq_scolarite.pdf", "reglement_des_etudes.pdf"], f)
    log_question("Menu du restaurant ?", "Quel est le menu ?", True, "information absente", "A3F9KX", 1.2, [], f)
    rows = load_questions(f)
    assert [r["reponse_directe"] for r in rows] == ["oui", "non"]
    assert rows[0]["question"] == "Combien coûte l'inscription ?"        # espaces normalisés
    assert rows[0]["documents_cites"] == "faq_scolarite.pdf | reglement_des_etudes.pdf"  # sans doublon
    assert rows[0]["latence_s"] == "3.46"
    assert rows[1]["ticket"] == "A3F9KX" and rows[1]["question_comprise"] == "Quel est le menu ?"
    assert not (tmp_path / "questions.csv.lock").exists()
    assert f.read_bytes().count(b"\xef\xbb\xbf") == 1  # un seul BOM (ouverture correcte dans Excel)


def test_regroupement_des_questions():
    assert question_key("Combien coûte l'inscription ?") == question_key("combien coute l inscription")
    assert question_key("Stage ?") != question_key("Examen ?")


def test_journal_absent(tmp_path):
    assert load_questions(tmp_path / "rien.csv") == []


def test_tri_enregistre_et_migration(tmp_path):
    """Ancien fichier sans colonne « exclue » : complété ; le tri du secrétariat est enregistré."""
    import csv
    from src.stats import FIELDS, set_exclusions
    f = tmp_path / "questions.csv"
    old = [k for k in FIELDS if k != "exclue"]
    with f.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=old, delimiter=";"); w.writeheader()
        w.writerow({k: "" for k in old} | {"date": "2026-12-15T10:00:00", "question": "merci"})
    log_question("Combien coûte l'inscription ?", None, False, None, None, 2.0, [], f)
    rows = load_questions(f)
    assert [r["question"] for r in rows] == ["merci", "Combien coûte l'inscription ?"]
    assert set_exclusions([(0, "2026-12-15T10:00:00", "merci", True),
                           (1, "date-inconnue", "Combien coûte l'inscription ?", False)], f) == 1
    rows = load_questions(f)
    assert rows[0]["exclue"] == "non" and rows[1]["exclue"] == ""  # la 2e ligne ne correspond pas
