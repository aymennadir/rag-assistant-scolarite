"""Construction de l'index (utilisé par scripts/build_index.py et par l'application des étudiants).

L'index est reconstruit automatiquement quand les documents de data/raw changent, par exemple
quand le secrétariat ajoute une réponse à la base de connaissances depuis son application.
Seule l'application des étudiants écrit dans ChromaDB : l'application du secrétariat se
contente de modifier data/raw/faq_secretariat.md.
"""
import hashlib
import threading
from dataclasses import dataclass
from pathlib import Path

from .chunking import chunk_documents
from .config import CHROMA_DIR, CHUNKING, EMBEDDING_MODEL, RAW_DIR
from .ingestion import SUPPORTED_EXTENSIONS, load_directory

SIGNATURE_FILE = CHROMA_DIR / "signature.txt"  # état des documents au moment de l'indexation
_REBUILD_LOCK = threading.RLock()  # réentrant : ensure_fresh_index appelle rebuild_index


@dataclass
class IndexReport:
    sources: list[str]
    chunks: int
    indexed: int


def source_files(directory: Path = RAW_DIR) -> list[Path]:
    """Documents pris en compte par l'index (mêmes règles que load_directory)."""
    return sorted(p for p in directory.rglob("*")
                  if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS
                  and not p.name.startswith("~$"))


def documents_signature(directory: Path = RAW_DIR) -> str:
    """Empreinte des documents (nom, taille, date) et des réglages qui changent l'index."""
    h = hashlib.sha256(f"{EMBEDDING_MODEL}|{CHUNKING}".encode())
    for p in source_files(directory):
        st = p.stat()
        h.update(f"|{p.relative_to(directory).as_posix()}:{st.st_size}:{st.st_mtime_ns}".encode())
    return h.hexdigest()


def index_is_stale() -> bool:
    try:
        return SIGNATURE_FILE.read_text(encoding="utf-8").strip() != documents_signature()
    except FileNotFoundError:
        return True


def rebuild_index() -> IndexReport:
    from .vectorstore import index_chunks  # import tardif : ChromaDB n'est chargé qu'ici

    with _REBUILD_LOCK:
        signature = documents_signature()  # calculée avant la lecture : un ajout pendant
        documents = load_directory(RAW_DIR)  # l'indexation déclenchera une nouvelle mise à jour
        if not documents:
            raise RuntimeError(f"Aucun document lisible dans {RAW_DIR}. Ajoutez des PDF/DOCX/TXT/MD.")
        chunks = chunk_documents(documents)
        report = IndexReport(sorted({d.source for d in documents}), len(chunks), index_chunks(chunks))
        SIGNATURE_FILE.parent.mkdir(parents=True, exist_ok=True)
        SIGNATURE_FILE.write_text(signature, encoding="utf-8")
        return report


def ensure_fresh_index() -> IndexReport | None:
    """Reconstruit l'index si les documents ont changé depuis la dernière indexation.

    Renvoie le rapport si une reconstruction a eu lieu, None sinon. Plusieurs sessions
    peuvent appeler cette fonction en même temps : une seule reconstruit.
    """
    if not index_is_stale():
        return None
    with _REBUILD_LOCK:
        if not index_is_stale():  # une autre session vient de le faire
            return None
        return rebuild_index()
