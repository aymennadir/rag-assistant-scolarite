"""Paramètres centralisés du projet (modifiables via le fichier .env)."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

# --- Dossiers -----------------------------------------------------------------
RAW_DIR = ROOT / "data" / "raw"            # documents sources (PDF, DOCX, TXT, MD)
CHROMA_DIR = ROOT / "data" / "chroma_db"   # index vectoriel (généré)
LOGS_DIR = ROOT / "logs"
ESCALATION_FILE = LOGS_DIR / "escalations.csv"  # questions transmises à un humain
FEEDBACK_FILE = LOGS_DIR / "feedback.csv"       # avis des étudiants (pouce levé / baissé)
QUESTIONS_FILE = LOGS_DIR / "questions.csv"     # journal des questions (statistiques du secrétariat)
# Réponses validées par le secrétariat, ajoutées à la base de connaissances (indexées comme
# les autres documents) : l'assistant « apprend » des questions qu'il a dû transmettre.
KNOWLEDGE_FILE = RAW_DIR / "faq_secretariat.md"
HISTORY_TURNS = 2  # nombre d'échanges précédents utilisés pour comprendre une question de suivi


def _flag(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "oui", "yes"}


# --- Secrétariat ------------------------------------------------------------------
# Mot de passe de l'onglet « File du secrétariat » (obligatoire : sans lui, l'onglet reste fermé)
SECRETARIAT_PASSWORD = os.getenv("SECRETARIAT_PASSWORD", "")

# E-mail de réponse aux étudiants. Sans SMTP_HOST, mode démo : les e-mails sont enregistrés
# dans logs/emails/ au lieu d'être envoyés.
SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))  # 587 = STARTTLS, 465 = SSL
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMTP_FROM = os.getenv("SMTP_FROM", SMTP_USER)
EMAIL_OUTBOX = LOGS_DIR / "emails"


def smtp_configured() -> bool:
    return bool(SMTP_HOST and SMTP_USER and SMTP_PASSWORD)


# --- Indexation (déterministe) -----------------------------------------------
COLLECTION_NAME = "documents"
# Modèle d'embeddings local. E5 est entraîné pour la recherche et multilingue (FR/EN/AR...).
# Ancien modèle (comparaison) : paraphrase-multilingual-MiniLM-L12-v2
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "intfloat/multilingual-e5-small")
# Découpage : "sections" (un extrait par article / question de FAQ / section)
#             ou "fixed" (morceaux de CHUNK_SIZE caractères, quel que soit le contenu)
CHUNKING = os.getenv("CHUNKING", "sections").strip().lower()
CHUNK_SIZE = 500          # mode "fixed" : taille max d'un extrait, en caractères
CHUNK_OVERLAP = 100       # mode "fixed" : chevauchement entre deux extraits consécutifs
SECTION_MAX_CHARS = 1200  # mode "sections" : une section plus longue est redécoupée

# --- Recherche ----------------------------------------------------------------
TOP_K = int(os.getenv("TOP_K", "4"))
# Recherche hybride : sémantique (embeddings) + mots-clés (BM25), fusionnées par RRF
HYBRID_SEARCH = _flag("HYBRID_SEARCH", True)
SEARCH_CANDIDATES = 20  # candidats retenus par chaque méthode avant la fusion
# Reformulation de la question par le LLM avant la recherche (vocabulaire officiel, français)
QUERY_REWRITE = _flag("QUERY_REWRITE", True)
# Similarité cosinus minimale du meilleur extrait. En dessous : pas de rédaction par le LLM,
# la question part directement à un humain. Dépend du modèle d'embeddings, à recalibrer avec
# `python -m evaluation.evaluate --recherche` : ~0.35 pour MiniLM, ~0.80 pour E5 (scores plus
# resserrés). Avec E5, ce seuil n'écarte que les questions très éloignées ; les autres
# questions hors sujet sont arrêtées par le LLM (« JE_NE_SAIS_PAS ») puis par validator.py.
SIMILARITY_THRESHOLD = float(os.getenv("SIMILARITY_THRESHOLD", "0.80"))

# --- Génération (IA générative) ----------------------------------------------
# Fournisseur du LLM : "groq" (modèles open-source, gratuit) ou "anthropic" (Claude, payant)
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "groq").lower()

# Groq (https://console.groq.com) : clé dans GROQ_API_KEY
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")

# Anthropic (https://platform.claude.com) : clé dans ANTHROPIC_API_KEY
CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "claude-opus-5-5")
CLAUDE_EFFORT = os.getenv("CLAUDE_EFFORT", "low")  # low | medium | high : Q&A simple -> low
MAX_TOKENS = 16000
