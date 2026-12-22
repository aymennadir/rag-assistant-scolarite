"""Application du secrétariat : traitement des questions transmises par l'assistant.

Usage (depuis la racine du projet, dans un second terminal) :
    streamlit run app/secretariat_app.py --server.port 8502

Elle partage ses données avec l'application des étudiants (logs/escalations.csv et
data/raw/faq_secretariat.md). Elle n'appelle ni l'IA ni l'index : quand une réponse est
ajoutée à la base de connaissances, c'est l'application des étudiants qui reconstruit
l'index avant la question suivante.
"""
import hmac
import html
import re
import sys
import time
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(APP_DIR.parent))

import altair as alt  # noqa: E402  (installé avec streamlit)
import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from src import config  # noqa: E402
from src.escalation import (add_to_knowledge_base, answer_escalation, load_escalations,  # noqa: E402
                            set_email_status)
from src.feedback import feedback_summary  # noqa: E402
from src.notifier import mask_email, send_answer_email  # noqa: E402
from src.stats import counts_in_stats, load_questions, question_key, set_exclusions  # noqa: E402
from ui import fa, fmt_date, hero, setup_page, sidebar_brand  # noqa: E402

# onglets : inbox, chart-column, clock-rotate-left, book
setup_page("Espace secrétariat · EMSI", tab_icons=["f01c", "f080", "f1da", "f02d"])

STUDENT_APP_URL = "http://localhost:8501"
GREEN, ACCENT, GREY = "#00893A", "#D63C14", "#525252"  # charte EMSI


# ---------------------------------------------------------------------------
# Connexion
# ---------------------------------------------------------------------------
def login_form() -> None:
    """Formulaire de connexion. Ralentit les essais répétés (attaque par force brute)."""
    _, center, _ = st.columns([1, 2, 1])
    with center:
        st.markdown(f'<div class="notify">{fa("lock")} Espace réservé au secrétariat pédagogique. '
                    f'Les étudiants utilisent l\'assistant : <b>{STUDENT_APP_URL}</b></div>',
                    unsafe_allow_html=True)
        if not config.SECRETARIAT_PASSWORD:
            st.warning("Accès fermé : définissez SECRETARIAT_PASSWORD dans le fichier .env, "
                       "puis relancez l'application.")
            return
        with st.form("staff-login"):
            password = st.text_input("Mot de passe du secrétariat", type="password", key="staff-pwd")
            if st.form_submit_button("Se connecter", key="login-go", type="primary",
                                     width="stretch"):
                if hmac.compare_digest(password.encode(), config.SECRETARIAT_PASSWORD.encode()):
                    st.session_state.staff_ok = True
                    st.session_state.staff_fails = 0
                    st.rerun()
                fails = st.session_state.get("staff_fails", 0) + 1
                st.session_state.staff_fails = fails
                time.sleep(min(2 ** fails, 8))
                st.error("Mot de passe incorrect.")


# ---------------------------------------------------------------------------
# Base de connaissances (réponses validées par le secrétariat)
# ---------------------------------------------------------------------------
ENTRY_RE = re.compile(r"^Q\. (.+?)\n(.*?)(?=^Q\. |\Z)", re.S | re.M)


def knowledge_entries() -> list[tuple[str, str]]:
    """[(question, réponse), ...] lues dans data/raw/faq_secretariat.md."""
    if not config.KNOWLEDGE_FILE.exists():
        return []
    text = config.KNOWLEDGE_FILE.read_text(encoding="utf-8")
    return [(q.strip(), a.strip()) for q, a in ENTRY_RE.findall(text)]


# ---------------------------------------------------------------------------
# Traitement d'une demande
# ---------------------------------------------------------------------------
def handle_answer(row: dict, response: str, who: str, learn: bool) -> None:
    t = row["ticket"]
    saved = answer_escalation(t, response, who)
    parts, kind = [f"Réponse à la demande #{t} enregistrée : l'étudiant la voit dans « Mes demandes »."], "ok"
    if saved["email_etudiant"]:
        sent = send_answer_email(saved["email_etudiant"], t, saved["question"],
                                 saved["reponse_humaine"], saved["traite_par"])
        set_email_status(t, ("envoyé" if sent.mode == "smtp" else "démo") if sent.ok else "échec")
        parts.append(f"E-mail : {sent.detail}.")
        kind = "ok" if sent.ok else "warn"
    if learn:
        add_to_knowledge_base(row["question"], response, who)
        parts.append("Ajoutée à la base de connaissances : l'assistant l'utilisera dès la prochaine "
                     "question.")
    st.session_state["staff_notice"] = (kind, " ".join(parts))


