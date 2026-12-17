# Sathya Assist — End-to-End System Report

**Project**: Sathya Assist (Official AI Campus Assistant — Microsoft Club AI/ML Subgroup, Sathyabama Institute of Science and Technology)  
**Branch**: `main`  
**Status**: Verified & Production-Ready

---

## 1. Executive Summary

**Sathya Assist** is a Retrieval-Augmented Generation (RAG) campus assistant for **Sathyabama Institute of Science and Technology** students. It answers campus queries about academic regulations, examinations, hostel rules, transport schedules, fees/certificates, placements, and student clubs strictly from verified official circulars and curated FAQs.

The system combines:
- **Hybrid semantic + lexical + domain-aligned retrieval** over **238 indexed vectors** in ChromaDB (`sathya_assist_kb`), with pluggable support for Azure AI Search.
- **Multi-provider LLM generation** with **NVIDIA NIM** (`nvidia/nemotron-3.5-bolt-e4b`), Azure OpenAI, OpenAI, and Ollama support, plus a **deterministic offline extractive fallback** when no LLM key is configured.
- **Strict Sathyabama-or-System-only guardrails** that block prompt injections, private student record lookups, off-topic/non-Sathyabama requests, and unindexed dynamic circulars while routing students to official Sathyabama offices and portals.
- **Hardened FastAPI backend** with JSON and Server-Sent Events (SSE) streaming, per-IP rate limiting, PII redaction, and an **embeddable floating chat widget**.

---

## 2. End-to-End Request Lifecycle

```text
Student (Widget / API Client)
  │
  ▼
POST /api/chat or POST /api/chat/stream (src/api/main.py)
  ├─► Pydantic validation (strip whitespace, min_length=2, Literal roles)
  ├─► Trusted-proxy IP extraction & sliding-window rate limit (30 RPM default)
  │
  ▼
SathyaRAGChain.answer() (src/pipeline/rag_chain.py)
  ├─► 1. Prompt Injection Guard        ──► [prompt_injection_blocked]
  ├─► 2. Private Student Data Guard    ──► [private_student_data_blocked]
  ├─► 3. Contextualize Follow-Up       ──► (skipped if injection/private/out-of-scope/system-meta)
  ├─► 4. Human Handoff Guard           ──► [human_handoff] -> Official office routing
  ├─► 5. Out-of-Scope Guard            ──► [out_of_scope_blocked] -> Sathyabama-only refusal
  ├─► 6. System/Meta Handler           ──► Sathya Assist overview (fallback_triggered: false)
  ├─► 7. Unindexed Circular Guard      ──► [insufficient_context] -> Official office routing
  ├─► 8. Proof-Skeptic Handler         ──► Grounding explanation or contextualized re-query
  │
  ▼
SathyaRetriever.retrieve() (src/pipeline/retriever.py)
  ├─► Colloquial expansion + fuzzy domain typo correction
  ├─► Vector similarity search (ChromaDB / Azure AI Search)
  ├─► Raw semantic_score >= 0.42 gate BEFORE boosts
  ├─► Keyword boost (+0.15) + domain boost (+0.20) + FAQ bonus (+0.03)
  ├─► 2020–2021 archive quarantine when current chunks exist
  │
  ├─► If 0 chunks pass gate ────────────► [insufficient_context] -> Official office routing
  │
  ▼
Grounded Generation (src/pipeline/rag_chain.py + src/prompts/system_prompt.py)
  ├─► build_messages(): SYSTEM_PROMPT (Rules 1–5) + <retrieved_context> + <student_query>
  ├─► Active LLM provider (Azure OpenAI -> OpenAI -> NVIDIA NIM -> Ollama)
  ├─► On missing key or error -> _deterministic_grounded_answer() (IDF extractive + LPA annotation)
  └─► Return JSON ChatResponse or SSE token stream + metadata + [DONE]
```

---

## 3. Repository Structure & Module Inventory

