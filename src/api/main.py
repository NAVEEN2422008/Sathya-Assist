"""
Sathya Assist - FastAPI Backend & Streaming Chat API
Owner: Vikram (Full-Stack Integration & API Engineer)

Endpoints:
- GET  /api/health   : Service & ChromaDB readiness check
- POST /api/chat     : Grounded RAG Q&A (JSON or SSE streaming)
- POST /api/feedback : Student answer quality feedback logger
"""

import ipaddress
import json
import os
import sys
import threading
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Any, Deque, Dict, List, Literal, Optional, Set

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

if "pytest" not in sys.modules:
    try:
        from dotenv import load_dotenv
        load_dotenv(PROJECT_ROOT / ".env")
    except ImportError:
        pass

from src.pipeline.ingest import CHROMA_DIR, ingest_to_chromadb
from src.pipeline.rag_chain import SathyaRAGChain
from src.sathya_assist.config import METADATA_DIR, get_active_llm_provider
from src.sathya_assist.pii import redact_pii

FEEDBACK_LOG = METADATA_DIR / "feedback.jsonl"
FRONTEND_DIR = PROJECT_ROOT / "frontend"

RATE_LIMIT_RPM = int(os.getenv("RATE_LIMIT_RPM", "30"))
TRUSTED_PROXIES: Set[str] = {
    ip.strip() for ip in os.getenv("TRUSTED_PROXIES", "127.0.0.1,::1").split(",") if ip.strip()
}
_request_log: Dict[str, Deque[float]] = defaultdict(deque)
_rate_limit_lock = threading.Lock()

app = FastAPI(
    title="Sathya Assist API",
    description="Official RAG Campus Assistant API for Sathyabama Institute of Science and Technology (Microsoft Club)",
    version="1.0.0",
)

allowed_origins = [
    o.strip()
    for o in os.getenv(
        "ALLOWED_ORIGINS", "http://localhost:8000,http://127.0.0.1:8000"
    ).split(",")
    if o.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

if FRONTEND_DIR.exists():
    app.mount("/widget", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="widget")

_rag_chain: Optional[SathyaRAGChain] = None
_rag_chain_lock = threading.Lock()


def get_rag_chain() -> SathyaRAGChain:
    """Thread-safely lazy-initializes ChromaDB (if needed) and returns the singleton SathyaRAGChain."""
    global _rag_chain
    if _rag_chain is None:
        with _rag_chain_lock:
            if _rag_chain is None:
                if not CHROMA_DIR.exists():
                    ingest_to_chromadb()
                chain = SathyaRAGChain()
                if chain.retriever._collection.count() == 0:
                    ingest_to_chromadb()
                    chain = SathyaRAGChain()
                _rag_chain = chain
    return _rag_chain


def get_client_ip(request: Request) -> str:
    """Extracts client IP safely by walking X-Forwarded-For right-to-left when direct peer is a trusted proxy."""
    direct_ip = request.client.host if request.client else "unknown"
    if direct_ip in TRUSTED_PROXIES:
        xff = ",".join(request.headers.getlist("x-forwarded-for"))
        if xff:
            for raw_hop in reversed(xff.split(",")):
                hop = raw_hop.strip()
                if not hop:
                    continue
                try:
                    ip_obj = ipaddress.ip_address(hop)
                except ValueError:
                    return direct_ip
                normalized = str(ip_obj)
                if normalized in TRUSTED_PROXIES or hop in TRUSTED_PROXIES:
                    continue
                return normalized
    return direct_ip


def check_rate_limit(client_ip: str) -> None:
    """Enforces a thread-safe sliding-window per-IP rate limit and prunes expired IP buckets."""
    now = time.time()
    cutoff = now - 60.0
    with _rate_limit_lock:
        stale_ips = []
        for ip, dq in _request_log.items():
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if not dq and ip != client_ip:
                stale_ips.append(ip)
        for ip in stale_ips:
            del _request_log[ip]

        window = _request_log[client_ip]
        if len(window) >= RATE_LIMIT_RPM:
            raise HTTPException(
                status_code=429,
                detail="Rate limit exceeded. Please wait a moment before sending more queries.",
            )
        window.append(now)


class HistoryTurn(BaseModel):
    role: Literal["user", "assistant", "bot"] = Field(..., description="Message role: user, assistant, or bot")
    content: str = Field(..., min_length=1, max_length=4000, description="Message text")


class ChatRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=1000, description="Student question")
    category: Optional[str] = Field(None, description="Optional domain filter: academics, exams, hostels, transport, placements, fees")
    top_k: int = Field(4, ge=1, le=10)
    stream: bool = Field(False, description="Enable Server-Sent Events (SSE) streaming")
    history: Optional[List[HistoryTurn]] = Field(
        default=None,
        max_length=10,
        description="Optional recent conversation turns for follow-up context",
    )

    @field_validator("query", mode="before")
    @classmethod
    def strip_query(cls, v: Any) -> Any:
        if isinstance(v, str):
            return v.strip()
        return v


