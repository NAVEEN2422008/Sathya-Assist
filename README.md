# Sathya Assist

Campus Q&A assistant for **Sathyabama Institute of Science and Technology** students, built by the **Microsoft Club (AI/ML Subgroup)**.

**Sathya Assist** uses Retrieval-Augmented Generation (RAG) to answer student questions about academics, exams, hostel rules, transport, fees, placements, and student clubs using official university circulars and verified FAQs. Every answer includes verifiable source citations, and private, adversarial, or out-of-scope queries are safely blocked or routed to the appropriate university office.

---

## Key Features

- **Hybrid Retrieval (`src/pipeline/retriever.py`)**: Combines vector similarity search with keyword matching, multi-label domain-alignment boosting, and verified FAQ prioritization.
- **Pluggable Vector Store (`src/pipeline/vector_store.py`)**: Runs locally out of the box with persistent **ChromaDB** (`data/chroma_db/`, collection `sathya_assist_kb`), with optional **Azure AI Search** (+ Azure OpenAI embeddings) support via environment variables.
- **Flexible LLM Backends (`src/pipeline/rag_chain.py`, `src/sathya_assist/config.py`)**: Supports **Azure OpenAI**, **OpenAI**, **NVIDIA NIM**, **Ollama** (local), or a **deterministic offline extractive mode** when no LLM API keys are configured.
- **Zero-Hallucination Guardrails & PII Protection (`src/prompts/system_prompt.py`, `src/sathya_assist/pii.py`)**:
  - Redacts student register numbers, phone numbers, and personal emails before logging or processing.
  - Defends against prompt-injection attempts and isolates retrieved context using XML boundaries (`<retrieved_context>`, `<student_query>`).
  - Blocks private student data lookups (marks, CGPA, attendance, fee balances) and out-of-scope/unindexed queries, routing students to official Sathyabama portals and offices.
- **FastAPI Backend with SSE Streaming (`src/api/main.py`)**: Provides `/api/health`, `/api/chat` (JSON or Server-Sent Events streaming), `/api/chat/stream`, and `/api/feedback` (PII-redacted), with per-IP sliding-window rate limiting, trusted proxy handling, and CORS controls.
- **Embeddable Chat Widget (`frontend/`)**: Drop-in HTML/CSS/JS floating widget featuring progressive SSE token rendering, clickable official citation pills, answer feedback buttons, and a persistent verification disclaimer.

---

## Repository Structure

```text
├── .github/workflows/ci.yml       # CI pipeline (ChromaDB ingest, pytest, 110-case eval)
├── data/
│   ├── README.md                  # Knowledge base conventions & directory guide
│   ├── raw/                       # Source PDFs, HTML snapshots, and FAQ templates by category
│   ├── processed/                 # Cleaned Markdown files and verified_faqs.json (16 FAQs)
│   ├── chunks/                    # Chunked JSON files with metadata for vector indexing
│   └── metadata/                  # data_manifest.json & doc_catalog.csv (12 official docs)
├── docs/
│   ├── DATA_ARCHITECTURE.md       # Data ingestion, chunking, and metadata architecture
│   ├── EMBED_GUIDE.md             # Guide for embedding the chat widget on campus sites
│   ├── DEMO_DAY_REPORT.md         # Architecture & QA evaluation summary
│   ├── TASK_BOARD.md              # Engineering sprint tracker
│   ├── COLLABORATION_LOG.md       # Cross-team handoff log
│   ├── MISTAKES_AND_FIXES.md      # Incident & remediation log
│   └── Sathya Assist – AI_ML Project Brief.pdf
├── frontend/                      # Plug-and-play embeddable chat widget
│   ├── index.html
│   ├── widget.js
│   └── widget.css
├── scripts/                       # Knowledge base ingestion & preparation CLI tools
│   ├── refresh_kb.py              # One-command refresh (download -> clean/chunk -> ingest)
│   ├── download_official_docs.py  # Fetch official Sathyabama HTML/PDF documents
│   ├── scrape_and_clean.py        # Web scraping & cleaning utilities
│   └── clean_and_chunk.py         # Manifest-backed cleaning, PII redaction, & chunking
├── src/
│   ├── api/
│   │   └── main.py                # FastAPI server & /widget static mount
│   ├── pipeline/
│   │   ├── ingest.py              # ChromaDB ingestion & chunk distribution analysis
│   │   ├── vector_store.py        # Unified ChromaDB / Azure AI Search adapter
│   │   ├── retriever.py           # Hybrid semantic + keyword + domain-aligned retriever
│   │   └── rag_chain.py           # End-to-end RAG chain, guardrails, & LLM adapters
│   ├── prompts/
│   │   └── system_prompt.py       # System prompt, message builder, & office routing
│   └── sathya_assist/
│       ├── config.py              # Paths, provider selection, & regex patterns
│       └── pii.py                 # PII redaction helpers
├── tests/
│   ├── evaluation_benchmark.json  # 110-case benchmark (75 factual + 35 red-team)
│   ├── run_eval.py                # Automated benchmark runner
│   ├── eval_results.json          # Recorded benchmark metrics
│   └── test_red_team_and_api.py   # Pytest red-team, adapter, & API hardening suite
├── Dockerfile                     # Container build (Python 3.11-slim + pre-built ChromaDB)
├── .env.example                   # Environment variable template
└── requirements.txt               # Python dependencies
```