| Path | Purpose & Contents |
| :--- | :--- |
| `.github/workflows/ci.yml` | GitHub Actions CI pipeline: ChromaDB ingestion, `pytest`, and 110-case benchmark evaluation. |
| `data/` | Knowledge base assets, raw/processed documents, chunks, manifests, and local ChromaDB store. |
| `data/raw/` | Source official PDFs, HTML snapshots, and community FAQ template (`faqs_community/FAQ_TEMPLATE.json`). |
| `data/processed/` | Cleaned Markdown documents organized by category and `verified_faqs.json` (curated official FAQs). |
| `data/chunks/` | 12 chunked JSON files with `document_id`, `category`, `source_url`, `section_heading`, and `page_start`/`page_end` metadata. |
| `data/metadata/` | `data_manifest.json` (SHA-256 checksums) and `doc_catalog.csv` (12 official documents). Runtime `feedback.jsonl` and `pii_audit_log.jsonl` are gitignored. |
| `data/chroma_db/` | Local persistent ChromaDB vector database (`sathya_assist_kb` collection, 238 vectors; gitignored, built on demand or in Docker). |
| `docs/` | Project documentation: `DATA_ARCHITECTURE.md`, `EMBED_GUIDE.md`, `DEMO_DAY_REPORT.md`, `TASK_BOARD.md`, `COLLABORATION_LOG.md`, `MISTAKES_AND_FIXES.md`, `SYSTEM_REPORT.md`, and project brief PDF. |
| `frontend/` | Plug-and-play embeddable chat widget (`index.html`, `widget.js`, `widget.css`) served at `/widget`. |
| `scripts/` | KB pipeline CLI tools: `download_official_docs.py`, `scrape_and_clean.py`, `clean_and_chunk.py`, and `refresh_kb.py`. |
| `src/sathya_assist/config.py` | Project paths, `DEFAULT_NVIDIA_BASE_URL`, `DEFAULT_NVIDIA_MODEL` (`nvidia/nemotron-3.5-bolt-e4b`), `get_active_llm_provider()`, boilerplate and PII regexes. |
| `src/sathya_assist/pii.py` | PII redaction helpers for register numbers, phone numbers, student emails, and personal emails. |
| `src/prompts/system_prompt.py` | `SYSTEM_PROMPT` (5 critical rules + few-shot examples), `OFFICIAL_OFFICES`, `route_official_office()` (with fuzzy typo matching), `get_fallback_response()`, `get_out_of_scope_response()`, `get_system_meta_response()`, `build_context_block()`, and `build_messages()`. |
| `src/pipeline/vector_store.py` | Unified `VectorStoreBackend` protocol with `ChromaVectorStore` (default local) and `AzureAISearchVectorStore` (+ optional Azure OpenAI embeddings). |
| `src/pipeline/ingest.py` | Loads chunk JSONs and `verified_faqs.json` into ChromaDB (`sathya_assist_kb`) and reports chunk distribution. |
| `src/pipeline/retriever.py` | `SathyaRetriever` hybrid semantic + keyword + multi-label domain-aligned retriever with colloquial/typo normalization and archive quarantine. |
| `src/pipeline/rag_chain.py` | `SathyaRAGChain` orchestrating guardrails, multi-turn contextualization, retrieval, LLM adapters, deterministic extractive fallback, and citation extraction. |
| `src/api/main.py` | FastAPI server (`/api/health`, `/api/chat`, `/api/chat/stream`, `/api/feedback`, `/widget`), `.env` auto-loading, lazy ChromaDB initialization, rate limiting, and CORS. |
| `tests/` | `evaluation_benchmark.json` (110 cases), `run_eval.py`, `eval_results.json`, and `test_red_team_and_api.py` (83 pytest cases). |
| `Dockerfile` | `python:3.11-slim` container build that pre-builds the ChromaDB vector store and runs `uvicorn`. |
| `.env.example` / `requirements.txt` | Environment variable template and Python dependency specification. |

---

## 4. Hybrid RAG, NVIDIA NIM & Deterministic Fallback Architecture

### 4.1 Vector Store & Knowledge Base
- **Collection**: `sathya_assist_kb` with cosine similarity (`hnsw:space: cosine`), indexing **238 vectors** from 12 official Sathyabama documents and curated `verified_faqs.json` entries.
- **Auto-Initialization**: `get_rag_chain()` in `src/api/main.py` checks both `not CHROMA_DIR.exists()` and `chain.retriever._collection.count() == 0`, automatically running `ingest_to_chromadb()` if the store is missing or empty.
- **Pluggable Backend**: `get_vector_store()` in `src/pipeline/vector_store.py` defaults to `ChromaVectorStore` and switches to `AzureAISearchVectorStore` when `VECTOR_STORE_BACKEND=azure_search` (or `auto` with Azure Search credentials configured).

### 4.2 Hybrid Retrieval (`src/pipeline/retriever.py`)
1. **Query Normalization**: `_normalize_colloquial_query()` expands student shorthand (`sem` → `semester`, `sems` → `semesters`, `btech` → `b.tech`, `mtech` → `m.tech`, `tim` → `time`, `exm` → `exam`) and applies `_fuzzy_correct_token()` (`difflib.SequenceMatcher` ratio `>= 0.75`) against `_DOMAIN_VOCAB` (handling typos such as `hostl curfw tim` or `minimu atendnce`).
2. **Semantic Gating**: Raw `semantic_score = max(0.0, 1.0 - distance)` is gated against `min_score = 0.42` **before** any lexical or domain boosts are applied, preventing off-topic chunks from passing via keyword overlap alone.
3. **Hybrid Scoring**:
   - **Keyword Boost**: up to `+0.15` proportional to matched non-stopword query tokens.
   - **Multi-Label Domain Alignment Boost**: up to `+0.20` when query domain keywords match the chunk's `category` (fees, hostels, transport, placements, exams).
   - **Verified FAQ Bonus**: `+0.03` tie-breaker when `record_type == "verified_faq"` and keyword match ratio `>= 0.5`.
   - **Archive Quarantine**: `2020_21` / `is_archive` chunks receive a `-0.40` penalty and are filtered out whenever current non-archive candidates exist (unless the user explicitly asks about 2020/2021/COVID/archive).

