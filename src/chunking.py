"""Étape 2 : découpage des documents en extraits (chunks). Déterministe.

Deux stratégies (variable CHUNKING) :
- "fixed"    : morceaux de taille fixe, quel que soit le contenu (simple, mais peut couper
               une règle en deux ou mélanger deux sujets dans un même extrait) ;
- "sections" : un extrait par unité logique (article, question de FAQ, section numérotée),
               précédé de son contexte : « Règlement des études > TITRE III > Article 6 ».
"""
import re
from dataclasses import dataclass
from itertools import groupby

from .config import CHUNK_OVERLAP, CHUNK_SIZE, CHUNKING, SECTION_MAX_CHARS
from .ingestion import Document


@dataclass
class Chunk:
    id: str
    text: str
    source: str
    page: int | None
    section: str = ""


# ---------------------------------------------------------------------------
# Découpage à taille fixe
# ---------------------------------------------------------------------------
def split_text(text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """Découpe un texte en morceaux de `size` caractères au plus, avec chevauchement.

    On essaie de couper sur une fin de paragraphe ou de phrase pour ne pas
    casser une règle en deux.
    """
    if overlap >= size:
        raise ValueError("overlap doit être strictement inférieur à size")
    text = text.strip()
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            cut = max(text.rfind("\n\n", start, end), text.rfind(". ", start, end))
            if cut > start + size // 2:
                end = cut + 1
        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return chunks


def _chunk_fixed(documents: list[Document]) -> list[Chunk]:
    chunks: list[Chunk] = []
    for doc in documents:
        for i, piece in enumerate(split_text(doc.text)):
            chunks.append(Chunk(f"{doc.source}::p{doc.page or 0}::c{i}", piece, doc.source, doc.page))
    return chunks


# ---------------------------------------------------------------------------
# Découpage par sections
# ---------------------------------------------------------------------------
# Repérage des titres. À ADAPTER aux conventions de vos documents (c'est l'un des points
# à modifier lors d'un transfert vers une autre organisation).
# Niveau 0 : grandes parties (« TITRE II - ASSIDUITÉ », bandeaux en majuscules de la FAQ)
LEVEL0_RE = re.compile(r"^TITRE\s+[IVXLC]+\b")
# Niveau 1 : unités de réponse (article, question de FAQ, section numérotée...)
LEVEL1_RE = re.compile(
    r"^(Article\s+\d+\b"            # Article 6 - Session de rattrapage
    r"|Préambule$"
    r"|Q\.\s"                       # Q. J'ai perdu ma carte étudiante, que faire ?
    r"|\d{1,2}\.\s+[A-ZÀ-Ö]"        # 3. Pendant l'épreuve
    r"|Semestre\s+\d+$"             # Semestre 1 (calendrier)
    r"|Stage de fin d'études$"
    r"|Remarques$)"
)


def _is_caps_banner(line: str) -> bool:
    """Bandeau en majuscules de plusieurs mots (« DOCUMENTS ADMINISTRATIFS »)."""
    return len(line) >= 12 and len(line.split()) >= 2 and line == line.upper() and any(c.isalpha() for c in line)


def heading_level(line: str) -> int | None:
    if LEVEL0_RE.match(line) or _is_caps_banner(line):
        return 0
    if LEVEL1_RE.match(line):
        return 1
    return None


# Sommaire : il répète tous les titres et fausserait le découpage -> ignoré jusqu'à la fin de sa page
TOC_START_RE = re.compile(r"^(Sommaire|Table des matières)$", re.IGNORECASE)
TOC_LINE_RE = re.compile(r"(\.\s?){5,}\s*\d*\s*$")  # « . . . . . . 3 »
HEADER_LINES = 3  # premières lignes du document (logo, nom de l'établissement) : jamais des titres


def split_sections(lines: list[tuple[str, int | None]]) -> list[dict]:
    """Regroupe des lignes (texte, page) en sections délimitées par les titres."""
    sections: list[dict] = []
    current = {"part": "", "heading": "", "page": lines[0][1] if lines else None, "lines": []}
    toc_page = None
    for idx, (line, page) in enumerate(lines):
        line = line.strip()
        if TOC_START_RE.match(line):
            toc_page = page
            continue
        in_toc = toc_page is not None and page == toc_page  # attention : page vaut None pour .md/.txt
        if not line or in_toc or TOC_LINE_RE.search(line):
            continue
        level = heading_level(line) if idx >= HEADER_LINES else None
        if level is not None:
            if current["lines"]:
                sections.append(current)
            part = line if level == 0 else current["part"]
            current = {"part": part, "heading": line if level == 1 else "", "page": page, "lines": [line]}
        else:
            current["lines"].append(line)
    if current["lines"]:
        sections.append(current)
    # Une section réduite à son titre (bandeau suivi directement d'un article, entrée du
    # sommaire...) n'apporte rien seule : son titre est repris dans le contexte des suivantes.
    return [s for s in sections if len(s["lines"]) > 1 and len(" ".join(s["lines"])) >= 40]


def _chunk_sections(documents: list[Document]) -> list[Chunk]:
    chunks: list[Chunk] = []
    for source, pages in groupby(documents, key=lambda d: d.source):
        pages = list(pages)
        title = pages[0].title
        lines = [(line, p.page) for p in pages for line in p.text.splitlines()]
        for s_idx, sec in enumerate(split_sections(lines)):
            label = sec["heading"] or sec["part"] or "Début du document"
            context = " > ".join(x for x in [title, sec["part"], sec["heading"]] if x)
            body = "\n".join(sec["lines"])
            pieces = [body] if len(body) <= SECTION_MAX_CHARS else split_text(body, SECTION_MAX_CHARS, 150)
            for p_idx, piece in enumerate(pieces):
                chunks.append(Chunk(
                    id=f"{source}::s{s_idx}::c{p_idx}",
                    # Le contexte en tête d'extrait aide la recherche ET le LLM
                    text=f"[{context}]\n{piece}",
                    source=source, page=sec["page"], section=label,
                ))
    return chunks


def chunk_documents(documents: list[Document]) -> list[Chunk]:
    if CHUNKING == "sections":
        return _chunk_sections(documents)
    if CHUNKING == "fixed":
        return _chunk_fixed(documents)
    raise ValueError(f"CHUNKING inconnu : {CHUNKING!r} (choix : sections, fixed)")
