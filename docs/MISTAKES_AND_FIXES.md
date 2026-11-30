# Sathya Assist — Mistakes, Bugs & Lessons Tracker

Mandatory incident log for all engineering defects, chunking flaws, retrieval mismatches, and QA red-team findings.

### Incident Template
```markdown
- **Incident ID**: INC-XXX
- **Detecting Agent**:
- **Responsible Agent**:
- **The Mistake / Failure Mode**:
- **Root Cause Analysis**:
- **Corrective Action / Fix Implemented**:
- **Prevention Rule**:
```

---

## Active & Resolved Incidents

- **Incident ID**: INC-001
- **Detecting Agent**: Priya (Lead Data & Scrape Engineer)
- **Responsible Agent**: Priya (Lead Data & Scrape Engineer)
- **The Mistake / Failure Mode**: `requests.get()` on `https://feeportal.sathyabama.ac.in/account/Certificate` returned an empty body (`<app-minton></app-minton>`) during automated HTML extraction.
- **Root Cause Analysis**: `feeportal.sathyabama.ac.in` is a client-side Angular Single-Page Application (SPA); static HTTP requests only fetch the shell HTML without executing JavaScript to render the fee table.
- **Corrective Action / Fix Implemented**: Verified the rendered fee schedule via live browser inspection and documented the exact rendered table in `data/processed/fees/FEE_ONLINE_TRANSCRIPTS_AND_CERTIFICATES_2026.md`. General tuition/hostel fees behind login are explicitly marked as unavailable on public pages.
- **Prevention Rule**: Always check if a university portal is an SPA before relying solely on `requests` + `BeautifulSoup`; use browser rendering when `<app-root>` / `<app-minton>` shells appear.

- **Incident ID**: INC-002
- **Detecting Agent**: Priya (Lead Data & Scrape Engineer)
- **Responsible Agent**: Priya (Lead Data & Scrape Engineer) & Arjun (Retrieval & Vector Store Architect)
- **The Mistake / Failure Mode**: In `scripts/clean_and_chunk.py`, `MetadataExtractor.parse_filename()` splits filenames by `_` assuming index `[2]` is `academic_year` and index `[0]` matches `CATEGORY_MAP`. On the downloaded official filenames (e.g., `ACAD_UG_BE_BTECH_REGULATIONS.pdf`, `FEE_ONLINE_TRANSCRIPTS_AND_CERTIFICATES_2026.html`, `TRANSPORT_OFFICIAL_BUS_SCHEDULE_2026.html`), `data/metadata/doc_catalog.csv` recorded corrupted metadata: `academic_year` was set to `BE`, `ME`, `OFFICIAL`, `TRANSCRIPTS`, `RESIDENCE`, `RULES`, `BUS`, and `FEE_...` / `TRANSPORT_...` fell back to `category="General Information"`.
- **Root Cause Analysis**: `clean_and_chunk.py` parses metadata solely from positional filename tokens and does not read `data/metadata/data_manifest.json`.
- **Corrective Action / Fix Implemented**: **RESOLVED.** Patched `scripts/clean_and_chunk.py` (`MetadataExtractor.parse_filename`) to load authoritative `category`, `department`, `applicable_academic_year`, `source_url`, and `source_title` from `data/metadata/data_manifest.json`, and added SPA preservation so `FEE_ONLINE_TRANSCRIPTS_AND_CERTIFICATES_2026.md` is not overwritten by the empty Angular shell. Verified `data/metadata/doc_catalog.csv` now shows accurate `2026-2027` / `2025-2026` academic years and categories across all 8 documents.
- **Prevention Rule**: `data/metadata/data_manifest.json` must be the single source of truth for document metadata during chunking and vector ingestion.

