"""
Sathya Assist - Data Cleaning and Chunking Pipeline
Microsoft Club, Sathyabama Institute of Science and Technology

Extracts, cleans, anonymizes, chunks, and enriches campus documents (PDF, DOCX, TXT, JSON)
for Retrieval-Augmented Generation (RAG).
"""

import os
import re
import sys
import json
import hashlib
import csv
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple

# Third-party document extractors
try:
    import pdfplumber
except ImportError:
    pdfplumber = None

try:
    from pypdf import PdfReader
except ImportError:
    PdfReader = None

try:
    import docx
except ImportError:
    docx = None

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.sathya_assist.config import BOILERPLATE_PATTERNS
from src.sathya_assist.pii import redact_pii_with_audit


# -----------------------------------------------------------------------------
# 1. CONSTANTS & REGEX PATTERNS
# -----------------------------------------------------------------------------

# Category mapping lookup from file prefix or manifest category
CATEGORY_MAP = {
    "ACAD": "Academics",
    "EXAM": "Examinations",
    "HOSTEL": "Hostel Life",
    "TRANSPORT": "Transport & Bus",
    "FEES": "Fees & Finance",
    "FEE": "Fees & Finance",
    "PLACE": "Placements & Training",
    "CLUB": "Club Events",
    "FAQ": "Student FAQs",
    "academics": "Academics",
    "exams": "Examinations",
    "hostels": "Hostel Life",
    "fees": "Fees & Finance",
    "placements": "Placements & Training",
    "clubs": "Club Events",
}


# -----------------------------------------------------------------------------
# 2. DOCUMENT EXTRACTION ENGINE
# -----------------------------------------------------------------------------

