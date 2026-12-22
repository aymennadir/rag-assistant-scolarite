"""Génère des documents PDF FICTIFS, d'aspect officiel, pour tester l'assistant.

Usage (depuis la racine du projet) :
    python -m scripts.generate_sample_pdfs

Crée :
  data/raw/          5 documents « officiels » indexés par l'assistant
  data/cas_limites/  2 documents pour démontrer les limites (non indexés par défaut)

Les faits (dates, montants, règles) sont cohérents entre les documents et avec
evaluation/questions_test.csv : ne les modifiez pas sans mettre à jour le jeu de test.
"""
import io
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont
from reportlab.graphics.shapes import Circle, Drawing, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from reportlab.platypus import (CondPageBreak, HRFlowable, KeepTogether, PageBreak, Paragraph,
                                SimpleDocTemplate, Spacer, Table, TableStyle)
from reportlab.platypus.tableofcontents import TableOfContents

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
LIMITS = ROOT / "data" / "cas_limites"

ETABLISSEMENT = "Institut Supérieur Exemple"
MENTION = "Document fictif créé pour un projet pédagogique"
WIDTH = A4[0] - 4 * cm  # largeur utile (marges de 2 cm)

NAVY = colors.HexColor("#1F3A5F")
NAVY_DARK = colors.HexColor("#172B46")
GOLD = colors.HexColor("#C9A227")
GOLD_SOFT = colors.HexColor("#F7F0DA")
BLUE_SOFT = colors.HexColor("#E8EEF6")
LINE = colors.HexColor("#C9D3E0")
MUTED = colors.HexColor("#6B7280")
INK = colors.HexColor("#1E2A38")

# --- Styles : titres à empattements (Times), texte en Helvetica ---------------
S = {
    "brand": ParagraphStyle("brand", fontName="Times-Bold", fontSize=13, leading=15, textColor=NAVY),
    "brand_sub": ParagraphStyle("brand_sub", fontName="Helvetica", fontSize=8, leading=10, textColor=MUTED),
    "title": ParagraphStyle("title", fontName="Times-Bold", fontSize=24, leading=28, textColor=NAVY_DARK,
                            spaceBefore=14, spaceAfter=2),
    "subtitle": ParagraphStyle("subtitle", fontName="Helvetica", fontSize=10.5, leading=14, textColor=MUTED,
                               spaceAfter=10),
    "meta": ParagraphStyle("meta", fontName="Helvetica", fontSize=8.5, leading=11, textColor=INK),
    "titre": ParagraphStyle("titre", fontName="Times-Bold", fontSize=14, leading=18, textColor=colors.white,
                            alignment=TA_CENTER),
    "h2": ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=11.5, leading=15, textColor=NAVY,
                         spaceBefore=12, spaceAfter=4, keepWithNext=1),
    "body": ParagraphStyle("body", fontName="Helvetica", fontSize=10, leading=14.5, textColor=INK,
                           spaceAfter=5),
    "small": ParagraphStyle("small", fontName="Helvetica", fontSize=8.5, leading=11.5, textColor=MUTED),
    "cell": ParagraphStyle("cell", fontName="Helvetica", fontSize=9, leading=12, textColor=INK),
    "cell_head": ParagraphStyle("cell_head", fontName="Helvetica-Bold", fontSize=8.5, leading=11,
                                textColor=colors.white),
    "callout_t": ParagraphStyle("callout_t", fontName="Helvetica-Bold", fontSize=9.5, leading=13,
                                textColor=colors.HexColor("#7A5E0C"), spaceAfter=3),
    "callout": ParagraphStyle("callout", fontName="Helvetica", fontSize=9.5, leading=13.5, textColor=INK,
                              leftIndent=10, bulletIndent=0),
    "q": ParagraphStyle("q", fontName="Helvetica-Bold", fontSize=10, leading=14, textColor=NAVY,
                        spaceBefore=6, spaceAfter=2),
    "toc_title": ParagraphStyle("toc_title", fontName="Times-Bold", fontSize=13, leading=16, textColor=NAVY,
                                spaceBefore=6, spaceAfter=6),
}