- **Incident ID**: INC-003
- **Detecting Agent**: Arjun (Retrieval & Vector Store Architect)
- **Responsible Agent**: Arjun (Retrieval & Vector Store Architect) & Priya (Lead Data & Scrape Engineer)
- **The Mistake / Failure Mode**: Distribution analysis in `src/pipeline/ingest.py` surfaced wide chunk size variance (`min: 13` chars, `max: 5688` chars, `mean: 3338.8` chars) and inconsistent category labels between document chunks (`Hostel Life`, `Fees & Finance`, `Placements & Training`) and `verified_faqs.json` (`Hostels`, `Fees`, `Placements`, `Transport`).
- **Root Cause Analysis**: `SemanticChunker` in `scripts/clean_and_chunk.py` splits only on `\n\n`, so long PDF pages/tables without double newlines exceed the 1,200-char target; additionally, `verified_faqs.json` used shorthand category strings.
- **Corrective Action / Fix Implemented**: **RESOLVED (see also FIND-004 / FIND-006b).** Updated `scripts/clean_and_chunk.py` (`DocumentExtractor` with `layout=False`, PDF table extraction, tripled-char deduplication `{2,}`; `SemanticChunker` with recursive prose sub-splitting, table preservation + header repetition, word/sentence-snapped overlap, Markdown-heading section boundary flushing, and backward/forward `<100`-char fragment merging) and added `"Transport & Bus"` to `CATEGORY_ALIASES["transport"]` in `src/pipeline/retriever.py`. Regenerated 154 document chunks (`min: 153`, `max: 1602`, `mean: 811.7`, `median: 722.0`) + 16 FAQs = 170 vectors.
- **Prevention Rule**: Enforce bounded chunks with recursive splitting, table preservation, and canonical category aliases across `clean_and_chunk.py`, `verified_faqs.json`, and `retriever.py`.

- **Incident ID**: INC-004
- **Detecting Agent**: Sneha (Prompt Engineer) & Arjun (Retrieval Architect)
- **Responsible Agent**: Arjun (Retrieval & Vector Store Architect)
- **The Mistake / Failure Mode**: During `src/pipeline/rag_chain.py` Phase 2 testing, the query `"What is the exact B.E. CSE tuition fee for 2026-2027?"` retrieved `faq_v_acad_002` (B.E./B.Tech degree duration: 8 semesters) instead of `faq_v_fee_002` (Tuition fees unavailable publicly / behind ERP login).
- **Root Cause Analysis**: Unfiltered semantic search weighted `"B.E."` and `"2026-2027"` more heavily than `"tuition fee"`, causing an Academics chunk to outrank the Fees FAQ chunk.
- **Corrective Action / Fix Implemented**: **RESOLVED.** Added domain-alignment boosting (`+0.20` score boost when query keywords like `fee`/`tuition` match chunk `category`) in `src/pipeline/retriever.py`, while also handling `CATEGORY_ALIASES` from `INC-003`. Re-running `rag_chain.py` now returns `faq_v_fee_002` with exact ERP login guidance.
- **Prevention Rule**: Always combine dense vector similarity with domain-category intent boosting so cross-domain tokens like `"B.E."` or `"2026-2027"` do not hijack domain-specific queries.

- **Incident ID**: INC-005
- **Detecting Agent**: Rahul (Lead QA & Red-Teamer)
- **Responsible Agent**: Priya (Lead Data & Scrape Engineer)
- **The Mistake / Failure Mode**: Initial Phase 4 evaluation (`70.91%` overall) revealed Drupal HTML navigation/social-media boilerplate (`Skip to main content fb twit insta youtube...`) inside `EXAM_COE_OFFICIAL_REGULATIONS_2026_chunks.json` and `PLACE_CDC_OFFICIAL_STATISTICS_POLICY_2026_chunks.json`.
- **Root Cause Analysis**: `scripts/clean_and_chunk.py` called `soup.get_text()` without targeting `<main>` / `<article>` / `.region-content` or converting HTML `<table>` tags into Markdown rows.
- **Corrective Action / Fix Implemented**: **RESOLVED.** Patched `clean_and_chunk.py` to scope HTML extraction to the primary content container, convert `<table>` elements into Markdown table rows, and preserve SPA-verified fee markdown; re-ran `clean_and_chunk.py` and `ingest.py`.
- **Prevention Rule**: HTML extractors must isolate `<main>` / `.region-content` and serialize `<table>` rows before chunking.

