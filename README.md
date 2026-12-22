# Assistant RAG : réponses automatiques aux questions récurrentes des étudiants

Projet « Exploring the Power of Generative AI to Automate Everyday Tasks ».

**Problème.** Le secrétariat reçoit sans cesse les mêmes questions (dates d'inscription,
absences, rattrapage, stage…). Pour chacune, il faut retrouver l'article dans les documents
officiels puis rédiger une réponse, ce qui prend 5 à 10 minutes à chaque fois.

**Solution.** Un assistant qui cherche la réponse dans les documents officiels, la fait
rédiger par un LLM (gpt-oss via Groq, ou Claude) en citant ses sources, et transmet à un humain
tout ce qui est incertain. L'étudiant reçoit alors un **numéro de demande** et, s'il le souhaite,
la réponse du secrétariat **par e-mail**. Le secrétariat travaille dans un **espace protégé par
mot de passe**, et ses réponses peuvent enrichir la base de connaissances.

**Interface :** deux applications web Streamlit aux couleurs de l'EMSI (icônes Font Awesome) :
- **application des étudiants** (port 8501) : Assistant, Mes demandes, Fonctionnement ;
- **application du secrétariat** (port 8502, mot de passe) : demandes à traiter, statistiques
  de l'assistant, historique, base de connaissances.

## Structure du projet

```
Projet-RAG/
├── README.md                  ← ce fichier (base du tutoriel, étape 5)
├── requirements.txt           ← dépendances Python
├── requirements-eval.txt      ← dépendances de l'évaluation RAGAS (facultatif)
├── .env.example               ← modèle de configuration (clés, mot de passe, e-mail)
├── .env                       ← VOTRE configuration (secrets : ne jamais la partager)
├── .streamlit/config.toml     ← couleurs de l'interface (vert EMSI)
├── .gitignore
│
├── data/
│   ├── raw/                   ← DOCUMENTS INDEXÉS (PDF, DOCX, TXT, MD) – exemples fictifs :
│   │   ├── reglement_des_etudes.pdf
│   │   ├── calendrier_universitaire_2026-2027.pdf
│   │   ├── guide_stage_fin_etudes.pdf
│   │   ├── faq_scolarite.pdf
│   │   ├── charte_des_examens.pdf
│   │   └── faq_secretariat.md   (créé quand le secrétariat ajoute une réponse à la base)
│   ├── cas_limites/           ← documents pour démontrer les échecs (non indexés)
│   │   ├── note_de_service_prolongation.pdf   (contredit le règlement)
│   │   └── reglement_bibliotheque_scanne.pdf  (PDF image, illisible sans OCR)
│   └── chroma_db/             ← index vectoriel (généré automatiquement)
│
├── src/                       ← le cœur du pipeline
│   ├── config.py              ← tous les paramètres (seuil, modèles, options de recherche)
│   ├── ingestion.py           ← 1. lecture et nettoyage des documents        [déterministe]
│   ├── chunking.py            ← 2. découpage par article / section           [déterministe]
│   ├── embeddings.py          ← 3. vecteurs de sens (modèle E5 local)        [déterministe]
│   ├── vectorstore.py         ← 3. base ChromaDB                             [déterministe]
│   ├── hybrid.py              ← 4. mots-clés (BM25) + fusion des classements [déterministe]
│   ├── retriever.py           ← 4. recherche hybride des extraits            [déterministe]
│   ├── prompts.py             ← prompts envoyés au LLM (réponse + reformulation)
│   ├── generator.py           ← 0. reformulation + 5. rédaction par le LLM   [IA générative]
│   ├── validator.py           ← 6. contrôles avant / après le LLM            [déterministe]
│   ├── escalation.py          ← 7. demandes (tickets) + base de connaissances [humain]
│   ├── notifier.py            ← envoi de la réponse par e-mail (SMTP ou mode démo)
│   ├── feedback.py            ← avis des étudiants (pouce levé / baissé)
│   ├── smalltalk.py           ← remarques et politesses (« merci », « hello »…) : réponse sans recherche
│   ├── stats.py               ← journal des questions + tri des messages pour les statistiques
│   ├── indexer.py             ← (re)construction de l'index
│   └── pipeline.py            ← orchestration de toutes les étapes
│
├── scripts/
│   ├── generate_sample_pdfs.py ← (re)crée les PDF d'exemple fictifs
│   ├── build_index.py         ← construit l'index à partir de data/raw/
│   └── ask.py                 ← poser une question en ligne de commande
│
├── app/
│   ├── streamlit_app.py       ← application des étudiants (3 onglets)
│   ├── secretariat_app.py     ← application du secrétariat (mot de passe)
│   ├── ui.py                  ← éléments communs : page, logo, en-tête, icônes
│   ├── style.css              ← charte EMSI + icônes Font Awesome
│   └── assets/                ← logo EMSI
│
├── evaluation/
│   ├── questions_test.csv     ← jeu de test : normales, pièges, hors sujet, injection
│   ├── evaluate.py            ← score de la recherche et des réponses (étape 6)
│   ├── ragas_eval.py          ← évaluation RAGAS (4 métriques, juge LLM)
│   ├── references_ragas.json  ← réponses de référence pour RAGAS
│   ├── ragas_resultats.csv    ← notes RAGAS par question (généré)
│   └── historique.csv         ← une ligne par évaluation : configuration + score (généré)
│
├── tests/                     ← tests unitaires (sans appel à l'API)
│   ├── test_chunking.py
│   ├── test_hybrid.py
│   ├── test_human_loop.py
│   ├── test_smalltalk.py      ← détection des remarques et politesses
│   ├── test_stats.py          ← journal des questions et tri des messages
│   ├── test_tickets.py
│   ├── test_two_apps.py       ← verrou commun aux deux applications, fraîcheur de l'index
│   └── test_validator.py
│
├── docs/
│   ├── workflow.md            ← schéma du workflow + correspondance avec le guide
│   ├── ameliorations.md       ← mesures avant / après des améliorations (étape 6)
│   ├── evaluation_ragas.md    ← résultats RAGAS expliqués (présentation)
│   └── figures/               ← schémas, captures d'écran, graphique RAGAS
│
└── logs/                      ← généré pendant l'utilisation
    ├── escalations.csv        ← demandes transmises : numéro, message exact, question comprise, e-mail, réponse…
    ├── questions.csv          ← toutes les questions posées (statistiques, sans donnée personnelle)
    ├── feedback.csv           ← avis des étudiants
    └── emails/                ← e-mails du mode démo (<numéro>.eml)
```

