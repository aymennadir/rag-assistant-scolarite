import pytest

from src.chunking import split_text
from src.ingestion import clean_text


def test_texte_court_un_seul_extrait():
    assert split_text("Bonjour.", size=100, overlap=10) == ["Bonjour."]


def test_aucun_extrait_ne_depasse_la_taille():
    text = "Une phrase de test assez longue. " * 100
    chunks = split_text(text, size=200, overlap=50)
    assert len(chunks) > 1
    assert all(len(c) <= 200 for c in chunks)


def test_chevauchement_entre_extraits():
    text = "".join(f"Phrase numero {i}. " for i in range(60))
    chunks = split_text(text, size=150, overlap=40)
    # La fin d'un extrait se retrouve au début du suivant
    assert chunks[0][-20:].strip() in chunks[1]


def test_overlap_invalide():
    with pytest.raises(ValueError):
        split_text("abc", size=10, overlap=10)


def test_texte_vide():
    assert split_text("   ", size=100, overlap=10) == []


def test_clean_text():
    assert clean_text("a  \t b\r\n\n\n\nc\xa0d") == "a b\n\nc d"


def test_decoupage_par_sections():
    from src.chunking import split_sections

    lines = [(x, 1) for x in [
        "IS", "INSTITUT SUPÉRIEUR EXEMPLE", "Règlement des études",
        "Sommaire",                               # sommaire : ignoré jusqu'à la fin de la page
        "Article 1 - Inscription", " . . . . . . . . 2",
    ]] + [(x, 2) for x in [
        "TITRE I - INSCRIPTION",
        "Article 1 - Inscription",
        "L'inscription se fait entre le 1er septembre et le 15 octobre.",
        "Article 2 - Droits",
        "Les droits d'inscription s'élèvent à 250 euros.",
    ]]
    sections = split_sections(lines)
    # 1re section = bloc d'en-tête du document ; le sommaire n'a créé aucune section
    assert [s["heading"] for s in sections] == ["", "Article 1 - Inscription", "Article 2 - Droits"]
    assert sections[0]["part"] == ""  # le nom de l'établissement n'est pas pris pour une partie
    assert all(s["part"] == "TITRE I - INSCRIPTION" for s in sections[1:])
    assert sections[1]["page"] == 2


def test_heading_level():
    from src.chunking import heading_level

    assert heading_level("TITRE III - ÉVALUATION") == 0
    assert heading_level("DOCUMENTS ADMINISTRATIFS") == 0
    assert heading_level("Article 6 - Session de rattrapage") == 1
    assert heading_level("Q. J'ai perdu ma carte étudiante, que faire ?") == 1
    assert heading_level("La session de rattrapage a lieu en juin.") is None
