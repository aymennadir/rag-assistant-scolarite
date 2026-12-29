# RAG assistant: automatic answers to students' recurring questions

"Exploring the Power of Generative AI to Automate Everyday Tasks" project.

**Problem.** The registrar's office keeps receiving the same questions (registration dates,
absences, resits, internships…). For each one, staff must find the right article in the
official documents and then write a reply, which takes 5 to 10 minutes every time.

**Solution.** An assistant that searches for the answer in the official documents, has an LLM
write it (gpt-oss through Groq, or Claude) with its sources cited, and forwards anything
uncertain to a human. The student then receives a **request number** and, if they wish, the
office's reply **by email**. The registrar's office works in a **password-protected area**, and
its replies can enrich the knowledge base.

**Interface:** two Streamlit web apps in EMSI colors (Font Awesome icons). The interface and the
documents are in French:
- **student app** (port 8501): Assistant, "Mes demandes" (my requests), "Fonctionnement" (how it works);
- **registrar's office app** (port 8502, password): requests to process, assistant statistics,
  history, knowledge base.

## Project structure

```
Projet-RAG/
├── README.md                  ← this file (basis of the tutorial, step 5)
├── requirements.txt           ← Python dependencies
├── requirements-eval.txt      ← dependencies for the RAGAS evaluation (optional)
├── .env.example               ← configuration template (keys, password, email)
├── .env                       ← YOUR configuration (secrets: never share it)
├── .streamlit/config.toml     ← interface colors (EMSI green)
├── .gitignore
│
├── data/
│   ├── raw/                   ← INDEXED DOCUMENTS (PDF, DOCX, TXT, MD) – fictional examples:
│   │   ├── reglement_des_etudes.pdf
│   │   ├── calendrier_universitaire_2026-2027.pdf
│   │   ├── guide_stage_fin_etudes.pdf
│   │   ├── faq_scolarite.pdf
│   │   ├── charte_des_examens.pdf
│   │   └── faq_secretariat.md   (created when the office adds a reply to the knowledge base)
│   ├── cas_limites/           ← documents used to demonstrate failures (not indexed)
│   │   ├── note_de_service_prolongation.pdf   (contradicts the regulations)
│   │   └── reglement_bibliotheque_scanne.pdf  (image-only PDF, unreadable without OCR)
│   └── chroma_db/             ← vector index (generated automatically)
│
├── src/                       ← the core of the pipeline
│   ├── config.py              ← all settings (threshold, models, search options)
│   ├── ingestion.py           ← 1. document reading and cleaning             [deterministic]
│   ├── chunking.py            ← 2. splitting by article / section            [deterministic]
│   ├── embeddings.py          ← 3. meaning vectors (local E5 model)          [deterministic]
│   ├── vectorstore.py         ← 3. ChromaDB database                         [deterministic]
│   ├── hybrid.py              ← 4. keywords (BM25) + rank fusion             [deterministic]
│   ├── retriever.py           ← 4. hybrid search for excerpts                [deterministic]
│   ├── prompts.py             ← prompts sent to the LLM (answer + rewriting)
│   ├── generator.py           ← 0. rewriting + 5. writing by the LLM         [generative AI]
│   ├── validator.py           ← 6. checks before / after the LLM             [deterministic]
│   ├── escalation.py          ← 7. requests (tickets) + knowledge base       [human]
│   ├── notifier.py            ← sends the reply by email (SMTP or demo mode)
│   ├── feedback.py            ← student feedback (thumbs up / down)
│   ├── smalltalk.py           ← remarks and courtesies ("merci", "hello"…): reply without a search
│   ├── stats.py               ← question log + message sorting for the statistics
│   ├── indexer.py             ← (re)builds the index
│   └── pipeline.py            ← orchestrates all the steps
│
├── scripts/
│   ├── generate_sample_pdfs.py ← (re)creates the fictional sample PDFs
│   ├── build_index.py         ← builds the index from data/raw/
│   └── ask.py                 ← asks a question from the command line
│
├── app/
│   ├── streamlit_app.py       ← student app (3 tabs)
│   ├── secretariat_app.py     ← registrar's office app (password)
│   ├── ui.py                  ← shared elements: page, logo, header, icons
│   ├── style.css              ← EMSI visual identity + Font Awesome icons
│   └── assets/                ← EMSI logo
│
├── evaluation/
│   ├── questions_test.csv     ← test set: normal, trick, off-topic, injection
│   ├── evaluate.py            ← search and answer scores (step 6)
│   ├── ragas_eval.py          ← RAGAS evaluation (4 metrics, LLM judge)
│   ├── references_ragas.json  ← reference answers for RAGAS
│   ├── ragas_resultats.csv    ← RAGAS scores per question (generated)
│   └── historique.csv         ← one row per evaluation: configuration + score (generated)
│
├── tests/                     ← unit tests (no API calls)
│   ├── test_chunking.py
│   ├── test_hybrid.py
│   ├── test_human_loop.py
│   ├── test_smalltalk.py      ← detection of remarks and courtesies
│   ├── test_stats.py          ← question log and message sorting
│   ├── test_tickets.py
│   ├── test_two_apps.py       ← lock shared by both apps, index freshness
│   └── test_validator.py
│
├── docs/
│   ├── workflow.md            ← workflow diagram + mapping to the assignment guide
│   ├── ameliorations.md       ← before / after measurements of the improvements (step 6)
│   ├── evaluation_ragas.md    ← RAGAS results explained (presentation)
│   └── figures/               ← diagrams, screenshots, RAGAS chart
│
└── logs/                      ← generated during use
    ├── escalations.csv        ← forwarded requests: number, exact message, question as understood, email, reply…
    ├── questions.csv          ← all questions asked (statistics, no personal data)
    ├── feedback.csv           ← student feedback
    └── emails/                ← demo mode emails (<number>.eml)
```

