"""Recherche par mots-clés (BM25) et fusion de classements (RRF). Déterministe, sans IA.

Pourquoi ? Les embeddings captent le sens mais ratent parfois les mots exacts
(« duplicata », « semestre 1 », « rattrapage »). BM25 fait l'inverse. En fusionnant les
deux classements, on garde le meilleur des deux.
"""
import math
import re
import unicodedata
from collections import Counter

# Mots trop fréquents pour aider la recherche
STOPWORDS = set("""
a au aux avec ce ces cet cette d dans de des du elle en est et etre eux il ils je l la le les leur
lui ma mais me meme mes moi mon ne nos notre nous on ou par pas pour qu que qui sa se ses son sur
ta te tes toi ton tu un une vos votre vous y c j m n s t peut peux puis faut quel quelle quels
quelles combien comment quand ou est-ce dois doit sont ai as avez the of to is what how for in
""".split())


def strip_accents(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def tokenize(text: str) -> list[str]:
    """Minuscules, sans accents, sans mots vides ; pluriel simple ramené au singulier."""
    words = re.findall(r"[a-z0-9]+", strip_accents(text.lower()))
    tokens = []
    for w in words:
        if w in STOPWORDS or (len(w) < 2 and not w.isdigit()):
            continue
        if len(w) > 3 and w.endswith("s") and not w.isdigit():
            w = w[:-1]
        tokens.append(w)
    return tokens


class BM25:
    """Implémentation classique d'Okapi BM25 (k1 = 1,5 ; b = 0,75)."""

    def __init__(self, documents: list[str], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.docs = [Counter(tokenize(d)) for d in documents]
        self.lengths = [sum(c.values()) for c in self.docs]
        self.avg_len = (sum(self.lengths) / len(self.lengths)) if self.docs else 0.0
        df = Counter(term for doc in self.docs for term in doc)
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def scores(self, query: str) -> list[float]:
        terms = tokenize(query)
        out = []
        for doc, length in zip(self.docs, self.lengths):
            s = 0.0
            for t in terms:
                tf = doc.get(t, 0)
                if tf:
                    norm = tf + self.k1 * (1 - self.b + self.b * length / (self.avg_len or 1))
                    s += self.idf[t] * tf * (self.k1 + 1) / norm
            out.append(s)
        return out

    def top(self, query: str, n: int) -> list[int]:
        """Indices des n meilleurs documents (uniquement ceux qui partagent au moins un mot)."""
        scores = self.scores(query)
        ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
        return [i for i in ranked[:n] if scores[i] > 0]


def reciprocal_rank_fusion(rankings: list[list[str]], k: int = 60) -> list[str]:
    """Fusionne plusieurs classements : score(d) = somme de 1 / (k + rang de d)."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, doc_id in enumerate(ranking, start=1):
            scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k + rank)
    return sorted(scores, key=scores.get, reverse=True)