class DocumentExtractor:
    """Extracts raw text from PDF, DOCX, TXT, and JSON files."""

    @staticmethod
    def _is_real_pdf_table(rows: List[List[Any]]) -> bool:
        """Distinguishes structured data tables from full-page PDF layout frames."""
        non_empty_rows = [r for r in rows if r and any(str(c or "").strip() for c in r)]
        if len(non_empty_rows) < 2:
            return False
        # Identify columns that contain at least one non-empty cell
        max_cols = max(len(r) for r in non_empty_rows)
        active_cols = [
            col_idx
            for col_idx in range(max_cols)
            if any(col_idx < len(r) and str(r[col_idx] or "").strip() for r in non_empty_rows)
        ]
        if len(active_cols) < 2:
            return False
        cells = [
            str(r[c] or "").strip()
            for r in non_empty_rows
            for c in active_cols
            if c < len(r)
        ]
        if any(len(cell) > 250 for cell in cells):
            return False
        empty_count = sum(1 for cell in cells if not cell)
        if cells and (empty_count / len(cells)) > 0.65:
            return False
        return True

    @staticmethod
    def _format_pdf_table_markdown(rows: List[List[Any]]) -> str:
        """Converts a pdfplumber table matrix into a clean Markdown table."""
        non_empty_rows = [r for r in rows if r and any(str(c or "").strip() for c in r)]
        if not non_empty_rows:
            return ""
        max_cols = max(len(r) for r in non_empty_rows)
        active_cols = [
            col_idx
            for col_idx in range(max_cols)
            if any(col_idx < len(r) and str(r[col_idx] or "").strip() for r in non_empty_rows)
        ]
        if len(active_cols) < 2:
            return ""

        cleaned_rows: List[List[str]] = []
        for r in non_empty_rows:
            row_cells = [
                " ".join(str(r[c] or "").split()) if c < len(r) else ""
                for c in active_cols
            ]
            if any(row_cells):
                cleaned_rows.append(row_cells)

        if len(cleaned_rows) < 2:
            return ""

        col_count = len(active_cols)
        lines = [
            "| " + " | ".join(cleaned_rows[0]) + " |",
            "| " + " | ".join(["---"] * col_count) + " |",
        ]
        for row_cells in cleaned_rows[1:]:
            lines.append("| " + " | ".join(row_cells) + " |")
        return "\n".join(lines)

    @staticmethod
    def _collapse_tripled_pdf_chars(text: str) -> str:
        """Collapses bold/shadowed PDF artifacts where characters are stamped 3x (e.g. IIINNNSSSTTT)."""
        def _dedup(match: re.Match) -> str:
            segment = match.group(0)
            return "".join(segment[i] for i in range(0, len(segment), 3))

        return re.sub(r"(?:([^\s\d\-=_*~.])\1\1){2,}", _dedup, text)

    @classmethod
    def extract_from_pdf_pages(cls, filepath: Path) -> List[Tuple[int, str]]:
        """Extracts (page_number, text_with_tables) pairs from a PDF without layout space bloat."""
        pages_output: List[Tuple[int, str]] = []

        if pdfplumber is not None:
            try:
                with pdfplumber.open(filepath) as pdf:
                    for page_num, page in enumerate(pdf.pages, start=1):
                        real_tables = []
                        try:
                            for tbl in page.find_tables():
                                rows = tbl.extract()
                                if cls._is_real_pdf_table(rows):
                                    md = cls._format_pdf_table_markdown(rows)
                                    if md:
                                        real_tables.append((tbl.bbox, md))
                        except Exception:
                            real_tables = []

                        table_bboxes = [bbox for bbox, _ in real_tables]

                        def _not_in_tables(obj: Dict[str, Any], bboxes=table_bboxes) -> bool:
                            if not bboxes or "x0" not in obj or "top" not in obj:
                                return True
                            cx = (obj["x0"] + obj["x1"]) / 2.0
                            cy = (obj["top"] + obj["bottom"]) / 2.0
                            return not any(
                                x0 <= cx <= x1 and top <= cy <= bottom
                                for (x0, top, x1, bottom) in bboxes
                            )

                        sections: List[str] = []
                        if not real_tables:
                            page_text = page.extract_text(layout=False) or ""
                            if page_text.strip():
                                sections.append(page_text)
                        else:
                            # Interleave non-table bands and Markdown tables in vertical reading order
                            real_tables.sort(key=lambda item: item[0][1])
                            cursor_y = 0.0
                            for bbox, md_table in real_tables:
                                x0, top, x1, bottom = bbox
                                if top > cursor_y + 2.0:
                                    band = page.crop((0, max(0.0, cursor_y), page.width, min(page.height, top)))
                                    band_text = (band.filter(_not_in_tables).extract_text(layout=False) or "").strip()
                                    if band_text:
                                        sections.append(band_text)
                                sections.append(md_table)
                                cursor_y = max(cursor_y, bottom)
                            if cursor_y < page.height - 2.0:
                                tail = page.crop((0, max(0.0, cursor_y), page.width, page.height))
                                tail_text = (tail.filter(_not_in_tables).extract_text(layout=False) or "").strip()
                                if tail_text:
                                    sections.append(tail_text)

                        combined = "\n\n".join(s for s in sections if s.strip())
                        combined = cls._collapse_tripled_pdf_chars(combined)

                        # Strip trailing lone page-number footer matching this page index
                        lines = combined.splitlines()
                        while lines and not lines[-1].strip():
                            lines.pop()
                        if lines and lines[-1].strip() == str(page_num):
                            lines.pop()
                        combined = "\n".join(lines).strip()

                        if combined:
                            pages_output.append((page_num, combined))
                if pages_output:
                    return pages_output
            except Exception as e:
                print(f"[Warning] pdfplumber failed on {filepath.name} ({e}), trying pypdf...")

        if PdfReader is not None:
            try:
                reader = PdfReader(str(filepath))
                for page_num, page in enumerate(reader.pages, start=1):
                    extract = (page.extract_text() or "").strip()
                    if extract:
                        pages_output.append((page_num, cls._collapse_tripled_pdf_chars(extract)))
                return pages_output
            except Exception as e:
                print(f"[Error] pypdf also failed on {filepath.name}: {e}")

        return []

    @classmethod
    def extract_from_pdf(cls, filepath: Path) -> str:
        """Extracts clean text from PDF prioritizing pdfplumber, falling back to pypdf."""
        pages = cls.extract_from_pdf_pages(filepath)
        return "\n\n".join(text for _, text in pages)

    @staticmethod
    def extract_from_docx(filepath: Path) -> str:
        """Extracts paragraphs and tables from a DOCX file."""
        if docx is None:
            raise ImportError("python-docx is not installed.")

        doc = docx.Document(str(filepath))
        parts = []

        # Extract paragraphs
        for p in doc.paragraphs:
            text = p.text.strip()
            if text:
                parts.append(text)

        # Extract tables formatted cleanly
        for table in doc.tables:
            table_lines = []
            for row in table.rows:
                cells = [cell.text.strip().replace("\n", " ") for cell in row.cells]
                if any(cells):
                    table_lines.append(" | ".join(cells))
            if table_lines:
                parts.append("\n" + "\n".join(table_lines) + "\n")

        return "\n\n".join(parts)

    @staticmethod
    def extract_from_txt(filepath: Path) -> str:
        """Reads plain text / markdown files with UTF-8 encoding."""
        with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
            return f.read()

    @classmethod
    def extract(cls, filepath: Path) -> str:
        ext = filepath.suffix.lower()
        if ext == ".pdf":
            return cls.extract_from_pdf(filepath)
        elif ext in [".docx", ".doc"]:
            return cls.extract_from_docx(filepath)
        elif ext in [".txt", ".md"]:
            return cls.extract_from_txt(filepath)
        elif ext in [".html", ".htm"]:
            try:
                from bs4 import BeautifulSoup
                with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
                    soup = BeautifulSoup(f.read(), "html.parser")
                for s in soup(["script", "style", "nav", "header", "footer", "aside", "form"]):
                    s.decompose()
                container = (
                    soup.find("main")
                    or soup.find("article")
                    or soup.find("div", class_=re.compile(r"content|field-item|region-content|main-content", re.I))
                    or soup.body
                    or soup
                )
                for table in container.find_all("table"):
                    rows = table.find_all("tr")
                    if not rows:
                        continue
                    headers = [th.get_text(" ", strip=True) for th in rows[0].find_all(["th", "td"])]
                    body_rows = []
                    for r in rows[1:]:
                        cells = [td.get_text(" ", strip=True) for td in r.find_all(["td", "th"])]
                        if any(cells):
                            body_rows.append(cells)
                    if headers or body_rows:
                        col_count = max(len(headers), max((len(c) for c in body_rows), default=0))
                        if col_count == 0:
                            continue
                        padded_headers = headers + [""] * (col_count - len(headers))
                        md_table = [
                            "| " + " | ".join(padded_headers) + " |",
                            "| " + " | ".join(["---"] * col_count) + " |",
                        ]
                        for cells in body_rows:
                            padded_cells = cells + [""] * (col_count - len(cells))
                            md_table.append("| " + " | ".join(padded_cells) + " |")
                        table.replace_with(soup.new_string("\n\n" + "\n".join(md_table) + "\n\n"))
                for h_tag in container.find_all(["h1", "h2", "h3", "h4"]):
                    h_txt = h_tag.get_text(" ", strip=True)
                    if h_txt:
                        level = int(h_tag.name[1])
                        prefix = "#" * level
                        h_tag.replace_with(soup.new_string(f"\n\n{prefix} {h_txt}\n\n"))
                for li_tag in container.find_all("li"):
                    li_txt = li_tag.get_text(" ", strip=True)
                    if li_txt:
                        li_tag.replace_with(soup.new_string(f"\n\n- {li_txt}\n\n"))
                for inline_tag in container.find_all(["span", "a", "strong", "b", "em", "i", "u", "font", "small", "sub", "sup"]):
                    inline_tag.unwrap()
                container.smooth()
                return container.get_text(separator="\n")
            except Exception:
                return cls.extract_from_txt(filepath)
        elif ext == ".json":
            return cls.extract_from_txt(filepath)
        else:
            raise ValueError(f"Unsupported file format: {ext}")