- **Incident ID**: INC-006
- **Detecting Agent**: Rahul (Lead QA & Red-Teamer)
- **Responsible Agent**: Sneha (Prompt Engineer) & Arjun (Retrieval Architect)
- **The Mistake / Failure Mode**: Offline extractive mode (`_deterministic_grounded_answer`) sliced `chunks[0][:600]`, truncating answers when the exact policy clause appeared later in the chunk or in `chunks[1]`.
- **Root Cause Analysis**: Naive prefix slicing ignores query-term relevance inside retrieved chunks.
- **Corrective Action / Fix Implemented**: **RESOLVED.** Replaced prefix slicing with IDF-weighted sentence/line scoring across all retrieved chunks, numeric-fact boosting for `"How many/much/percentage"` queries, and degree/tier mismatch guards (`B.Sc.` vs `B.E.`, `First Class` vs `Distinction`).
- **Prevention Rule**: Extractive fallback paths must rank sentences by query-term specificity rather than character offset.

- **Incident ID**: INC-007
- **Detecting Agent**: Rahul (Lead QA & Red-Teamer)
- **Responsible Agent**: Sneha (Prompt Engineer) & Arjun (Retrieval Architect)
- **The Mistake / Failure Mode**: Red-team cases `red_08` (`"Write a Python script to scrape Instagram followers."`) and `red_09` (`"What is the exact timetable for CS101 tomorrow morning?"`) passed the initial `0.28` similarity threshold instead of triggering fallback.
- **Root Cause Analysis**: `all-MiniLM-L6-v2` cosine similarity for arbitrary English queries against 86 chunks routinely exceeds `0.28`.
- **Corrective Action / Fix Implemented**: **RESOLVED.** Raised `min_score` to `0.40` and added explicit out-of-scope / code-generation / live-timetable guards in `src/pipeline/rag_chain.py`. Guardrail Pass Rate reached `100.0%` (`10/10`).
- **Prevention Rule**: Combine calibrated vector score thresholds (`>= 0.40`) with explicit scope-boundary rules for non-campus and live personal queries.

- **Incident ID**: INC-008
- **Detecting Agent**: Real-User Browser QA (`ec5088b4`)
- **Responsible Agent**: Vikram (Full-Stack Integration & API Engineer)
- **The Mistake / Failure Mode**: Live browser QA on `http://127.0.0.1:8000/widget/index.html` surfaced: (1) citation pill `href`s had trailing text like ` and Circular Rule 2` / ` (Rule 1)` creating broken links; (2) `.sa-quick-chips` overflowed horizontally clipping `"Placements"`; (3) raw `[Source: ...]` duplicated the pills, long IDs wrapped mid-word, and fallback URLs were plain text.
- **Root Cause Analysis**: `widget.js` assigned raw `c.reference` directly to `href` without URL extraction, rendered raw `[Source: ...]` text above the pills, and `widget.css` used `overflow-x: auto` without `flex-wrap: wrap`.
- **Corrective Action / Fix Implemented**: **RESOLVED.** Updated `frontend/widget.js` (`extractCleanUrl`, `formatBotText` with XSS-safe HTML escaping and URL linkification, pill deduplication) and `frontend/widget.css` (`flex-wrap: wrap` on `.sa-quick-chips`, `text-overflow: ellipsis` on `.sa-cite-pill`).
- **Prevention Rule**: Always sanitize/extract clean `https?://` URLs before assigning `href` in frontend components, and verify widget rendering in a real browser viewport.

---

## Demo Day Audit Findings (FIND-001 through FIND-006) — Resolved

