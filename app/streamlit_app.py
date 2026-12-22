"""Application des étudiants : assistant de scolarité.

Usage (depuis la racine du projet) :
    streamlit run app/streamlit_app.py

L'espace du secrétariat est une application séparée : app/secretariat_app.py.
"""
import html
import io
import re
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(APP_DIR.parent))

import streamlit as st  # noqa: E402

from src import config  # noqa: E402
from src.escalation import attach_email, find_by_ticket, is_valid_email, normalize_ticket  # noqa: E402
from src.feedback import record_feedback  # noqa: E402
from src.indexer import ensure_fresh_index, source_files  # noqa: E402
from src.pipeline import Answer, answer_question  # noqa: E402
from src.smalltalk import is_comment, reply_to  # noqa: E402
from src.stats import log_question  # noqa: E402
from src.validator import CITATION_RE, extract_citations  # noqa: E402
from ui import fa, fmt_date, hero, model_label, setup_page, sidebar_brand  # noqa: E402

setup_page("Assistant de scolarité · EMSI", tab_icons=["f086", "f145", "f085"])  # comments, ticket, gears


SUGGESTIONS = [
    "Combien coûte l'inscription ?",
    "J'ai raté trop de TD, je peux passer l'examen ?",
    "Quand ont lieu les examens du semestre 1 ?",
    "Combien de pages doit faire le rapport de stage ?",
]

# messages : [{"role": "user", "content": str}
#             | {"role": "assistant", "answer": Answer, "rating": int | None, "email": str | None}]
st.session_state.setdefault("messages", [])
st.session_state.setdefault("my_tickets", [])  # demandes transmises pendant cette session


# ---------------------------------------------------------------------------
# Données affichées
# ---------------------------------------------------------------------------
def indexed_documents() -> list[Path]:
    return source_files()


def index_size() -> int | None:
    try:
        from src.vectorstore import get_collection
        return get_collection().count()
    except Exception:
        return None


@st.cache_resource(show_spinner=False)
def warm_up() -> bool:
    """Charge le modèle d'embeddings en arrière-plan dès le démarrage : la page s'affiche tout de
    suite, et le modèle est prêt quand l'étudiant envoie sa première question."""
    from src.embeddings import preload_in_background
    preload_in_background()
    return True


warm_up()


def refresh_index() -> None:
    """Les réponses ajoutées par le secrétariat (dans son application) modifient data/raw :
    l'index est alors reconstruit ici, avant la prochaine question."""
    try:
        if report := ensure_fresh_index():
            st.toast(f"Base de connaissances mise à jour ({report.indexed} extraits).")
    except Exception as e:  # l'assistant continue avec l'index existant
        st.warning(f"Mise à jour de l'index impossible : {e}")


with st.spinner("Mise à jour de la base de connaissances…"):
    refresh_index()


def source_label(chunk) -> str:
    """« Article 6 - Session de rattrapage · p. 3 » (ou le nom du fichier si pas de section)."""
    if chunk.section and chunk.section != "Début du document":
        return f"{chunk.section} · p. {chunk.page}" if chunk.page else chunk.section
    return chunk.reference


def search_label() -> str:
    parts = ["hybride" if config.HYBRID_SEARCH else "sémantique",
             "par sections" if config.CHUNKING == "sections" else "taille fixe"]
    if config.QUERY_REWRITE:
        parts.append("reformulation")
    return " · ".join(parts)


def build_history(messages: list[dict]) -> list[tuple[str, str]]:
    """Derniers échanges (question, réponse) : la mémoire utilisée pour les questions de suivi."""
    history, last_question = [], None
    for m in messages:
        if m["role"] == "user":
            last_question = m["content"]
        elif m.get("smalltalk"):  # « bonjour », « merci »… : pas utile à la mémoire
            last_question = None
        elif last_question is not None:
            a = m["answer"]
            answer_text = "(question transmise au secrétariat)" if a.escalated else a.text
            history.append((a.standalone_question or last_question, answer_text))
            last_question = None
    return history[-config.HISTORY_TURNS:]


