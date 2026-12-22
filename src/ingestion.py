"""Étape 1 du pipeline : lecture des documents sources (déterministe, sans IA)."""
import re
from dataclasses import dataclass
from pathlib import Path

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md"}


@dataclass
class Document:
    text: str
    source: str            # chemin relatif du fichier, affiché comme référence
    page: int | None = None
    title: str = ""        # titre du document (métadonnées PDF/DOCX, sinon nom du fichier)


def clean_text(text: str) -> str:
    """Supprime les espaces multiples et les lignes vides en excès."""
    text = text.replace("\r\n", "\n").replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _load_pdf(path: Path, source: str) -> list[Document]:
    from pypdf import PdfReader

    reader = PdfReader(path)
    title = (reader.metadata.title if reader.metadata else None) or _title_from_name(path)
    return [
        Document(clean_text(_page_text_without_margins(page)), source, i + 1, title)
        for i, page in enumerate(reader.pages)
    ]


def _title_from_name(path: Path) -> str:
    return path.stem.replace("_", " ").replace("-", " ").capitalize()


# En-têtes et pieds de page (nom de l'établissement, « Page 2 / 4 »...) se répètent sur
# chaque page et noient le contenu utile des extraits : on ignore le texte situé dans
# les marges haute et basse de la page.
PDF_MARGIN_PT = 1.8 * 72 / 2.54  # 1,8 cm en points PDF


def _page_text_without_margins(page) -> str:
    height = float(page.mediabox.height)
    parts: list[str] = []

    def visitor(text, cm, tm, font_dict, font_size):
        y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]  # position verticale réelle du texte
        if PDF_MARGIN_PT < y < height - PDF_MARGIN_PT:
            parts.append(text)

    page.extract_text(visitor_text=visitor)
    return "".join(parts)


def _load_docx(path: Path, source: str) -> list[Document]:
    import docx

    d = docx.Document(path)
    text = "\n".join(p.text for p in d.paragraphs)
    return [Document(clean_text(text), source, None, d.core_properties.title or _title_from_name(path))]


def _load_text(path: Path, source: str) -> list[Document]:
    return [Document(clean_text(path.read_text(encoding="utf-8")), source, None, _title_from_name(path))]


LOADERS = {".pdf": _load_pdf, ".docx": _load_docx, ".txt": _load_text, ".md": _load_text}


def load_directory(directory: Path) -> list[Document]:
    """Charge tous les fichiers supportés d'un dossier (récursivement)."""
    documents: list[Document] = []
    for path in sorted(directory.rglob("*")):
        ext = path.suffix.lower()
        if not path.is_file() or ext not in SUPPORTED_EXTENSIONS or path.name.startswith("~$"):
            continue
        source = path.relative_to(directory).as_posix()
        docs = [d for d in LOADERS[ext](path, source) if d.text]
        if not docs:
            # Cas d'échec typique : PDF scanné (image), donc aucun texte extractible.
            print(f"[AVERTISSEMENT] Aucun texte extrait de {source} (PDF scanné ?) - ignoré.")
            continue
        documents.extend(docs)
    return documents
