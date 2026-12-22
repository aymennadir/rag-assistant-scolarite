"""Étape 4 : recherche des extraits les plus pertinents. Déterministe.

- Recherche sémantique : similarité cosinus entre embeddings (ChromaDB).
- Recherche hybride (HYBRID_SEARCH=true) : on ajoute un classement par mots-clés (BM25)
  et on fusionne les classements par Reciprocal Rank Fusion.
- Plusieurs requêtes possibles (question d'origine + question reformulée) : tous les
  classements sont fusionnés de la même façon.
"""
from dataclasses import dataclass

from .config import HYBRID_SEARCH, SEARCH_CANDIDATES, TOP_K
from .embeddings import get_embedder
from .hybrid import BM25, reciprocal_rank_fusion
from .vectorstore import check_index_matches_config, get_collection


@dataclass
class RetrievedChunk:
    text: str
    source: str
    page: int | None
    score: float       # similarité cosinus avec la question (1 = identique, 0 = sans rapport)
    section: str = ""  # ex. « Article 6 - Session de rattrapage » (découpage par sections)

    @property
    def reference(self) -> str:
        return f"{self.source}, p. {self.page}" if self.page else self.source


class _Corpus:
    """Copie en mémoire des extraits indexés, pour BM25 (reconstruite si l'index change)."""

    def __init__(self):
        self.key = None

    def load(self, collection) -> "_Corpus":
        # Une reconstruction crée une nouvelle collection (nouvel id) : la copie est alors
        # rechargée, même si le nombre d'extraits n'a pas changé.
        key = (str(collection.id), collection.count())
        if key != self.key:
            data = collection.get(include=["documents", "metadatas"])
            self.ids, self.texts, self.metas = data["ids"], data["documents"], data["metadatas"]
            self.bm25 = BM25(self.texts)
            self.key = key
        return self


_corpus = _Corpus()


def _cosine(query_emb: list[float], ids: list[str], collection) -> dict[str, float]:
    """Similarité cosinus pour des extraits trouvés uniquement par BM25."""
    if not ids:
        return {}
    data = collection.get(ids=ids, include=["embeddings"])
    return {i: float(sum(a * b for a, b in zip(query_emb, e)))
            for i, e in zip(data["ids"], data["embeddings"])}


def retrieve(question: str, k: int = TOP_K, queries: list[str] | None = None) -> list[RetrievedChunk]:
    collection = get_collection()
    if collection.count() == 0:
        raise RuntimeError("Index vide : lancez d'abord `python -m scripts.build_index`.")
    check_index_matches_config()
    corpus = _corpus.load(collection)
    embedder = get_embedder()
    n = min(SEARCH_CANDIDATES, collection.count())

    rankings: list[list[str]] = []
    cosine: dict[str, float] = {}
    query_embs = []
    for q in queries or [question]:
        emb = embedder.embed_query(q)
        query_embs.append(emb)
        res = collection.query(query_embeddings=[emb], n_results=n, include=["distances"])
        ids = res["ids"][0]
        rankings.append(ids)
        for i, dist in zip(ids, res["distances"][0]):
            cosine[i] = max(cosine.get(i, 0.0), 1 - dist)
        if HYBRID_SEARCH:
            rankings.append([corpus.ids[j] for j in corpus.bm25.top(q, n)])

    top_ids = reciprocal_rank_fusion(rankings)[:k]

    # Extraits trouvés seulement par BM25 : on calcule aussi leur similarité cosinus
    missing = [i for i in top_ids if i not in cosine]
    for emb in query_embs:
        for i, s in _cosine(emb, missing, collection).items():
            cosine[i] = max(cosine.get(i, 0.0), s)

    index = {doc_id: j for j, doc_id in enumerate(corpus.ids)}
    out = []
    for doc_id in top_ids:
        j = index[doc_id]
        meta = corpus.metas[j]
        out.append(RetrievedChunk(text=corpus.texts[j], source=meta["source"], page=meta.get("page") or None,
                                  score=cosine.get(doc_id, 0.0), section=meta.get("section", "")))
    return out