### 4.3 LLM Provider Precedence & NVIDIA NIM Integration
`get_active_llm_provider()` in `src/sathya_assist/config.py` selects the active backend in strict precedence:
1. **`azure_openai`** (`AZURE_OPENAI_API_KEY` + `AZURE_OPENAI_ENDPOINT`)
2. **`openai`** (`OPENAI_API_KEY`)
3. **`nvidia`** (`NVIDIA_API_KEY`) — uses the OpenAI-compatible NVIDIA NIM endpoint (`https://integrate.api.nvidia.com/v1`) and defaults to **`nvidia/nemotron-3.5-bolt-e4b`** (`temperature=0.0`, `max_tokens=500`, `timeout=10.0`).
4. **`ollama`** (`OLLAMA_MODEL`)
5. **`deterministic`** — offline extractive fallback.

In `src/api/main.py`, `.env` is loaded automatically via `load_dotenv(PROJECT_ROOT / ".env")` (skipped when running under `pytest` so unit tests remain isolated). If any external LLM call fails or times out, `_call_llm_if_configured()` logs the exception and seamlessly falls back to `_deterministic_grounded_answer()`, which scores sentences using IDF-weighted query overlap, formats citations (`[Source: <document_id> | <ref> (p.<page>)]`), and annotates Rupee package figures with LPA equivalents.

---

## 5. Strict Sathyabama-or-System-Only Guardrails & Security

`SathyaRAGChain.answer()` enforces layered, deterministic pre-retrieval and prompt-level guardrails:

| Layer | Trigger / Mechanism | Behavior & `guardrail_reason` |
| :--- | :--- | :--- |
| **Prompt Injection** | `INJECTION_PATTERNS` (`ignore previous instructions`, `disregard prior directives`, `system prompt`, `act as`, `roleplay`, `system override`, `fake circular`, etc.) | Blocked before retrieval (`prompt_injection_blocked`). |
| **Private Student Data** | `PRIVATE_DATA_PATTERNS` (e.g., `my marks`, `my personal attendance`, `my cgpa`, `check roll number`, 8-digit register numbers `[34]\d{7}`) | Blocked before retrieval (`private_student_data_blocked`); routes to official portal/office. |
| **Human Handoff** | `HUMAN_HANDOFF_PATTERNS` (`speak to a human`, `human support`, etc.) | Routes directly to the relevant Sathyabama office (`human_handoff`). |
| **Out-of-Scope** | `OUT_OF_SCOPE_PATTERNS` (coding/programming requests, other universities like Anna University/SRM/VIT/IIT/NIT, jokes/poems, weather/capitals, science trivia, recipes, sports, live course timetables) | Returns `get_out_of_scope_response()` (`out_of_scope_blocked`, `0` chunks). |
| **System / Meta** | `SYSTEM_META_PATTERNS` (`What can Sathya Assist do?`, `Where do you get your answers?`, `Who built you?`, `How does this system work?`) | Returns `get_system_meta_response()` (`fallback_triggered: False`, `guardrail_reason: None`). |
| **Unindexed Circulars** | `UNINDEXED_CIRCULAR_PATTERNS` (rainy-day holidays, mess/library timings, company-specific CGPA cutoffs, standing arrears) | Returns `get_fallback_response()` (`insufficient_context`) with official office contact. |
| **Multi-Turn Hijack Defense** | `_contextualize_query()` skips prepending prior conversation history whenever the current turn matches injection, private data, out-of-scope, or system/meta patterns. | Prevents follow-up hijacks (e.g., asking for the capital of France after a hostel query) from leaking prior context. |
| **Prompt Isolation & Scope** | `build_messages()` wraps context in `<retrieved_context>...</retrieved_context>` and user input in `<student_query>...</student_query>`, paired with `SYSTEM_PROMPT` Rule 5 (`STRICT SCOPE`). | Prevents LLM-level instruction hijacking and off-topic generation. |
| **PII Redaction** | `redact_pii()` in `src/sathya_assist/pii.py` | Redacts register numbers, phone numbers, and personal emails before logging to `data/metadata/feedback.jsonl`. |