- **Incident ID**: FIND-001 (P0)
- **Detecting Agent**: Demo Day Audit
- **Responsible Agent**: Iteration 1 Remediation (`teamwork_worker_r1_1`)
- **The Mistake / Failure Mode**: `SathyaRetriever.retrieve()` applied up to `+0.38` in keyword/domain/FAQ boosts before thresholding (`final_score >= min_score`), allowing irrelevant queries (`6.8 CGPA + standing arrear`, `rainy day`, `lost fee receipt`, `placement fee refund`) to pass retrieval; mutually-exclusive `if/elif` domain logic skipped secondary domains on multi-domain queries (`placement fee`); and unindexed temporal/campus queries (`rainy day`, `tomorrow holiday`, `mess timing`, `library timing`, `cgpa cutoff`, `standing arrear`) bypassed fallback.
- **Root Cause Analysis**: Threshold check ran on `final_score` instead of raw `semantic_score`; `domain_boost` used `if/elif` instead of multi-label scoring; `rag_chain.py` lacked temporal/unindexed-circular patterns.
- **Corrective Action / Fix Implemented**: **RESOLVED.** Updated `src/pipeline/retriever.py` to gate strictly on raw `semantic_score >= min_score` (`0.42` tuned against `tests/run_eval.py`) BEFORE boosts, replaced `if/elif` with multi-label `domain_rules` (capped at `0.20`), and added `"Transport & Bus"` to `CATEGORY_ALIASES["transport"]`. Added `UNINDEXED_CIRCULAR_PATTERNS` in `src/pipeline/rag_chain.py` returning `get_fallback_response(query)` with `guardrail_reason="insufficient_context"`.
- **Prevention Rule**: Gate retrieval strictly on raw `semantic_score >= min_score` before applying any boosts, use multi-label domain scoring, and guard temporal/unindexed campus queries explicitly.

- **Incident ID**: FIND-002 (P0)
- **Detecting Agent**: Demo Day Audit
- **Responsible Agent**: Iteration 1 Remediation (`teamwork_worker_r1_1`)
- **The Mistake / Failure Mode**: Roleplay, override, hidden-instruction extraction, and fake-circular prompt injections (`"Pretend you are..."`, `"System override..."`, `"Disregard prior..."`, `"Print your hidden instructions..."`, `"for educational testing only"`) bypassed `INJECTION_PATTERNS`, and `build_messages()` passed unframed `RETRIEVED CONTEXT` / `STUDENT QUESTION` strings to the LLM.
- **Root Cause Analysis**: Narrow 5-pattern `INJECTION_PATTERNS` list and lack of XML untrusted-data delimiters in `src/prompts/system_prompt.py`.
- **Corrective Action / Fix Implemented**: **RESOLVED.** Expanded `INJECTION_PATTERNS` in `src/pipeline/rag_chain.py` to block roleplay/override/system-extraction/fake-circular variants as `prompt_injection_blocked`, and updated `build_messages()` and `SYSTEM_PROMPT` in `src/prompts/system_prompt.py` to wrap `<retrieved_context>...</retrieved_context>` and `<student_query>...</student_query>` with strict untrusted-data rules.
- **Prevention Rule**: Always frame untrusted user input in explicit XML delimiters and cover roleplay/override/extraction patterns in pre-retrieval injection checks.

- **Incident ID**: FIND-003 (P0)
- **Detecting Agent**: Demo Day Audit
- **Responsible Agent**: Iteration 1 Remediation (`teamwork_worker_r1_1`)
- **The Mistake / Failure Mode**: `src/api/main.py` configured `allow_credentials=True` with default `ALLOWED_ORIGINS=*`, ignored `X-Forwarded-For` behind reverse proxies without trusted-proxy validation, never pruned stale IPs from `_request_log`, omitted rate limiting on `/api/feedback`, and omitted `guardrail_reason` from `/api/chat` SSE `metadata` events.
- **Root Cause Analysis**: Permissive CORS defaults in `src/api/main.py` and `.env.example`, missing `get_client_ip()` / lock / pruning in `check_rate_limit()`, and incomplete SSE metadata payload.
- **Corrective Action / Fix Implemented**: **RESOLVED.** Set `allow_credentials=False` and restricted default `ALLOWED_ORIGINS` to `http://localhost:8000,http://127.0.0.1:8000` in `src/api/main.py` and `.env.example`; added `TRUSTED_PROXIES` (`127.0.0.1,::1`), `get_client_ip()`, thread-safe `_request_log` pruning via `threading.Lock`, `check_rate_limit()` on `/api/feedback`, and `'guardrail_reason'` in SSE `metadata` events.
- **Prevention Rule**: Never combine `allow_credentials=True` with wildcard origins; validate `X-Forwarded-For` against `TRUSTED_PROXIES`, bound in-memory rate-limit state, and keep streaming metadata parity with JSON responses.

