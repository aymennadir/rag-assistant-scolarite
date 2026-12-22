"""Calcul des embeddings (vecteurs de sens) avec un modèle local sentence-transformers.

Certains modèles (famille E5 : intfloat/multilingual-e5-*) ont été entraînés avec des
préfixes différents pour les questions et pour les passages : on les ajoute ici.
"""
import threading

from .config import EMBEDDING_MODEL


class Embedder:
    def __init__(self, model_name: str):
        from sentence_transformers import SentenceTransformer

        self.model_name = model_name
        try:  # modèle déjà téléchargé : chargement sans connexion (plus rapide, pas d'appel réseau)
            self.model = SentenceTransformer(model_name, local_files_only=True)
        except Exception:  # premier lancement : téléchargement depuis Hugging Face
            self.model = SentenceTransformer(model_name)
        is_e5 = "e5" in model_name.lower()
        self.query_prefix = "query: " if is_e5 else ""
        self.passage_prefix = "passage: " if is_e5 else ""

    def _encode(self, texts: list[str]) -> list[list[float]]:
        # Vecteurs normalisés : le produit scalaire est alors égal à la similarité cosinus.
        return self.model.encode(texts, normalize_embeddings=True, batch_size=32).tolist()

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        return self._encode([self.passage_prefix + t for t in texts])

    def embed_query(self, text: str) -> list[float]:
        return self._encode([self.query_prefix + text])[0]


_embedder: Embedder | None = None
_lock = threading.Lock()


def get_embedder() -> Embedder:
    """Modèle chargé une seule fois, même si plusieurs threads le demandent en même temps
    (chargement en arrière-plan au démarrage de l'interface + première question)."""
    global _embedder
    if _embedder is None:
        with _lock:
            if _embedder is None:
                _embedder = Embedder(EMBEDDING_MODEL)
    return _embedder


def preload_in_background() -> threading.Thread:
    """Lance le chargement du modèle sans bloquer l'affichage de l'interface."""
    thread = threading.Thread(target=get_embedder, name="chargement-embeddings", daemon=True)
    thread.start()
    return thread