## Fonctionnement

```
Question (+ mémoire des 2 derniers échanges)
   │
   ▼
Reformulation (LLM) ─► Recherche hybride : sens (E5) + mots-clés (BM25)
                                        │
                                        ▼
                             Pertinence ≥ seuil ? ──non──┐
                                        │ oui            │
                                        ▼                │
                     Le LLM (gpt-oss / Claude) rédige    │
                     à partir des extraits (mot à mot)   │
                                        │                │
                                        ▼                │
                 Réponse citée et sources valides ? ─non─┤
                                        │ oui            ▼
                                        ▼          Demande #A3F9KX ─► Secrétariat (mot de passe)
                         Réponse + sources                 │              │
                         à l'étudiant                      │              ▼
                                                           │      Réponse ─► e-mail à l'étudiant
                                                           │              ─► « Mes demandes »
                                                           │              ─► base de connaissances
                                                           ▼                 (si coché)
                                               L'étudiant suit sa demande
```

L'IA générative n'intervient qu'à **deux étapes** : reformuler la question et rédiger la
réponse. Tout le reste (lecture, découpage, recherche, seuil, contrôle des citations) est
déterministe, donc vérifiable et gratuit. Schéma détaillé : [docs/workflow.md](docs/workflow.md).

**Résultats :** 26/26 questions test réussies (85 % avant les améliorations de la recherche).
Le détail des mesures est dans [docs/ameliorations.md](docs/ameliorations.md).

**Évaluation RAGAS** (23 questions, juge `gpt-oss-20b`) : fidélité aux sources **0,96**,
pertinence des réponses **0,92**, précision des extraits **0,89**, rappel des extraits **0,98**.
Détail et analyse : [docs/evaluation_ragas.md](docs/evaluation_ragas.md).

## Fonctionnalités de l'interface

