"""
Sathya Assist - Vector Store Backend Adapter
Owner: Arjun (Retrieval & Vector Store Architect)

Provides a unified vector store interface supporting:
1. Local ChromaDB (default when Azure AI Search env vars are unset)
2. Azure AI Search (+ optional Azure OpenAI embeddings) when configured via environment variables
"""

import json
import logging
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Protocol

import chromadb

from src.sathya_assist.config import DATA_DIR

logger = logging.getLogger(__name__)

DEFAULT_CHROMA_DIR = DATA_DIR / "chroma_db"
DEFAULT_COLLECTION_NAME = "sathya_assist_kb"


class VectorStoreBackend(Protocol):
    """Minimal collection-compatible interface consumed by SathyaRetriever."""

    def count(self) -> int: ...

    def query(
        self,
        query_texts: List[str],
        n_results: int = 5,
        where: Optional[Dict[str, Any]] = None,
        include: Optional[List[str]] = None,
    ) -> Dict[str, Any]: ...


class ChromaVectorStore:
    """Local persistent ChromaDB adapter (default offline/local backend)."""

    backend_name = "chromadb"

    def __init__(
        self,
        chroma_dir: Path = DEFAULT_CHROMA_DIR,
        collection_name: str = DEFAULT_COLLECTION_NAME,
    ):
        self.chroma_dir = Path(chroma_dir)
        self.collection_name = collection_name
        self._client = chromadb.PersistentClient(path=str(self.chroma_dir))
        self._collection = self._client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"},
        )

    def count(self) -> int:
        return self._collection.count()

    def query(
        self,
        query_texts: List[str],
        n_results: int = 5,
        where: Optional[Dict[str, Any]] = None,
        include: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        return self._collection.query(
            query_texts=query_texts,
            n_results=n_results,
            where=where,
            include=include or ["documents", "metadatas", "distances"],
        )


class AzureAISearchVectorStore:
    """
    Azure AI Search REST adapter (with optional Azure OpenAI query embeddings).
    Activated when AZURE_SEARCH_ENDPOINT and AZURE_SEARCH_API_KEY are set
    (or VECTOR_STORE_BACKEND=azure_search).
    """

    backend_name = "azure_ai_search"

    def __init__(
        self,
        endpoint: Optional[str] = None,
        api_key: Optional[str] = None,
        index_name: Optional[str] = None,
        api_version: Optional[str] = None,
        timeout: float = 10.0,
    ):
        self.endpoint = (endpoint or os.getenv("AZURE_SEARCH_ENDPOINT", "")).rstrip("/")
        self.api_key = api_key or os.getenv("AZURE_SEARCH_API_KEY", "")
        self.index_name = index_name or os.getenv("AZURE_SEARCH_INDEX_NAME", "sathya-assist-kb")
        self.api_version = api_version or os.getenv("AZURE_SEARCH_API_VERSION", "2024-07-01")
        self.timeout = timeout
        if not self.endpoint or not self.api_key:
            raise ValueError("AZURE_SEARCH_ENDPOINT and AZURE_SEARCH_API_KEY must be set for AzureAISearchVectorStore.")

    def _request(self, method: str, path: str, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        url = f"{self.endpoint}{path}"
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        req = urllib.request.Request(
            url,
            data=data,
            method=method,
            headers={
                "Content-Type": "application/json",
                "api-key": self.api_key,
            },
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _embed_query_if_configured(self, text: str) -> Optional[List[float]]:
        azure_key = os.getenv("AZURE_OPENAI_API_KEY")
        azure_endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")
        embed_deployment = os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT")
        if not (azure_key and azure_endpoint and embed_deployment):
            return None
        try:
            from openai import AzureOpenAI

            client = AzureOpenAI(
                api_key=azure_key,
                azure_endpoint=azure_endpoint,
                api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-06-01"),
                timeout=self.timeout,
            )
            res = client.embeddings.create(model=embed_deployment, input=text)
            return list(res.data[0].embedding)
        except Exception:
            logger.exception("Azure OpenAI embedding call failed; falling back to keyword search.")
            return None

    def count(self) -> int:
        try:
            res = self._request(
                "GET",
                f"/indexes/{self.index_name}/docs/$count?api-version={self.api_version}",
            )
            return int(res) if isinstance(res, int) else 0
        except Exception:
            logger.exception("Failed to fetch Azure AI Search document count.")
            return 0

    @staticmethod
    def _build_odata_filter(where: Optional[Dict[str, Any]]) -> Optional[str]:
        if not where:
            return None
        clauses: List[str] = []
        for field, cond in where.items():
            if isinstance(cond, dict) and "$in" in cond:
                vals = [str(v).replace("'", "''") for v in cond["$in"]]
                joined = ",".join(vals)
                clauses.append(f"search.in({field}, '{joined}', ',')")
            elif isinstance(cond, str):
                safe = cond.replace("'", "''")
                clauses.append(f"{field} eq '{safe}'")
        return " and ".join(clauses) if clauses else None

    def query(
        self,
        query_texts: List[str],
        n_results: int = 5,
        where: Optional[Dict[str, Any]] = None,
        include: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        q_text = query_texts[0] if query_texts else ""
        payload: Dict[str, Any] = {
            "search": q_text,
            "top": n_results,
            "select": "chunk_id,content,document_id,source_filename,source_url,category,section_heading,record_type,page_start,page_end",
        }
        odata_filter = self._build_odata_filter(where)
        if odata_filter:
            payload["filter"] = odata_filter

        vector = self._embed_query_if_configured(q_text)
        if vector is not None:
            payload["vectorQueries"] = [
                {
                    "kind": "vector",
                    "vector": vector,
                    "fields": "content_vector",
                    "k": n_results,
                }
            ]

        res = self._request(
            "POST",
            f"/indexes/{self.index_name}/docs/search?api-version={self.api_version}",
            payload=payload,
        )
        hits = res.get("value", [])
        ids: List[str] = []
        docs: List[str] = []
        metas: List[Dict[str, Any]] = []
        dists: List[float] = []
        for hit in hits:
            cid = str(hit.get("chunk_id") or hit.get("id") or "")
            ids.append(cid)
            docs.append(str(hit.get("content", "")))
            meta = {
                k: hit[k]
                for k in (
                    "document_id",
                    "source_filename",
                    "source_url",
                    "category",
                    "section_heading",
                    "record_type",
                    "page_start",
                    "page_end",
                )
                if hit.get(k) is not None
            }
            metas.append(meta)
            # Normalize Azure Search score (0..1+) into cosine-style distance (1 - score)
            raw_score = float(hit.get("@search.rerankerScore") or hit.get("@search.score") or 0.0)
            norm_sim = min(1.0, max(0.0, raw_score / 4.0 if raw_score > 1.0 else raw_score))
            dists.append(round(1.0 - norm_sim, 4))

        return {"ids": [ids], "documents": [docs], "metadatas": [metas], "distances": [dists]}


def get_vector_store(
    chroma_dir: Path = DEFAULT_CHROMA_DIR,
    collection_name: str = DEFAULT_COLLECTION_NAME,
) -> VectorStoreBackend:
    """
    Returns AzureAISearchVectorStore when Azure Search env vars are configured
    (or VECTOR_STORE_BACKEND=azure_search), otherwise defaults to local ChromaDB.
    """
    backend = os.getenv("VECTOR_STORE_BACKEND", "auto").strip().lower()
    azure_endpoint = os.getenv("AZURE_SEARCH_ENDPOINT", "").strip()
    azure_key = os.getenv("AZURE_SEARCH_API_KEY", "").strip()

    if backend == "azure_search" or (backend == "auto" and azure_endpoint and azure_key):
        logger.info("Using AzureAISearchVectorStore backend.")
        return AzureAISearchVectorStore(endpoint=azure_endpoint, api_key=azure_key)

    return ChromaVectorStore(chroma_dir=chroma_dir, collection_name=collection_name)
