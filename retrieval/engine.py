import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import chromadb
from chromadb.config import Settings as ChromaSettings
from rank_bm25 import BM25Okapi
from sentence_transformers import SentenceTransformer

# Silence ChromaDB 0.5.23 + posthog 8.x signature mismatch & enforce zero telemetry offline
try:
    import chromadb.telemetry.product.posthog as _chroma_posthog
    _chroma_posthog.Posthog.capture = lambda self, *args, **kwargs: None
except Exception:
    pass

from core.config import settings
from core.database import db
from core.resource_manager import apply_offline_environment
from document_processing.extractor import SUPPORTED_EXTENSIONS, extract_document
from knowledge.chunker import chunk_document


def _tokenize(text: str) -> List[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


class HybridRetrievalEngine:
    """Persistent local vector + BM25 hybrid retrieval engine."""

    COLLECTION_NAME = "vbi_business_knowledge"

    def __init__(self) -> None:
        apply_offline_environment()
        self._embedder: Optional[SentenceTransformer] = None
        self._reranker = None
        self._reranker_checked = False
        settings.CHROMA_DIR.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(
            path=str(settings.CHROMA_DIR),
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        self._collection = self._client.get_or_create_collection(
            name=self.COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )
        self._bm25: Optional[BM25Okapi] = None
        self._bm25_ids: List[str] = []
        self._bm25_docs: List[str] = []
        self._bm25_metas: List[Dict[str, Any]] = []
        self._rebuild_bm25_index()

    @property
    def embedder(self) -> SentenceTransformer:
        if self._embedder is None:
            local_path = settings.EMBEDDING_LOCAL_PATH
            if local_path.exists():
                self._embedder = SentenceTransformer(str(local_path), local_files_only=True)
            else:
                self._embedder = SentenceTransformer(settings.EMBEDDING_MODEL_NAME)
        return self._embedder

    def _rebuild_bm25_index(self) -> None:
        count = self._collection.count()
        if count == 0:
            self._bm25 = None
            self._bm25_ids = []
            self._bm25_docs = []
            self._bm25_metas = []
            return
        data = self._collection.get(include=["documents", "metadatas"])
        self._bm25_ids = data.get("ids", [])
        self._bm25_docs = data.get("documents", [])
        self._bm25_metas = data.get("metadatas", [])
        tokenized = [_tokenize(doc) for doc in self._bm25_docs]
        self._bm25 = BM25Okapi(tokenized) if tokenized else None

    def index_file(self, filepath: Path, category: str = "general", force: bool = False) -> Dict[str, Any]:
        if not filepath.exists():
            raise FileNotFoundError(f"File not found: {filepath}")
        if filepath.suffix.lower() not in SUPPORTED_EXTENSIONS:
            raise ValueError(f"Unsupported file type: {filepath.suffix}")

        extracted = extract_document(filepath)
        existing = db.get_document_by_hash(extracted.file_hash)
        if existing and not force:
            return {"status": "duplicate", "document": existing}

        doc_id = existing["id"] if existing else str(uuid.uuid4())
        if existing and force:
            self.delete_document(doc_id)

        chunks = chunk_document(extracted, doc_id=doc_id, category=category)
        if not chunks:
            return {"status": "empty", "filename": extracted.filename}

        texts = [c.text for c in chunks]
        embeddings = self.embedder.encode(texts, normalize_embeddings=True).tolist()
        ids = [c.chunk_id for c in chunks]
        metadatas = [
            {
                "doc_id": c.doc_id,
                "filename": c.filename,
                "category": c.category,
                "page_number": c.page_number,
                "chunk_index": c.chunk_index,
            }
            for c in chunks
        ]

        self._collection.upsert(ids=ids, documents=texts, embeddings=embeddings, metadatas=metadatas)

        doc_record = {
            "id": doc_id,
            "filename": extracted.filename,
            "filepath": extracted.filepath,
            "file_hash": extracted.file_hash,
            "file_type": extracted.file_type,
            "category": category,
            "page_count": len(extracted.pages),
            "chunk_count": len(chunks),
            "ocr_used": 1 if extracted.ocr_used else 0,
            "indexed_at": datetime.now(timezone.utc).isoformat(),
            "status": "indexed",
        }
        db.upsert_document(doc_record)
        self._rebuild_bm25_index()
        return {"status": "indexed", "document": doc_record}

    def index_directory(self, directory: Path, default_category: str = "knowledge_library") -> Dict[str, Any]:
        results = {"indexed": 0, "duplicates": 0, "errors": []}
        if not directory.exists():
            return results
        for path in sorted(directory.rglob("*")):
            if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS:
                category = path.parent.name if path.parent != directory else default_category
                try:
                    res = self.index_file(path, category=category)
                    if res["status"] == "indexed":
                        results["indexed"] += 1
                    elif res["status"] == "duplicate":
                        results["duplicates"] += 1
                except Exception as exc:
                    results["errors"].append({"file": str(path), "error": str(exc)})
        return results

    def delete_document(self, doc_id: str) -> None:
        self._collection.delete(where={"doc_id": doc_id})
        db.delete_document(doc_id)
        self._rebuild_bm25_index()

    def search(
        self,
        query: str,
        top_k: int = 6,
        category: Optional[str] = None,
        semantic_weight: float = 0.65,
    ) -> List[Dict[str, Any]]:
        total_chunks = self._collection.count()
        if total_chunks == 0 or not query.strip():
            return []

        n_candidates = min(max(top_k * 3, 12), total_chunks)
        query_emb = self.embedder.encode([query], normalize_embeddings=True).tolist()[0]
        where_filter = {"category": category} if category else None

        sem_res = self._collection.query(
            query_embeddings=[query_emb],
            n_results=n_candidates,
            where=where_filter,
            include=["documents", "metadatas", "distances"],
        )

        scores: Dict[str, Dict[str, Any]] = {}
        sem_ids = sem_res.get("ids", [[]])[0]
        sem_docs = sem_res.get("documents", [[]])[0]
        sem_metas = sem_res.get("metadatas", [[]])[0]
        sem_dists = sem_res.get("distances", [[]])[0]

        for cid, doc, meta, dist in zip(sem_ids, sem_docs, sem_metas, sem_dists):
            sim = max(0.0, 1.0 - float(dist))
            scores[cid] = {
                "chunk_id": cid,
                "text": doc,
                "metadata": meta,
                "semantic_score": sim,
                "keyword_score": 0.0,
            }

        # Keyword BM25 scoring
        if self._bm25 is not None:
            q_tokens = _tokenize(query)
            if q_tokens:
                bm25_raw = self._bm25.get_scores(q_tokens)
                max_bm25 = max(bm25_raw) if len(bm25_raw) > 0 else 0.0
                if max_bm25 > 0:
                    ranked_indices = sorted(range(len(bm25_raw)), key=lambda i: bm25_raw[i], reverse=True)[:n_candidates]
                    for idx in ranked_indices:
                        raw_val = float(bm25_raw[idx])
                        if raw_val <= 0:
                            continue
                        meta = self._bm25_metas[idx]
                        if category and meta.get("category") != category:
                            continue
                        cid = self._bm25_ids[idx]
                        norm_kw = raw_val / max_bm25
                        if cid not in scores:
                            scores[cid] = {
                                "chunk_id": cid,
                                "text": self._bm25_docs[idx],
                                "metadata": meta,
                                "semantic_score": 0.0,
                                "keyword_score": norm_kw,
                            }
                        else:
                            scores[cid]["keyword_score"] = norm_kw

        # Reciprocal Rank Fusion (RRF, k=60) + optional local CrossEncoder reranker
        rrf_k = 60.0
        sem_ranked = sorted(
            scores.values(), key=lambda x: (-x["semantic_score"], x["chunk_id"])
        )
        kw_ranked = sorted(
            [x for x in scores.values() if x["keyword_score"] > 0],
            key=lambda x: (-x["keyword_score"], x["chunk_id"]),
        )
        sem_pos = {x["chunk_id"]: idx + 1 for idx, x in enumerate(sem_ranked) if x["semantic_score"] > 0}
        kw_pos = {x["chunk_id"]: idx + 1 for idx, x in enumerate(kw_ranked)}

        ranked = []
        for item in scores.values():
            cid = item["chunk_id"]
            rrf_score = 0.0
            if cid in sem_pos:
                rrf_score += semantic_weight / (rrf_k + sem_pos[cid])
            if cid in kw_pos:
                rrf_score += (1.0 - semantic_weight) / (rrf_k + kw_pos[cid])
            ranked.append(
                {
                    "chunk_id": cid,
                    "text": item["text"],
                    "filename": item["metadata"].get("filename", "unknown"),
                    "page_number": item["metadata"].get("page_number", 1),
                    "category": item["metadata"].get("category", "general"),
                    "score": round(rrf_score * 100.0, 4),
                    "semantic_score": round(item["semantic_score"], 4),
                    "keyword_score": round(item["keyword_score"], 4),
                }
            )
        ranked.sort(key=lambda x: (-x["score"], x["chunk_id"]))

        # Optional local CrossEncoder reranking if cached locally
        reranker_dir = settings.EMBEDDINGS_DIR / "bge-reranker-base"
        if not self._reranker_checked:
            self._reranker_checked = True
            if reranker_dir.exists():
                try:
                    from sentence_transformers import CrossEncoder
                    self._reranker = CrossEncoder(str(reranker_dir), local_files_only=True)
                except Exception:
                    self._reranker = None
        if self._reranker is not None and ranked:
            candidates = ranked[: min(len(ranked), max(top_k * 2, 10))]
            pairs = [(query, c["text"]) for c in candidates]
            rerank_scores = self._reranker.predict(pairs, batch_size=8)
            for c, rs in zip(candidates, rerank_scores):
                c["score"] = round(float(rs), 4)
            candidates.sort(key=lambda x: (-x["score"], x["chunk_id"]))
            return candidates[:top_k]

        return ranked[:top_k]

    def stats(self) -> Dict[str, Any]:
        return {
            "total_documents": len(db.list_documents()),
            "total_chunks": self._collection.count(),
            "embedding_model": settings.EMBEDDING_MODEL_NAME,
            "local_embedding_ready": settings.EMBEDDING_LOCAL_PATH.exists(),
        }


retrieval_engine = HybridRetrievalEngine()
