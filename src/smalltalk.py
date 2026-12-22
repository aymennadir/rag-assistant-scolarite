"""Messages qui ne sont pas des questions : politesse, remerciement, remarque, test.

L'assistant y répond directement, sans IA ni recherche, et sans transmettre au secrétariat
(« hello » ou « votre réponse est mauvaise » ne doivent pas créer de demande).
Ces messages sont aussi exclus des statistiques (voir stats.py).
"""
import re
import unicodedata

# Texte comparé sans accents et en minuscules (voir normalize)
NEGATIVE_RE = re.compile(
    r"\b(mauvaise?s?|faux|fausses?|fautes?|erreurs?|errone(e|es|s)?|nul(le)?s?|incorrecte?s?|"
    r"inexacte?s?|n importe quoi|pas (bon|juste|correct|vrai|compris|clair))\b")
THANKS_RE = re.compile(r"\b(merci|ok|okay|d accord|parfait|super|bravo|genial|cool|top|thanks)\b")
GREETING_RE = re.compile(r"\b(bonjour|bonsoir|salut|hello|hi|coucou|test|tester)\b")
QUESTION_RE = re.compile(
    r"\b(combien|comment|quand|quel|quelle|quels|quelles|pourquoi|est ce|puis je|peut on|"
    r"peux je|je peux|on peut|dois je|faut il|y a t il|ya t il|c est quoi|qu est ce|"
    r"je voudrais savoir|j aimerais savoir|what|how|when|where|which|why)\b")

GREETING_REPLY = ("Bonjour ! Je réponds aux questions sur le règlement des études, le calendrier, "
                  "les stages, les examens et les démarches. Quelle est votre question ?")
THANKS_REPLY = "Avec plaisir ! Avez-vous une autre question ?"
NEGATIVE_REPLY = ("Merci pour votre retour. Si une réponse vous semble fausse, cliquez sur le pouce "
                  "baissé sous cette réponse, puis reformulez votre question avec plus de détails. "
                  "Si je ne trouve pas la réponse dans les documents officiels, elle sera transmise "
                  "au secrétariat.")


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(re.findall(r"[a-z0-9]+", text))


def is_comment(message: str) -> bool:
    """Vrai si le message n'est pas une question : remarque, politesse ou test, sans « ? » ni
    tournure interrogative. Une recherche par mots-clés (« frais inscription ») reste une question."""
    if "?" in message:
        return False
    text = normalize(message)
    if QUESTION_RE.search(text):
        return False
    return bool(NEGATIVE_RE.search(text) or THANKS_RE.search(text) or GREETING_RE.search(text))


def reply_to(message: str) -> str:
    """Réponse courte à un message qui n'est pas une question."""
    text = normalize(message)
    if NEGATIVE_RE.search(text):
        return NEGATIVE_REPLY
    if THANKS_RE.search(text):
        return THANKS_REPLY
    return GREETING_REPLY
