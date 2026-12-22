"""Orchestration complète :
question -> (mémoire) -> (reformulation) -> recherche -> validation -> LLM -> validation -> réponse."""
import time
from dataclasses import dataclass, field

from .config import HISTORY_TURNS, QUERY_REWRITE
from .escalation import escalate
from .generator import condense_question, generate_answer, rewrite_query
from .retriever import RetrievedChunk, retrieve
from .validator import check_answer, check_retrieval, extract_citations

HUMAN_MESSAGE = (
    "Je n'ai pas trouvé de réponse fiable dans les documents officiels. "
    "Votre question a été transmise au secrétariat, qui vous répondra directement."
)


@dataclass
class Answer:
    question: str
    text: str
    escalated: bool
    reason: str | None = None
    sources: list[RetrievedChunk] = field(default_factory=list)    # extraits cités
    retrieved: list[RetrievedChunk] = field(default_factory=list)  # tous les extraits trouvés
    llm_called: bool = False
    latency_s: float = 0.0
    search_query: str | None = None         # question reformulée utilisée pour la recherche
    standalone_question: str | None = None  # question de suivi réécrite grâce à la conversation
    ticket: str | None = None               # numéro de la demande transmise au secrétariat


def search(question: str) -> tuple[list[RetrievedChunk], str | None]:
    """Reformule (si activé) puis recherche avec la question d'origine ET la reformulation."""
    rewritten = rewrite_query(question) if QUERY_REWRITE else None
    queries = [question]
    if rewritten and rewritten.lower() != question.lower():
        queries.append(rewritten)
    return retrieve(question, queries=queries), rewritten


def answer_question(question: str, log_escalation: bool = True,
                    history: list[tuple[str, str]] | None = None, on_token=None) -> Answer:
    """history : échanges précédents [(question, réponse)] pour comprendre les questions de suivi.
    on_token : fonction appelée avec le texte partiel pendant la rédaction (affichage mot à mot)."""
    start = time.perf_counter()
    question = question.strip()
    if not question:
        raise ValueError("La question est vide.")

    # 0. Mémoire : « Et pour le rattrapage ? » -> question compréhensible seule (IA, optionnelle)
    standalone = condense_question(question, history[-HISTORY_TURNS:]) if history else None
    if standalone and standalone.lower() == question.lower():
        standalone = None
    effective = standalone or question

    def to_human(reason: str, chunks, llm_called: bool, draft: str = "") -> Answer:
        if draft.strip().upper().startswith("JE_NE_SAIS_PAS"):
            draft = ""  # rien d'utile pour le secrétariat
        ticket = escalate(effective, reason, draft, message=question) if log_escalation else None
        return Answer(question, HUMAN_MESSAGE, escalated=True, reason=reason, retrieved=chunks,
                      llm_called=llm_called, latency_s=round(time.perf_counter() - start, 2),
                      search_query=rewritten, standalone_question=standalone, ticket=ticket)

    # 1. Reformulation (IA, optionnelle) puis recherche des extraits (déterministe)
    chunks, rewritten = search(effective)

    # 2. Contrôle de pertinence AVANT la rédaction : inutile d'appeler le LLM si rien n'est pertinent
    v = check_retrieval([c.score for c in chunks])
    if not v.ok:
        return to_human(v.reason, chunks, llm_called=bool(rewritten or standalone))

    # 3. Rédaction de la réponse (IA générative)
    gen = generate_answer(effective, chunks, on_token=on_token)

    # 4. Contrôle de la réponse APRÈS l'IA (déterministe)
    v = check_answer(gen.text, len(chunks), gen.stop_reason)
    if not v.ok:
        return to_human(v.reason, chunks, llm_called=True, draft=gen.text)

    cited = [chunks[i - 1] for i in sorted(extract_citations(gen.text))]
    return Answer(question, gen.text, escalated=False, sources=cited, retrieved=chunks,
                  llm_called=True, latency_s=round(time.perf_counter() - start, 2),
                  search_query=rewritten, standalone_question=standalone)