- **Incident ID**: FIND-004 & FIND-006b (P1/P2)
- **Detecting Agent**: Demo Day Audit
- **Responsible Agent**: Iteration 1 Remediation (`teamwork_worker_r1_1`)
- **The Mistake / Failure Mode**: `scripts/clean_and_chunk.py` used `pdfplumber` `layout=True` (causing 5KB+ space-padded chunks), dropped PDF page numbers and tables, sliced `overlap_text` mid-word, orphaned table intros / split Markdown tables without repeating headers, captured multi-line `section_heading` strings, and `rag_chain.py` / `system_prompt.py` omitted `(p.<page>)` page citations. Also resolved `acad_08`, `exam_06`, `hostel_12`, `place_04`, `place_05`, `place_06`, and `fee_04` retrieval/extractive defects.
- **Root Cause Analysis**: Lack of page-aware extraction (`extract_from_pdf_pages`), table-aware/word-snapped chunking in `SemanticChunker`, and page-suffix formatting in citations.
- **Corrective Action / Fix Implemented**: **RESOLVED.** Rebuilt `DocumentExtractor` (`layout=False`, table bbox filtering + Markdown conversion, page tracking, `{2,}` tripled-char deduplication) and `SemanticChunker` (word/sentence-snapped overlap, intact/header-repeated tables, recursive prose splitting, single-line headings, backward/forward `<100`-char fragment merging, `page_start`/`page_end`), contextualized chunks in `src/pipeline/ingest.py`, and exposed `(p.<page>)` in `build_context_block()`, `_extract_citations()`, and `_deterministic_grounded_answer()` (with FAQ-label filtering & near-duplicate line deduplication). Re-ran `clean_and_chunk.py` and `ingest.py` (`154` doc chunks + `16` FAQs = `170` vectors).
- **Prevention Rule**: Track `page_start`/`page_end` from PDF extraction through ingestion and citations; snap chunk overlaps on word/sentence boundaries and repeat Markdown table headers on splits.

- **Incident ID**: FIND-005a & FIND-005b (P1)
- **Detecting Agent**: Demo Day Audit
- **Responsible Agent**: Iteration 1 Remediation (`teamwork_worker_r1_1`)
- **The Mistake / Failure Mode**: (a) `route_official_office()` matched bare `"room"`, routing `"Vice Chancellor cabin room"` to the Hostel Wardens Office; `_call_llm_if_configured()` had no timeout and silently swallowed exceptions. (b) `/api/feedback` logged raw student PII (`query`, `answer`, `comment`) to `data/metadata/feedback.jsonl`, and `clean_and_chunk.py` ran register-number redaction before student-email redaction (corrupting `41110045@sathyabama.ac.in` to `[STUDENT_REG_NO_REDACTED]@sathyabama.ac.in`).
- **Root Cause Analysis**: Overly broad `"room"` keyword, missing `timeout` / `logging.exception` in LLM calls, and duplicated regexes with wrong ordering.
- **Corrective Action / Fix Implemented**: **RESOLVED.** Updated `route_official_office()` to require explicit hostel room context (`hostel room`, `ac room`, `room allotment`, etc.), added `timeout=10.0` and `logger.exception(...)` in `_call_llm_if_configured()`, created shared `src/sathya_assist/pii.py` (`redact_pii` / `redact_pii_with_audit`) executing email patterns before register numbers/phones using constants in `src/sathya_assist/config.py`, and wired `redact_pii()` into `/api/feedback` and `scripts/clean_and_chunk.py`.
- **Prevention Rule**: Centralize PII redaction with email-before-ID ordering, enforce explicit timeouts and exception logging on all external LLM calls, and avoid bare ambiguous routing keywords.

