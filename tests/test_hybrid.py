from src.hybrid import BM25, reciprocal_rank_fusion, tokenize


def test_tokenize_sans_accents_ni_mots_vides():
    assert tokenize("Combien coûte un duplicata de carte étudiante ?") == ["coute", "duplicata", "carte", "etudiante"]


def test_tokenize_pluriel_simple():
    assert tokenize("les absences") == ["absence"]


def test_bm25_trouve_le_mot_exact():
    docs = [
        "Le stage dure entre 8 et 12 semaines.",
        "Le duplicata de la carte étudiante coûte 10 euros.",
        "La session de rattrapage a lieu en juin.",
    ]
    bm25 = BM25(docs)
    assert bm25.top("duplicata carte", 3)[0] == 1
    assert bm25.top("menu restaurant", 3) == []  # aucun mot en commun -> aucun résultat


def test_rrf_favorise_les_documents_bien_classes_partout():
    fused = reciprocal_rank_fusion([["a", "b", "c"], ["b", "a", "d"], ["b", "c"]])
    assert fused[0] == "b"
    assert set(fused) == {"a", "b", "c", "d"}
