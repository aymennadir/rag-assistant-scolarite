"""Messages qui ne sont pas des questions."""
from src.smalltalk import GREETING_REPLY, NEGATIVE_REPLY, THANKS_REPLY, is_comment, reply_to
from src.stats import counts_in_stats


def test_pas_des_questions():
    for m in ["hello", "Bonjour", "merci", "ok", "votre reponse est mauvaise", "c est faute", "test"]:
        assert is_comment(m), m


def test_vraies_questions():
    for m in ["Combien coûte l'inscription ?", "frais inscription", "bonjour, combien coute le duplicata",
              "J'ai raté trop de TD je peux passer l'exam", "c est faux pour le stage, combien de semaines",
              "Quel est le menu", "Merci, et pour le rattrapage ?"]:
        assert not is_comment(m), m


def test_reponses_adaptees():
    assert reply_to("votre réponse est fausse") == NEGATIVE_REPLY
    assert reply_to("merci beaucoup") == THANKS_REPLY
    assert reply_to("salut") == GREETING_REPLY


def test_choix_du_secretariat_prioritaire():
    assert not counts_in_stats({"question": "merci", "exclue": ""})       # automatique
    assert counts_in_stats({"question": "merci", "exclue": "non"})        # réintégré à la main
    assert not counts_in_stats({"question": "Combien ?", "exclue": "oui"})  # retiré à la main