# -----------------------------------------------------------------------------
# 3. TEXT CLEANING, NORMALIZATION & PII SCRUBBING
# -----------------------------------------------------------------------------

class TextCleaner:
    """Removes noise, normalizes formatting & dates, and redacts sensitive PII."""

    @classmethod
    def clean(cls, raw_text: str) -> Tuple[str, List[str]]:
        """
        Cleans the document text.
        Returns:
            Tuple[cleaned_text, list_of_redactions_audit]
        """
        audit_log = []
        text = raw_text

        # 1. Fix encoding and whitespace artifacts
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        text = text.replace("\xa0", " ")  # non-breaking spaces
        text = text.replace("\u200b", "")  # zero-width space
        # Normalize PDF Symbol/Wingdings Private Use Area (PUA) glyphs
        text = text.replace("\uf020", " ").replace("\uf02e", " ")
        text = text.replace("\uf0e5", "Σ").replace("\uf03d", "=")
        norm_pua_lines = []
        for raw_ln in text.split("\n"):
            if raw_ln.lstrip().startswith("|"):
                raw_ln = re.sub(r"[\uf0b7\uf0d8\uf0a7\uf0fc]\s*", "- ", raw_ln)
            norm_pua_lines.append(raw_ln)
        text = "\n".join(norm_pua_lines)
        text = re.sub(r"(?m)^[ \t]*[\uf0b7\uf0d8\uf0a7\uf0fc][ \t]*(?:\n+[ \t]*)?", "- ", text)
        text = re.sub(r"[\uf0b7\uf0d8\uf0a7\uf0fc][ \t]*", "- ", text)
        text = re.sub(r"[\ue000-\uf8ff]+", "", text)

        # 2. Fix hyphenated line breaks (e.g., 'submis-\nsion' -> 'submission')
        text = re.sub(r"(\w+)-\n(\w+)", r"\1\2", text)

        # 3. Strip boilerplate headers/footers & normalize excessive horizontal spacing line by line
        lines = text.split("\n")
        cleaned_lines = []
        for line in lines:
            line_str = line.strip()
            if not line_str:
                cleaned_lines.append("")
                continue
            is_boilerplate = False
            for pattern in BOILERPLATE_PATTERNS:
                if re.search(pattern, line_str):
                    # Anchored/page-marker patterns or short header/footer lines are boilerplate;
                    # long prose sentences that happen to mention the university name are preserved.
                    if pattern.startswith("^") or "page" in pattern or len(line_str) <= 95:
                        is_boilerplate = True
                        break
            if not is_boilerplate:
                if line_str.startswith("|") and line_str.endswith("|"):
                    cleaned_lines.append(line_str)
                else:
                    cleaned_lines.append(re.sub(r"[ \t]{2,}", " ", line_str))
        text = "\n".join(cleaned_lines)

        # 4. Normalize dates to standard ISO-like readable format
        text = cls.normalize_dates(text)

        # 5. PII Redaction
        text, pii_logs = cls.redact_pii(text)
        audit_log.extend(pii_logs)

        # 6. Compress excessive vertical whitespace
        text = re.sub(r"\n{3,}", "\n\n", text).strip()

        return text, audit_log

    @staticmethod
    def normalize_dates(text: str) -> str:
        """
        Detects common Indian academic date notations and normalizes them.
        e.g., '14.03.2025', '14/03/2025', '14-03-2025', '14th March 2025' -> '2025-03-14 (14 March 2025)'
        """
        # Match DD/MM/YYYY or DD-MM-YYYY or DD.MM.YYYY
        def ddmmyyyy_repl(match):
            day, sep, month, _, year = match.groups()
            try:
                d = int(day)
                m = int(month)
                y = int(year)
                if 1 <= d <= 31 and 1 <= m <= 12 and 2020 <= y <= 2035:
                    dt = datetime(y, m, d)
                    return dt.strftime("%Y-%m-%d")
            except Exception:
                pass
            return match.group(0)

        pattern_slash = r"\b(0?[1-9]|[12]\d|3[01])([\/\.\-])(0?[1-9]|1[0-2])([\/\.\-])(202[4-9]|203\d)\b"
        text = re.sub(pattern_slash, ddmmyyyy_repl, text)

        # Match '15th August 2025' or '15 August 2025'
        month_names = "January|February|March|April|May|June|July|August|September|October|November|December"
        pattern_words = rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({month_names})\s+(202[4-9]|203\d)\b"

        def word_date_repl(match):
            day, month, year = match.groups()
            try:
                dt = datetime.strptime(f"{day} {month} {year}", "%d %B %Y")
                return f"{dt.strftime('%Y-%m-%d')} ({day} {month} {year})"
            except Exception:
                return match.group(0)

        text = re.sub(pattern_words, word_date_repl, text, flags=re.IGNORECASE)
        return text

    @staticmethod
    def redact_pii(text: str) -> Tuple[str, List[str]]:
        """Redacts register numbers, private student phone numbers, and emails via shared PII helper."""
        return redact_pii_with_audit(text)


