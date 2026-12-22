"""Envoi de la réponse du secrétariat par e-mail.

- SMTP configuré dans .env (SMTP_HOST, SMTP_USER, SMTP_PASSWORD…) : l'e-mail est réellement envoyé.
- Sinon, MODE DÉMO : l'e-mail est enregistré dans logs/emails/<ticket>.eml (ouvrable avec
  Outlook ou Thunderbird), ce qui permet de montrer le fonctionnement sans compte de messagerie.
"""
import html
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path

from .config import (EMAIL_OUTBOX, SMTP_FROM, SMTP_HOST, SMTP_PASSWORD, SMTP_PORT, SMTP_USER,
                     smtp_configured)


@dataclass
class SendResult:
    ok: bool
    mode: str     # "smtp" ou "demo"
    detail: str   # message lisible pour le secrétariat


def build_message(to: str, ticket: str, question: str, response: str, handled_by: str) -> EmailMessage:
    msg = EmailMessage()
    msg["Subject"] = f"Réponse du secrétariat à votre demande #{ticket}"
    msg["From"] = SMTP_FROM or "Secrétariat pédagogique <secretariat@exemple.invalid>"
    msg["To"] = to
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain="assistant-scolarite.local")
    text = (f"Bonjour,\n\nVous avez posé la question suivante à l'assistant de scolarité :\n"
            f"« {question} »\n\nRéponse du secrétariat pédagogique ({handled_by}) :\n{response}\n\n"
            f"Référence de votre demande : #{ticket}\n"
            f"Vous pouvez aussi la consulter dans l'onglet « Mes demandes » de l'assistant.\n\n"
            f"Cordialement,\nLe secrétariat pédagogique\n")
    msg.set_content(text)
    e = html.escape
    msg.add_alternative(f"""<!doctype html><html><body style="font-family:Arial,sans-serif;color:#26292A">
<div style="max-width:560px;border:1px solid #E1E4E1;border-top:5px solid #00893A;border-radius:10px;padding:20px">
  <p style="color:#525252;font-size:12px;letter-spacing:1px;text-transform:uppercase;margin:0">Secrétariat pédagogique</p>
  <h2 style="color:#00893A;margin:6px 0 16px">Réponse à votre demande #{e(ticket)}</h2>
  <p style="margin:0 0 6px;color:#6B7070">Votre question :</p>
  <p style="margin:0 0 16px;font-style:italic">« {e(question)} »</p>
  <p style="margin:0 0 6px;color:#6B7070">Réponse ({e(handled_by)}) :</p>
  <p style="margin:0 0 16px;white-space:pre-line">{e(response)}</p>
  <p style="font-size:12px;color:#6B7070;margin:0">Vous pouvez aussi consulter cette réponse dans l'onglet
  « Mes demandes » de l'assistant, avec le numéro #{e(ticket)}.</p>
</div></body></html>""", subtype="html")
    return msg


def send_answer_email(to: str, ticket: str, question: str, response: str, handled_by: str,
                      outbox: Path = EMAIL_OUTBOX) -> SendResult:
    msg = build_message(to, ticket, question, response, handled_by)
    if not smtp_configured():
        outbox.mkdir(parents=True, exist_ok=True)
        path = outbox / f"{ticket}.eml"
        path.write_bytes(bytes(msg))
        return SendResult(True, "demo", f"mode démo : e-mail enregistré dans {path.name}")
    try:
        context = ssl.create_default_context()
        if SMTP_PORT == 465:
            server = smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=15, context=context)
        else:
            server = smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=15)
            server.starttls(context=context)
        with server:
            server.login(SMTP_USER, SMTP_PASSWORD)
            server.send_message(msg)
        return SendResult(True, "smtp", f"e-mail envoyé à {to}")
    except (smtplib.SMTPException, OSError) as e:
        return SendResult(False, "smtp", f"échec de l'envoi ({type(e).__name__}) : {e}")


def mask_email(email: str) -> str:
    """a.b@exemple.com -> a***@exemple.com (affichage dans la file du secrétariat)."""
    if "@" not in email:
        return email
    name, domain = email.split("@", 1)
    return f"{name[:1]}***@{domain}"