class Citation(BaseModel):
    document_id: str
    reference: str
    category: str
    score: float


class ChatResponse(BaseModel):
    query: str
    answer: str
    citations: List[Citation]
    fallback_triggered: bool
    guardrail_reason: Optional[str] = None
    latency_ms: float


class FeedbackRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=1000)
    answer: str = Field(..., min_length=1, max_length=4000)
    rating: int = Field(..., ge=1, le=5, description="1 (unhelpful) to 5 (accurate)")
    comment: Optional[str] = Field(None, max_length=500)


@app.get("/api/health")
def health_check() -> Dict[str, Any]:
    chain = get_rag_chain()
    vector_count = chain.retriever._collection.count()
    return {
        "status": "ok",
        "service": "Sathya Assist API",
        "vectors_indexed": vector_count,
        "rate_limit_rpm": RATE_LIMIT_RPM,
        "llm_provider": get_active_llm_provider(),
    }


def _run_chat(payload: ChatRequest, request: Request, force_stream: Optional[bool] = None):
    client_ip = get_client_ip(request)
    check_rate_limit(client_ip)

    chain = get_rag_chain()
    answer_kwargs: Dict[str, Any] = {
        "query": payload.query,
        "top_k": payload.top_k,
        "category": payload.category,
    }
    if payload.history:
        answer_kwargs["history"] = [{"role": h.role, "content": h.content} for h in payload.history]
    result = chain.answer(**answer_kwargs)

    use_stream = payload.stream if force_stream is None else force_stream
    if use_stream:
        def event_stream():
            words = result["answer"].split(" ")
            for idx, word in enumerate(words):
                token = word if idx == 0 else " " + word
                yield f"data: {json.dumps({'type': 'token', 'content': token})}\n\n"
            yield f"data: {json.dumps({'type': 'metadata', 'citations': result['citations'], 'fallback_triggered': result['fallback_triggered'], 'guardrail_reason': result['guardrail_reason'], 'latency_ms': result['latency_ms']})}\n\n"
            yield "data: [DONE]\n\n"

        return StreamingResponse(event_stream(), media_type="text/event-stream")

    return ChatResponse(
        query=result["query"],
        answer=result["answer"],
        citations=[Citation(**c) for c in result["citations"]],
        fallback_triggered=result["fallback_triggered"],
        guardrail_reason=result["guardrail_reason"],
        latency_ms=result["latency_ms"],
    )


@app.post("/api/chat", response_model=ChatResponse)
def chat_endpoint(payload: ChatRequest, request: Request):
    return _run_chat(payload, request)


@app.post("/api/chat/stream")
def chat_stream_endpoint(payload: ChatRequest, request: Request):
    return _run_chat(payload, request, force_stream=True)


@app.post("/api/feedback")
def submit_feedback(payload: FeedbackRequest, request: Request) -> Dict[str, str]:
    check_rate_limit(get_client_ip(request))
    FEEDBACK_LOG.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "query": redact_pii(payload.query),
        "answer": redact_pii(payload.answer),
        "rating": payload.rating,
        "comment": redact_pii(payload.comment) if payload.comment is not None else None,
    }
    with open(FEEDBACK_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return {"status": "recorded", "message": "Thank you for helping improve Sathya Assist."}