# ---------------------------------------------------------------------------
# Mise en page commune
# ---------------------------------------------------------------------------
def canvas_factory(title: str, reference: str):
    """Canvas qui ajoute en-tête et pied de page avec « Page X / Y »."""

    class NumberedCanvas(canvas.Canvas):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._pages = []

        def showPage(self):
            self._pages.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total = len(self._pages)
            for state in self._pages:
                self.__dict__.update(state)
                self._decorate(total)
                super().showPage()
            super().save()

        def _decorate(self, total: int) -> None:
            w, h = A4
            n = self._pageNumber
            self.saveState()
            if n > 1:  # la première page porte déjà le bloc de titre
                self.setFillColor(NAVY)
                self.setFont("Times-Bold", 9)
                self.drawString(2 * cm, h - 1.25 * cm, ETABLISSEMENT)
                self.setFont("Helvetica", 8.5)
                self.setFillColor(MUTED)
                self.drawRightString(w - 2 * cm, h - 1.25 * cm, f"{title}  ·  {reference}")
                self.setStrokeColor(GOLD)
                self.setLineWidth(0.8)
                self.line(2 * cm, h - 1.45 * cm, w - 2 * cm, h - 1.45 * cm)
            self.setStrokeColor(LINE)
            self.setLineWidth(0.5)
            self.line(2 * cm, 1.6 * cm, w - 2 * cm, 1.6 * cm)
            self.setFont("Helvetica-Oblique", 7.5)
            self.setFillColor(MUTED)
            self.drawString(2 * cm, 1.15 * cm, MENTION)
            self.setFont("Helvetica-Bold", 8)
            self.setFillColor(NAVY)
            self.drawRightString(w - 2 * cm, 1.15 * cm, f"Page {n} / {total}")
            self.restoreState()

    return NumberedCanvas


class OfficialDoc(SimpleDocTemplate):
    """Ajoute signets PDF (panneau de navigation) et entrées de sommaire."""

    def afterFlowable(self, flowable):
        bookmark = getattr(flowable, "_bookmark", None)
        if bookmark:
            level, text = bookmark
            key = f"s{abs(hash(text))}"
            self.canv.bookmarkPage(key)
            self.canv.addOutlineEntry(text, key, level=level, closed=False)
            self.notify("TOCEntry", (level, text, self.page, key))


def logo(size: float = 44) -> Drawing:
    d = Drawing(size, size)
    d.add(Circle(size / 2, size / 2, size / 2 - 1, fillColor=NAVY, strokeColor=GOLD, strokeWidth=2))
    d.add(String(size / 2, size / 2 - 6, "IS", fontName="Times-Bold", fontSize=17,
                 fillColor=GOLD, textAnchor="middle"))
    return d


def cover(title: str, subtitle: str, meta: list[tuple[str, str]]) -> list:
    brand = Table(
        [[logo(), [Paragraph(ETABLISSEMENT.upper(), S["brand"]),
                   Paragraph("Direction des études · Secrétariat pédagogique", S["brand_sub"])]]],
        colWidths=[1.8 * cm, WIDTH - 1.8 * cm],
    )
    brand.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                               ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    cells = [Paragraph(f'<font size="6.5" color="#6B7280">{k.upper()}</font><br/><b>{v}</b>', S["meta"])
             for k, v in meta]
    meta_table = Table([cells], colWidths=[WIDTH / len(cells)] * len(cells))
    meta_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), BLUE_SOFT),
        ("LINEABOVE", (0, 0), (-1, 0), 2, NAVY),
        ("LINEAFTER", (0, 0), (-2, -1), 0.5, LINE),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
    ]))
    return [brand, HRFlowable(width="100%", thickness=1.5, color=GOLD, spaceBefore=6, spaceAfter=0),
            Paragraph(title, S["title"]), Paragraph(subtitle, S["subtitle"]), meta_table, Spacer(1, 12)]


def titre(text: str) -> list:
    """Bandeau de titre de partie (niveau 0 du sommaire), jamais seul en bas de page."""
    p = Paragraph(text, S["titre"])
    t = Table([[p]], colWidths=[WIDTH])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), NAVY),
                           ("LINEBELOW", (0, 0), (-1, -1), 2, GOLD),
                           ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))
    t._bookmark = (0, text)
    return [CondPageBreak(5 * cm), Spacer(1, 8), t]


def h2(text: str, level: int = 1) -> Paragraph:
    p = Paragraph(text, S["h2"])
    p._bookmark = (level, text)
    return p


def paras(*texts: str) -> list:
    return [Paragraph(t, S["body"]) for t in texts]


def callout(title: str, items: list[str], color=GOLD, background=GOLD_SOFT) -> Table:
    content = [Paragraph(title, S["callout_t"])] + [
        Paragraph(i, S["callout"], bulletText="•") for i in items]
    t = Table([[content]], colWidths=[WIDTH])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), background),
        ("LINEBEFORE", (0, 0), (0, -1), 3, color),
        ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ("LEFTPADDING", (0, 0), (-1, -1), 12), ("RIGHTPADDING", (0, 0), (-1, -1), 12),
    ]))
    return KeepTogether([Spacer(1, 4), t, Spacer(1, 8)])