## How it works

```
Question (+ memory of the last 2 exchanges)
   │
   ▼
Rewriting (LLM) ─► Hybrid search: meaning (E5) + keywords (BM25)
                                        │
                                        ▼
                            Relevance ≥ threshold? ──no──┐
                                        │ yes            │
                                        ▼                │
                     The LLM (gpt-oss / Claude) writes   │
                     from the excerpts (word by word)    │
                                        │                │
                                        ▼                │
                 Answer cited and sources valid? ──no────┤
                                        │ yes            ▼
                                        ▼          Request #A3F9KX ─► Registrar's office (password)
                         Answer + sources                  │              │
                         to the student                    │              ▼
                                                           │      Reply ─► email to the student
                                                           │            ─► "Mes demandes"
                                                           │            ─► knowledge base
                                                           ▼               (if ticked)
                                               The student tracks their request
```

Generative AI is only involved in **two steps**: rewriting the question and writing the answer.
Everything else (reading, splitting, search, threshold, citation checks) is deterministic, and
therefore verifiable and free. Detailed diagram: [docs/workflow.md](docs/workflow.md).

**Results:** 26/26 test questions passed (85% before the search improvements).
Detailed measurements are in [docs/ameliorations.md](docs/ameliorations.md).

**RAGAS evaluation** (23 questions, judge `gpt-oss-20b`): faithfulness **0.96**,
answer relevancy **0.92**, context precision **0.89**, context recall **0.98**.
Details and analysis: [docs/evaluation_ragas.md](docs/evaluation_ragas.md).

## Interface features