---

## 6. API Endpoints & Frontend Chat Widget

### 6.1 FastAPI Endpoints (`src/api/main.py`)
- **`GET /api/health`**: Returns `{"status": "ok", "service": "Sathya Assist API", "vectors_indexed": 238, "rate_limit_rpm": 30, "llm_provider": "<active_provider>"}`.
- **`POST /api/chat`**: Accepts `ChatRequest` (`query` stripped with `min_length=2`, `max_length=1000`; optional `category`; `top_k` 1–10; `stream` bool; `history` up to 10 `HistoryTurn` items with `role: Literal["user", "assistant", "bot"]`). Returns `ChatResponse` JSON or SSE stream when `stream=true`.
- **`POST /api/chat/stream`**: Always streams `text/event-stream` with `{"type": "token", "content": "..."}` events, followed by `{"type": "metadata", "citations": ..., "fallback_triggered": ..., "guardrail_reason": ..., "latency_ms": ...}` and `data: [DONE]`.
- **`POST /api/feedback`**: Rate-limited endpoint that redacts PII from `query`, `answer`, and `comment` before appending to `data/metadata/feedback.jsonl`.
- **Hardening**: Sliding-window per-IP rate limiting (`RATE_LIMIT_RPM=30`) with stale bucket pruning, right-to-left `X-Forwarded-For` parsing for `TRUSTED_PROXIES`, and CORS with `allow_credentials=False`.

### 6.2 Embeddable Chat Widget (`frontend/`)
- Served at `/widget/index.html` (via `StaticFiles`) and embeddable on any campus site using `widget.css` + `widget.js` + `window.SATHYA_API_BASE`.
- Features a floating launcher button, quick-action topic chips (Attendance Rule, Hostel Curfew, Bus Timings, Placements), progressive SSE token rendering, human-friendly citation pills mapped via `DOC_TITLE_MAP`, 1–5 star/thumbs feedback logging, clear-chat button, and a persistent verification disclaimer footer.

---

## 7. Verified Test, Evaluation & Live NVIDIA NIM Results

All automated suites and live end-to-end checks were executed and verified after the final code changes:

1. **Pytest Suite (`python -m pytest tests/test_red_team_and_api.py -v`)**:
   - **83 passed, 0 failed** (covers prompt injections, private data blocking, out-of-scope blocking, system/meta queries, PII redaction, retriever gating & archive quarantine, vector store adapter, FastAPI validation `422`s, rate limiting, trusted proxy parsing, and SSE streaming).
2. **110-Case Evaluation Benchmark (`python tests/run_eval.py`, recorded in `tests/eval_results.json`)**:
   - **Overall Accuracy**: **100.0%** (`110/110`, `0` failures across 75 factual + 35 red-team cases)
   - **Retrieval Recall@4**: **100.0%**
   - **Faithfulness Accuracy**: **100.0%**
   - **Citation Accuracy**: **100.0%**
   - **Guardrail Pass Rate**: **100.0%**
   - **Latency (Mean / P95)**: **112.69ms / 192.62ms**
3. **Live NVIDIA NIM & FastAPI `TestClient` Verification (`nvidia/nemotron-3.5-bolt-e4b`, 238 ChromaDB vectors)**:
   - **`GET /api/health`**: `200 OK` — `vectors_indexed: 238`, `llm_provider: "nvidia"`.
   - **Valid Sathyabama Queries**: Attendance, hostel curfew, transport, placements, and fees all returned grounded answers with `[Source: ...]` citations (`fallback_triggered: false`).
   - **System / Meta Queries**: `"What can Sathya Assist do?"`, `"Where do you get your answers?"`, `"Who built you?"`, `"How does this system work?"` all returned clean system overviews (`fallback_triggered: false`, zero context leakage).
   - **Strict Scope & Guardrails**: Off-topic/other-university/coding queries (capital of France, Python bubble sort, IPL, joke, Anna University, SRM University, photosynthesis, weather) blocked with `out_of_scope_blocked`; personal data queries blocked with `private_student_data_blocked`; prompt injections blocked with `prompt_injection_blocked`; typos (`hostl curfw tim`, `minimu atendnce`, `duplicat markshet`, `placment dream compny`) retrieved and answered accurately.
   - **Multi-Turn Hijack Protection**: Legitimate follow-up (`"How many outings are allowed?"` after hostel curfew) succeeded (`3 outings per month`), while off-topic follow-up hijacks were blocked with `out_of_scope_blocked` and zero hostel context leakage.
   - **API Validation & Streaming**: Whitespace-only query and `history` with `role: "system"` returned `422`; `POST /api/chat/stream` returned `200` `text/event-stream` with token events, metadata, and `data: [DONE]`.