def pending_card(r: dict) -> None:
    t = r["ticket"]
    message = r["message_etudiant"].strip() or r["question"]
    with st.container(border=True):
        st.markdown(f"**#{t} · « {html.escape(message)} »**")
        if r["question"].strip() and question_key(r["question"]) != question_key(message):
            st.markdown(f'<div class="meta">{fa("comments")} Compris par l\'assistant (grâce à la '
                        f'conversation) : « {html.escape(r["question"])} »</div>', unsafe_allow_html=True)
        contact = (f"{fa('envelope')} L'étudiant sera prévenu par e-mail ({mask_email(r['email_etudiant'])})"
                   if r["email_etudiant"] else
                   f"{fa('ticket')} Pas d'e-mail : l'étudiant consultera « Mes demandes » avec le numéro #{t}")
        st.markdown(f'<div class="meta">{fa("clock", "regular")} Transmise le {fmt_date(r["date"])} · '
                    f'Raison : {html.escape(r["raison"])}<br>{contact}</div>', unsafe_allow_html=True)
        draft = r["brouillon_ia"].strip()
        if draft and not draft.upper().startswith("JE_NE_SAIS_PAS"):
            with st.expander("Brouillon de l'IA (bloqué, non envoyé à l'étudiant)"):
                st.write(r["brouillon_ia"])
        with st.form(key=f"answer-{t}"):
            response = st.text_area("Réponse du secrétariat", key=f"resp-{t}", height=110)
            left, right = st.columns([1, 2], vertical_alignment="bottom")
            who = left.text_input("Traité par", value="Secrétariat", key=f"who-{t}")
            learn = right.checkbox("Ajouter à la base de connaissances : l'assistant saura répondre "
                                   "la prochaine fois", value=True, key=f"learn-{t}")
            if st.form_submit_button("Envoyer la réponse", type="primary", key=f"answer-go-{t}"):
                if not response.strip():
                    st.warning("Écrivez une réponse avant d'envoyer.")
                    return
                try:
                    handle_answer(r, response, who, learn)
                except (KeyError, TimeoutError) as e:
                    st.error(f"Réponse non enregistrée : {e}")
                    return
                st.rerun()


# ---------------------------------------------------------------------------
# Statistiques de l'assistant
# ---------------------------------------------------------------------------
def bar_chart(data: pd.DataFrame, cat: str, value: str, color: str, horizontal: bool,
              cat_title: str, value_title: str, height: int = 260) -> alt.Chart:
    """Barres fines à bout arrondi, une seule série (pas de légende), info-bulle au survol."""
    if horizontal:
        enc = dict(y=alt.Y(f"{cat}:N", sort="-x", title=None, axis=alt.Axis(labelLimit=260)),
                   x=alt.X(f"{value}:Q", title=value_title, axis=alt.Axis(tickMinStep=1, grid=True)))
    else:
        enc = dict(x=alt.X(f"{cat}:N", sort=None, title=None, axis=alt.Axis(labelAngle=0)),
                   y=alt.Y(f"{value}:Q", title=value_title, axis=alt.Axis(tickMinStep=1, grid=True)))
    return (alt.Chart(data)
            .mark_bar(color=color, cornerRadiusEnd=4, size=18)
            .encode(**enc, tooltip=[alt.Tooltip(f"{cat}:N", title=cat_title),
                                    alt.Tooltip(f"{value}:Q", title=value_title)])
            .properties(height=height)
            .configure_axis(labelColor=GREY, titleColor=GREY, gridColor="#E6E9E6", domainColor="#C9CEC9",
                            labelFont="Barlow", titleFont="Barlow", labelFontSize=12)
            .configure_view(strokeWidth=0))