def table(rows: list[list[str]], widths_cm: list[float]) -> Table:
    data = [[Paragraph(x, S["cell_head"] if i == 0 else S["cell"]) for x in r] for i, r in enumerate(rows)]
    t = Table(data, colWidths=[w * cm for w in widths_cm], repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("LINEBELOW", (0, 0), (-1, 0), 1.5, GOLD),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F5F7FA")]),
        ("LINEBELOW", (0, 1), (-1, -1), 0.4, LINE),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    return t


def toc() -> list:
    t = TableOfContents()
    t.levelStyles = [
        ParagraphStyle("toc0", fontName="Times-Bold", fontSize=10.5, leading=15, textColor=NAVY,
                       leftIndent=0, spaceBefore=4),
        ParagraphStyle("toc1", fontName="Helvetica", fontSize=9.5, leading=13, textColor=INK, leftIndent=14),
    ]
    return [Paragraph("Sommaire", S["toc_title"]), t, PageBreak()]


def signature(lines: list[str]) -> Table:
    t = Table([["", [Paragraph(x, S["small"] if i else S["meta"]) for i, x in enumerate(lines)]]],
              colWidths=[WIDTH - 7 * cm, 7 * cm])
    t.setStyle(TableStyle([("LINEABOVE", (1, 0), (1, 0), 0.6, NAVY), ("TOPPADDING", (0, 0), (-1, -1), 6)]))
    return KeepTogether([Spacer(1, 18), t])


def build(path: Path, title: str, subtitle: str, reference: str, meta: list[tuple[str, str]],
          story: list, keywords: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = OfficialDoc(str(path), pagesize=A4, title=title, author=ETABLISSEMENT, subject=subtitle,
                      keywords=keywords, creator="scripts/generate_sample_pdfs.py",
                      leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2.1 * cm, bottomMargin=2.1 * cm)
    doc.multiBuild(cover(title, subtitle, meta) + story, canvasmaker=canvas_factory(title, reference))
    print(f"  créé : {path.relative_to(ROOT)}")


# ---------------------------------------------------------------------------
# 1. Règlement des études
# ---------------------------------------------------------------------------
def reglement() -> None:
    story = toc() + [
        h2("Préambule", level=0),
        *paras(
            "Le présent règlement fixe les règles applicables à la scolarité des étudiants inscrits à "
            "l'Institut Supérieur Exemple. Il a été adopté par le conseil pédagogique le 30 juin 2026 et "
            "s'applique à compter de l'année universitaire 2026-2027. Tout étudiant inscrit est réputé en "
            "avoir pris connaissance.",
        ),
        *titre("TITRE I - INSCRIPTION"),
        h2("Article 1 - Inscription administrative"),
        *paras(
            "L'inscription administrative est obligatoire chaque année. Elle se fait en ligne sur l'espace "
            "étudiant entre le 1er septembre et le 15 octobre. Passé le 15 octobre, une inscription tardive "
            "reste possible jusqu'au 31 octobre, sur demande écrite motivée adressée au secrétariat "
            "pédagogique. Aucune inscription n'est acceptée après le 31 octobre.",
            "Les droits d'inscription s'élèvent à 250 euros. Les étudiants boursiers en sont exonérés sur "
            "présentation de leur attestation de bourse.",
        ),
        callout("À retenir", [
            "Inscription en ligne du 1er septembre au 15 octobre.",
            "Inscription tardive sur demande motivée jusqu'au 31 octobre, aucune inscription ensuite.",
            "Droits d'inscription : 250 euros, exonération pour les étudiants boursiers.",
        ]),
        h2("Article 2 - Inscription pédagogique"),
        *paras(
            "L'inscription pédagogique consiste à choisir les modules optionnels du semestre. Elle se fait "
            "sur l'espace étudiant au plus tard trois semaines après le début de chaque semestre. Un "
            "étudiant qui n'a pas effectué son inscription pédagogique ne peut pas être évalué dans les "
            "modules optionnels.",
        ),
        *titre("TITRE II - ASSIDUITÉ"),
        h2("Article 3 - Présence aux enseignements"),
        *paras(
            "La présence aux travaux dirigés (TD) et aux travaux pratiques (TP) est obligatoire. Au-delà de "
            "trois absences non justifiées dans un même module, l'étudiant est déclaré défaillant et ne peut "
            "pas se présenter à l'examen de la session normale de ce module.",
            "La présence aux cours magistraux est fortement recommandée mais n'est pas contrôlée.",
        ),
        h2("Article 4 - Justification des absences"),
        *paras(
            "Une absence est justifiée par un certificat médical ou un document officiel remis au "
            "secrétariat dans un délai de 5 jours ouvrables après l'absence. Passé ce délai, l'absence est "
            "considérée comme non justifiée.",
        ),
        callout("À retenir", [
            "TD et TP obligatoires ; cours magistraux non contrôlés.",
            "Plus de trois absences non justifiées dans un module : étudiant défaillant, pas d'examen en "
            "session normale (le rattrapage reste possible, voir article 6).",
            "Justificatif à remettre sous 5 jours ouvrables.",
        ]),
        *titre("TITRE III - ÉVALUATION"),
        h2("Article 5 - Examens et notation"),
        *paras(
            "Chaque module est évalué par un contrôle continu (40 % de la note) et un examen final (60 % de "
            "la note). Les notes sont exprimées sur 20.",
            "Un module est validé lorsque sa note est supérieure ou égale à 10/20. Un semestre est validé "
            "lorsque la moyenne des modules, pondérée par leurs coefficients, est supérieure ou égale à "
            "10/20 et qu'aucune note de module n'est inférieure à 7/20.",
            "L'étudiant doit se présenter à l'examen muni de sa carte étudiante. Tout retard de plus de 30 "
            "minutes interdit l'accès à la salle d'examen. Le déroulement des épreuves est précisé par la "
            "charte des examens.",
        ),
        table([["Composante", "Poids dans la note du module"],
               ["Contrôle continu", "40 %"],
               ["Examen final", "60 %"]], [10, 7]),
        Spacer(1, 6),
        h2("Article 6 - Session de rattrapage"),
        *paras(
            "L'étudiant qui n'a pas validé un module peut se présenter à la session de rattrapage. Les "
            "étudiants déclarés défaillants (article 3) y sont également admis.",
            "La note retenue après le rattrapage est la meilleure des deux notes (session normale et "
            "rattrapage), plafonnée à 12/20. La session de rattrapage a lieu au mois de juin.",
        ),
        h2("Article 7 - Consultation des copies et réclamations"),
        *paras(
            "L'étudiant peut consulter sa copie lors de la séance de consultation organisée par "
            "l'enseignant. Une réclamation sur une note doit être déposée par écrit au secrétariat dans un "
            "délai de 7 jours après l'affichage des résultats.",
        ),
        h2("Article 8 - Fraude aux examens"),
        *paras(
            "Toute tentative de fraude (téléphone allumé, documents non autorisés, plagiat d'un rapport) "
            "entraîne la note de 0/20 à l'épreuve concernée et la saisine du conseil de discipline, qui peut "
            "prononcer une exclusion temporaire de l'établissement.",
            "Un rapport ou un mémoire contenant plus de 20 % de texte copié sans citation est considéré "
            "comme un plagiat.",
        ),
        *titre("TITRE IV - PROGRESSION ET DIPLÔME"),
        h2("Article 9 - Redoublement"),
        *paras(
            "L'étudiant qui ne valide pas son année après la session de rattrapage peut redoubler une seule "
            "fois par cycle. Les modules validés avec une note supérieure ou égale à 10/20 restent acquis et "
            "n'ont pas à être repassés.",
        ),
        h2("Article 10 - Diplôme et mentions"),
        *paras(
            "Le diplôme est délivré à l'étudiant qui a validé tous les semestres de sa formation ainsi que "
            "son stage de fin d'études. La mention est attribuée selon la moyenne générale du cycle :",
        ),
        table([["Moyenne générale", "Mention"],
               ["De 10 à moins de 12", "Passable"],
               ["De 12 à moins de 14", "Assez bien"],
               ["De 14 à moins de 16", "Bien"],
               ["16 et plus", "Très bien"]], [10, 7]),
        Spacer(1, 6),
        *titre("TITRE V - STAGE"),
        h2("Article 11 - Stage de fin d'études"),
        *paras(
            "Le stage de fin d'études dure entre 8 et 12 semaines. La convention de stage doit être signée "
            "par l'entreprise, l'étudiant et le responsable de formation avant le début du stage. Un stage "
            "commencé sans convention signée n'est pas pris en compte.",
            "Le rapport de stage est remis au plus tard deux semaines après la fin du stage. La soutenance "
            "est notée sur 20 et compte pour 50 % de la note du stage. Les modalités détaillées figurent "
            "dans le guide du stage de fin d'études.",
        ),
        signature(["Le Directeur des études", "Adopté par le conseil pédagogique le 30 juin 2026"]),
    ]
    build(RAW / "reglement_des_etudes.pdf", "Règlement des études",
          "Règles de scolarité applicables à tous les étudiants", "REG-ETU-2026",
          [("Référence", "REG-ETU-2026"), ("Version", "2.0"), ("Adopté le", "30 juin 2026"),
           ("Applicable", "Année 2026-2027")],
          story, "règlement, inscription, assiduité, examens, rattrapage, stage")


# ---------------------------------------------------------------------------
# 2. Calendrier universitaire
# ---------------------------------------------------------------------------
def calendrier() -> None:
    story = [
        h2("Semestre 1", level=0),
        table([["Événement", "Dates"],
               ["Inscriptions administratives en ligne", "du 1er septembre au 15 octobre 2026"],
               ["Rentrée et début du semestre 1", "lundi 14 septembre 2026"],
               ["Inscription tardive (sur demande motivée)", "jusqu'au 31 octobre 2026"],
               ["Vacances d'automne", "du 26 octobre au 1er novembre 2026"],
               ["Vacances de fin d'année", "du 19 décembre 2026 au 3 janvier 2027"],
               ["Examens du semestre 1", "du 11 au 22 janvier 2027"],
               ["Vacances d'hiver", "du 25 au 31 janvier 2027"],
               ["Publication des résultats du semestre 1", "vendredi 5 février 2027"]], [9.5, 7.5]),
        h2("Semestre 2", level=0),
        table([["Événement", "Dates"],
               ["Début du semestre 2", "lundi 1er février 2027"],
               ["Vacances de printemps", "du 5 au 18 avril 2027"],
               ["Examens du semestre 2", "du 17 au 28 mai 2027"],
               ["Session de rattrapage (semestres 1 et 2)", "du 14 au 25 juin 2027"],
               ["Publication des résultats définitifs", "vendredi 9 juillet 2027"]], [9.5, 7.5]),
        h2("Stage de fin d'études", level=0),
        table([["Événement", "Dates"],
               ["Date limite de dépôt des conventions de stage", "lundi 15 mars 2027"],
               ["Soutenances de stage", "du 6 au 17 septembre 2027"]], [9.5, 7.5]),
        Spacer(1, 8),
        callout("Remarques", [
            "Aucun cours n'a lieu pendant les périodes de vacances. Les bâtiments sont fermés du 24 décembre "
            "2026 au 1er janvier 2027 inclus.",
            "Le planning détaillé des examens (salles et horaires) est publié sur l'espace étudiant au plus "
            "tard trois semaines avant le début de chaque session.",
            "Les résultats sont publiés uniquement sur l'espace étudiant. Aucun résultat n'est communiqué "
            "par téléphone.",
        ], color=NAVY, background=BLUE_SOFT),
    ]
    build(RAW / "calendrier_universitaire_2026-2027.pdf", "Calendrier universitaire",
          "Dates clés de l'année universitaire 2026-2027", "CAL-2026",
          [("Référence", "CAL-2026"), ("Version", "1.1"), ("Publié le", "1er juillet 2026"),
           ("Période", "Sept. 2026 - Sept. 2027")],
          story, "calendrier, dates, examens, vacances, rattrapage, rentrée")


# ---------------------------------------------------------------------------
# 3. Guide du stage
# ---------------------------------------------------------------------------
def guide_stage() -> None:
    story = [
        h2("1. Objectifs du stage", level=0),
        *paras("Le stage de fin d'études permet de mettre en pratique les compétences acquises pendant la "
               "formation dans un contexte professionnel. Il est obligatoire pour l'obtention du diplôme."),
        h2("2. La procédure en 5 étapes", level=0),
        table([["Étape", "Action", "Échéance", "Responsable"],
               ["1", "Trouver une entreprise et un sujet de stage", "avant fin février", "Étudiant"],
               ["2", "Faire valider le sujet", "avant la convention", "Responsable de formation"],
               ["3", "Saisir la convention sur la plateforme des stages",
                "3 semaines avant le début, au plus tard le 15 mars 2027", "Étudiant"],
               ["4", "Faire signer la convention par les trois parties", "avant le premier jour", "Étudiant"],
               ["5", "Déposer le rapport puis soutenir",
                "2 semaines après la fin du stage ; soutenances du 6 au 17 septembre 2027", "Étudiant"]],
              [1.3, 6.2, 5.5, 4]),
        h2("3. Trouver un stage", level=0),
        *paras("La recherche du stage relève de la responsabilité de l'étudiant. Les offres reçues par "
               "l'établissement sont publiées sur la plateforme des stages de l'espace étudiant. Le sujet doit "
               "être validé par le responsable de formation avant la signature de la convention."),
        h2("4. Convention de stage", level=0),
        *paras("La convention est saisie sur la plateforme des stages au moins trois semaines avant le début "
               "du stage, et au plus tard le 15 mars 2027. Elle doit être signée par l'entreprise, l'étudiant "
               "et le responsable de formation avant le premier jour du stage."),
        callout("Attention", [
            "Un stage commencé sans convention signée n'est pas pris en compte et l'étudiant n'est pas couvert "
            "par l'assurance de l'établissement.",
        ], color=colors.HexColor("#B42318"), background=colors.HexColor("#FDECEA")),
        h2("5. Durée et gratification", level=0),
        *paras("Le stage dure entre 8 et 12 semaines à temps plein. Une durée plus courte n'est pas acceptée.",
               "Au-delà de 8 semaines de présence, l'entreprise verse obligatoirement une gratification "
               "mensuelle à l'étudiant. Le montant est indiqué dans la convention."),
        h2("6. Stage à l'étranger", level=0),
        *paras("Un stage à l'étranger est possible. L'étudiant doit fournir, en plus de la convention, une "
               "attestation d'assurance santé et rapatriement valable pour toute la durée du séjour."),
        h2("7. Rapport de stage", level=0),
        *paras("Le rapport comporte entre 30 et 50 pages, hors annexes. Il est déposé au format PDF sur la "
               "plateforme des stages au plus tard deux semaines après la fin du stage. Un rapport déposé en "
               "retard perd 2 points par jour de retard."),
        CondPageBreak(6 * cm),
        h2("8. Soutenance et notation", level=0),
        *paras("La soutenance dure 20 minutes de présentation suivies de 10 minutes de questions devant un "
               "jury de deux enseignants. Les soutenances ont lieu du 6 au 17 septembre 2027."),
        table([["Élément évalué", "Poids dans la note du stage"],
               ["Soutenance orale", "50 %"],
               ["Rapport écrit", "30 %"],
               ["Appréciation du tuteur en entreprise", "20 %"]], [10, 7]),
        Spacer(1, 8),
        callout("Documents à fournir", [
            "Convention de stage signée par les trois parties.",
            "Attestation d'assurance santé et rapatriement (stage à l'étranger uniquement).",
            "Rapport de stage au format PDF.",
            "Fiche d'appréciation remplie par le tuteur en entreprise.",
        ], color=NAVY, background=BLUE_SOFT),
    ]
    build(RAW / "guide_stage_fin_etudes.pdf", "Guide du stage de fin d'études",
          "Modalités pratiques pour la promotion 2026-2027", "GUI-STA-2026",
          [("Référence", "GUI-STA-2026"), ("Version", "1.0"), ("Publié le", "1er septembre 2026"),
           ("Public", "Étudiants de dernière année")],
          story, "stage, convention, rapport, soutenance, gratification")


# ---------------------------------------------------------------------------
# 4. FAQ scolarité
# ---------------------------------------------------------------------------
def faq() -> None:
    themes = {
        "Inscription et frais": [
            ("Comment annuler mon inscription et être remboursé ?",
             "Une demande d'annulation déposée avant le 31 octobre donne droit au remboursement des droits "
             "d'inscription, moins 23 euros de frais de dossier. Après cette date, aucun remboursement n'est "
             "possible."),
        ],
        "Documents administratifs": [
            ("Comment obtenir une attestation de scolarité ?",
             "L'attestation de scolarité est téléchargeable immédiatement sur l'espace étudiant, rubrique "
             "« Mes documents », dès que l'inscription administrative est terminée."),
            ("Comment obtenir un relevé de notes officiel ?",
             "Le relevé de notes officiel (signé et tamponné) se demande au secrétariat pédagogique. Il est "
             "disponible sous 3 jours ouvrables. Un relevé non officiel est consultable à tout moment sur "
             "l'espace étudiant."),
            ("J'ai perdu ma carte étudiante, que faire ?",
             "Faites une demande de duplicata au secrétariat avec une photo d'identité récente. Le duplicata "
             "coûte 10 euros et il est remis sous une semaine."),
        ],
        "Cours et examens": [
            ("Puis-je changer de groupe de TD ?",
             "Oui, sur demande écrite motivée (emploi salarié, problème de transport, raison médicale) "
             "déposée au secrétariat avant la fin de la deuxième semaine du semestre. Le changement dépend des "
             "places disponibles."),
            ("Je suis malade le jour d'un examen, que faire ?",
             "Envoyez un certificat médical au secrétariat dans les 5 jours ouvrables. L'absence justifiée à "
             "un examen de session normale vous permet de passer l'épreuve en session de rattrapage, sans "
             "plafonnement de la note."),
            ("Puis-je demander un aménagement d'examen (tiers-temps) ?",
             "Oui. Les étudiants en situation de handicap déposent leur demande auprès du service santé au "
             "plus tard un mois avant la première session d'examens. L'aménagement est valable pour toute "
             "l'année universitaire."),
            ("Où consulter mes notes ?",
             "Les notes sont publiées uniquement sur l'espace étudiant, rubrique « Mes résultats ». Pour "
             "contester une note, déposez une réclamation écrite au secrétariat dans les 7 jours qui suivent "
             "l'affichage des résultats."),
        ],
        "Contacter le secrétariat": [
            ("Quels sont les horaires du secrétariat pédagogique ?",
             "Le secrétariat est ouvert du lundi au jeudi de 9h à 12h et de 14h à 16h30, et le vendredi de 9h "
             "à 12h. Il est fermé pendant les vacances de fin d'année."),
            ("Comment contacter le secrétariat ?",
             "Par courriel à scolarite@institut.example, en indiquant votre nom, votre numéro étudiant et "
             "votre formation. Une réponse est apportée sous 48 heures ouvrables."),
        ],
    }
    story = []
    for theme, qr in themes.items():
        story += titre(theme.upper())
        for q, r in qr:
            story.append(KeepTogether([Paragraph(f"Q. {q}", S["q"]), Paragraph(r, S["body"])]))
        story.append(Spacer(1, 6))
    build(RAW / "faq_scolarite.pdf", "Foire aux questions - Scolarité",
          "Réponses aux questions les plus fréquentes des étudiants", "FAQ-SCOL-2026",
          [("Référence", "FAQ-SCOL-2026"), ("Version", "3.2"), ("Mise à jour", "15 septembre 2026"),
           ("Service", "Secrétariat pédagogique")],
          story, "FAQ, attestation, relevé de notes, carte étudiante, horaires, secrétariat")


# ---------------------------------------------------------------------------
# 5. Charte des examens
# ---------------------------------------------------------------------------
def charte_examens() -> None:
    story = [
        h2("1. Avant l'épreuve", level=0),
        *paras("Le planning des examens (salles et horaires) est publié sur l'espace étudiant au plus tard trois "
               "semaines avant le début de chaque session. Chaque étudiant doit vérifier sa salle et son "
               "horaire ; aucune convocation individuelle n'est envoyée.",
               "Les étudiants doivent être présents devant la salle 15 minutes avant le début de l'épreuve."),
        h2("2. Accès à la salle", level=0),
        *paras("L'accès à la salle est réservé aux étudiants munis de leur carte étudiante. Tout retard de plus "
               "de 30 minutes interdit l'accès à la salle d'examen, sans possibilité de composer plus tard.",
               "Les sacs, manteaux et téléphones éteints sont déposés à l'entrée de la salle."),
        h2("3. Pendant l'épreuve", level=0),
        *paras("Aucun étudiant ne peut quitter définitivement la salle avant la fin de la première heure "
               "d'épreuve. Les sorties temporaires ne sont autorisées qu'accompagnées d'un surveillant.",
               "Les documents et la calculatrice sont interdits, sauf mention contraire inscrite sur le sujet. "
               "La possession d'un téléphone, même éteint, sur la table est considérée comme une tentative de "
               "fraude."),
        callout("Le jour de l'examen", [
            "Arriver 15 minutes avant le début de l'épreuve, avec sa carte étudiante.",
            "Plus de 30 minutes de retard : accès refusé.",
            "Sortie définitive impossible pendant la première heure.",
            "Téléphone éteint et rangé dans le sac, à l'entrée de la salle.",
        ]),
        h2("4. Après l'épreuve", level=0),
        *paras("Les copies sont anonymes et corrigées dans un délai de trois semaines. Les résultats sont publiés "
               "sur l'espace étudiant. Les réclamations suivent l'article 7 du règlement des études."),
        h2("5. Fraude", level=0),
        *paras("Toute fraude ou tentative de fraude constatée par un surveillant fait l'objet d'un procès-verbal. "
               "Conformément à l'article 8 du règlement des études, elle entraîne la note de 0/20 à l'épreuve "
               "et la saisine du conseil de discipline."),
        h2("6. Aménagements d'examen", level=0),
        *paras("Les étudiants bénéficiant d'un aménagement (tiers-temps, salle séparée) composent dans les "
               "conditions prévues par la décision du service santé. La demande doit avoir été déposée au plus "
               "tard un mois avant la première session d'examens."),
    ]
    build(RAW / "charte_des_examens.pdf", "Charte des examens",
          "Déroulement des épreuves écrites et règles à respecter", "CHA-EXA-2026",
          [("Référence", "CHA-EXA-2026"), ("Version", "1.0"), ("Adoptée le", "30 juin 2026"),
           ("Applicable", "Toutes les sessions")],
          story, "examens, charte, retard, fraude, carte étudiante, aménagement")


# ---------------------------------------------------------------------------
# Cas limites (démonstration des échecs, étapes 5B / 6)
# ---------------------------------------------------------------------------
def note_de_service_contradictoire() -> None:
    """Contredit l'article 1 du règlement : démontre le problème des documents contradictoires."""
    story = [
        table([["Destinataires", "Objet"],
               ["Tous les étudiants inscrits en 2026-2027", "Prolongation des inscriptions administratives"]],
              [7, 10]),
        Spacer(1, 10),
        *paras("En raison d'une panne de la plateforme d'inscription survenue du 28 septembre au 1er octobre "
               "2026, la date limite des inscriptions administratives de l'année 2026-2027 est "
               "exceptionnellement reportée au 20 octobre 2026.",
               "La période d'inscription tardive est prolongée en conséquence jusqu'au 6 novembre 2026.",
               "Cette note de service prévaut sur l'article 1 du règlement des études pour l'année en cours."),
        signature(["Le Directeur des études", "Fait le 2 octobre 2026"]),
    ]
    build(LIMITS / "note_de_service_prolongation.pdf", "Note de service n° 2026-14",
          "Diffusion : affichage et espace étudiant", "NS-2026-14",
          [("Référence", "NS-2026-14"), ("Date", "2 octobre 2026"), ("Émetteur", "Direction des études"),
           ("Priorité", "Haute")],
          story, "note de service, inscription, prolongation")


def pdf_scanne() -> None:
    """PDF composé uniquement d'une image : aucun texte extractible sans OCR."""
    LIMITS.mkdir(parents=True, exist_ok=True)
    w, h = 1240, 1754  # A4 à 150 dpi
    img = Image.new("RGB", (w, h), (246, 243, 234))
    draw = ImageDraw.Draw(img)
    try:
        font, bold = ImageFont.truetype("times.ttf", 30), ImageFont.truetype("timesbd.ttf", 42)
    except OSError:
        font = bold = ImageFont.load_default()
    draw.text((140, 150), "INSTITUT SUPÉRIEUR EXEMPLE", fill=(40, 40, 40), font=font)
    draw.text((140, 230), "Règlement intérieur de la bibliothèque", fill=(20, 20, 20), font=bold)
    lignes = [
        "Article 1. La bibliothèque est ouverte du lundi au samedi de 8h à 20h.",
        "Article 2. Chaque étudiant peut emprunter 5 ouvrages pour 3 semaines.",
        "Article 3. Tout retard entraîne une suspension du droit d'emprunt",
        "                d'une semaine par jour de retard.",
        "Article 4. Les ordinateurs sont réservés à la recherche documentaire.",
    ]
    for i, ligne in enumerate(lignes):
        draw.text((140, 340 + i * 55), ligne, fill=(30, 30, 30), font=font)
    # Tampon
    cx, cy, r = 930, 900, 150
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(40, 70, 150), width=6)
    draw.ellipse((cx - r + 14, cy - r + 14, cx + r - 14, cy + r - 14), outline=(40, 70, 150), width=2)
    draw.text((cx, cy), "APPROUVÉ", fill=(40, 70, 150), font=bold, anchor="mm")
    # Effet « scanner » : grain, léger flou, légère rotation
    random.seed(7)
    noise = Image.effect_noise((w, h), 18).convert("RGB")
    img = Image.blend(img, noise, 0.08).filter(ImageFilter.GaussianBlur(0.6))
    img = img.rotate(0.8, expand=False, fillcolor=(230, 228, 220))

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=70)
    buf.seek(0)
    path = LIMITS / "reglement_bibliotheque_scanne.pdf"
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setTitle("Scan - Règlement de la bibliothèque")
    c.drawImage(ImageReader(buf), 0, 0, width=A4[0], height=A4[1])
    c.save()
    print(f"  créé : {path.relative_to(ROOT)}")


def main() -> None:
    print("Documents indexés (data/raw) :")
    reglement()
    calendrier()
    guide_stage()
    faq()
    charte_examens()
    print("Cas limites (data/cas_limites) :")
    note_de_service_contradictoire()
    pdf_scanne()


if __name__ == "__main__":
    main()
