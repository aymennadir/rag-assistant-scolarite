from src.prompts import NO_ANSWER_TOKEN
from src.validator import check_answer, check_retrieval, extract_citations


def test_retrieval_sous_le_seuil_escalade():
    assert not check_retrieval([0.1, 0.2], threshold=0.35).ok


def test_retrieval_au_dessus_du_seuil():
    assert check_retrieval([0.1, 0.6], threshold=0.35).ok


def test_retrieval_vide():
    assert not check_retrieval([]).ok


def test_reponse_valide():
    assert check_answer("L'inscription se termine le 15 octobre [1].", 4, "end_turn").ok


def test_reponse_je_ne_sais_pas():
    v = check_answer(NO_ANSWER_TOKEN, 4, "end_turn")
    assert not v.ok and "absente" in v.reason


def test_reponse_sans_citation():
    assert not check_answer("L'inscription se termine le 15 octobre.", 4, "end_turn").ok


def test_citation_inexistante():
    v = check_answer("Voir [7].", 4, "end_turn")
    assert not v.ok and "7" in v.reason


def test_refus_et_troncature():
    assert not check_answer("texte [1]", 4, "refusal").ok
    assert not check_answer("texte [1]", 4, "max_tokens").ok


def test_extract_citations():
    assert extract_citations("a [1] b [2][3] c [1]") == {1, 2, 3}


def test_citation_crochets_asiatiques():
    assert extract_citations("voir 【1】 et 【2】") == {1, 2}
    assert check_answer("Non, vous êtes défaillant【1】.", 4, "end_turn").ok


def test_citation_format_gpt_oss_avec_lignes():
    from src.validator import normalize_citations
    text = "défaillant[1†L4-L7][3†L1-L4]."
    assert extract_citations(text) == {1, 3}
    assert normalize_citations(text) == "défaillant[1][3]."
    assert normalize_citations("voir 【2】") == "voir [2]"