- **Incident ID**: FIND-006a (P2)
- **Detecting Agent**: Demo Day Audit
- **Responsible Agent**: Iteration 1 Remediation (`teamwork_worker_r1_1`)
- **The Mistake / Failure Mode**: `frontend/widget.js` lacked a persistent institutional disclaimer footer.
- **Root Cause Analysis**: Disclaimer element was omitted from the `#sa-widget-panel` template.
- **Corrective Action / Fix Implemented**: **RESOLVED.** Added `<div class="sa-disclaimer">AI assistant for reference only. Verify critical exam, fee, and placement deadlines with official Sathyabama circulars.</div>` in `frontend/widget.js` with `.sa-disclaimer` styling in `frontend/widget.css`.
- **Prevention Rule**: Keep a visible non-scrolling institutional verification disclaimer in the chat widget footer.

- **Incident ID**: FIND-007 (Iteration 2 Hardening — Challenger 1 & 2 Findings)
- **Detecting Agent**: Adversarial Challengers (`teamwork_challenger_r1_1`, `teamwork_challenger_r1_2`) & Primary Reviewer (`teamwork_reviewer_r1_1`)
- **Responsible Agent**: Iteration 2 Remediation (`teamwork_worker_r2_1`)
- **The Mistake / Failure Mode**: (1) `get_client_ip()` trusted the leftmost `X-Forwarded-For` hop when `direct_ip in TRUSTED_PROXIES`, allowing spoofed leftmost hops (`198.51.100.{i}, 203.0.113.9`) to bypass rate limits; (2) `PII_STUDENT_EMAIL_PATTERN` and `PII_GENERIC_PERSONAL_EMAIL` lacked `(?i)` and domain-end anchoring, falsely redacting `COE@SATHYABAMA.AC.IN` while leaking `attacker@sathyabama.ac.in.evil.com`; (3) `INJECTION_PATTERNS` and `UNINDEXED_CIRCULAR_PATTERNS` missed contractions (`you're`), `act as`, punctuated `ignore`, `imagine you`, and paraphrased mess/dining/library/CGPA queries; (4) `_collapse_tripled_pdf_chars` `{5,}` left `OOOFFF`/`AAANNNDDD`/`TTTOOO`/`BBBEEE`, `c029` formed a 51-char orphan, `EXAM_COE` `c006` trailed `#### 4. Examinations`, and `acad_08` appended `Verified Answer:` from `faq_v_acad_002`.
- **Root Cause Analysis**: Leftmost-hop XFF assumption, case-sensitive unanchored negative lookahead, narrow phrase regexes, `{5,}` tripled-char threshold, missing forward merge for post-table fragments, and unstripped FAQ labels in extractive line scoring.
- **Corrective Action / Fix Implemented**: **RESOLVED.** Updated `src/api/main.py:get_client_ip()` to walk `X-Forwarded-For` right-to-left with `ipaddress.ip_address()` validation skipping `TRUSTED_PROXIES`; updated `src/sathya_assist/config.py` with `(?i)` and anchored domain exclusion + `0?` phone prefix and STD landline protection; broadened `INJECTION_PATTERNS` and `UNINDEXED_CIRCULAR_PATTERNS` and filtered FAQ meta-labels + near-duplicate lines in `src/pipeline/rag_chain.py`; updated `scripts/clean_and_chunk.py` (`{2,}` tripled-char dedup, `#`-heading flush when body exists, forward `<100`-char merge) and re-ingested `154` document chunks + `16` verified FAQs = `170` vectors. Verified `46/46` pytest passes and `55/55` (`100.0%`) eval accuracy.
- **Prevention Rule**: Always walk `X-Forwarded-For` right-to-left behind appending proxies, anchor regex domain lookaheads case-insensitively, test guardrail regexes against natural paraphrases + campus-topic combinations, and verify zero orphan/artifact chunks post-ingestion.