| Fonctionnalité | Ce qu'elle fait | Code |
|---|---|---|
| **Réponses mot à mot** | La réponse s'affiche pendant sa rédaction (streaming). La vérification a lieu à la fin : si elle échoue, le texte est remplacé par « Transmis au secrétariat ». | `generator.py` |
| **Mémoire de conversation** | Une question de suivi (« Et pour le rattrapage ? ») est réécrite à partir des 2 derniers échanges, puis traitée normalement. « Compris comme : … » s'affiche sous la réponse. « Nouvelle conversation » efface la mémoire. | `pipeline.py`, `CONDENSE_PROMPT` |
| **Voir la source** | Dans « Voir les extraits cités », le bouton « Ouvrir la page N » affiche la page du PDF d'où vient la réponse, avec un bouton de téléchargement. | `streamlit_app.py` |
| **Remarques et politesses** | Un message qui n'est pas une question (« merci », « hello », « ok », « c'est faux », « votre réponse est mauvaise ») reçoit une réponse courte et polie, sans recherche dans les documents, sans ticket et sans compter dans les statistiques. Dès qu'il y a un « ? » ou un mot interrogatif (« comment », « quand »…), le message est traité comme une vraie question. | `smalltalk.py` |
| **Avis pouce levé / baissé** | Icônes Font Awesome sous chaque réponse ; enregistré dans `logs/feedback.csv`. Le taux de satisfaction s'affiche dans l'application du secrétariat. | `feedback.py` |
| **Numéro de demande** | Une question transmise reçoit un numéro (ex. `#A3F9KX`, sans caractères ambigus). L'étudiant le saisit dans l'onglet « Mes demandes » pour voir si le secrétariat a répondu, et lire la réponse. | `escalation.py` |
| **Réponse par e-mail** | Sous une question transmise, l'étudiant peut laisser son e-mail (facultatif, avec son accord). Quand le secrétariat répond, l'e-mail part automatiquement. Sans serveur d'envoi configuré, **mode démo** : l'e-mail est enregistré dans `logs/emails/<numéro>.eml`. | `notifier.py` |
| **Application du secrétariat** | Application séparée (port 8502), invisible pour les étudiants, protégée par le mot de passe `SECRETARIAT_PASSWORD` (`.env`). Onglets « À traiter », « Statistiques », « Historique » (export CSV) et « Base de connaissances ». Les e-mails des étudiants y sont masqués (`a***@exemple.com`). Chaque demande affiche le **message exact** de l'étudiant ; si l'assistant l'a reformulé (mémoire de conversation), la question comprise s'affiche en dessous (« Compris par l'assistant : … »). Le brouillon de l'IA n'est montré que s'il contient une vraie proposition de réponse. | `secretariat_app.py` |
| **Statistiques de l'assistant** | Chaque question posée est enregistrée dans `logs/questions.csv` (date, question, réponse directe ou transmise, raison, temps de réponse, documents cités ; aucune donnée personnelle). L'onglet « Statistiques » du secrétariat en tire des indicateurs et des graphiques, filtrables par période. | `stats.py`, `secretariat_app.py` |
| **Tri des messages** | Les remarques et politesses sont retirées **automatiquement** des statistiques. En bas de l'onglet « Statistiques », le tableau « Tri des messages » permet de corriger ce tri : décocher **Compter** retire un message (test, message hors sujet), cocher le réintègre, puis **Enregistrer le tri**. Le choix est enregistré dans la colonne `exclue` de `logs/questions.csv` (`oui`, `non`, ou vide = automatique). | `stats.py`, `smalltalk.py` |
| **Démarrage rapide** | Le modèle d'embeddings se charge en arrière-plan dès l'ouverture, depuis le disque (sans passer par Internet après le premier téléchargement) : la page s'affiche en environ 5 s au lieu de 35 s. | `embeddings.py` |
| **Réponse du secrétariat** | Un formulaire par demande en attente. Si « Ajouter à la base de connaissances » est coché, la réponse est ajoutée à `data/raw/faq_secretariat.md`. L'application des étudiants détecte le changement et reconstruit l'index avant la question suivante : l'assistant sait alors répondre, en citant cette source. | `escalation.py`, `indexer.py` |
| **Charte EMSI** | Logo, vert EMSI `#00893A`, gris `#525252`, rouge-orangé `#D63C14` ; titres en *Barlow Condensed*. Aucun emoji : toutes les icônes sont des icônes **Font Awesome 6**. | `style.css`, `assets/` |

> La base de connaissances ne s'enrichit **que** par une décision humaine (case à cocher) : l'IA
> n'ajoute jamais elle-même une information. L'e-mail de l'étudiant n'est **jamais** transmis à
> l'IA : il reste dans `logs/escalations.csv`.

### Envoyer de vrais e-mails

Par défaut, l'application fonctionne en mode démo. Pour envoyer réellement les e-mails, ajoutez
dans `.env` (exemple avec Gmail, qui exige un *mot de passe d'application*) :

```
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=adresse@gmail.com
SMTP_PASSWORD=mot-de-passe-d-application
SMTP_FROM=Secrétariat pédagogique <adresse@gmail.com>
```

Si l'envoi échoue (mot de passe, réseau), la réponse est quand même enregistrée et reste
consultable dans « Mes demandes » ; le secrétariat voit la raison de l'échec.

## Espace secrétariat (mot de passe)

L'application du secrétariat (`app/secretariat_app.py`) donne accès aux questions des étudiants,
à leurs e-mails et à la base de connaissances : elle est séparée de l'application des étudiants
et **protégée par un mot de passe**.

**Définir ou changer le mot de passe** : dans le fichier `.env` (à la racine du projet), puis
relancer l'application.

```
SECRETARIAT_PASSWORD=un-mot-de-passe-solide
```

- Sans cette ligne, l'espace reste **fermé** (message « Accès fermé »), pour ne jamais l'ouvrir
  par erreur.
- Le mot de passe est comparé de façon sécurisée (`hmac.compare_digest`) et chaque erreur
  ralentit l'essai suivant (2 s, 4 s, puis 8 s).
- Le mot de passe se trouve **uniquement** dans `.env`, jamais dans le code ni dans
  `.env.example` : ne partagez pas `.env` (il est exclu par `.gitignore` et ne doit pas être mis
  dans un ZIP ou un dossier partagé).
- Le bouton « Se déconnecter » ferme la session du secrétariat.

**Traiter une demande** : se connecter, écrire la réponse, indiquer qui répond (« Traité par »),
laisser cochée la case « Ajouter à la base de connaissances » si la réponse peut servir à
d'autres étudiants, puis « Envoyer la réponse ». L'application enregistre la réponse, envoie
l'e-mail si l'étudiant en a laissé un, et met à jour l'index si la case est cochée.

## Tutoriel : reproduire le projet

### Prérequis

- Python 3.10 ou plus récent
- Une clé API **Groq**, gratuite : https://console.groq.com/keys (modèles open-source gratuits)
  — ou une clé Anthropic (Claude, payant) : https://platform.claude.com
- Environ 1 Go d'espace disque (modèle d'embeddings téléchargé au premier lancement)

### 1. Installation

```bash
cd Projet-RAG
python -m venv .venv
# Windows :
.venv\Scripts\activate
# macOS / Linux :
source .venv/bin/activate

pip install -r requirements.txt
```

### 2. Configuration

Copiez `.env.example` en `.env`, puis renseignez votre clé et le mot de passe du secrétariat :

```
LLM_PROVIDER=groq
GROQ_API_KEY=gsk_...
SECRETARIAT_PASSWORD=un-mot-de-passe-solide
```

Pour utiliser Claude à la place : `LLM_PROVIDER=anthropic` et `ANTHROPIC_API_KEY=sk-ant-...`.
Le reste du pipeline ne change pas : seul `src/generator.py` dépend du fournisseur.

Facultatif : les lignes `SMTP_…` pour envoyer de vrais e-mails (voir « Envoyer de vrais
e-mails » ci-dessus). Sans elles, l'application fonctionne en mode démo.

### 3. Ajouter les documents

Placez vos documents dans `data/raw/`. Cinq PDF fictifs d'aspect officiel (règlement des études,
calendrier, guide du stage, FAQ, charte des examens) y sont déjà présents pour tester. Pour les recréer :

