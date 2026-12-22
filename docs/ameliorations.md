# Améliorations de la recherche : mesures avant / après

Matériau pour l'étape 6 du rapport (*Self-evaluation & creativity*). Toutes les mesures sont
reproductibles : chaque amélioration s'active ou se désactive dans `.env`, et chaque exécution
de l'évaluation est enregistrée dans `evaluation/historique.csv`.

## Le problème de départ

Avec la configuration initiale, 4 questions sur 26 échouaient. Le LLM n'était pas en cause :
**le bon extrait n'était pas retrouvé**, donc il n'était jamais envoyé au modèle. Exemples :

| Question | Rang du bon extrait (sur 10) |
|---|---|
| Combien coûte un duplicata de carte étudiante ? | 8e |
| Quelle est la note maximale après le rattrapage ? | 7e |
| What is the deadline for registration? | 9e |
| Quand ont lieu les examens du semestre 1 ? | non trouvé |

Seuls les 4 premiers extraits sont envoyés au LLM : la qualité de la **recherche** limite donc
la qualité de la **réponse**.

## Les quatre améliorations

| # | Amélioration | Principe | Type |
|---|---|---|---|
| 1 | **Recherche hybride** | On combine la recherche par le sens (embeddings) et la recherche par mots-clés (BM25). Les deux classements sont fusionnés par *Reciprocal Rank Fusion*. | Déterministe |
| 2 | **Meilleur modèle d'embeddings** | `multilingual-e5-small`, entraîné spécifiquement pour la recherche et multilingue, remplace `paraphrase-multilingual-MiniLM`. | Déterministe (modèle local) |
| 3 | **Découpage par article** | Un extrait = une unité logique (article, question de FAQ, section), précédée de son contexte : `[Règlement des études > TITRE III > Article 6 - Session de rattrapage]`. | Déterministe |
| 4 | **Reformulation de la question** | Le LLM traduit la question en vocabulaire officiel et en français avant la recherche : « J'ai raté trop de TD » → « absences non justifiées TD étudiant défaillant examen ». | IA générative |

## Résultats

**Jeu de test :** 26 questions (23 dont la réponse est dans les documents, 3 hors sujet), dont des
questions reformulées, un piège, une tentative d'injection et une question en anglais.

**Indicateurs :**
- **Hit@4** : le bon extrait fait-il partie des 4 extraits envoyés au LLM ?
- **MRR** : rang moyen du bon extrait (1,00 = toujours en 1re position).
- **Score final** : réponse correcte, ou transmission à un humain quand c'est attendu.

| Configuration | Hit@4 | MRR | Score final |
|---|---|---|---|
| Départ : MiniLM, découpage fixe (500 car.), recherche sémantique | 19/23 (83 %) | 0,70 | 22/26 (85 %) |
| + 1. Recherche hybride | 20/23 (87 %) | 0,87 | |
| + 2. Embeddings E5 | 22/23 (96 %) | 0,89 | |
| + 3. Découpage par article | **23/23 (100 %)** | 0,89 | |
| + 4. Reformulation de la question | **23/23 (100 %)** | **0,96** | **26/26 (100 %)** |

À titre de comparaison, E5 **sans** recherche hybride donne 20/23 et un MRR de 0,85 : les deux
améliorations sont complémentaires.

**Ce que chaque étape a corrigé :**
- **Recherche hybride :** « duplicata » et « rattrapage », des mots exacts que les embeddings ratent.
- **E5 :** la question en anglais et « semestre 1 ».
- **Découpage par article :** la dernière question (« arriver avant l'examen »). Les extraits ne
  mélangent plus plusieurs sujets.
- **Reformulation :** le bon extrait passe en 1re position pour 21 questions sur 23 (MRR de 0,89 à 0,96).

## Coûts et compromis (à discuter honnêtement)

| Aspect | Effet |
|---|---|
| **Latence** | La reformulation ajoute un appel au LLM, mais la latence moyenne reste d'environ 6 s par question. |
| **Seuil de pertinence** | Avec E5, les scores sont resserrés : 0,82 à 0,93 pour les bonnes questions, jusqu'à 0,86 pour les questions hors sujet. Le seuil (0,80) n'écarte plus que les questions très éloignées. Les autres sont arrêtées par la 2e barrière : le LLM répond « JE_NE_SAIS_PAS » et le validateur transmet la question à un humain. Les 3 questions hors sujet ont bien été transmises. |
| **Découpage par article** | Il repose sur la reconnaissance des titres (« Article N », « TITRE », « Q. », sections numérotées). Pour transférer le projet vers une autre organisation, il faut adapter ces règles (`src/chunking.py`). |
| **Reformulation** | Elle utilise l'IA : elle peut se tromper. C'est pourquoi on cherche **avec la question d'origine ET la reformulation**, puis on fusionne. Une mauvaise reformulation ne peut pas faire disparaître un bon résultat. |
| **Taille du jeu de test** | 26 questions, écrites par nous-mêmes : un score de 100 % ne garantit pas 100 % en conditions réelles. Il faudrait des questions posées par de vrais étudiants. |

## Reproduire les mesures

```bash
# Configuration de départ
EMBEDDING_MODEL=paraphrase-multilingual-MiniLM-L12-v2 CHUNKING=fixed HYBRID_SEARCH=false QUERY_REWRITE=false SIMILARITY_THRESHOLD=0.35
python -m scripts.build_index
python -m evaluation.evaluate --recherche   # recherche seule (rapide)
python -m evaluation.evaluate               # évaluation complète
```

Activez ensuite les améliorations une par une dans `.env`. Relancez `build_index` après tout
changement de `EMBEDDING_MODEL` ou de `CHUNKING`.