# ---------------------------------------------------------------------------
# Affichage d'une page source
# ---------------------------------------------------------------------------
@st.cache_data(show_spinner=False)
def render_pdf_page(path: str, page: int, modified: float) -> bytes:
    import pypdfium2 as pdfium

    image = pdfium.PdfDocument(path)[page - 1].render(scale=1.6).to_pil()
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


@st.dialog("Document source", width="large")
def show_source(source: str, page: int | None, section: str) -> None:
    path = config.RAW_DIR / source
    if not path.exists():
        st.error("Ce document n'est plus disponible.")
        return
    st.markdown(f"**{section or source}**  \n{source}" + (f" · page {page}" if page else ""))
    if path.suffix.lower() == ".pdf" and page:
        st.image(render_pdf_page(str(path), page, path.stat().st_mtime))
    elif path.suffix.lower() in {".md", ".txt"}:
        st.code(path.read_text(encoding="utf-8"), language=None, wrap_lines=True)
    mime = "application/pdf" if path.suffix.lower() == ".pdf" else "text/plain"
    st.download_button("Télécharger le document complet", data=path.read_bytes(),
                       file_name=path.name, mime=mime, key=f"dl-{source}")


# ---------------------------------------------------------------------------
# Rendu d'une réponse
# ---------------------------------------------------------------------------
def format_answer(text: str) -> str:
    """Échappe le HTML produit par le LLM puis transforme [1] en pastille."""
    safe = html.escape(text).replace("\n", "<br>")
    safe = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", safe)  # au cas où le modèle met du gras Markdown
    return CITATION_RE.sub(lambda m: f'<span class="cite">{m.group(1)}</span>', safe)


def meta_html(items: list[str]) -> str:
    return "".join(f"<span>{m}</span>" for m in items)


def thinking_card() -> str:
    return ('<div class="card answer thinking"><div class="label">Recherche dans les documents officiels'
            '</div><div class="dots"><span></span><span></span><span></span></div></div>')


def streaming_card(partial: str) -> str:
    return (f'<div class="card answer"><div class="label">Rédaction de la réponse…</div>'
            f'<div class="body">{format_answer(partial)}<span class="caret"></span></div></div>')


def on_feedback(idx: int) -> None:
    msg = st.session_state.messages[idx]
    value = st.session_state.get(f"fb-{idx}")
    if value is None or msg.get("rating") is not None:
        return
    msg["rating"] = value
    ans: Answer = msg["answer"]
    record_feedback(ans.standalone_question or ans.question, ans.text,
                    [source_label(s) for s in ans.sources], positive=value == 1)


def render_email_optin(ans: Answer, idx: int) -> None:
    """Sous une question transmise : l'étudiant peut demander à recevoir la réponse par e-mail."""
    msg = st.session_state.messages[idx]
    if msg.get("email"):
        st.markdown(f'<div class="notify ok">{fa("envelope-circle-check")} La réponse du secrétariat '
                    f'vous sera envoyée à <b>{html.escape(msg["email"])}</b>. Vous pouvez aussi la suivre '
                    f'dans l\'onglet « Mes demandes » avec le numéro <b>#{ans.ticket}</b>.</div>',
                    unsafe_allow_html=True)
        return
    with st.form(key=f"mail-{idx}", border=False):
        left, right = st.columns([3, 2], vertical_alignment="bottom")
        email = left.text_input("Recevoir la réponse par e-mail (facultatif)", key=f"mail-in-{idx}",
                                placeholder="prenom.nom@exemple.com")
        submitted = right.form_submit_button("Me prévenir par e-mail", key=f"mail-go-{idx}")
        consent = st.checkbox("J'accepte que mon adresse soit utilisée uniquement pour me transmettre "
                              "cette réponse.", key=f"mail-ok-{idx}")
        if submitted:
            if not is_valid_email(email):
                st.error("Adresse e-mail invalide.")
            elif not consent:
                st.error("Cochez la case d'accord pour recevoir la réponse par e-mail.")
            else:
                try:
                    attach_email(ans.ticket, email)
                except KeyError:
                    st.error("Cette demande est introuvable : elle a peut-être été supprimée.")
                else:
                    msg["email"] = email.strip()
                    st.rerun()