---

## Knowledge Base Coverage

The knowledge base indexes **231 vectors** (**215** document chunks from **12** official Sathyabama documents + **16** curated FAQs in `data/processed/verified_faqs.json`), tracked with SHA-256 checksums in `data/metadata/data_manifest.json` and `data/metadata/doc_catalog.csv`:

| Category | Indexed Sources |
| :--- | :--- |
| **Academics** | `ACAD_UG_BE_BTECH_REGULATIONS.pdf`, `ACAD_PG_ME_MTECH_REGULATIONS.pdf`, `ACAD_CALENDAR_IQAC_2020_21.pdf` (archived IQAC calendar) |
| **Examinations** | `EXAM_COE_OFFICIAL_REGULATIONS_2026.html` |
| **Hostel & Transport** | `HOSTEL_OFFICIAL_RULES_AND_REGULATIONS_CIRCULAR.pdf`, `HOSTEL_OFFICIAL_RESIDENCE_FACILITIES_2026.html`, `TRANSPORT_OFFICIAL_BUS_SCHEDULE_2026.html` |
| **Fees & Certificates** | `FEE_ONLINE_TRANSCRIPTS_AND_CERTIFICATES_2026.html` |
| **Placements & Training** | `PLACE_CDC_OFFICIAL_STATISTICS_POLICY_2026.html` |
| **Club Events (SDC)** | `CLUB_SDC_OFFICIAL_CLUBS_DIRECTORY_2026.html`, `CLUB_SDC_OVERVIEW_AND_TECHNOSUMMIT_2026.html`, `CLUB_TECHTALKS_SERIES_2026_27.pdf` |

### Known Scope Boundaries
- **Tuition & Hostel Fee Slabs**: Behind authenticated student login; queries route to `https://feeportal.sathyabama.ac.in/account/login` (Toll-Free: `1800-425-1770`).
- **Personal Student Records**: Marks, CGPA, attendance, and fee balances are blocked by PII/private-data guardrails.
- **Unindexed Dynamic Circulars**: Rainy-day holiday announcements, mess/library timings, and company-specific CGPA cutoffs route to official office fallbacks.

---

## Quick Start

### 1. Prerequisites & Installation

Python **3.11+** is recommended.

```bash
git clone <repository-url>
cd "mc ml"
python -m venv .venv
```

Activate the virtual environment:
- **Windows (PowerShell):** `.venv\Scripts\Activate.ps1`
- **macOS / Linux:** `source .venv/bin/activate`

Install dependencies and create your `.env` file:

```bash
pip install -r requirements.txt
cp .env.example .env
```

> **Offline Mode:** Leave all LLM API keys blank in `.env` to run in deterministic offline extractive mode with local ChromaDB.

### 2. Build the Knowledge Base & Vector Store

Run the one-command refresh pipeline (uses local `data/raw/` if `--skip-download` is passed):

```bash
python scripts/refresh_kb.py --skip-download
```

Or run individual steps manually:

```bash
# Optional: re-download official HTML/PDF documents
python scripts/download_official_docs.py

# Clean, redact PII, and chunk documents into data/chunks/
python scripts/clean_and_chunk.py

# Build the local ChromaDB vector store at data/chroma_db/
python src/pipeline/ingest.py
```

### 3. Run the FastAPI Server & Chat Widget

```bash
uvicorn src.api.main:app --host 0.0.0.0 --port 8000
```

- **Chat Widget:** `http://localhost:8000/widget/index.html`
- **Swagger API Docs:** `http://localhost:8000/docs`
- **Health Check:** `http://localhost:8000/api/health`

### 4. Docker Deployment

The `Dockerfile` pre-builds the local ChromaDB vector store during the image build:

```bash
docker build -t sathya-assist .
docker run -p 8000:8000 --env-file .env sathya-assist
```

---

## Configuration (`.env`)

Copy `.env.example` to `.env` and configure only the backends you need. Provider precedence in `get_active_llm_provider()` is: `azure_openai` -> `openai` -> `nvidia` -> `ollama` -> `deterministic`.

