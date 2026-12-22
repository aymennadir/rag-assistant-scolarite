"""Appels au LLM : rédaction de la réponse (et, en option, reformulation de la question).

Deux fournisseurs au choix (variable LLM_PROVIDER dans .env) :
  - "groq"      : modèle open-source (gpt-oss-120b) hébergé par Groq, offre gratuite
  - "anthropic" : Claude, payant
Le reste du pipeline ne change pas : on renvoie toujours un objet Generation.
"""
import re
from dataclasses import dataclass
from functools import lru_cache

from .config import CLAUDE_EFFORT, CLAUDE_MODEL, GROQ_MODEL, LLM_PROVIDER, MAX_TOKENS
from .prompts import (CONDENSE_PROMPT, REWRITE_PROMPT, SYSTEM_PROMPT, build_condense_prompt,
                      build_user_prompt)
from .validator import normalize_citations


@dataclass
class Generation:
    text: str
    stop_reason: str | None  # normalisé : "end_turn", "max_tokens" ou "refusal"
    model: str
    input_tokens: int
    output_tokens: int


# --- Groq ---------------------------------------------------------------------
# Correspondance des raisons d'arrêt Groq -> vocabulaire utilisé par validator.py
_GROQ_STOP = {"stop": "end_turn", "length": "max_tokens", "content_filter": "refusal"}


@lru_cache(maxsize=1)
def _groq_client():
    from groq import Groq

    return Groq()  # lit GROQ_API_KEY dans l'environnement


def _complete_groq(system: str, user: str, light: bool) -> Generation:
    extra = {}
    if light and "gpt-oss" in GROQ_MODEL:
        extra["reasoning_effort"] = "low"  # tâche simple : peu de raisonnement, plus rapide
    response = _groq_client().chat.completions.create(
        model=GROQ_MODEL,
        temperature=0,  # réponses stables et reproductibles
        max_tokens=4096,  # marge pour le raisonnement interne du modèle
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        **extra,
    )
    choice = response.choices[0]
    return Generation(
        text=(choice.message.content or "").strip(),
        stop_reason=_GROQ_STOP.get(choice.finish_reason, choice.finish_reason),
        model=response.model,
        input_tokens=response.usage.prompt_tokens,
        output_tokens=response.usage.completion_tokens,
    )


def _stream_groq(system: str, user: str, on_token) -> Generation:
    """Même appel, mais le texte est transmis au fur et à mesure (affichage mot à mot)."""
    stream = _groq_client().chat.completions.create(
        model=GROQ_MODEL,
        temperature=0,
        max_tokens=4096,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        stream=True,
    )
    text, finish, model = "", None, GROQ_MODEL
    for chunk in stream:
        if not chunk.choices:
            continue
        choice = chunk.choices[0]
        if choice.delta and choice.delta.content:
            text += choice.delta.content
            on_token(text)
        if choice.finish_reason:
            finish = choice.finish_reason
        model = chunk.model or model
    return Generation(text=text.strip(), stop_reason=_GROQ_STOP.get(finish, finish), model=model,
                      input_tokens=0, output_tokens=0)


# --- Anthropic (Claude) ---------------------------------------------------------
@lru_cache(maxsize=1)
def _anthropic_client():
    import anthropic

    return anthropic.Anthropic()  # lit ANTHROPIC_API_KEY dans l'environnement


def _complete_anthropic(system: str, user: str, light: bool) -> Generation:
    response = _anthropic_client().beta.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=MAX_TOKENS,
        output_config={"effort": "low" if light else CLAUDE_EFFORT},
        # Si le modèle refuse une requête (filtre de sécurité), l'API relance
        # automatiquement sur un modèle de repli adapté.
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    text = "".join(block.text for block in response.content if block.type == "text").strip()
    return Generation(
        text=text,
        stop_reason=response.stop_reason,
        model=response.model,
        input_tokens=response.usage.input_tokens,
        output_tokens=response.usage.output_tokens,
    )


def _stream_anthropic(system: str, user: str, on_token) -> Generation:
    with _anthropic_client().beta.messages.stream(
        model=CLAUDE_MODEL,
        max_tokens=MAX_TOKENS,
        output_config={"effort": CLAUDE_EFFORT},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        system=system,
        messages=[{"role": "user", "content": user}],
    ) as stream:
        partial = ""
        for delta in stream.text_stream:
            partial += delta
            on_token(partial)
        message = stream.get_final_message()
    text = "".join(block.text for block in message.content if block.type == "text").strip()
    return Generation(text=text, stop_reason=message.stop_reason, model=message.model,
                      input_tokens=message.usage.input_tokens, output_tokens=message.usage.output_tokens)


# --- Points d'entrée ------------------------------------------------------------
_PROVIDERS = {"groq": _complete_groq, "anthropic": _complete_anthropic}
_STREAMERS = {"groq": _stream_groq, "anthropic": _stream_anthropic}


def _complete(system: str, user: str, light: bool = False) -> Generation:
    if LLM_PROVIDER not in _PROVIDERS:
        raise ValueError(f"LLM_PROVIDER inconnu : {LLM_PROVIDER!r} (choix : {', '.join(_PROVIDERS)})")
    return _PROVIDERS[LLM_PROVIDER](system, user, light)


def generate_answer(question: str, chunks, on_token=None) -> Generation:
    """Rédige la réponse. Avec on_token, le texte partiel est transmis au fur et à mesure."""
    user = build_user_prompt(question, chunks)
    if on_token is None:
        gen = _complete(SYSTEM_PROMPT, user)
    else:
        if LLM_PROVIDER not in _STREAMERS:
            raise ValueError(f"LLM_PROVIDER inconnu : {LLM_PROVIDER!r}")
        gen = _STREAMERS[LLM_PROVIDER](SYSTEM_PROMPT, user, on_token)
    # gpt-oss cite parfois avec 【1】 ou [1†L4-L7] : on uniformise en [1]
    gen.text = normalize_citations(gen.text)
    return gen


def condense_question(question: str, history: list[tuple[str, str]]) -> str | None:
    """Rend une question de suivi compréhensible seule. None si échec (on garde l'originale)."""
    if not history:
        return None
    try:
        gen = _complete(CONDENSE_PROMPT, build_condense_prompt(question, history), light=True)
    except Exception as e:  # la mémoire est un bonus : elle ne doit jamais bloquer
        print(f"[AVERTISSEMENT] Reformulation de la question de suivi impossible : {e}")
        return None
    text = gen.text.strip().splitlines()[0].strip(' "«»') if gen.text.strip() else ""
    if gen.stop_reason != "end_turn" or not text or len(text) > 400:
        return None
    return text


def rewrite_query(question: str) -> str | None:
    """Reformule la question pour la recherche. Renvoie None en cas d'échec (on garde l'originale)."""
    try:
        gen = _complete(REWRITE_PROMPT, f"<question>\n{question}\n</question>", light=True)
    except Exception as e:  # la reformulation est un bonus : elle ne doit jamais bloquer
        print(f"[AVERTISSEMENT] Reformulation impossible : {e}")
        return None
    text = gen.text.strip().splitlines()[0] if gen.text.strip() else ""
    text = re.sub(r"[<>\"«»]", "", text).strip(" ?")  # artefacts parfois produits (« ?> », guillemets)
    # Garde-fous déterministes : réponse vide, tronquée ou anormalement longue -> ignorée
    if gen.stop_reason != "end_turn" or not text or len(text) > 300:
        return None
    return text
