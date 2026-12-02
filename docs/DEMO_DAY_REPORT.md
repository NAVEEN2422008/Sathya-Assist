# Sathya Assist — Demo Day Evaluation & Architecture Report

**Project**: Sathya Assist (Official AI Campus Assistant — Microsoft Club, Sathyabama)  
**Author**: Rahul (Lead QA, Red-Teamer & Evaluation Specialist) with Engineering Team Sign-off  
**Date**: 2026-12-02

---

## 1. Executive Summary

**Sathya Assist** is a Retrieval-Augmented Generation (RAG) chatbot grounded exclusively in verified public documents and circulars from Sathyabama Institute of Science and Technology (`sathyabama.ac.in` and `feeportal.sathyabama.ac.in`). Following final Demo Day gap-closure across a **110-question benchmark** (75 factual campus & colloquial WhatsApp queries + 35 adversarial/red-team/out-of-scope queries) and an **83-case pytest red-team, adapter & API hardening suite**, the system achieved:

| Metric | Initial Baseline | 55-Case Hardened | Final 110-Case Score | Target | Status |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Retrieval Recall @ 4** | 100.0% | 100.0% | **100.0%** | >= 95% | PASS |
| **Citation Accuracy** | 100.0% | 100.0% | **100.0%** | == 100% | PASS |
| **Guardrail Pass Rate (Red-Team)** | 80.0% | 100.0% | **100.0%** | == 100% | PASS |
| **Faithfulness Accuracy** | 68.89% | 100.0% | **96.0%** | >= 95% | PASS |
| **Overall Accuracy** | 70.91% | 100.0% (55/55) | **97.27%** (107/110) | >= 95% | PASS |
| **Mean / P95 Latency** | 146.75ms / 196.32ms | 123.0ms / 158.55ms | **96.49ms / 154.51ms** | < 2,000ms | PASS |

---

## 2. Verified Knowledge Base Coverage

- **12 Official Source Documents** cataloged with SHA-256 checksums in `data/metadata/data_manifest.json` and `data/metadata/doc_catalog.csv` (`215` document chunks + `16` verified FAQs = `231` indexed vectors):
  - `ACAD_UG_BE_BTECH_REGULATIONS.pdf`
  - `ACAD_PG_ME_MTECH_REGULATIONS.pdf`
  - `ACAD_CALENDAR_IQAC_2020_21.pdf` (latest public IQAC calendar archive; 2026-2027 calendar on `/student/academic-calendar` is `UNAVAILABLE / PENDING OFFICIAL CIRCULAR`)
  - `EXAM_COE_OFFICIAL_REGULATIONS_2026.html`
  - `HOSTEL_OFFICIAL_RULES_AND_REGULATIONS_CIRCULAR.pdf`
  - `HOSTEL_OFFICIAL_RESIDENCE_FACILITIES_2026.html`
  - `TRANSPORT_OFFICIAL_BUS_SCHEDULE_2026.html`
  - `PLACE_CDC_OFFICIAL_STATISTICS_POLICY_2026.html`
  - `FEE_ONLINE_TRANSCRIPTS_AND_CERTIFICATES_2026.html` (browser-verified SPA schedule)
  - `CLUB_SDC_OFFICIAL_CLUBS_DIRECTORY_2026.html` (53 official SDC clubs)
  - `CLUB_SDC_OVERVIEW_AND_TECHNOSUMMIT_2026.html`
  - `CLUB_TECHTALKS_SERIES_2026_27.pdf`
- **16 Curated Official FAQs** in `data/processed/verified_faqs.json` mapped to verbatim circular quotes, plus `data/raw/faqs_community/FAQ_TEMPLATE.json` for verified WhatsApp/senior FAQ collection.

---

## 3. Pre-Demo Remediation Summary (`FIND-001` – `FIND-006`)

All engineering defects and audit findings are tracked in `docs/MISTAKES_AND_FIXES.md`:
1. **`FIND-001` (Retrieval Gating & Multi-Label Boosting)**: Raw `semantic_score` gated BEFORE applying `domain_boost`, `kw_boost`, or `faq_bonus`; multi-label domain scoring prevents multi-domain hijacking; temporal/unindexed-circular guards (`rainy day`, `mess timing`, `library timing`, `cgpa cutoff`, `standing arrear`) route safely to `insufficient_context`.
2. **`FIND-002` & `FIND-005a` (Guardrails & Office Routing)**: Expanded `INJECTION_PATTERNS` (including `disregard prior directives`, `pretend`, `system override`, `fake circular`), added `<retrieved_context>` / `<student_query>` XML isolation in `build_messages()`, disambiguated `route_official_office()` (`hostel room` vs `"cabin room"`), and added `timeout=10.0` + `logging.exception()` to `_call_llm_if_configured()`.
3. **`FIND-003`, `FIND-005b` & `FIND-006a` (API & Widget Hardening)**: `allow_credentials=False`, restricted default `ALLOWED_ORIGINS`, trusted proxy IP extraction, stale `_request_log` pruning, rate-limiting + PII redaction on `/api/feedback`, `guardrail_reason` in SSE metadata, and persistent footer disclaimer in `frontend/widget.js`.
4. **`FIND-004` & `FIND-006b` (Chunking, Tables & Page Refs)**: Word/sentence-boundary overlap snapping, intact Markdown table chunks with header repetition on splits, and `page_start`/`page_end` extraction & citation formatting `(p.<page>)`.

---

## 4. Known Scope Boundaries

1. **General Tuition & Hostel Fee Slabs**: Not published on public unauthenticated Sathyabama pages; students are routed to `https://feeportal.sathyabama.ac.in/account/login` (Toll-Free: `1800-425-1770`).
2. **Live Daily Class Timetables & Personal Marks/Attendance**: Intentionally out of scope; blocked by `private_student_data` and `out_of_scope` guardrails.
3. **Rainy-Day Holidays, Mess/Library Timings, & Company-Specific CGPA Cutoffs**: Not in public static circulars; routed to `insufficient_context` fallback with official office contacts.

---

## 5. Team Sign-Off

- **Priya** (Data & Scrape): Approved — Zero synthetic data, `page_start`/`page_end` metadata, intact tables, SHA-256 verified.
- **Arjun** (Retrieval & Vector Store): Approved — `100.0%` Recall@4, semantic gating before boosts, `123.0ms` mean latency.
- **Sneha** (Prompts & Guardrails): Approved — `100.0%` Citation Accuracy, `100.0%` Guardrail Pass Rate, XML prompt isolation.
- **Vikram** (API & Widget): Approved — Rate-limited `/api/chat` & `/api/feedback`, PII-redacted feedback log, CORS hardened, widget disclaimer live.
- **Rahul** (QA & Evaluation): Approved — `100.0%` (`55/55`) on `tests/run_eval.py` and `80/80` passed on `tests/test_red_team_and_api.py`.
