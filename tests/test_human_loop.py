from src.chunking import split_sections
from src.escalation import add_to_knowledge_base, answer_escalation, escalate, load_escalations
from src.feedback import feedback_summary, record_feedback
from src.prompts import build_condense_prompt


def test_reponse_du_secretariat(tmp_path):
    queue = tmp_path / "escalations.csv"
    t1 = escalate("Quel est le menu du restaurant ?", "information absente", path=queue)
    escalate("Où se trouve la salle B12 ?", "information absente", path=queue)
    answer_escalation(t1, "Le menu est affiché à l'entrée du restaurant.", "Mme Dupont", path=queue)
    rows = load_escalations(queue)
    assert rows[0]["reponse_humaine"] == "Le menu est affiché à l'entrée du restaurant."
    assert rows[0]["traite_par"] == "Mme Dupont"
    assert rows[0]["date_reponse"]
    assert rows[1]["reponse_humaine"] == ""  # l'autre question reste en attente


def test_ajout_a_la_base_de_connaissances_devient_un_extrait(tmp_path):
    kb = tmp_path / "faq_secretariat.md"
    add_to_knowledge_base("Quel est le menu du restaurant", "Le menu est affiché à l'entrée.", "Secrétariat", kb)
    add_to_knowledge_base("Où est la salle B12 ?", "Au 1er étage du bâtiment B.", "Secrétariat", kb)
    lines = [(line, None) for line in kb.read_text(encoding="utf-8").splitlines()]
    sections = [s for s in split_sections(lines) if s["heading"]]
    # chaque question validée devient un extrait autonome, reconnu par le découpage par sections
    assert [s["heading"] for s in sections] == ["Q. Quel est le menu du restaurant ?", "Q. Où est la salle B12 ?"]
    assert "Au 1er étage du bâtiment B." in sections[1]["lines"]


def test_avis_etudiants(tmp_path):
    f = tmp_path / "feedback.csv"
    record_feedback("Q1", "R1", ["Article 1 · p. 2"], positive=True, path=f)
    record_feedback("Q2", "R2", [], positive=False, path=f)
    record_feedback("Q3", "R3", [], positive=True, path=f)
    assert feedback_summary(f) == (2, 1)


def test_prompt_de_memoire():
    history = [("Quand ont lieu les examens du semestre 1 ?", "Du 11 au 22 janvier 2027 [1]." + "x" * 1000)]
    prompt = build_condense_prompt("Et pour le rattrapage ?", history)
    assert "Étudiant : Quand ont lieu les examens du semestre 1 ?" in prompt
    assert "<nouvelle_question>\nEt pour le rattrapage ?\n</nouvelle_question>" in prompt
    assert len(prompt) < 700  # les longues réponses sont tronquées