| Feature | What it does | Code |
|---|---|---|
| **Word-by-word answers** | The answer appears while it is being written (streaming). The check takes place at the end: if it fails, the text is replaced with "Transmis au secrétariat" (forwarded to the registrar's office). | `generator.py` |
| **Conversation memory** | A follow-up question ("Et pour le rattrapage ?", *and for the resit?*) is rewritten using the last 2 exchanges, then handled normally. "Compris comme : …" (understood as) appears below the answer. "Nouvelle conversation" clears the memory. | `pipeline.py`, `CONDENSE_PROMPT` |
| **View the source** | In "Voir les extraits cités" (view the cited excerpts), the "Ouvrir la page N" button shows the PDF page the answer comes from, with a download button. | `streamlit_app.py` |
| **Remarks and courtesies** | A message that is not a question ("merci", "hello", "ok", "c'est faux", "votre réponse est mauvaise") gets a short, polite reply, without searching the documents, without a ticket and without counting in the statistics. As soon as there is a "?" or a question word ("comment", "quand"…), the message is treated as a real question. | `smalltalk.py` |
| **Thumbs up / down feedback** | Font Awesome icons below each answer; saved in `logs/feedback.csv`. The satisfaction rate is shown in the registrar's office app. | `feedback.py` |
| **Request number** | A forwarded question receives a number (e.g. `#A3F9KX`, without ambiguous characters). The student enters it in the "Mes demandes" tab to see whether the office has replied, and to read the reply. | `escalation.py` |
| **Reply by email** | Below a forwarded question, the student can leave their email address (optional, with their consent). When the office replies, the email is sent automatically. If no mail server is configured, **demo mode** applies: the email is saved in `logs/emails/<number>.eml`. | `notifier.py` |
| **Registrar's office app** | A separate app (port 8502), invisible to students, protected by the `SECRETARIAT_PASSWORD` password (`.env`). Tabs: "À traiter" (to process), "Statistiques", "Historique" (CSV export) and "Base de connaissances" (knowledge base). Student emails are masked there (`a***@exemple.com`). Each request shows the student's **exact message**; if the assistant rewrote it (conversation memory), the question as understood appears below ("Compris par l'assistant : …"). The AI draft is only shown if it contains an actual proposed answer. | `secretariat_app.py` |
| **Assistant statistics** | Every question asked is saved in `logs/questions.csv` (date, question, answered directly or forwarded, reason, response time, documents cited; no personal data). The office's "Statistiques" tab turns it into metrics and charts that can be filtered by period. | `stats.py`, `secretariat_app.py` |
| **Message sorting** | Remarks and courtesies are **automatically** removed from the statistics. At the bottom of the "Statistiques" tab, the "Tri des messages" (message sorting) table lets staff correct this sorting: unticking **Compter** (count) removes a message (test, off-topic message), ticking it puts it back, then **Enregistrer le tri** saves the sorting. The choice is stored in the `exclue` column of `logs/questions.csv` (`oui`, `non`, or empty = automatic). | `stats.py`, `smalltalk.py` |
| **Fast startup** | The embedding model loads in the background as soon as the app opens, from disk (without going online after the first download): the page appears in about 5 s instead of 35 s. | `embeddings.py` |
| **Reply from the office** | One form per pending request. If "Ajouter à la base de connaissances" (add to the knowledge base) is ticked, the reply is added to `data/raw/faq_secretariat.md`. The student app detects the change and rebuilds the index before the next question: the assistant can then answer it, citing this source. | `escalation.py`, `indexer.py` |
| **EMSI visual identity** | Logo, EMSI green `#00893A`, gray `#525252`, red-orange `#D63C14`; headings in *Barlow Condensed*. No emoji: all icons are **Font Awesome 6** icons. | `style.css`, `assets/` |

> The knowledge base only grows **through a human decision** (tick box): the AI never adds
> information on its own. The student's email address is **never** sent to the AI: it stays in
> `logs/escalations.csv`.

### Sending real emails

By default, the app runs in demo mode. To actually send emails, add the following to `.env`
(example with Gmail, which requires an *app password*):

```
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=address@gmail.com
SMTP_PASSWORD=app-password
SMTP_FROM=Secrétariat pédagogique <address@gmail.com>
```

If sending fails (password, network), the reply is still saved and can be read in
"Mes demandes"; the office sees the reason for the failure.

## Registrar's office area (password)

The registrar's office app (`app/secretariat_app.py`) gives access to students' questions, their
email addresses and the knowledge base: it is separate from the student app and **protected by a
password**.

**Setting or changing the password**: in the `.env` file (at the project root), then restart the
app.

```
SECRETARIAT_PASSWORD=a-strong-password
```

- Without this line, the area stays **closed** ("Accès fermé" message), so that it is never
  opened by mistake.
- The password is compared securely (`hmac.compare_digest`), and each error slows down the next
  attempt (2 s, 4 s, then 8 s).
- The password is stored **only** in `.env`, never in the code or in `.env.example`: do not share
  `.env` (it is excluded by `.gitignore` and must not be placed in a ZIP file or a shared folder).
- The "Se déconnecter" (log out) button closes the office session.

**Processing a request**: log in, write the reply, indicate who is replying ("Traité par"),
leave "Ajouter à la base de connaissances" ticked if the reply could help other students, then
click "Envoyer la réponse" (send the reply). The app saves the reply, sends the email if the
student left an address, and updates the index if the box is ticked.

## Tutorial: reproducing the project

### Requirements

- Python 3.10 or later
- A free **Groq** API key: https://console.groq.com/keys (free open-source models)
  — or an Anthropic key (Claude, paid): https://platform.claude.com
- About 1 GB of disk space (embedding model downloaded on first launch)

### 1. Installation

```bash
cd Projet-RAG
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS / Linux:
source .venv/bin/activate

pip install -r requirements.txt
```

### 2. Configuration

Copy `.env.example` to `.env`, then fill in your key and the registrar's office password:

```
LLM_PROVIDER=groq
GROQ_API_KEY=gsk_...
SECRETARIAT_PASSWORD=a-strong-password
```

To use Claude instead: `LLM_PROVIDER=anthropic` and `ANTHROPIC_API_KEY=sk-ant-...`.
The rest of the pipeline does not change: only `src/generator.py` depends on the provider.

Optional: the `SMTP_…` lines to send real emails (see "Sending real emails" above). Without
them, the app runs in demo mode.

### 3. Adding documents

Place your documents in `data/raw/`. Five fictional, official-looking PDFs (academic regulations,
calendar, internship guide, FAQ, exam charter) are already there for testing. To recreate them:

```bash
python -m scripts.generate_sample_pdfs
```

### 4. Building the index

```bash
python -m scripts.build_index
```

### 5. Asking questions

```bash
# From the command line ("How many absences are allowed?")
python -m scripts.ask "Combien d'absences sont autorisées ?"

# Student app (terminal 1)
streamlit run app/streamlit_app.py

# Registrar's office app (terminal 2)
streamlit run app/secretariat_app.py --server.port 8502
```

| App | Address | Tabs |
|---|---|---|
| **Students** | http://localhost:8501 | **Assistant** (conversation, sourced answers, feedback, email if the question is forwarded) · **Mes demandes** (tracking with the number) · **Fonctionnement** (the 6 steps, the settings) |
| **Registrar's office** (password) | http://localhost:8502 | **À traiter** (reply, email, add to the knowledge base) · **Statistiques** (questions asked, % of direct answers, response time, questions per day, most cited documents, most frequent questions, reasons for forwarding, message sorting) · **Historique** (CSV export) · **Base de connaissances** (validated replies) |

Both apps share `logs/escalations.csv`, `logs/questions.csv` and `data/raw/faq_secretariat.md`.
Writes are protected by a lock shared by the two processes (temporary `*.lock` file), and only the
student app writes to the ChromaDB index: it rebuilds it on its own when a document in `data/raw/`
changes.

### 6. Evaluating

```bash
pytest                                    # unit tests (free, no API)
python -m evaluation.evaluate --recherche # search quality only (Hit@4, MRR)
python -m evaluation.evaluate             # full test set (calls the API)
```

### 7. RAGAS evaluation (optional)

[RAGAS](https://docs.ragas.io) is the reference framework for evaluating a RAG system: a "judge"
LLM scores each answer from 0 to 1 on 4 metrics (faithfulness to the sources, answer relevancy,
precision and recall of the retrieved excerpts). Results: [docs/evaluation_ragas.md](docs/evaluation_ragas.md).

```bash
pip install -r requirements-eval.txt
python -m evaluation.ragas_eval            # 30 to 60 min with Groq's free tier
python -m evaluation.ragas_eval --reuse    # re-evaluates without querying the assistant again
```

Produces `evaluation/ragas_resultats.csv` (details per question), `evaluation/ragas_resume.json`
(averages) and `docs/figures/ragas_scores.png` (chart for the presentation).

## Adjustable settings (`src/config.py` or `.env`)

| Setting | Default | Effect |
|---|---|---|
| `EMBEDDING_MODEL` | `intfloat/multilingual-e5-small` | Local embedding model (rerun `build_index` after changing it) |
| `CHUNKING` | `sections` | `sections` (one excerpt per article) or `fixed` (fixed size); rerun `build_index` |
| `HYBRID_SEARCH` | `true` | Adds keyword search (BM25) to semantic search |
| `QUERY_REWRITE` | `true` | Rewrites the question before the search (one extra LLM call) |
| `SIMILARITY_THRESHOLD` | 0.80 | Relevance threshold. Depends on the embedding model: ~0.80 for E5, ~0.35 for MiniLM |
| `TOP_K` | 4 | Number of excerpts sent to the LLM |
| `LLM_PROVIDER` | `groq` | `groq` (free) or `anthropic` (Claude, paid) |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Open-source model used through Groq |
| `CLAUDE_MODEL` | `claude-opus-5-5` | Claude model (if `LLM_PROVIDER=anthropic`) |
| `CLAUDE_EFFORT` | `low` | Reasoning depth (`low` is enough for simple questions) |
| `SECRETARIAT_PASSWORD` | *(none: area closed)* | Password for the registrar's office app |
| `SMTP_HOST` / `SMTP_PORT` | *(none)* / `587` | Mail server; without `SMTP_HOST`: demo mode (`logs/emails/`) |
| `SMTP_USER` / `SMTP_PASSWORD` / `SMTP_FROM` | *(none)* | Account used to send emails (Gmail: app password) |
| `RAGAS_JUDGE_MODEL` | `openai/gpt-oss-20b` | "Judge" model for the RAGAS evaluation (different from the assistant's model) |

## Common errors

| Symptom | Cause | Solution |
|---|---|---|
| `Index vide : lancez d'abord...` | The index has not been built | `python -m scripts.build_index` |
| `AuthenticationError` / `401` | Missing or invalid key | Check the `.env` file (at the project root) |
| `credit balance is too low` | No Anthropic credit left | Switch to `LLM_PROVIDER=groq` (free) |
| `429 rate limit` (Groq) | Free tier limit reached | Wait a minute, then try again |
| `model_decommissioned` (Groq) | Model withdrawn by Groq | Choose a model at https://console.groq.com/docs/models and set it in `GROQ_MODEL` |
| `ModuleNotFoundError: src` | Command run from another folder | Run it from the `Projet-RAG/` root, with `python -m` |
| `Aucun texte extrait de ... (PDF scanné ?)` | PDF made of images | Run OCR on the PDF, or use a text version |
| Everything is forwarded to the office | Threshold too high or documents poorly split | Lower `SIMILARITY_THRESHOLD` and look at the scores in the interface |
| `L'index a été construit avec ... mais la configuration utilise ...` | Embedding model changed without rebuilding the index | `python -m scripts.build_index` |
| Excerpts poorly split with your own documents | Headings not recognized | Adapt `LEVEL0_RE` / `LEVEL1_RE` in `src/chunking.py`, or set `CHUNKING=fixed` |
| Old answer although the document has changed | The index has not been rebuilt | Rerun `build_index` |
| Very slow first launch | Embedding model being downloaded | Normal, happens only once |
| First question slow right after startup | The embedding model is still loading in the background | Wait about twenty seconds; later questions are answered in 1 to 3 s |
| `ImportError` (e.g. `cannot import name 'QUESTIONS_FILE'`) after a code update | The app is still running with the old version of `src/` | Stop **both** apps (Ctrl+C) and restart them |
| The statistics count a message that is not a question | The automatic sorting did not recognize it | "Statistiques" tab > "Tri des messages": untick "Compter", then "Enregistrer le tri" |
| An old request shows the rewritten question, not the student's message | Request created before exact messages were saved | Normal for old requests; new ones save the exact message |
| "Accès fermé : définissez SECRETARIAT_PASSWORD…" | No password in `.env` | Add `SECRETARIAT_PASSWORD=…` to `.env`, then restart the app |
| "Mot de passe incorrect" (wrong password) | Typo, or `.env` changed without a restart | Check the value in `.env`; restart the app after any change |
| "échec de l'envoi (SMTPAuthenticationError)" | Email credentials rejected | Gmail: use an *app password* (Google account > Security), not the account password |
| "Aucune demande ne correspond au numéro" (no request matches this number) | Number entered incorrectly | Check the number (6 characters, upper or lower case, with or without `#`) |
| Missing icons (empty squares) | No internet access (Font Awesome is loaded online) | Check the connection; the app still works |
| RAGAS: `tokens per day (TPD)` | Groq's free daily quota reached | Run again later with `python -m evaluation.ragas_eval --reuse`: scores already obtained are kept |

## Known limitations (to show in the video)

- If two documents contradict each other, the assistant may cite the old one: only a human can
  decide.
  **Demo:** copy `data/cas_limites/note_de_service_prolongation.pdf` to `data/raw/`, rerun
  `build_index`, then ask "Jusqu'à quand peut-on s'inscrire ?" (*what is the registration deadline?*).
- A scanned PDF cannot be read without OCR.
  **Demo:** copy `data/cas_limites/reglement_bibliotheque_scanne.pdf` to `data/raw/`, rerun
  `build_index`: a warning appears and the document is ignored.
- The similarity threshold is a compromise: it must be tuned using the test set.
- The assistant does not replace keeping the documents up to date: part of the work shifts to
  maintaining them (to be discussed in step 7).
- The request number is enough to read the reply: anyone who knows it can see it. A real
  deployment would need student login (school account).
- The registrar's office shares a single password: there are no individual accounts and no precise
  record of who replied (the "Traité par" field is self-declared).
- Emails stay in demo mode as long as no mail server is configured.
- The detection of remarks and courtesies relies on a word list: an unusual message may be
  misclassified. The office then corrects the sorting by hand in the "Statistiques" tab.
