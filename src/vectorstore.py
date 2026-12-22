"""Étape 3 : base vectorielle ChromaDB (locale, gratuite).

Les embeddings sont calculés par src/embeddings.py puis fournis à ChromaDB, ce qui permet
d'utiliser n'importe quel modèle sentence-transformers (y compris ceux à préfixes, comme E5).
"""
from functools import lru_cache

import chromadb

from .chunking import Chunk
from .config import CHROMA_DIR, CHUNKING, COLLECTION_NAME, EMBEDDING_MODEL
from .embeddings import get_embedder


@lru_cache(maxsize=1)
def _client():
    CHROMA_DIR.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(path=str(CHROMA_DIR))


def get_collection():
    return _client().get_or_create_collection(
        name=COLLECTION_NAME,
        embedding_function=None,  # embeddings fournis explicitement
        metadata={"hnsw:space": "cosine"},  # distance cosinus -> similarité = 1 - distance
    )


def index_info() -> dict:
    """Paramètres avec lesquels l'index actuel a été construit."""
    return dict(get_collection().metadata or {})


def check_index_matches_config() -> None:
    info = index_info()
    built_with = info.get("embedding_model")
    if built_with and built_with != EMBEDDING_MODEL:
        raise RuntimeError(
            f"L'index a été construit avec {built_with} mais la configuration utilise "
            f"{EMBEDDING_MODEL}. Relancez `python -m scripts.build_index`."
        )


def reset_collection():
    """Supprime l'index existant (à utiliser quand les documents ou les réglages changent)."""
    client = _client()
    if COLLECTION_NAME in [getattr(c, "name", c) for c in client.list_collections()]:
        client.delete_collection(COLLECTION_NAME)
    return _client().create_collection(
        name=COLLECTION_NAME,
        embedding_function=None,
        metadata={"hnsw:space": "cosine", "embedding_model": EMBEDDING_MODEL, "chunking": CHUNKING},
    )


def index_chunks(chunks: list[Chunk], batch_size: int = 64) -> int:
    collection = reset_collection()
    embedder = get_embedder()
    for i in range(0, len(chunks), batch_size):
        batch = chunks[i : i + batch_size]
        collection.add(
            ids=[c.id for c in batch],
            documents=[c.text for c in batch],
            embeddings=embedder.embed_passages([c.text for c in batch]),
            metadatas=[{"source": c.source, "page": c.page or 0, "section": c.section} for c in batch],
        )
    return collection.count()
