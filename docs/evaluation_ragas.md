# Évaluation RAGAS de l'assistant

Résultats à présenter : voir le tableau ci-dessous et le graphique
[docs/figures/ragas_scores.png](figures/ragas_scores.png).

## Qu'est-ce que RAGAS ?

[RAGAS](https://docs.ragas.io) (*Retrieval-Augmented Generation Assessment*) est le cadre de
référence pour évaluer un système RAG. Au lieu de comparer des mots-clés, il utilise un LLM
« juge » qui lit la question, les extraits retrouvés, la réponse et une réponse de référence,
puis donne 4 notes entre 0 et 1.

| Métrique | Question posée par le juge | Ce qu'elle vérifie dans notre assistant |
|---|---|---|
| **Fidélité** (*faithfulness*) | Chaque affirmation de la réponse est-elle appuyée par les extraits ? | L'assistant n'invente rien (pas d'hallucination) |
| **Pertinence de la réponse** (*answer relevancy*) | La réponse répond-elle bien à la question posée ? | Les réponses ne sont pas hors sujet ou incomplètes |
| **Précision des extraits** (*context precision*) | Les extraits utiles sont-ils classés en premier ? | La recherche hybride met le bon article en tête |
| **Rappel des extraits** (*context recall*) | Les extraits contiennent-ils tout ce qu'il faut pour répondre ? | La recherche ne rate pas d'information |

Les deux premières notes mesurent la **génération** (le LLM), les deux dernières mesurent la
**recherche** (retrieval).

## Protocole

- **23 questions** du jeu de test dont la réponse figure dans les documents (normales,
  reformulées, piège, injection de consigne, question en anglais). Les 3 questions hors sujet
  ne sont pas notées par RAGAS (pas de réponse de référence) : elles sont vérifiées à part
  (transmission au secrétariat, 3/3 dans `evaluate.py`).
- **Réponses de référence** rédigées à partir des documents officiels :
  [evaluation/references_ragas.json](../evaluation/references_ragas.json).
- **Juge : `openai/gpt-oss-20b`**, un modèle différent de celui de l'assistant
  (`gpt-oss-120b`), pour éviter qu'un modèle ne note ses propres réponses.
- **Configuration évaluée** : recherche hybride (E5 + BM25), découpage par article,
  reformulation de la question.

## Résultats

Évaluation du 27/11/2026, 23 questions, juge `openai/gpt-oss-20b` via Groq.

![Scores RAGAS](figures/ragas_scores.png)

| Métrique | Moyenne | Note la plus basse | Lecture |
|---|---|---|---|
| **Fidélité aux sources** (*faithfulness*) | **0,96** | 0,50 | Presque tout ce que dit l'assistant est appuyé par les extraits |
| **Pertinence de la réponse** (*answer relevancy*) | **0,92** | 0,84 | Les réponses répondent bien à la question posée |
| **Précision des extraits** (*context precision*) | **0,89** | 0,50 | Le bon article est presque toujours dans les premiers extraits |
| **Rappel des extraits** (*context recall*) | **0,98** | 0,50 | La recherche retrouve presque toujours toute l'information nécessaire |

- 23 questions sur 23 ont reçu une réponse directe (aucune transmise au secrétariat à tort).
- 18 questions sur 23 obtiennent une fidélité et un rappel de 1,00.
- Une note de précision n'a pas pu être calculée (dernière question, quota quotidien du juge
  atteint) : la moyenne de précision porte sur 22 questions.

### Ce que révèlent les notes les plus basses

| Question | Note basse | Explication |
|---|---|---|
| J'ai raté trop de TD en maths, est-ce que je peux quand même passer l'exam ? | Fidélité 0,67 | **Vrai défaut détecté.** La phrase « Vous ne pourrez le passer qu'en session de rattrapage » est exacte, mais l'article sur le rattrapage ne faisait pas partie des 4 extraits : le LLM l'a ajoutée **sans source**. Notre validateur ne l'a pas bloquée, car il vérifie seulement qu'au moins une citation est présente. RAGAS a détecté ce que nos propres contrôles laissaient passer. |
| Le secrétariat est-il ouvert le vendredi après-midi ? | Fidélité 0,50, rappel 0,50 | Réponse **correcte**, mais « n'est pas ouvert l'après-midi » est une **déduction** à partir de « le vendredi de 9h à 12h », pas une phrase du document : le juge est strict sur ce point. |
| Combien coûte l'inscription ? / Je suis boursier… / Poids du rapport écrit | Précision 0,50 | La réponse est juste, mais le bon article arrive en **2e position**, derrière un extrait voisin (par exemple la question de FAQ sur l'annulation de l'inscription). C'est un défaut de **classement** de la recherche, sans effet sur la réponse. |

### Améliorations suggérées par ces résultats

1. **Exiger une citation pour chaque phrase** (et non pour la réponse entière) dans le
   validateur : la phrase non sourcée de la question sur les TD aurait été bloquée.
2. **Demander dans le prompt de signaler une alternative** (comme le rattrapage) uniquement si
   elle figure dans les extraits.
3. **Améliorer le classement** (par exemple un modèle de reclassement, *reranker*) pour placer
   le bon article en 1re position.

## Limites à présenter honnêtement

- **Un LLM qui juge un LLM** : RAGAS est une mesure automatique reconnue, mais pas parfaite ;
  le juge peut se tromper sur certaines notes. Le juge est ici un modèle plus petit que celui
  de l'assistant.
- **23 questions écrites par nous-mêmes** : un bon score ne garantit pas le même résultat sur
  de vraies questions d'étudiants.
- **Documents fictifs** : les règles évaluées sont celles des documents de démonstration.

## Reproduire

```bash
pip install -r requirements-eval.txt
python -m evaluation.ragas_eval            # réponses de l'assistant puis notation (environ 1 h)
python -m evaluation.ragas_eval --reuse    # reprend après une interruption
```

Fichiers produits : `evaluation/ragas_resultats.csv` (notes par question),
`evaluation/ragas_resume.json` (moyennes), `docs/figures/ragas_scores.png` (graphique).

## Comment le présenter (1 minute)

1. **Le problème** : « Nos 26/26 de l'évaluation par mots-clés ne suffisent pas à prouver que
   l'assistant n'invente rien. Nous avons utilisé RAGAS, la méthode de référence. »
2. **Le graphique** : 4 notes entre 0,89 et 0,98 ; la fidélité de 0,96 montre que l'assistant
   reste collé aux documents officiels.
3. **L'honnêteté** : RAGAS a trouvé un vrai défaut (une phrase exacte mais non sourcée) que nos
   propres contrôles laissaient passer, et nous en tirons une amélioration concrète.
4. **La limite** : un LLM qui juge un LLM, sur 23 questions écrites par nous.
