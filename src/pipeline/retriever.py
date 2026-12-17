"""
Sathya Assist - Hybrid Semantic & Keyword Retriever
Owner: Arjun (Retrieval & Vector Store Architect)

Queries the persisted ChromaDB collection with category alias normalization
(INC-003 mitigation), lexical keyword boosting, and confidence thresholding.
"""

import difflib
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.pipeline.ingest import CHROMA_DIR, COLLECTION_NAME
from src.pipeline.vector_store import get_vector_store

# Normalizes user/API category filters across document chunks and verified_faqs.json
CATEGORY_ALIASES: Dict[str, List[str]] = {
    "academics": ["Academics"],
    "academic": ["Academics"],
    "exams": ["Examinations"],
    "exam": ["Examinations"],
    "examinations": ["Examinations"],
    "hostels": ["Hostel Life", "Hostels", "Transport", "Transport & Bus"],
    "hostel": ["Hostel Life", "Hostels"],
    "transport": ["Hostel Life", "Transport", "Transport & Bus"],
    "placements": ["Placements & Training", "Placements"],
    "placement": ["Placements & Training", "Placements"],
    "cdc": ["Placements & Training", "Placements"],
    "fees": ["Fees & Finance", "Fees"],
    "fee": ["Fees & Finance", "Fees"],
}

STOPWORDS = {
    "what", "is", "the", "for", "and", "or", "in", "on", "to", "of", "a", "an",
    "are", "how", "can", "i", "do", "does", "when", "where", "who", "my", "me",
    "we", "you", "they", "he", "she", "it", "this", "that", "will", "with",
    "from", "into", "about", "per", "bro", "pls", "please",
    "sathyabama", "students", "student", "college", "university", "there", "if",
}


_COLLOQUIAL_EXPANSIONS = [
    (r"\bsems\b", "semesters"),
    (r"\bsem\b", "semester"),
    (r"\bbtech\b", "b.tech"),
    (r"\bmtech\b", "m.tech"),
    (r"\btim\b", "time"),
    (r"\bexm\b", "exam"),
]

_DOMAIN_VOCAB = {
    "academics", "academic", "arrear", "arrears", "attendance", "bonafide",
    "bus", "buses", "campus", "certificate", "certificates", "circular",
    "company", "companies", "curfew", "degree", "dining", "distinction",
    "dream", "duplicate", "eligibility", "exam", "exams", "examination",
    "examinations", "fee", "fees", "grade", "grades", "holiday", "hostel",
    "hostels", "internship", "laundry", "library", "marksheet", "mess",
    "outing", "outings", "package", "payment", "percentage", "placement",
    "placements", "portal", "recruiters", "refund", "regulations", "result",
    "results", "revaluation", "room", "rooms", "rules", "schedule",
    "scholarship", "semester", "semesters", "shuttle", "syllabus", "time",
    "timing", "timings", "timetable", "transcript", "transcripts", "transport",
    "tuition", "warden", "wardens",
}

_ARCHIVE_INTENT_RE = re.compile(r"\b(?:2020|2021|covid|pandemic|archive|historical)\b", re.IGNORECASE)


def _fuzzy_correct_token(tok: str) -> str:
    if len(tok) < 4 or tok in STOPWORDS or tok in _DOMAIN_VOCAB or tok.isdigit():
        return tok
    best_word = tok
    best_ratio = 0.0
    for vocab_word in _DOMAIN_VOCAB:
        if abs(len(tok) - len(vocab_word)) > 3:
            continue
        ratio = difflib.SequenceMatcher(None, tok, vocab_word).ratio()
        if ratio >= 0.75 and ratio > best_ratio:
            best_ratio = ratio
            best_word = vocab_word
    return best_word


def _normalize_colloquial_query(query: str) -> str:
    q = query
    for pat, repl in _COLLOQUIAL_EXPANSIONS:
        q = re.sub(pat, repl, q, flags=re.IGNORECASE)
    # Fuzzy-correct misspelled domain words while preserving punctuation/numbers
    return re.sub(r"[A-Za-z]+", lambda m: _fuzzy_correct_token(m.group(0).lower()) if m.group(0).islower() or not m.group(0).isupper() else m.group(0), q)


def _tokenize_keywords(text: str) -> List[str]:
    norm = _normalize_colloquial_query(text)
    tokens = re.findall(r"[a-z0-9\.]+", norm.lower())
    return [t for t in tokens if len(t) > 1 and t not in STOPWORDS]


