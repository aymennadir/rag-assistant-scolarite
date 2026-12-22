"""Éléments d'interface communs aux deux applications (étudiants et secrétariat)."""
import base64
from pathlib import Path

import streamlit as st

from src import config

APP_DIR = Path(__file__).resolve().parent
LOGO_PATH = APP_DIR / "assets" / "emsi_logo.png"


def setup_page(title: str, tab_icons: list[str]) -> None:
    """Configuration de la page, thème EMSI et icônes Font Awesome des onglets.

    tab_icons : code Font Awesome de chaque onglet, dans l'ordre (ex. "f086" pour comments).
    """
    st.set_page_config(page_title=title, page_icon=str(APP_DIR / "assets" / "emsi_icon.png"),
                       layout="wide")
    tabs_css = "".join(f'[data-testid="stTab"][data-key="{i}"] p::before {{ content: "\\{code}"; }}'
                       for i, code in enumerate(tab_icons))
    st.markdown(f"<style>{(APP_DIR / 'style.css').read_text(encoding='utf-8')}{tabs_css}</style>",
                unsafe_allow_html=True)


@st.cache_data
def _logo_data_uri(path: str) -> str:
    """Logo intégré directement dans la page (pas besoin de servir un fichier)."""
    return "data:image/png;base64," + base64.b64encode(Path(path).read_bytes()).decode()


def logo() -> str:
    return _logo_data_uri(str(LOGO_PATH))


def fa(name: str, style: str = "solid") -> str:
    """Icône Font Awesome (chargée dans style.css)."""
    return f'<i class="fa-{style} fa-{name}"></i>'


def fmt_date(iso: str) -> str:
    """2026-11-27T10:05:00 -> 27/11/2026 à 10:05"""
    try:
        d, t = iso.split("T")
        y, m, dd = d.split("-")
        return f"{dd}/{m}/{y} à {t[:5]}"
    except ValueError:
        return iso


def model_label() -> str:
    if config.LLM_PROVIDER == "anthropic":
        return f"Claude · {config.CLAUDE_MODEL}"
    return f"Groq · {config.GROQ_MODEL.split('/')[-1]}"


def hero(eyebrow: str, title: str, text: str, badges: list[tuple[str, str]]) -> None:
    """Bandeau d'en-tête aux couleurs de l'EMSI. badges : [(icône, texte), ...]"""
    badges_html = "".join(f'<span class="badge">{fa(icon)} {label}</span>' for icon, label in badges)
    st.markdown(f"""
<div class="hero">
  <div class="hero-top">
    <img src="{logo()}" alt="EMSI - École Marocaine des Sciences de l'Ingénieur">
    <div class="hero-sep"></div>
    <div class="hero-text">
      <div class="eyebrow">{eyebrow}</div>
      <h1>{title}</h1>
      <p>{text}</p>
    </div>
  </div>
  <div class="badges">{badges_html}</div>
  <div class="hero-bar"><span class="g"></span><span class="a"></span><span class="k"></span></div>
</div>""", unsafe_allow_html=True)


def sidebar_brand(subtitle: str) -> None:
    st.markdown(f"""
<div class="brand">
  <img src="{logo()}" alt="EMSI - École Marocaine des Sciences de l'Ingénieur">
  <div class="sub">{subtitle}</div>
</div>""", unsafe_allow_html=True)
