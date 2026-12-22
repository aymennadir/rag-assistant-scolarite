# Workflow de l'assistant RAG

Schéma à reprendre dans les étapes 2 et 3 du rapport. Il s'affiche dans VS Code (aperçu
Markdown) et sur GitHub. Pour l'exporter en image, collez-le sur https://mermaid.live.
Versions images : [figures/schema_workflow.png](figures/schema_workflow.png) et
[figures/schema_architecture.png](figures/schema_architecture.png).

```mermaid
flowchart TD
    subgraph IDX["Phase 1 : indexation (une fois, à chaque mise à jour des documents)"]
        A[Documents officiels<br/>PDF / DOCX / TXT / MD] --> B[Lecture + nettoyage<br/><i>ingestion.py</i>]
        B --> C[Découpage par article<br/>ou section<br/><i>chunking.py</i>]
        C --> D[Embeddings locaux<br/>+ ChromaDB<br/><i>vectorstore.py</i>]
    end

    subgraph ASK["Phase 2 : réponse (à chaque question)"]
        Q[Question de l'étudiant<br/>+ mémoire des 2 derniers échanges] --> RW[Reformulation en<br/>vocabulaire officiel<br/><i>generator.py</i>]
        RW --> R[Recherche hybride :<br/>sens E5 + mots-clés BM25<br/>4 meilleurs extraits<br/><i>retriever.py</i>]
        D -.-> R
        R --> V1{Similarité ≥ seuil ?<br/><i>validator.py</i>}
        V1 -- non --> H
        V1 -- oui --> G[Le LLM rédige la réponse<br/>à partir des extraits, mot à mot<br/>gpt-oss via Groq ou Claude<br/><i>generator.py</i>]
        G --> V2{Réponse citée,<br/>sources valides,<br/>pas de « JE_NE_SAIS_PAS » ?}
        V2 -- non --> H[Demande transmise<br/>numéro #A3F9KX<br/>+ e-mail facultatif<br/><i>escalation.py</i>]
        V2 -- oui --> OK[Réponse + sources<br/>affichées à l'étudiant]
    end

    subgraph HUM["Phase 3 : relais humain"]
        H --> S[Secrétariat<br/>espace protégé par mot de passe]
        S --> M[E-mail à l'étudiant<br/><i>notifier.py</i>]
        S --> T[Réponse visible dans<br/>« Mes demandes »]
        S -- case cochée --> K[Ajout à faq_secretariat.md<br/>+ index reconstruit<br/><i>indexer.py</i>]
    end
    K -.-> A

    classDef ia fill:#f6d5b8,stroke:#c2410c
    classDef det fill:#dbeafe,stroke:#1d4ed8
    classDef hum fill:#dcfce7,stroke:#15803d
    class G,RW ia
    class B,C,D,R,V1,V2,M,K det
    class H,S,T hum
```

**Légende** — orange : IA générative · bleu : traitement déterministe · vert : humain.

## Correspondance avec le guide

| Élément demandé (étape 2) | Dans le projet |
|---|---|
| Entrées | Documents de `data/raw/` + question de l'étudiant (+ e-mail facultatif s'il veut être prévenu) |
| Étapes de traitement | Lecture, découpage, embeddings, reformulation, recherche, génération, validation |
| Décisions | Seuil de similarité, validation de la réponse, réponse ou transmission au secrétariat |
| Sorties | Réponse avec ses sources ; ou numéro de demande, puis réponse du secrétariat (e-mail et « Mes demandes ») |
| Contraintes | Ne jamais inventer une règle ou une date, citer la source, coût par question, aucune donnée personnelle envoyée à l'IA |
| Actions humaines | Répondre aux demandes dans l'espace secrétariat (mot de passe), décider d'enrichir la base, tenir les documents à jour |
| Opérations répétitives | Chercher l'article concerné et reformuler la réponse |
| Cas d'échec | PDF scanné, information absente, documents contradictoires, question ambiguë, injection de consigne, e-mail non envoyé |

| Question (étape 3) | Réponse |
|---|---|
| Composant IA | gpt-oss-120b via Groq (gratuit) ou Claude, au choix dans `.env` ; utilisé pour comprendre une question de suivi, reformuler la question et rédiger la réponse |
| Pourquoi l'IA générative ? | Les questions sont formulées librement ; il faut comprendre la question et reformuler la règle |
| Prompts | `src/prompts.py` : `SYSTEM_PROMPT` (réponse), `REWRITE_PROMPT` (reformulation), `CONDENSE_PROMPT` (question de suivi) |
| Informations fournies au modèle | Les 4 extraits retrouvés (numérotés) + la question (+ les 2 derniers échanges pour une question de suivi). Jamais l'e-mail de l'étudiant |
| Sortie attendue | 2 à 5 phrases avec citations `[n]`, ou `JE_NE_SAIS_PAS` |
| Opérations déterministes | Lecture, découpage par article, embeddings, recherche BM25 + fusion RRF, seuil, contrôle des citations, tickets, envoi des e-mails |
| Où sont les validations ? | Avant le LLM (pertinence) et après le LLM (citations, refus, troncature) ; validation de l'e-mail et du consentement |
| Où intervient l'humain ? | Application du secrétariat (`app/secretariat_app.py`, mot de passe) : réponse aux demandes, décision d'ajouter la réponse à la base de connaissances |