class SathyaRetriever:
    """Hybrid retriever over ChromaDB with metadata filtering and lexical boost."""

    def __init__(
        self,
        chroma_dir: Path = CHROMA_DIR,
        collection_name: str = COLLECTION_NAME,
    ):
        self.chroma_dir = Path(chroma_dir)
        self.collection_name = collection_name
        self._vector_store = get_vector_store(
            chroma_dir=self.chroma_dir,
            collection_name=self.collection_name,
        )
        self._collection = self._vector_store
        self._cached_count: Optional[int] = None

    def _get_collection_count(self) -> int:
        cached = getattr(self, "_cached_count", None)
        if cached is None:
            try:
                cached = self._collection.count()
            except Exception:
                cached = 20
            self._cached_count = cached
        return cached or 20

    def retrieve(
        self,
        query: str,
        top_k: int = 5,
        category: Optional[str] = None,
        min_score: float = 0.42,
    ) -> List[Dict[str, Any]]:
        """
        Retrieves top_k relevant chunks for a query.
        Gates on raw semantic_score >= min_score BEFORE applying lexical/domain/FAQ boosts.
        Returns a list of dicts: {chunk_id, content, metadata, score, semantic_score, keyword_boost}.
        """
        if not query or not query.strip():
            return []

        where_filter = None
        if category:
            cats = CATEGORY_ALIASES.get(category.strip().lower())
            if cats:
                where_filter = {"category": {"$in": cats}}

        fetch_n = min(max(top_k * 4, 20), self._get_collection_count())
        norm_query = _normalize_colloquial_query(query)
        res = self._collection.query(
            query_texts=[norm_query],
            n_results=fetch_n,
            where=where_filter,
            include=["documents", "metadatas", "distances"],
        )

        ids = res.get("ids", [[]])[0]
        docs = res.get("documents", [[]])[0]
        metas = res.get("metadatas", [[]])[0]
        dists = res.get("distances", [[]])[0]

        q_keywords = _tokenize_keywords(norm_query)
        q_low = norm_query.lower()
        wants_archive = bool(_ARCHIVE_INTENT_RE.search(q_low))
        domain_rules = [
            (["fee", "tuition", "payment", "marksheet", "transcript", "cost", "rupees", "rs."], lambda c: "fee" in c),
            (["hostel", "curfew", "outing", "warden", "mess", "laundry"], lambda c: "hostel" in c),
            (["bus", "transport", "shuttle"], lambda c: "transport" in c or "hostel" in c),
            (["placement", "cdc", "dream", "super dream", "ctc", "package", "recruit", "companies", "company", "visited", "placed"], lambda c: "placement" in c),
            (["exam", "cae", "revaluation", "arrear", "coe", "grade", "distinction"], lambda c: "exam" in c),
        ]
        matched_domain_preds = [
            pred for kws, pred in domain_rules if any(k in q_low for k in kws)
        ]

        candidates: List[Dict[str, Any]] = []

        for cid, doc, meta, dist in zip(ids, docs, metas, dists):
            semantic_score = max(0.0, 1.0 - float(dist))
            # Gate strictly on raw semantic relevance BEFORE applying any boosts
            if semantic_score < min_score:
                continue

            doc_lower = doc.lower()

            kw_boost = 0.0
            if q_keywords:
                hits = sum(1 for kw in q_keywords if kw in doc_lower)
                kw_boost = min(0.15, (hits / len(q_keywords)) * 0.15)

            # Multi-label domain alignment boost (capped cleanly at 0.20)
            cat_val = str(meta.get("category", "")).lower()
            domain_hits = sum(1 for pred in matched_domain_preds if pred(cat_val))
            domain_boost = min(0.20, domain_hits * 0.20)

            # Slight priority tie-breaker for curated verified FAQs that genuinely cover the query
            kw_ratio = (hits / len(q_keywords)) if q_keywords else 0.0
            faq_bonus = 0.03 if (meta.get("record_type") == "verified_faq" and kw_ratio >= 0.5) else 0.0

            doc_id = str(meta.get("document_id", ""))
            is_archive = "2020_21" in doc_id or bool(meta.get("is_archive"))
            archive_penalty = 0.40 if (is_archive and not wants_archive) else 0.0

            final_score = semantic_score + kw_boost + domain_boost + faq_bonus - archive_penalty

            candidates.append({
                "chunk_id": cid,
                "content": doc,
                "metadata": meta,
                "score": round(final_score, 4),
                "semantic_score": round(semantic_score, 4),
                "keyword_boost": round(kw_boost, 4),
                "_is_archive": is_archive,
            })

        # Quarantine 2020-2021 archive chunks whenever current non-archive candidates exist
        if not wants_archive:
            non_archive = [c for c in candidates if not c["_is_archive"]]
            if non_archive:
                candidates = non_archive
        for c in candidates:
            c.pop("_is_archive", None)

        candidates.sort(key=lambda x: x["score"], reverse=True)
        return candidates[:top_k]


if __name__ == "__main__":
    retriever = SathyaRetriever()
    for test_q in [
        "What is the hostel curfew time?",
        "How much is duplicate marksheet fee?",
        "What is the Dream company CTC difference rule?",
    ]:
        hits = retriever.retrieve(test_q, top_k=2)
        print(f"\nQuery: {test_q}")
        for h in hits:
            print(f"  - [{h['score']}] {h['chunk_id']} ({h['metadata'].get('category')})")