```bash
python -m scripts.generate_sample_pdfs
```

### 4. Construire l'index

```bash
python -m scripts.build_index
```

### 5. Poser des questions

```bash
# En ligne de commande
python -m scripts.ask "Combien d'absences sont autorisées ?"

# Application des étudiants (terminal 1)
streamlit run app/streamlit_app.py

# Application du secrétariat (terminal 2)
streamlit run app/secretariat_app.py --server.port 8502
```

| Application | Adresse | Onglets |
|---|---|---|
| **Étudiants** | http://localhost:8501 | **Assistant** (conversation, réponses sourcées, avis, e-mail si la question est transmise) · **Mes demandes** (suivi avec le numéro) · **Fonctionnement** (les 6 étapes, les paramètres) |
| **Secrétariat** (mot de passe) | http://localhost:8502 | **À traiter** (répondre, e-mail, ajout à la base) · **Statistiques** (questions posées, % de réponses directes, temps de réponse, questions par jour, documents les plus cités, questions les plus posées, raisons de transmission, tri des messages) · **Historique** (export CSV) · **Base de connaissances** (réponses validées) |

Les deux applications partagent `logs/escalations.csv`, `logs/questions.csv` et `data/raw/faq_secretariat.md`. Les
écritures sont protégées par un verrou commun aux deux processus (fichier `*.lock` temporaire),
et seule l'application des étudiants écrit dans l'index ChromaDB : elle le reconstruit d'elle-même
quand un document de `data/raw/` change.

