"""Étape 6 : validations déterministes avant d'afficher une réponse.

Ce module ne fait PAS appel à l'IA : ce sont des règles simples et vérifiables
qui décident si la réponse est montrée ou transmise à un humain (HITL).
"""
import re
from dataclasses import dataclass

from .config import SIMILARITY_THRESHOLD
from .prompts import NO_ANSWER_TOKEN

# Accepte [1] et les variantes produites par certains modèles (ex. gpt-oss) :
# 【1】, [1†L4-L7], 【1†source】
CITATION_RE = re.compile(r"[\[【](\d+)(?:†[^\]】]*)?[\]】]")


def normalize_citations(text: str) -> str:
    """Réécrit toutes les variantes de citation au format simple [n]."""
    return CITATION_RE.sub(lambda m: f"[{m.group(1)}]", text)


@dataclass
class Validation:
    ok: bool
    reason: str | None = None


def check_retrieval(scores: list[float], threshold: float = SIMILARITY_THRESHOLD) -> Validation:
    """Avant le LLM : les documents contiennent-ils quelque chose de pertinent ?"""
    if not scores:
        return Validation(False, "aucun extrait trouvé")
    best = max(scores)
    if best < threshold:
        return Validation(False, f"pertinence trop faible ({best:.2f} < {threshold:.2f})")
    return Validation(True)


def extract_citations(text: str) -> set[int]:
    return {int(n) for n in CITATION_RE.findall(text)}


def check_answer(text: str, n_sources: int, stop_reason: str | None) -> Validation:
    """Après le LLM : la réponse est-elle exploitable et sourcée ?"""
    if stop_reason == "refusal":
        return Validation(False, "requête refusée par le modèle")
    if stop_reason == "max_tokens":
        return Validation(False, "réponse tronquée")
    if not text or NO_ANSWER_TOKEN in text:
        return Validation(False, "information absente des documents")
    citations = extract_citations(text)
    if not citations:
        return Validation(False, "réponse sans citation de source")
    invalid = citations - set(range(1, n_sources + 1))
    if invalid:
        return Validation(False, f"citation vers une source inexistante {sorted(invalid)}")
    return Validation(True)