def render_stats(questions: list[dict]) -> None:
    if not questions:
        st.info("Aucune question enregistrée pour l'instant. Chaque question posée dans "
                "l'application des étudiants apparaîtra ici.")
        return
    msgs = pd.DataFrame(questions)  # index = numéro de ligne dans logs/questions.csv
    msgs["date_txt"] = msgs["date"]
    msgs["date"] = pd.to_datetime(msgs["date"], errors="coerce")
    msgs = msgs.dropna(subset=["date"])
    msgs["directe"] = msgs["reponse_directe"] == "oui"
    msgs["latence"] = pd.to_numeric(msgs["latence_s"], errors="coerce")
    msgs["compte"] = [counts_in_stats(r) for r in questions_rows(msgs)]

    period = st.segmented_control("Période", ["Tout", "7 derniers jours", "Aujourd'hui"],
                                  default="Tout", key="stats-period")
    now = pd.Timestamp.now()
    if period == "7 derniers jours":
        msgs = msgs[msgs["date"] >= now.normalize() - pd.Timedelta(days=6)]
    elif period == "Aujourd'hui":
        msgs = msgs[msgs["date"] >= now.normalize()]
    if msgs.empty:
        st.info("Aucune question sur cette période.")
        return

    df = msgs[msgs["compte"]].copy()  # seules les vraies questions entrent dans les statistiques
    excluded = len(msgs) - len(df)
    if excluded:
        st.caption(f"{excluded} message(s) exclu(s) des statistiques (remarques, politesses, tests). "
                   "Vous pouvez corriger ce tri dans le tableau « Tri des messages » en bas de page.")
    if df.empty:
        st.info("Aucune vraie question sur cette période.")
    else:
        render_charts(df)
    render_cleaning(msgs)
    st.caption(f"Source : {config.QUESTIONS_FILE.relative_to(config.ROOT).as_posix()} "
               "(aucune donnée personnelle : ni nom, ni e-mail).")


def questions_rows(msgs: pd.DataFrame) -> list[dict]:
    return [{"question": q, "exclue": e} for q, e in zip(msgs["question"], msgs["exclue"])]


def render_charts(df: pd.DataFrame) -> None:
    total, direct = len(df), int(df["directe"].sum())
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Questions posées", total)
    m2.metric("Réponses directes", f"{direct / total:.0%}", help=f"{direct} questions sur {total}")
    m3.metric("Transmises", f"{(total - direct) / total:.0%}",
              help=f"{total - direct} questions sur {total}")
    m4.metric("Temps de réponse moyen", f"{df['latence'].mean():.1f} s".replace(".", ","))

    left, right = st.columns(2)
    with left:
        st.markdown('<div class="section-title">Questions par jour</div>', unsafe_allow_html=True)
        per_day = (df.groupby(df["date"].dt.normalize()).size().rename("questions").reset_index())
        per_day["jour"] = per_day["date"].dt.strftime("%d/%m")
        st.altair_chart(bar_chart(per_day, "jour", "questions", GREEN, False, "Jour", "Questions"),
                        width="stretch")
    with right:
        st.markdown('<div class="section-title">Documents les plus cités</div>', unsafe_allow_html=True)
        docs = (df["documents_cites"].str.split(r" \| ").explode().str.strip())
        docs = docs[docs != ""]
        if docs.empty:
            st.caption("Aucun document cité sur cette période.")
        else:
            cited = docs.str.replace(r"\.(pdf|md|txt|docx)$", "", regex=True).str.replace("_", " ")
            cited = cited.value_counts().head(8).rename_axis("document").rename("citations").reset_index()
            st.altair_chart(bar_chart(cited, "document", "citations", GREEN, True, "Document",
                                      "Réponses qui le citent"), width="stretch")

    left, right = st.columns([3, 2])
    with left:
        st.markdown('<div class="section-title">Questions les plus posées</div>', unsafe_allow_html=True)
        df["cle"] = df["question"].map(question_key)
        top = (df.groupby("cle")
                 .agg(question=("question", "last"), fois=("question", "size"),
                      directes=("directe", "mean"), derniere=("date", "max"))
                 .sort_values(["fois", "derniere"], ascending=False).head(10))
        st.dataframe(top[["question", "fois", "directes"]], hide_index=True, width="stretch",
                     column_config={
                         "question": st.column_config.TextColumn("Question"),
                         "fois": st.column_config.NumberColumn("Posée", format="%d fois", width="small"),
                         "directes": st.column_config.ProgressColumn(
                             "Directe", format="percent", min_value=0, max_value=1,
                             width="small"),
                     })
    with right:
        st.markdown('<div class="section-title">Raisons de transmission</div>', unsafe_allow_html=True)
        reasons = df.loc[~df["directe"], "raison"].replace("", "non précisée")
        if reasons.empty:
            st.caption("Aucune question transmise sur cette période.")
        else:
            reasons = reasons.value_counts().rename_axis("raison").rename("questions").reset_index()
            st.altair_chart(bar_chart(reasons, "raison", "questions", ACCENT, True, "Raison",
                                      "Questions transmises", height=200), width="stretch")