### 6. Évaluer

```bash
pytest                                    # tests unitaires (gratuits, sans API)
python -m evaluation.evaluate --recherche # qualité de la recherche seule (Hit@4, MRR)
python -m evaluation.evaluate             # jeu de test complet (appelle l'API)
```

### 7. Évaluation RAGAS (facultatif)

[RAGAS](https://docs.ragas.io) est le cadre de référence pour évaluer un système RAG : un LLM
« juge » note chaque réponse de 0 à 1 selon 4 métriques (fidélité aux sources, pertinence de la
réponse, précision et rappel des extraits retrouvés). Résultats : [docs/evaluation_ragas.md](docs/evaluation_ragas.md).

```bash
pip install -r requirements-eval.txt
python -m evaluation.ragas_eval            # 30 à 60 min avec l'offre gratuite de Groq
python -m evaluation.ragas_eval --reuse    # réévalue sans réinterroger l'assistant
```

Produit `evaluation/ragas_resultats.csv` (détail par question), `evaluation/ragas_resume.json`
(moyennes) et `docs/figures/ragas_scores.png` (graphique pour la présentation).

## Paramètres réglables (`src/config.py` ou `.env`)

| Paramètre | Défaut | Effet |
|---|---|---|
| `EMBEDDING_MODEL` | `intfloat/multilingual-e5-small` | Modèle d'embeddings local (relancer `build_index` après modification) |
| `CHUNKING` | `sections` | `sections` (un extrait par article) ou `fixed` (taille fixe) ; relancer `build_index` |
| `HYBRID_SEARCH` | `true` | Ajoute la recherche par mots-clés (BM25) à la recherche par le sens |
| `QUERY_REWRITE` | `true` | Reformule la question avant la recherche (un appel LLM en plus) |
| `SIMILARITY_THRESHOLD` | 0.80 | Seuil de pertinence. Dépend du modèle d'embeddings : ~0.80 pour E5, ~0.35 pour MiniLM |
| `TOP_K` | 4 | Nombre d'extraits envoyés au LLM |
| `LLM_PROVIDER` | `groq` | `groq` (gratuit) ou `anthropic` (Claude, payant) |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Modèle open-source utilisé via Groq |
| `CLAUDE_MODEL` | `claude-opus-5-5` | Modèle Claude (si `LLM_PROVIDER=anthropic`) |
| `CLAUDE_EFFORT` | `low` | Profondeur de raisonnement (`low` suffit pour des questions simples) |
| `SECRETARIAT_PASSWORD` | *(aucun : espace fermé)* | Mot de passe de l'application du secrétariat |
| `SMTP_HOST` / `SMTP_PORT` | *(aucun)* / `587` | Serveur d'envoi des e-mails ; sans `SMTP_HOST` : mode démo (`logs/emails/`) |
| `SMTP_USER` / `SMTP_PASSWORD` / `SMTP_FROM` | *(aucun)* | Compte d'envoi des e-mails (Gmail : mot de passe d'application) |
| `RAGAS_JUDGE_MODEL` | `openai/gpt-oss-20b` | Modèle « juge » de l'évaluation RAGAS (différent de celui de l'assistant) |

## Erreurs fréquentes