def render_answer(ans: Answer, idx: int) -> None:
    meta = [f"{fa('clock', 'regular')} {ans.latency_s} s"]
    if ans.standalone_question:
        meta.append(f"{fa('comments')} Compris comme : « {html.escape(ans.standalone_question)} »")
    if ans.escalated:
        meta.append(f"Raison : {html.escape(ans.reason or '')}")
        if ans.search_query:
            meta.append(f"{fa('magnifying-glass')} Recherche : « {html.escape(ans.search_query)} »")
        ticket = f" · Demande #{ans.ticket}" if ans.ticket else ""
        st.markdown(f"""
<div class="card escalated">
  <div class="label">{fa("user-tie")} Transmis au secrétariat{ticket}</div>
  <div class="body">{html.escape(ans.text)}</div>
  <div class="meta">{meta_html(meta)}</div>
</div>""", unsafe_allow_html=True)
        if ans.ticket:
            render_email_optin(ans, idx)
        return

    cited = [n for n in sorted(extract_citations(ans.text)) if n <= len(ans.retrieved)]
    chips = "".join(
        f'<span class="chip"><span class="n">{n}</span>{html.escape(source_label(ans.retrieved[n - 1]))}'
        f'<span class="score">· {ans.retrieved[n - 1].score:.2f}</span></span>'
        for n in cited
    )
    if ans.search_query:
        meta.append(f"{fa('magnifying-glass')} Recherche : « {html.escape(ans.search_query)} »")
    meta.append(model_label())
    st.markdown(f"""
<div class="card answer">
  <div class="label">Réponse · documents officiels</div>
  <div class="body">{format_answer(ans.text)}</div>
  <div class="chips">{chips}</div>
  <div class="meta">{meta_html(meta)}</div>
</div>""", unsafe_allow_html=True)

    col_src, col_fb = st.columns([5, 2], vertical_alignment="center")
    with col_src:
        with st.expander("Voir les extraits cités"):
            for n in cited:
                c = ans.retrieved[n - 1]
                st.markdown(f"**[{n}] {c.section or c.reference}** — {c.reference} — similarité {c.score:.2f}")
                st.caption(c.text)
                label = f"Ouvrir la page {c.page}" if c.page else "Ouvrir le document"
                if st.button(label, key=f"src-{idx}-{n}"):
                    show_source(c.source, c.page, c.section)
    with col_fb:
        msg = st.session_state.messages[idx]
        if msg.get("rating") is None:
            st.feedback("thumbs", key=f"fb-{idx}", on_change=on_feedback, args=(idx,))
        else:  # avis déjà donné : on affiche le pouce choisi au lieu du widget désactivé
            up = msg["rating"] == 1
            st.markdown(f'<div class="rated {"up" if up else "down"}">'
                        f'{fa("thumbs-up" if up else "thumbs-down")} Merci pour votre avis</div>',
                        unsafe_allow_html=True)


def smalltalk_card(text: str) -> str:
    return (f'<div class="card answer"><div class="label">{fa("comment-dots")} Assistant</div>'
            f'<div class="body">{html.escape(text)}</div></div>')


def ticket_card(row: dict) -> str:
    """Carte de suivi d'une demande (onglet « Mes demandes »)."""
    answered = bool(row["reponse_humaine"].strip())
    status = (f'{fa("circle-check")} Répondue' if answered else f'{fa("hourglass-half")} En attente')
    body = (f'<div class="body">{html.escape(row["reponse_humaine"]).replace(chr(10), "<br>")}</div>'
            f'<div class="meta"><span>{fa("user-tie")} Répondu par {html.escape(row["traite_par"])}'
            f'</span><span>{fa("clock", "regular")} {fmt_date(row["date_reponse"])}</span></div>'
            if answered else
            f'<div class="meta"><span>{fa("clock", "regular")} Transmise le {fmt_date(row["date"])}</span>'
            f'<span>Le secrétariat n\'a pas encore répondu.</span></div>')
    return (f'<div class="card ticket {"answered" if answered else "pending"}">'
            f'<div class="label">Demande #{row["ticket"]} · {status}</div>'
            f'<div class="tq">« {html.escape(row["message_etudiant"] or row["question"])} »</div>{body}</div>')


