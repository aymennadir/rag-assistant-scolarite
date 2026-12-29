# RAG assistant workflow

Diagram to reuse in steps 2 and 3 of the report. It displays in VS Code (Markdown preview) and on
GitHub. To export it as an image, paste it into https://mermaid.live.
Image versions (in French): [figures/schema_workflow.png](figures/schema_workflow.png) and
[figures/schema_architecture.png](figures/schema_architecture.png).

```mermaid
flowchart TD
    subgraph IDX["Phase 1: indexing (once, at each document update)"]
        A[Official documents<br/>PDF / DOCX / TXT / MD] --> B[Reading + cleaning<br/><i>ingestion.py</i>]
        B --> C[Splitting by article<br/>or section<br/><i>chunking.py</i>]
        C --> D[Local embeddings<br/>+ ChromaDB<br/><i>vectorstore.py</i>]
    end

    subgraph ASK["Phase 2: answer (for each question)"]
        Q[Student's question<br/>+ memory of the last 2 exchanges] --> RW[Rewriting in<br/>official vocabulary<br/><i>generator.py</i>]
        RW --> R[Hybrid search:<br/>E5 meaning + BM25 keywords<br/>4 best excerpts<br/><i>retriever.py</i>]
        D -.-> R
        R --> V1{Similarity ≥ threshold?<br/><i>validator.py</i>}
        V1 -- no --> H
        V1 -- yes --> G[The LLM writes the answer<br/>from the excerpts, word by word<br/>gpt-oss through Groq or Claude<br/><i>generator.py</i>]
        G --> V2{Answer cited,<br/>valid sources,<br/>no 'JE_NE_SAIS_PAS'?}
        V2 -- no --> H[Request forwarded<br/>number #A3F9KX<br/>+ optional email<br/><i>escalation.py</i>]
        V2 -- yes --> OK[Answer + sources<br/>shown to the student]
    end

    subgraph HUM["Phase 3: human handover"]
        H --> S[Registrar's office<br/>password-protected area]
        S --> M[Email to the student<br/><i>notifier.py</i>]
        S --> T[Reply visible in<br/>'Mes demandes']
        S -- box ticked --> K[Added to faq_secretariat.md<br/>+ index rebuilt<br/><i>indexer.py</i>]
    end
    K -.-> A

    classDef ia fill:#f6d5b8,stroke:#c2410c
    classDef det fill:#dbeafe,stroke:#1d4ed8
    classDef hum fill:#dcfce7,stroke:#15803d
    class G,RW ia
    class B,C,D,R,V1,V2,M,K det
    class H,S,T hum
```

**Legend** — orange: generative AI · blue: deterministic processing · green: human.

## Mapping to the assignment guide

| Required item (step 2) | In the project |
|---|---|
| Inputs | Documents in `data/raw/` + the student's question (+ optional email address to be notified) |
| Processing steps | Reading, splitting, embeddings, rewriting, search, generation, validation |
| Decisions | Similarity threshold, answer validation, answering or forwarding to the registrar's office |
| Outputs | Answer with its sources; or a request number, then the office's reply (email and "Mes demandes") |
| Constraints | Never make up a rule or a date, cite the source, cost per question, no personal data sent to the AI |
| Human actions | Reply to requests in the registrar's office area (password), decide whether to enrich the knowledge base, keep the documents up to date |
| Repetitive operations | Finding the relevant article and rephrasing the answer |
| Failure cases | Scanned PDF, missing information, contradictory documents, ambiguous question, prompt injection, email not sent |

| Question (step 3) | Answer |
|---|---|
| AI component | gpt-oss-120b through Groq (free) or Claude, chosen in `.env`; used to understand a follow-up question, rewrite the question and write the answer |
| Why generative AI? | Questions are phrased freely; the question must be understood and the rule rephrased |
| Prompts | `src/prompts.py`: `SYSTEM_PROMPT` (answer), `REWRITE_PROMPT` (rewriting), `CONDENSE_PROMPT` (follow-up question) |
| Information given to the model | The 4 retrieved excerpts (numbered) + the question (+ the last 2 exchanges for a follow-up question). Never the student's email address |
| Expected output | 2 to 5 sentences with citations `[n]`, or `JE_NE_SAIS_PAS` |
| Deterministic operations | Reading, splitting by article, embeddings, BM25 search + RRF fusion, threshold, citation checks, tickets, sending emails |
| Where are the validations? | Before the LLM (relevance) and after the LLM (citations, refusal, truncation); validation of the email address and consent |
| Where does the human step in? | Registrar's office app (`app/secretariat_app.py`, password): replying to requests, deciding whether to add the reply to the knowledge base |