| Symptôme | Cause | Solution |
|---|---|---|
| `Index vide : lancez d'abord...` | L'index n'a pas été construit | `python -m scripts.build_index` |
| `AuthenticationError` / `401` | Clé absente ou invalide | Vérifier le fichier `.env` (à la racine du projet) |
| `credit balance is too low` | Plus de crédit Anthropic | Passer à `LLM_PROVIDER=groq` (gratuit) |
| `429 rate limit` (Groq) | Limite de l'offre gratuite atteinte | Attendre une minute, puis relancer |
| `model_decommissioned` (Groq) | Modèle retiré par Groq | Choisir un modèle sur https://console.groq.com/docs/models et le mettre dans `GROQ_MODEL` |
| `ModuleNotFoundError: src` | Commande lancée depuis un autre dossier | Lancer depuis la racine `Projet-RAG/`, avec `python -m` |
| `Aucun texte extrait de ... (PDF scanné ?)` | PDF composé d'images | Faire un OCR du PDF, ou utiliser une version texte |
| Tout part au secrétariat | Seuil trop haut ou documents mal découpés | Baisser `SIMILARITY_THRESHOLD` et regarder les scores dans l'interface |
| `L'index a été construit avec ... mais la configuration utilise ...` | Modèle d'embeddings changé sans reconstruire l'index | `python -m scripts.build_index` |
| Extraits mal découpés avec vos propres documents | Titres non reconnus | Adapter `LEVEL0_RE` / `LEVEL1_RE` dans `src/chunking.py`, ou passer `CHUNKING=fixed` |
| Ancienne réponse alors que le document a changé | L'index n'a pas été reconstruit | Relancer `build_index` |
| Premier lancement très lent | Téléchargement du modèle d'embeddings | Normal, une seule fois |
| Première question lente juste après le démarrage | Le modèle d'embeddings finit de se charger en arrière-plan | Attendre une vingtaine de secondes ; les questions suivantes répondent en 1 à 3 s |
| `ImportError` (ex. `cannot import name 'QUESTIONS_FILE'`) après une mise à jour du code | L'application tourne encore avec l'ancienne version de `src/` | Arrêter **les deux** applications (Ctrl+C) et les relancer |
| Les statistiques comptent un message qui n'est pas une question | Le tri automatique ne l'a pas reconnu | Onglet « Statistiques » > « Tri des messages » : décocher « Compter », puis « Enregistrer le tri » |
| Une ancienne demande affiche la question reformulée, pas le message de l'étudiant | Demande créée avant l'enregistrement du message exact | Normal pour les anciennes demandes ; les nouvelles enregistrent le message exact |
| « Accès fermé : définissez SECRETARIAT_PASSWORD… » | Pas de mot de passe dans `.env` | Ajouter `SECRETARIAT_PASSWORD=…` dans `.env`, puis relancer l'application |
| « Mot de passe incorrect » | Faute de frappe, ou `.env` modifié sans relancer | Vérifier la valeur dans `.env` ; relancer l'application après une modification |
| « échec de l'envoi (SMTPAuthenticationError) » | Identifiants e-mail refusés | Gmail : utiliser un *mot de passe d'application* (compte Google > Sécurité), pas le mot de passe du compte |
| « Aucune demande ne correspond au numéro » | Numéro mal saisi | Vérifier le numéro (6 caractères, majuscules ou minuscules, avec ou sans `#`) |
| Icônes absentes (carrés vides) | Pas d'accès internet (Font Awesome est chargé en ligne) | Vérifier la connexion ; l'application fonctionne quand même |
| RAGAS : `tokens per day (TPD)` | Quota journalier gratuit de Groq atteint | Relancer plus tard avec `python -m evaluation.ragas_eval --reuse` : les notes déjà obtenues sont conservées |

## Limites connues (à montrer dans la vidéo)

- Si deux documents se contredisent, l'assistant peut citer l'ancien : seul un humain peut trancher.
  **Démo :** copiez `data/cas_limites/note_de_service_prolongation.pdf` dans `data/raw/`,
  relancez `build_index`, puis demandez « Jusqu'à quand peut-on s'inscrire ? ».
- Un PDF scanné n'est pas lu sans OCR.
  **Démo :** copiez `data/cas_limites/reglement_bibliotheque_scanne.pdf` dans `data/raw/`,
  relancez `build_index` : un avertissement s'affiche et le document est ignoré.
- Le seuil de similarité est un compromis : il faut le régler à partir du jeu de test.
- L'assistant ne remplace pas la mise à jour des documents : on déplace une partie du travail
  vers leur maintenance (à discuter à l'étape 7).
- Le numéro de demande suffit pour lire la réponse : toute personne qui le connaît peut la voir.
  Pour un vrai déploiement, il faudrait une connexion étudiant (compte de l'école).
- Le secrétariat partage un seul mot de passe : pas de comptes individuels ni de traçabilité
  fine de qui a répondu (le champ « Traité par » est déclaratif).
- Les e-mails sont en mode démo tant qu'aucun serveur d'envoi n'est configuré.
- La détection des remarques et politesses repose sur une liste de mots : un message inhabituel
  peut être mal classé. Le secrétariat corrige alors le tri à la main dans l'onglet « Statistiques ».