# ---------------------------------------------------------------------------
# Barre latérale
# ---------------------------------------------------------------------------
with st.sidebar:
    sidebar_brand("Secrétariat pédagogique")

    docs = indexed_documents()
    st.markdown(f'<div class="side-title">{fa("folder-open")} Base documentaire · {len(docs)}</div>',
                unsafe_allow_html=True)
    st.markdown("".join(
        f'<div class="doc">{fa("file-pdf" if d.suffix.lower() == ".pdf" else "file-lines")}'
        f'<span>{html.escape(d.stem.replace("_", " "))}</span></div>'
        for d in docs
    ) or "<div class='doc'>Aucun document dans data/raw</div>", unsafe_allow_html=True)

    n_chunks = index_size()
    status = ("ok", "Index prêt") if n_chunks else ("ko", "Index à construire")
    st.markdown(f"""
<div class="side-title">{fa("gear")} Système</div>
<div class="kv"><span class="status {status[0]}">{fa("circle")} {status[1]}</span><span>{n_chunks or 0} extraits</span></div>
<div class="kv"><span>Modèle</span><span>{html.escape(model_label())}</span></div>
<div class="kv"><span>Embeddings</span><span>{html.escape(config.EMBEDDING_MODEL.split('/')[-1])}</span></div>
<div class="kv"><span>Recherche</span><span>{"hybride" if config.HYBRID_SEARCH else "sémantique"}</span></div>
<div class="kv"><span>Découpage</span><span>{"par article" if config.CHUNKING == "sections" else "taille fixe"}</span></div>
<div class="kv"><span>Reformulation</span><span>{"oui" if config.QUERY_REWRITE else "non"}</span></div>
<div class="kv"><span>Mémoire</span><span>{config.HISTORY_TURNS} derniers échanges</span></div>
<div class="kv"><span>Seuil de pertinence</span><span>{config.SIMILARITY_THRESHOLD:.2f}</span></div>
""", unsafe_allow_html=True)
    session_slot = st.empty()  # mis à jour à la fin du script, après le traitement de la question


def render_session_stats() -> None:
    asked = [m for m in st.session_state.messages if m["role"] == "assistant" and not m.get("smalltalk")]
    session_slot.markdown(f"""
<div class="side-title">{fa("chart-simple")} Cette session</div>
<div class="kv"><span>Questions posées</span><span>{len(asked)}</span></div>
<div class="kv"><span>Réponses directes</span><span>{sum(not m["answer"].escalated for m in asked)}</span></div>
<div class="kv"><span>Transmises à un humain</span><span>{sum(m["answer"].escalated for m in asked)}</span></div>
""", unsafe_allow_html=True)


render_session_stats()  # valeurs actuelles tout de suite (pas de bloc vide pendant le traitement)