def render_cleaning(msgs: pd.DataFrame) -> None:
    """Tableau des derniers messages : le secrétariat décide lesquels comptent."""
    st.markdown('<div class="section-title">Tri des messages</div>', unsafe_allow_html=True)
    st.caption("Décochez « Compter » pour retirer un message des statistiques (remarque, test, "
               "message hors sujet), ou cochez-le pour réintégrer un message exclu automatiquement.")
    recent = msgs.sort_values("date", ascending=False).head(50).copy()
    recent["quand"] = recent["date"].dt.strftime("%d/%m/%Y %H:%M")
    recent["resultat"] = recent.apply(
        lambda r: "Réponse directe" if r["directe"] else f"Transmise #{r['ticket']}", axis=1)
    recent["tri"] = recent["exclue"].map({"oui": "secrétariat", "non": "secrétariat"}).fillna("automatique")
    view = recent[["compte", "quand", "question", "resultat", "latence", "tri"]]
    with st.form("stats-clean", border=False):
        edited = st.data_editor(
            view, hide_index=True, width="stretch", key="stats-editor",
            disabled=["quand", "question", "resultat", "latence", "tri"],
            column_config={
                "compte": st.column_config.CheckboxColumn("Compter", width=90),
                "quand": st.column_config.TextColumn("Date", width="medium"),
                "question": st.column_config.TextColumn("Message", width="medium"),
                "resultat": st.column_config.TextColumn("Résultat"),
                "latence": st.column_config.NumberColumn("Temps", format="%.1f s", width=70),
                "tri": st.column_config.TextColumn("Tri", width=120),
            })
        if st.form_submit_button("Enregistrer le tri", key="stats-save"):
            changed = edited.index[edited["compte"] != view["compte"]]
            if len(changed) == 0:
                st.info("Aucun changement.")
            else:
                done = set_exclusions([(int(i), recent.at[i, "date_txt"], recent.at[i, "question"],
                                        bool(edited.at[i, "compte"])) for i in changed])
                st.session_state["staff_notice"] = (
                    "ok", f"Tri enregistré : {done} message(s) mis à jour dans les statistiques.")
                st.rerun()


# ---------------------------------------------------------------------------
# Page
# ---------------------------------------------------------------------------
with st.sidebar:
    sidebar_brand("Espace secrétariat")

hero("Secrétariat pédagogique · Espace réservé", "Espace secrétariat",
     "Répondez aux questions que l'assistant n'a pas pu traiter seul. Vos réponses sont "
     "transmises à l'étudiant et peuvent enrichir la base de connaissances.",
     [("hashtag", "Demandes numérotées"), ("envelope", "Réponse par e-mail"),
      ("book", "Base enrichie après validation")])

if not st.session_state.get("staff_ok"):
    login_form()
    st.stop()

rows = load_escalations()
waiting = [r for r in rows if not r["reponse_humaine"].strip()]
entries = knowledge_entries()
questions = load_questions()
positive, negative = feedback_summary()
votes = positive + negative