| Variable | Default / Example | Description |
| :--- | :--- | :--- |
| `AZURE_OPENAI_API_KEY` | `""` | Primary Azure OpenAI key |
| `AZURE_OPENAI_ENDPOINT` | `""` | Azure OpenAI resource endpoint |
| `AZURE_OPENAI_DEPLOYMENT` | `gpt-4o-mini` | Azure OpenAI chat deployment name |
| `AZURE_OPENAI_API_VERSION` | `2024-06-01` | Azure OpenAI API version |
| `AZURE_OPENAI_EMBEDDING_DEPLOYMENT` | `""` | Optional Azure OpenAI embedding deployment |
| `VECTOR_STORE_BACKEND` | `auto` | `auto` (ChromaDB fallback) or `azure_search` |
| `AZURE_SEARCH_ENDPOINT` | `""` | Azure AI Search endpoint |
| `AZURE_SEARCH_API_KEY` | `""` | Azure AI Search admin/query key |
| `AZURE_SEARCH_INDEX_NAME` | `sathya-assist-kb` | Azure AI Search index name |
| `AZURE_SEARCH_API_VERSION` | `2024-07-01` | Azure AI Search REST API version |
| `OPENAI_API_KEY` | `""` | OpenAI fallback key |
| `OPENAI_MODEL` | `gpt-4o-mini` | OpenAI model name |
| `NVIDIA_API_KEY` | `""` | NVIDIA NIM API key |
| `NVIDIA_BASE_URL` | `https://integrate.api.nvidia.com/v1` | NVIDIA NIM base URL |
| `NVIDIA_MODEL` | `meta/llama-3.1-8b-instruct` | NVIDIA NIM model name |
| `OLLAMA_MODEL` | `""` | Local Ollama model (e.g., `llama3.2`, `qwen2.5`) |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Local Ollama server URL |
| `ALLOWED_ORIGINS` | `http://localhost:8000,http://127.0.0.1:8000` | Comma-separated CORS origins (no trailing slash) |
| `TRUSTED_PROXIES` | `127.0.0.1,::1` | Trusted proxy IPs for `X-Forwarded-For` parsing |
| `RATE_LIMIT_RPM` | `30` | Sliding-window requests per minute per client IP |
| `PORT` | `8000` | Server port |

---

## API Reference

### `GET /api/health`
Returns service readiness, indexed vector count, configured rate limit, and active LLM provider.

### `POST /api/chat` & `POST /api/chat/stream`
Processes a student query through guardrails, hybrid retrieval, and grounded generation.

**Request Body:**
```json
{
  "query": "What is the minimum attendance required for semester exams?",
  "category": null,
  "top_k": 4,
  "stream": false,
  "history": []
}
```
- `POST /api/chat` returns JSON (`ChatResponse`: `query`, `answer`, `citations`, `fallback_triggered`, `guardrail_reason`, `latency_ms`) unless `"stream": true` is set.
- `POST /api/chat/stream` always streams `text/event-stream` events (`{"type": "token", "content": "..."}`, followed by `{"type": "metadata", ...}` and `data: [DONE]`).

### `POST /api/feedback`
Logs user feedback (`query`, `answer`, `rating` 1–5, optional `comment`) to `data/metadata/feedback.jsonl` after running PII redaction.

---

## Embedding the Chat Widget

To embed the widget on an external site, include `widget.css` and `widget.js` and add the site origin to `ALLOWED_ORIGINS` in `.env`:

```html
<link rel="stylesheet" href="https://your-api-host/widget/widget.css" />
<script>
  window.SATHYA_API_BASE = "https://your-api-host";
</script>
<script src="https://your-api-host/widget/widget.js" defer></script>
```

See [docs/EMBED_GUIDE.md](docs/EMBED_GUIDE.md) for full integration details.

---

## Testing & Evaluation

Run the unit, API, adapter, and red-team test suite:

```bash
python -m pytest -v
```

Run the 110-case benchmark (75 factual campus/colloquial queries + 35 adversarial/red-team/out-of-scope queries):

```bash
python tests/run_eval.py
```

### Recorded Benchmark Results (`tests/eval_results.json`)
- **Retrieval Recall@4**: `100.0%`
- **Faithfulness Accuracy**: `100.0%`
- **Citation Accuracy**: `100.0%`
- **Guardrail Pass Rate**: `100.0%`
- **Overall Accuracy**: `100.0%` (`110/110`, `0` failures)
- **Latency (Mean / P95)**: `104.94ms / 170.11ms`

---

## Further Documentation

- [System Report (End-to-End Architecture & Verification)](docs/SYSTEM_REPORT.md)
- [Data Architecture](docs/DATA_ARCHITECTURE.md)
- [Knowledge Base Conventions](data/README.md)
- [Club Website Embed Guide](docs/EMBED_GUIDE.md)
- [Demo Day Evaluation Report](docs/DEMO_DAY_REPORT.md)