with st.sidebar:
    st.markdown("<br>", unsafe_allow_html=True)
    if st.button("Nouvelle conversation", key="new-conv"):
        st.session_state.messages = []
        for key in [k for k in st.session_state if k.startswith(("fb-", "mail-"))]:
            del st.session_state[key]
        st.rerun()
    st.caption("Une nouvelle conversation efface la mémoire des questions précédentes.")
    st.markdown('<div class="demo-note">Prototype pédagogique : la base documentaire contient des '
                'documents de démonstration fictifs.</div>', unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# En-tête
# ---------------------------------------------------------------------------
hero("Secrétariat pédagogique · Année 2026-2027", "Assistant de scolarité",
     "Posez vos questions sur le règlement, le calendrier, les stages ou les démarches. "
     "Chaque réponse cite le document officiel dont elle provient.",
     [("file-lines", "Réponses sourcées"), ("shield-halved", "Aucune information inventée"),
      ("user-tie", "Relais humain si nécessaire")])

tab_chat, tab_track, tab_how = st.tabs(["Assistant", "Mes demandes", "Fonctionnement"])

# ---------------------------------------------------------------------------
# Onglet 1 : conversation
# ---------------------------------------------------------------------------
with tab_chat:
    pending = None
    welcome = st.empty()  # écran d'accueil, effacé dès qu'une question est posée
    if not st.session_state.messages:
        welcome_box = welcome.container()
        welcome_box.markdown("""
<div class="welcome">
  <h3>Bonjour, comment puis-je vous aider ?</h3>
  <p>Je réponds uniquement à partir des documents officiels de l'établissement.
     Si je ne trouve pas la réponse, votre question est transmise au secrétariat.
     Vous pouvez poser des questions de suivi (« Et pour le rattrapage ? »).</p>
</div>
<div class="section-title">Questions fréquentes</div>""", unsafe_allow_html=True)
        cols = welcome_box.columns(2)
        for i, q in enumerate(SUGGESTIONS):
            if cols[i % 2].button(q, key=f"sugg-{i}", width="stretch"):
                pending = q

    for idx, msg in enumerate(st.session_state.messages):
        if msg["role"] == "user":
            with st.chat_message("user"):
                st.markdown(f'<div class="user-q">{html.escape(msg["content"])}</div>', unsafe_allow_html=True)
        elif msg.get("smalltalk"):
            with st.chat_message("assistant"):
                st.markdown(smalltalk_card(msg["answer"].text), unsafe_allow_html=True)
        else:
            with st.chat_message("assistant"):
                render_answer(msg["answer"], idx)

    live = st.container()  # la nouvelle question s'affiche ici, au-dessus de la zone de saisie
    question = st.chat_input("Écrivez votre question…") or pending
    if question and is_comment(question):
        # Politesse, remerciement ou remarque : réponse immédiate, sans IA ni secrétariat
        welcome.empty()
        reply = reply_to(question)
        st.session_state.messages.append({"role": "user", "content": question})
        st.session_state.messages.append({"role": "assistant", "smalltalk": True,
                                          "answer": Answer(question, reply, escalated=False)})
        with live.container():
            with st.chat_message("user"):
                st.markdown(f'<div class="user-q">{html.escape(question)}</div>', unsafe_allow_html=True)
            with st.chat_message("assistant"):
                st.markdown(smalltalk_card(reply), unsafe_allow_html=True)
        question = None

    if question:
        welcome.empty()
        history = build_history(st.session_state.messages)
        st.session_state.messages.append({"role": "user", "content": question})
        # Pas de st.rerun() : la réponse finale est dessinée sur place, sans double affichage
        holder = live.empty()
        with holder.container():
            with st.chat_message("user"):
                st.markdown(f'<div class="user-q">{html.escape(question)}</div>', unsafe_allow_html=True)
            with st.chat_message("assistant"):
                box = st.empty()
                box.markdown(thinking_card(), unsafe_allow_html=True)

                def on_token(partial: str) -> None:
                    # « JE_NE_SAIS_PAS » n'est pas montré : la question sera transmise au secrétariat
                    if not partial.lstrip().startswith("JE"):
                        box.markdown(streaming_card(partial), unsafe_allow_html=True)

                try:
                    ans = answer_question(question, history=history, on_token=on_token)
                except Exception as e:  # message lisible pendant la démo
                    st.session_state.messages.pop()
                    holder.empty()
                    st.error(f"Erreur : {e}")
                    st.stop()
        st.session_state.messages.append({"role": "assistant", "answer": ans, "rating": None, "email": None})
        try:  # statistiques du secrétariat : ne doit jamais empêcher d'afficher la réponse
            log_question(question, ans.standalone_question, ans.escalated, ans.reason, ans.ticket,
                         ans.latency_s, [c.source for c in ans.sources])
        except Exception:
            pass
        if ans.ticket:
            st.session_state.my_tickets.append(ans.ticket)
        with holder.container():
            with st.chat_message("user"):
                st.markdown(f'<div class="user-q">{html.escape(question)}</div>', unsafe_allow_html=True)
            with st.chat_message("assistant"):
                render_answer(ans, len(st.session_state.messages) - 1)

# ---------------------------------------------------------------------------
# Onglet 2 : suivi des demandes par l'étudiant
# ---------------------------------------------------------------------------
with tab_track:
    st.markdown('<div class="section-title">Suivre une demande</div>', unsafe_allow_html=True)
    st.caption("Quand l'assistant ne trouve pas la réponse, votre question est transmise au secrétariat "
               "avec un numéro de demande. Saisissez-le ici pour voir la réponse.")
    with st.form("track", border=False):
        left, right = st.columns([3, 1], vertical_alignment="bottom")
        typed = left.text_input("Numéro de demande", placeholder="ex. A3F9KX", max_chars=10, key="track-in")
        if right.form_submit_button("Consulter", key="track-go", width="stretch"):
            st.session_state.track_ticket = normalize_ticket(typed)
    if wanted := st.session_state.get("track_ticket"):
        row = find_by_ticket(wanted)
        if row:
            st.markdown(ticket_card(row), unsafe_allow_html=True)
        else:
            st.warning(f"Aucune demande ne correspond au numéro #{wanted}.")

    mine = [t for t in dict.fromkeys(reversed(st.session_state.my_tickets)) if t != wanted]
    if mine:
        st.markdown('<div class="section-title">Vos demandes de cette session</div>', unsafe_allow_html=True)
        for t in mine:
            if row := find_by_ticket(t):
                st.markdown(ticket_card(row), unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# Onglet 3 : explication du pipeline (utile pour la vidéo)
# ---------------------------------------------------------------------------
with tab_how:
    st.markdown("""
<div class="section-title">Le parcours d'une question</div>
<div class="steps six">
  <div class="step"><div class="num">01<i class="fa-solid fa-wand-magic-sparkles"></i></div><h4>Reformulation</h4>
    <p>La question est traduite en vocabulaire officiel, en français. Une question de suivi est complétée grâce à la conversation.</p>
    <span class="tag ia">IA générative</span></div>
  <div class="step"><div class="num">02<i class="fa-solid fa-magnifying-glass"></i></div><h4>Recherche hybride</h4>
    <p>Par le sens (embeddings E5) et par les mots-clés (BM25), dans des extraits découpés par article.</p>
    <span class="tag det">Déterministe</span></div>
  <div class="step"><div class="num">03<i class="fa-solid fa-filter"></i></div><h4>Filtre</h4>
    <p>Si aucun extrait n'est assez proche, la question part au secrétariat sans rédaction.</p>
    <span class="tag det">Déterministe</span></div>
  <div class="step"><div class="num">04<i class="fa-solid fa-pen-nib"></i></div><h4>Rédaction</h4>
    <p>Le LLM rédige une réponse courte à partir des 4 meilleurs extraits, en citant ses sources.</p>
    <span class="tag ia">IA générative</span></div>
  <div class="step"><div class="num">05<i class="fa-solid fa-list-check"></i></div><h4>Vérification</h4>
    <p>Pas de citation, citation inventée ou « je ne sais pas » : la réponse est bloquée.</p>
    <span class="tag det">Déterministe</span></div>
  <div class="step"><div class="num">06<i class="fa-solid fa-user-tie"></i></div><h4>Relais humain</h4>
    <p>Le secrétariat répond (par e-mail ou via le numéro de demande) ; sa réponse peut enrichir la base.</p>
    <span class="tag hum">Humain</span></div>
</div>""", unsafe_allow_html=True)

    st.markdown('<div class="section-title">Paramètres actuels</div>', unsafe_allow_html=True)
    p1, p2, p3, p4 = st.columns(4)
    p1.metric("Documents", len(indexed_documents()))
    p2.metric("Extraits indexés", index_size() or 0)
    p3.metric("Extraits par question", config.TOP_K)
    p4.metric("Seuil de pertinence", f"{config.SIMILARITY_THRESHOLD:.2f}")
    st.caption(f"Embeddings : {config.EMBEDDING_MODEL} · Recherche : {search_label()} · "
               f"Rédaction : {model_label()} · Mémoire : {config.HISTORY_TURNS} derniers échanges")

# Compteurs de la session (après le traitement éventuel d'une question)
render_session_stats()