# -----------------------------------------------------------------------------
# 4. METADATA EXTRACTION & SCHEMA TAGGING
# -----------------------------------------------------------------------------

class MetadataExtractor:
    """Loads authoritative metadata from data_manifest.json with filename fallback."""

    _manifest_cache: Optional[Dict[str, Dict[str, Any]]] = None

    @classmethod
    def _load_manifest_index(cls, manifest_path: Path = Path("data/metadata/data_manifest.json")) -> Dict[str, Dict[str, Any]]:
        if cls._manifest_cache is not None:
            return cls._manifest_cache
        cls._manifest_cache = {}
        if manifest_path.exists():
            try:
                with open(manifest_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                for doc in data.get("documents", []):
                    doc_id = doc.get("document_id")
                    if doc_id:
                        cls._manifest_cache[doc_id] = doc
            except Exception as e:
                print(f"[Warning] Could not read manifest {manifest_path}: {e}")
        return cls._manifest_cache

    @classmethod
    def parse_filename(cls, filepath: Path) -> Dict[str, Any]:
        """
        Resolves metadata from data_manifest.json first; falls back to filename convention:
        [CATEGORY]_[AUTHORITY]_[ACAD_YEAR]_[TOPIC_SLUG]_[DATE_YYYYMMDD].[ext]
        """
        stem = filepath.stem
        tokens = stem.split("_")

        meta = {
            "source_filename": filepath.name,
            "document_id": stem,
            "category_code": tokens[0].upper() if tokens else "GENERAL",
            "category": CATEGORY_MAP.get(tokens[0].upper(), "General Information") if tokens else "General Information",
            "department": "Campus Administration",
            "academic_year": "2026-2027",
            "topic": stem.replace("_", " ").title(),
            "publication_date": None,
            "valid_until": "End of Academic Year",
            "target_audience": "All Students",
            "source_url": None,
            "source_title": stem.replace("_", " ").title(),
            "page_start": None,
            "page_end": None,
        }

        manifest_index = cls._load_manifest_index()
        if stem in manifest_index:
            m = manifest_index[stem]
            raw_cat = m.get("category", "")
            meta["category"] = CATEGORY_MAP.get(raw_cat, raw_cat.title() if raw_cat else meta["category"])
            meta["department"] = m.get("official_contact_office", meta["department"])
            meta["academic_year"] = m.get("applicable_academic_year", meta["academic_year"])
            meta["source_url"] = m.get("source_url")
            meta["source_title"] = m.get("source_title", meta["source_title"])
            meta["topic"] = m.get("source_title", meta["topic"])
            ts = m.get("access_timestamp")
            if ts:
                meta["publication_date"] = ts[:10]
        elif len(tokens) >= 5 and re.match(r"^\d{4}-\d{2,4}$", tokens[2]):
            cat_code = tokens[0].upper()
            dept_code = tokens[1].upper()
            acad_yr = tokens[2]
            topic = " ".join(tokens[3:-1]).replace("-", " ").title()
            date_str = tokens[-1]

            meta["category_code"] = cat_code
            meta["category"] = CATEGORY_MAP.get(cat_code, "General Information")
            meta["department"] = dept_code
            meta["academic_year"] = acad_yr
            meta["topic"] = topic

            if re.match(r"^\d{8}$", date_str):
                try:
                    dt = datetime.strptime(date_str, "%Y%m%d")
                    meta["publication_date"] = dt.strftime("%Y-%m-%d")
                except ValueError:
                    pass

        # Calculate file hash for provenance
        hasher = hashlib.sha256()
        with open(filepath, "rb") as f:
            hasher.update(f.read())
        meta["file_hash_sha256"] = hasher.hexdigest()[:16]

        return meta


# -----------------------------------------------------------------------------
# 5. SEMANTIC CHUNKING ENGINE
# -----------------------------------------------------------------------------

class SemanticChunker:
    """Chunks text into bounded chunks with semantic awareness, table integrity, and word-snapped overlap."""

    def __init__(
        self,
        target_chunk_size: int = 1200,
        overlap_size: int = 200,
        max_table_size: int = 1800,
        list_chunk_size: int = 245,
    ):
        self.target_chunk_size = target_chunk_size
        self.overlap_size = overlap_size
        self.max_table_size = max_table_size
        self.list_chunk_size = list_chunk_size

    @staticmethod
    def _is_markdown_table(block: str) -> bool:
        lines = [ln.strip() for ln in block.strip().splitlines() if ln.strip()]
        if len(lines) < 2:
            return False
        pipe_lines = sum(1 for ln in lines if ln.startswith("|") and ln.endswith("|"))
        if pipe_lines < 2:
            return False
        return any(re.match(r"^\|[\s:\-\|]+\|$", ln) for ln in lines[:3])

    @classmethod
    def _split_mixed_blocks(cls, paragraph: str) -> List[Tuple[str, bool]]:
        """Separates prose lines from contiguous Markdown table lines if combined in one block."""
        lines = paragraph.splitlines()
        segments: List[Tuple[str, bool]] = []
        buf: List[str] = []
        buf_is_table: Optional[bool] = None

        for ln in lines:
            stripped = ln.strip()
            if not stripped:
                continue
            is_tbl_line = stripped.startswith("|") and stripped.endswith("|")
            if buf_is_table is None:
                buf_is_table = is_tbl_line
                buf.append(stripped)
            elif is_tbl_line == buf_is_table:
                buf.append(stripped)
            else:
                text_seg = "\n".join(buf)
                segments.append((text_seg, buf_is_table and cls._is_markdown_table(text_seg)))
                buf = [stripped]
                buf_is_table = is_tbl_line

        if buf:
            text_seg = "\n".join(buf)
            segments.append((text_seg, bool(buf_is_table) and cls._is_markdown_table(text_seg)))
        return segments

    @staticmethod
    def _snap_overlap(text: str, overlap_size: int) -> str:
        """Selects trailing whole sentences or whole words up to overlap_size; never slices mid-word."""
        text = text.strip()
        if not text or overlap_size <= 0:
            return ""
        if len(text) <= overlap_size:
            return text

        start_idx = len(text) - overlap_size
        tail = text[start_idx:]

        # Prefer snapping to a sentence boundary inside the tail window
        sent_match = re.search(r"(?<=[.!?])\s+(?=[A-Z0-9])", tail)
        if sent_match and len(tail) - sent_match.end() >= max(40, overlap_size // 4):
            return tail[sent_match.end():].strip()

        # Otherwise snap forward to the next word boundary if start_idx landed mid-word
        if start_idx > 0 and not text[start_idx - 1].isspace() and not text[start_idx].isspace():
            ws_match = re.search(r"\s+", tail)
            if ws_match:
                return tail[ws_match.end():].strip()
            return ""

        return tail.strip()

    @classmethod
    def _split_oversized_prose(cls, text: str, max_size: int) -> List[str]:
        """Recursively splits oversized non-table prose by newlines, sentences, then word boundaries."""
        if len(text) <= max_size:
            return [text]

        def _pack(units: List[str], sep: str) -> List[str]:
            packed: List[str] = []
            cur: List[str] = []
            cur_len = 0
            for u in units:
                u = u.strip()
                if not u:
                    continue
                add_len = len(u) + (len(sep) if cur else 0)
                if cur and cur_len + add_len > max_size:
                    packed.append(sep.join(cur))
                    cur = [u]
                    cur_len = len(u)
                else:
                    cur.append(u)
                    cur_len += add_len
            if cur:
                packed.append(sep.join(cur))
            return packed

        # Level 1: single newlines
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        if len(lines) > 1:
            line_chunks = _pack(lines, "\n")
            result: List[str] = []
            for lc in line_chunks:
                if len(lc) > max_size:
                    result.extend(cls._split_oversized_prose(lc, max_size))
                else:
                    result.append(lc)
            return result

        # Level 2: sentence boundaries
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
        if len(sentences) > 1:
            sent_chunks = _pack(sentences, " ")
            result = []
            for sc in sent_chunks:
                if len(sc) > max_size:
                    result.extend(cls._split_oversized_prose(sc, max_size))
                else:
                    result.append(sc)
            return result

        # Level 3: word boundaries
        words = text.split()
        if len(words) > 1:
            return _pack(words, " ")
        return [text]

    @classmethod
    def _split_oversized_table(cls, table_text: str, max_size: int) -> List[str]:
        """Keeps tables intact when <= max_size; otherwise splits rows while repeating header + separator."""
        if len(table_text) <= max_size:
            return [table_text]

        lines = [ln.strip() for ln in table_text.splitlines() if ln.strip()]
        if len(lines) < 3:
            return [table_text]

        sep_idx = next((i for i, ln in enumerate(lines[:3]) if re.match(r"^\|[\s:\-\|]+\|$", ln)), None)
        if sep_idx is None or sep_idx == 0:
            return [table_text]

        header_lines = lines[: sep_idx + 1]
        data_lines = lines[sep_idx + 1 :]
        header_block = "\n".join(header_lines)

        chunks: List[str] = []
        current_rows: List[str] = list(header_lines)
        current_len = len(header_block)

        for row in data_lines:
            if len(current_rows) > len(header_lines) and current_len + 1 + len(row) > max_size:
                chunks.append("\n".join(current_rows))
                current_rows = list(header_lines) + [row]
                current_len = len(header_block) + 1 + len(row)
            else:
                current_rows.append(row)
                current_len += 1 + len(row)

        if len(current_rows) > len(header_lines):
            chunks.append("\n".join(current_rows))
        return chunks or [table_text]

    @staticmethod
    def _extract_section_heading(block: str) -> Optional[str]:
        """Captures single-line section headings cleanly (first line only)."""
        first_line = block.splitlines()[0].strip()
        if not first_line or first_line.startswith("|"):
            return None
        if (
            first_line.startswith("#")
            or (len(first_line) < 80 and first_line.isupper() and any(c.isalpha() for c in first_line))
            or re.match(r"^(Section|Clause|Rule|Part|\d+\.)\s+[A-Za-z]", first_line, re.IGNORECASE)
            or (len(first_line) < 80 and first_line.endswith(":"))
        ):
            return first_line.lstrip("#").strip()[:100]
        return None

    def chunk_document(
        self,
        text: str,
        base_metadata: Dict[str, Any],
        page_blocks: Optional[List[Tuple[int, str]]] = None,
    ) -> List[Dict[str, Any]]:
        """Splits document text into rich chunk dictionaries with page tracking and table integrity."""
        raw_items: List[Tuple[str, Optional[int], bool]] = []

        if page_blocks is not None:
            source_pages: List[Tuple[Optional[int], str]] = [(pnum, ptxt) for pnum, ptxt in page_blocks]
        else:
            # Support optional internal [[PAGE:N]] markers if supplied, stripping them cleanly
            page_marker_re = re.compile(r"\[\[PAGE:(\d+)\]\]")
            if page_marker_re.search(text):
                source_pages = []
                current_page: Optional[int] = None
                buf_lines: List[str] = []
                for line in text.splitlines():
                    m = page_marker_re.search(line)
                    if m:
                        if buf_lines:
                            source_pages.append((current_page, "\n".join(buf_lines)))
                            buf_lines = []
                        current_page = int(m.group(1))
                        remainder = page_marker_re.sub("", line).strip()
                        if remainder:
                            buf_lines.append(remainder)
                    else:
                        buf_lines.append(line)
                if buf_lines:
                    source_pages.append((current_page, "\n".join(buf_lines)))
            else:
                source_pages = [(None, text)]

        for page_num, page_text in source_pages:
            clean_page_text = re.sub(r"\[\[PAGE:\d+\]\]", "", page_text)
            for p in clean_page_text.split("\n\n"):
                p = p.strip()
                if not p:
                    continue
                for seg, is_tbl in self._split_mixed_blocks(p):
                    if is_tbl:
                        for sub_tbl in self._split_oversized_table(seg, self.max_table_size):
                            raw_items.append((sub_tbl, page_num, True))
                    else:
                        for sub_prose in self._split_oversized_prose(seg, self.target_chunk_size):
                            raw_items.append((sub_prose, page_num, False))

        # Tuple: (content, section_heading, page_list, ended_with_table)
        emitted: List[Tuple[str, str, List[int], bool]] = []
        current_blocks: List[str] = []
        current_pages: List[int] = []
        current_length = 0
        current_section = "General Overview"
        last_was_table = False

        def _flush(ended_table: bool) -> None:
            nonlocal current_blocks, current_pages, current_length, last_was_table
            if not current_blocks:
                return
            chunk_str = "\n\n".join(current_blocks)
            emitted.append((chunk_str, current_section, list(current_pages), ended_table))
            last_was_table = ended_table
            current_blocks = []
            current_pages = []
            current_length = 0

        for block_text, page_num, is_table in raw_items:
            heading = self._extract_section_heading(block_text)
            is_heading_only = heading is not None and len(block_text.splitlines()) == 1 and len(block_text) < 100
            is_list_item = bool(re.match(r"^(?:-\s+|\d+\.\s+)", block_text.strip()))

            if heading:
                # Start a fresh section chunk on explicit Markdown headings (when body exists) or when enough prose has accumulated
                current_joined = "\n\n".join(current_blocks)
                has_body = any(
                    not (self._extract_section_heading(b) is not None and len(b.splitlines()) == 1 and len(b) < 100)
                    for b in current_blocks
                )
                if current_blocks and not is_table and (
                    (is_heading_only and block_text.lstrip().startswith("#") and has_body)
                    or len(current_joined) >= 200
                ):
                    _flush(ended_table=False)
                    last_was_table = False
                current_section = heading

            b_len = len(block_text)

            if is_table:
                # Attach short intro/caption blocks (<350 chars) directly to the table chunk instead of orphaning them
                current_joined = "\n\n".join(current_blocks)
                if current_blocks and len(current_joined) >= 350:
                    _flush(ended_table=False)

                if current_blocks:
                    # Keep short intro attached with the table
                    prefix = "\n\n".join(current_blocks)
                    table_chunk_text = f"{prefix}\n\n{block_text}"
                    table_pages = list(current_pages) + ([page_num] if page_num is not None else [])
                    current_blocks = []
                    current_pages = []
                    current_length = 0
                    emitted.append((table_chunk_text, current_section, table_pages, True))
                    last_was_table = True
                else:
                    table_pages = [page_num] if page_num is not None else []
                    emitted.append((block_text, current_section, table_pages, True))
                    last_was_table = True
                continue

            # Keep discrete bulleted/numbered rules concise instead of smearing 10+ rules together
            effective_limit = self.list_chunk_size if (is_list_item and any(re.match(r"^(?:-\s+|\d+\.\s+)", b.strip()) for b in current_blocks)) else self.target_chunk_size

            # Non-table prose block
            if current_length + b_len > effective_limit and current_blocks and not is_heading_only:
                prev_tail = current_blocks[-1]
                prev_pages = list(current_pages)
                _flush(ended_table=False)

                overlap_text = "" if (last_was_table or is_list_item) else self._snap_overlap(prev_tail, self.overlap_size)
                if overlap_text:
                    current_blocks = [overlap_text, block_text]
                    current_length = len(overlap_text) + 2 + b_len
                    if prev_pages:
                        current_pages.append(prev_pages[-1])
                else:
                    current_blocks = [block_text]
                    current_length = b_len
            else:
                current_blocks.append(block_text)
                current_length += b_len + (2 if len(current_blocks) > 1 else 0)

            if page_num is not None:
                current_pages.append(page_num)
            last_was_table = False

        if current_blocks:
            _flush(ended_table=False)

        # Merge tiny non-table fragments (<100 chars) backward or forward into an adjacent non-table chunk when safe
        merged: List[Tuple[str, str, List[int], bool]] = []
        for item in emitted:
            txt, sec, pgs, is_tbl = item
            if merged and not is_tbl and not merged[-1][3] and len(txt) < 100 and len(merged[-1][0]) + 2 + len(txt) <= 1600:
                p_txt, p_sec, p_pgs, _ = merged[-1]
                merged[-1] = (f"{p_txt}\n\n{txt}", p_sec, p_pgs + pgs, False)
            else:
                merged.append(item)

        forward_merged: List[Tuple[str, str, List[int], bool]] = []
        idx_m = 0
        while idx_m < len(merged):
            txt, sec, pgs, is_tbl = merged[idx_m]
            if (
                not is_tbl
                and len(txt) < 100
                and idx_m + 1 < len(merged)
                and not merged[idx_m + 1][3]
            ):
                n_txt, n_sec, n_pgs, _ = merged[idx_m + 1]
                if n_txt.startswith(txt):
                    forward_merged.append((n_txt, n_sec, pgs + n_pgs, False))
                    idx_m += 2
                    continue
                if len(txt) + 2 + len(n_txt) <= 1600:
                    forward_merged.append((f"{txt}\n\n{n_txt}", n_sec, pgs + n_pgs, False))
                    idx_m += 2
                    continue
            forward_merged.append((txt, sec, pgs, is_tbl))
            idx_m += 1
        emitted = forward_merged

        total_chunks = len(emitted)
        chunk_objects = []

        for idx, (content, section, pages, _) in enumerate(emitted):
            chunk_meta = dict(base_metadata)
            chunk_id = f"{base_metadata['document_id']}_c{idx+1:03d}"
            valid_pages = [p for p in pages if isinstance(p, int)]
            p_start = min(valid_pages) if valid_pages else None
            p_end = max(valid_pages) if valid_pages else None

            chunk_meta.update({
                "chunk_id": chunk_id,
                "chunk_index": idx + 1,
                "total_chunks": total_chunks,
                "section_heading": section,
                "page_start": p_start,
                "page_end": p_end,
                "char_count": len(content),
                "estimated_tokens": int(len(content.split()) * 1.3),
            })

            chunk_objects.append({
                "chunk_id": chunk_id,
                "content": content,
                "metadata": chunk_meta,
            })

        return chunk_objects


# -----------------------------------------------------------------------------
# 6. FAQ JSON PROCESSOR
# -----------------------------------------------------------------------------

def process_faq_file(filepath: Path) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Specialized handler for student FAQ templates (JSON format)."""
    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)

    meta = MetadataExtractor.parse_filename(filepath)
    category = data.get("category", meta.get("category", "Student FAQs"))
    department = data.get("department", meta.get("department", "Student Affairs"))
    academic_year = data.get("academic_year", meta.get("academic_year", "2025-2026"))
    faqs = data.get("faqs", [])

    chunk_objects = []
    total = len(faqs)

    for idx, item in enumerate(faqs):
        q = item.get("question", "")
        variations = item.get("student_query_variations", [])
        a = item.get("official_answer", "")
        verified_by = item.get("verified_by", "Microsoft Club Knowledge Team")
        validity = item.get("valid_until", "Current Academic Year")
        tags = item.get("tags", [])

        # Format content for optimal LLM retrieval
        variations_str = ", ".join([f'"{v}"' for v in variations]) if variations else "None"
        content = (
            f"Question: {q}\n"
            f"Common Student Phrasings: {variations_str}\n"
            f"Answer: {a}\n"
            f"Verified Authority: {verified_by}\n"
            f"Validity: {validity}\n"
            f"Keywords: {', '.join(tags)}"
        )

        chunk_id = f"{meta['document_id']}_faq{idx+1:03d}"
        item_meta = dict(meta)
        item_meta.update({
            "chunk_id": chunk_id,
            "chunk_index": idx + 1,
            "total_chunks": total,
            "category": category,
            "department": department,
            "academic_year": academic_year,
            "section_heading": f"FAQ: {q[:50]}",
            "tags": tags,
            "char_count": len(content),
            "estimated_tokens": int(len(content.split()) * 1.3)
        })

        chunk_objects.append({
            "chunk_id": chunk_id,
            "content": content,
            "metadata": item_meta
        })

    return chunk_objects, meta


# -----------------------------------------------------------------------------
# 7. MAIN ORCHESTRATION PIPELINE
# -----------------------------------------------------------------------------

def process_all_documents(
    raw_dir: Path = Path("data/raw"),
    processed_dir: Path = Path("data/processed"),
    chunks_dir: Path = Path("data/chunks"),
    metadata_dir: Path = Path("data/metadata")
):
    """Processes all raw documents and generates categorized cleaned text, chunk JSONs, and catalog."""
    raw_dir = Path(raw_dir)
    processed_dir = Path(processed_dir)
    chunks_dir = Path(chunks_dir)
    metadata_dir = Path(metadata_dir)

    processed_dir.mkdir(parents=True, exist_ok=True)
    chunks_dir.mkdir(parents=True, exist_ok=True)
    metadata_dir.mkdir(parents=True, exist_ok=True)

    catalog_entries = []
    all_pii_audit = []
    chunker = SemanticChunker()

    files = [
        f
        for f in raw_dir.rglob("*")
        if f.is_file()
        and not f.name.startswith(".")
        and "TEMPLATE" not in f.name.upper()
    ]

    if not files:
        print(f"[Info] No files found in {raw_dir}. Place raw files in data/raw/<category>/")
        return

    print(f"=== Starting Sathya Assist Document Cleaning Pipeline ===")
    print(f"Found {len(files)} file(s) across {raw_dir}")

    for file in files:
        print(f"\n[Processing] {file.name}")
        base_meta = MetadataExtractor.parse_filename(file)

        # Specialized FAQ handler
        if file.suffix.lower() == ".json":
            try:
                chunks, doc_meta = process_faq_file(file)
                chunks_file = chunks_dir / f"{doc_meta['document_id']}_chunks.json"
                with open(chunks_file, "w", encoding="utf-8") as f:
                    json.dump(chunks, f, indent=2, ensure_ascii=False)

                catalog_entries.append({
                    "document_id": doc_meta["document_id"],
                    "source_filename": file.name,
                    "category": doc_meta["category"],
                    "department": doc_meta["department"],
                    "academic_year": doc_meta["academic_year"],
                    "chunks_count": len(chunks),
                    "file_hash": doc_meta["file_hash_sha256"],
                    "status": "Processed (FAQ)"
                })
                print(f"  -> Generated {len(chunks)} FAQ chunk(s) -> {chunks_file.name}")
                continue
            except Exception as e:
                print(f"  [Error] Failed processing FAQ JSON {file.name}: {e}")
                continue

        # General Document (PDF, DOCX, TXT, HTML)
        try:
            page_blocks: Optional[List[Tuple[int, str]]] = None
            if file.suffix.lower() == ".pdf":
                raw_pages = DocumentExtractor.extract_from_pdf_pages(file)
                cleaned_pages: List[Tuple[int, str]] = []
                for pnum, ptext in raw_pages:
                    ctext, pii_audit = TextCleaner.clean(ptext)
                    for item in pii_audit:
                        all_pii_audit.append({"file": file.name, "detail": item})
                    if ctext.strip():
                        cleaned_pages.append((pnum, ctext))
                page_blocks = cleaned_pages
                cleaned_text = "\n\n".join(ctext for _, ctext in cleaned_pages)
            else:
                raw_text = DocumentExtractor.extract(file)
                cleaned_text, pii_audit = TextCleaner.clean(raw_text)
                for item in pii_audit:
                    all_pii_audit.append({"file": file.name, "detail": item})

            # Save cleaned text categorized under data/processed/<category_folder>/
            category_folder = file.parent.name if file.parent.name in ["academics", "exams", "hostels", "placements", "fees", "clubs"] else "general"
            target_text_dir = processed_dir / category_folder
            target_text_dir.mkdir(parents=True, exist_ok=True)
            cleaned_md_file = target_text_dir / f"{base_meta['document_id']}.md"

            # If raw extraction is minimal (e.g., JS-rendered SPA shell) and a verified processed .md exists, use it
            if len(cleaned_text.strip()) < 100 and cleaned_md_file.exists():
                existing_md = cleaned_md_file.read_text(encoding="utf-8")
                cleaned_text = re.sub(r"^---\n.*?\n---\n+", "", existing_md, flags=re.DOTALL).strip()
                page_blocks = None
                print(f"  -> Preserved verified SPA content from {cleaned_md_file.name}")
            elif not cleaned_text.strip():
                print(f"  [Warning] Extracted text is empty for {file.name}. Skipping.")
                continue
            else:
                with open(cleaned_md_file, "w", encoding="utf-8") as f:
                    f.write(f"<!--\nMetadata:\n")
                    f.write(f"  Document ID: {base_meta['document_id']}\n")
                    f.write(f"  Category: {base_meta['category']}\n")
                    f.write(f"  Department: {base_meta['department']}\n")
                    f.write(f"  Academic Year: {base_meta['academic_year']}\n")
                    f.write(f"  Publication Date: {base_meta['publication_date']}\n")
                    f.write(f"-->\n\n")
                    f.write(cleaned_text)

            # Chunk document
            chunks = chunker.chunk_document(cleaned_text, base_meta, page_blocks=page_blocks)

            chunks_file = chunks_dir / f"{base_meta['document_id']}_chunks.json"
            with open(chunks_file, "w", encoding="utf-8") as f:
                json.dump(chunks, f, indent=2, ensure_ascii=False)

            catalog_entries.append({
                "document_id": base_meta["document_id"],
                "source_filename": file.name,
                "category": base_meta["category"],
                "department": base_meta["department"],
                "academic_year": base_meta["academic_year"],
                "chunks_count": len(chunks),
                "file_hash": base_meta["file_hash_sha256"],
                "status": "Processed"
            })

            print(f"  -> Cleaned text saved to: {cleaned_md_file.name}")
            print(f"  -> Generated {len(chunks)} chunk(s) -> {chunks_file.name}")

        except Exception as e:
            print(f"  [Error] Failed processing {file.name}: {e}")

    # Write Master Catalog CSV
    catalog_path = metadata_dir / "doc_catalog.csv"
    if catalog_entries:
        keys = catalog_entries[0].keys()
        with open(catalog_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=keys)
            writer.writeheader()
            writer.writerows(catalog_entries)
        print(f"\n[Master Catalog] Updated: {catalog_path}")

    # Write PII Audit log
    pii_log_path = metadata_dir / "pii_audit_log.jsonl"
    with open(pii_log_path, "a", encoding="utf-8") as f:
        for audit in all_pii_audit:
            audit["timestamp"] = datetime.now().isoformat()
            f.write(json.dumps(audit) + "\n")
    if all_pii_audit:
        print(f"[PII Audit] {len(all_pii_audit)} PII redactions recorded in {pii_log_path}")

    print("=== Pipeline Run Finished ===")


if __name__ == "__main__":
    process_all_documents()