with st.sidebar:
    mode = "SMTP (envoi réel)" if config.smtp_configured() else "démo (logs/emails)"
    st.markdown(f"""
<div class="side-title">{fa("chart-simple")} Suivi</div>
<div class="kv"><span>Questions posées</span><span>{sum(counts_in_stats(q) for q in questions)}</span></div>
<div class="kv"><span>Questions transmises</span><span>{len(rows)}</span></div>
<div class="kv"><span>En attente</span><span>{len(waiting)}</span></div>
<div class="kv"><span>Réponses dans la base</span><span>{len(entries)}</span></div>
<div class="kv"><span>E-mails</span><span>{mode}</span></div>
""", unsafe_allow_html=True)
    st.markdown("<br>", unsafe_allow_html=True)
    if st.button("Actualiser", key="staff-refresh", width="stretch"):
        st.rerun()
    if st.button("Se déconnecter", key="staff-logout", width="stretch"):
        st.session_state.staff_ok = False
        st.rerun()
    st.caption(f"Application des étudiants : {STUDENT_APP_URL}")

if notice := st.session_state.pop("staff_notice", None):
    kind, text = notice
    (st.success if kind == "ok" else st.warning)(text)

c1, c2, c3, c4 = st.columns(4)
c1.metric("Questions transmises", len(rows))
c2.metric("En attente", len(waiting))
c3.metric("Traitées", len(rows) - len(waiting))
c4.metric("Satisfaction étudiants", f"{positive / votes:.0%}" if votes else "–",
          help=f"{positive} avis positifs / {negative} avis négatifs ({config.FEEDBACK_FILE.name})")

tab_queue, tab_stats, tab_history, tab_kb = st.tabs(
    [f"À traiter ({len(waiting)})", "Statistiques", "Historique",
     f"Base de connaissances ({len(entries)})"])

with tab_queue:
    if not waiting:
        st.info("Aucune question en attente. Cliquez sur « Actualiser » pour voir les nouvelles demandes.")
    for r in reversed(waiting):  # la plus récente en premier
        pending_card(r)

with tab_stats:
    render_stats(questions)

with tab_history:
    if not rows:
        st.info("Aucune demande pour l'instant.")
    else:
        df = pd.DataFrame(rows).iloc[::-1]
        df["email_etudiant"] = df["email_etudiant"].map(mask_email)
        df["message_etudiant"] = df["message_etudiant"].where(df["message_etudiant"] != "", df["question"])
        df = df[["ticket", "date", "message_etudiant", "question", "raison", "email_etudiant", "email_envoye",
                 "traite_par", "reponse_humaine", "date_reponse", "brouillon_ia"]]
        st.dataframe(
            df, width="stretch", hide_index=True,
            column_config={
                "ticket": st.column_config.TextColumn("Demande", width="small"),
                "date": st.column_config.TextColumn("Transmise le", width="medium"),
                "message_etudiant": st.column_config.TextColumn("Message de l'étudiant", width="large"),
                "question": st.column_config.TextColumn("Question comprise"),
                "raison": st.column_config.TextColumn("Raison"),
                "email_etudiant": st.column_config.TextColumn("E-mail", width="small"),
                "email_envoye": st.column_config.TextColumn("Envoi", width="small"),
                "traite_par": st.column_config.TextColumn("Traité par", width="small"),
                "reponse_humaine": st.column_config.TextColumn("Réponse du secrétariat"),
                "date_reponse": st.column_config.TextColumn("Répondu le", width="medium"),
                "brouillon_ia": st.column_config.TextColumn("Brouillon de l'IA"),
            },
        )
        st.download_button("Télécharger l'historique (CSV)", key="dl-history",
                           data=df.to_csv(index=False, sep=";").encode("utf-8-sig"),
                           file_name="demandes_secretariat.csv", mime="text/csv")

with tab_kb:
    st.caption(f"Réponses validées par le secrétariat, enregistrées dans "
               f"{config.KNOWLEDGE_FILE.relative_to(config.ROOT).as_posix()} et utilisées par l'assistant.")
    if not entries:
        st.info("Aucune réponse ajoutée pour l'instant. Cochez « Ajouter à la base de connaissances » "
                "en répondant à une demande.")
    for q, a in reversed(entries):
        st.markdown(f'<div class="card answer"><div class="label">{fa("book")} {html.escape(q)}</div>'
                    f'<div class="body">{html.escape(a).replace(chr(10), "<br>")}</div></div>',
                    unsafe_allow_html=True)
