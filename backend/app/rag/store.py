"""Persistent thread-safe hybrid evidence store for RAG retrieval.

Stores document metadata as JSON, sparse TF-IDF matrices via scipy.sparse,
the fitted vectorizer via joblib, BM25 inverted index stats via JSON, and
optional L2-normalized dense embeddings via numpy.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import joblib
import numpy as np
from scipy import sparse

from .embeddings import BaseDenseEmbedder, TfidfBM25Embedder, get_embedding_provider

logger = logging.getLogger(__name__)

VALID_CORPORA = frozenset({"liar_factcheck", "live_news"})
STORE_VERSION = 1


def _default_index_dir() -> Path:
    try:
        from app.core.config import settings  # type: ignore

        artifacts_dir = getattr(settings, "ARTIFACTS_DIR", None)
        if artifacts_dir:
            return Path(artifacts_dir) / "rag_index"
    except Exception:
        pass
    # backend/app/rag/store.py -> backend/artifacts/rag_index
    return Path(__file__).resolve().parents[2] / "artifacts" / "rag_index"


def normalize_url_for_match(url: str | None) -> str | None:
    """Normalize URL for deduplication and exclude_url filtering."""
    if not url or not isinstance(url, str):
        return None
    raw = url.strip()
    if not raw:
        return None
    try:
        parts = urlsplit(raw)
        host = parts.netloc.lower()
        if host.startswith("www."):
            host = host[4:]
        path = parts.path.rstrip("/")
        return urlunsplit(("", host, path, parts.query, "")).lstrip("/")
    except Exception:
        return raw.lower().rstrip("/")


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_bytes(data)
    os.replace(tmp_path, path)


def _atomic_write_json(path: Path, payload: Any) -> None:
    text = json.dumps(payload, ensure_ascii=False)
    _atomic_write_bytes(path, text.encode("utf-8"))


class HybridEvidenceStore:
    """Thread-safe persistent hybrid lexical + optional dense evidence store."""

    def __init__(
        self,
        index_dir: str | Path | None = None,
        dense_embedder: BaseDenseEmbedder | None = None,
        auto_configure_dense: bool = True,
    ) -> None:
        self.index_dir = Path(index_dir) if index_dir is not None else _default_index_dir()
        self._lock = threading.RLock()

        if dense_embedder is not None:
            self._dense_embedder: BaseDenseEmbedder | None = dense_embedder
        elif auto_configure_dense:
            self._dense_embedder = get_embedding_provider()
        else:
            self._dense_embedder = None

        self._documents: list[dict[str, Any]] = []
        self._doc_index_by_id: dict[str, int] = {}
        self._lexical = TfidfBM25Embedder()
        self._dense_matrix: np.ndarray | None = None
        self._dense_mode: str | None = None
        self._last_updated_at: str | None = None
        self._embedding_mode: str = "tfidf_bm25"

        self._load_from_disk()

    @property
    def _meta_path(self) -> Path:
        return self.index_dir / "metadata.json"

    @property
    def _docs_path(self) -> Path:
        return self.index_dir / "documents.json"

    @property
    def _bm25_path(self) -> Path:
        return self.index_dir / "bm25_state.json"

    @property
    def _tfidf_matrix_path(self) -> Path:
        return self.index_dir / "tfidf_matrix.npz"

    @property
    def _tfidf_vectorizer_path(self) -> Path:
        return self.index_dir / "tfidf_vectorizer.joblib"

    @property
    def _dense_matrix_path(self) -> Path:
        return self.index_dir / "dense_embeddings.npy"

    def _load_from_disk(self) -> None:
        with self._lock:
            if not self._meta_path.exists() or not self._docs_path.exists():
                return
            try:
                meta = json.loads(self._meta_path.read_text(encoding="utf-8"))
                docs = json.loads(self._docs_path.read_text(encoding="utf-8"))
                if not isinstance(docs, list):
                    raise ValueError("documents.json is not a list")

                self._documents = docs
                self._doc_index_by_id = {
                    doc["doc_id"]: idx for idx, doc in enumerate(self._documents) if "doc_id" in doc
                }
                self._last_updated_at = meta.get("last_updated_at")
                self._embedding_mode = meta.get("embedding_mode", "tfidf_bm25")
                self._dense_mode = meta.get("dense_mode")

                # Load lexical TF-IDF + BM25 state.
                if (
                    self._tfidf_matrix_path.exists()
                    and self._tfidf_vectorizer_path.exists()
                    and self._bm25_path.exists()
                ):
                    self._lexical.matrix = sparse.load_npz(str(self._tfidf_matrix_path)).tocsr()
                    self._lexical.vectorizer = joblib.load(str(self._tfidf_vectorizer_path))
                    bm25_state = json.loads(self._bm25_path.read_text(encoding="utf-8"))
                    self._lexical.load_bm25_state(bm25_state)
                elif self._documents:
                    self._lexical.fit([d.get("text", "") for d in self._documents])

                # Load optional dense matrix if dimensions match documents.
                if self._dense_matrix_path.exists():
                    dense = np.load(str(self._dense_matrix_path))
                    if dense.ndim == 2 and dense.shape[0] == len(self._documents):
                        self._dense_matrix = dense.astype(np.float32)
                    else:
                        self._dense_matrix = None
                        self._dense_mode = None
                        self._embedding_mode = "tfidf_bm25"

                logger.info(
                    "Loaded RAG index from %s (%d chunks, mode=%s)",
                    self.index_dir,
                    len(self._documents),
                    self._embedding_mode,
                )
            except Exception as exc:
                logger.warning("Failed to load RAG index from %s (%s); starting fresh.", self.index_dir, exc)
                self._documents = []
                self._doc_index_by_id = {}
                self._lexical = TfidfBM25Embedder()
                self._dense_matrix = None
                self._dense_mode = None
                self._last_updated_at = None
                self._embedding_mode = "tfidf_bm25"

    def _persist_to_disk(self) -> None:
        self.index_dir.mkdir(parents=True, exist_ok=True)
        _atomic_write_json(self._docs_path, self._documents)

        if self._lexical.matrix is not None and self._lexical.vectorizer is not None:
            tmp_npz = self.index_dir / "tfidf_matrix_tmp.npz"
            sparse.save_npz(str(tmp_npz), self._lexical.matrix)
            os.replace(tmp_npz, self._tfidf_matrix_path)

            tmp_vec = self._tfidf_vectorizer_path.with_suffix(".joblib.tmp")
            joblib.dump(self._lexical.vectorizer, str(tmp_vec))
            os.replace(tmp_vec, self._tfidf_vectorizer_path)

            _atomic_write_json(self._bm25_path, self._lexical.export_bm25_state())
        else:
            for p in (self._tfidf_matrix_path, self._tfidf_vectorizer_path, self._bm25_path):
                if p.exists():
                    p.unlink(missing_ok=True)

        if self._dense_matrix is not None and len(self._documents) > 0:
            tmp_npy = self.index_dir / "dense_embeddings_tmp.npy"
            np.save(str(tmp_npy), self._dense_matrix.astype(np.float32))
            os.replace(tmp_npy, self._dense_matrix_path)
        elif self._dense_matrix_path.exists():
            self._dense_matrix_path.unlink(missing_ok=True)

        liar_count = sum(1 for d in self._documents if d.get("corpus_type") == "liar_factcheck")
        news_count = sum(1 for d in self._documents if d.get("corpus_type") == "live_news")
        meta = {
            "version": STORE_VERSION,
            "total_chunks": len(self._documents),
            "liar_chunks": liar_count,
            "live_news_chunks": news_count,
            "last_updated_at": self._last_updated_at,
            "embedding_mode": self._embedding_mode,
            "dense_mode": self._dense_mode,
        }
        _atomic_write_json(self._meta_path, meta)

    @staticmethod
    def _sanitize_doc(doc: dict[str, Any]) -> dict[str, Any] | None:
        text = str(doc.get("text") or "").strip()
        if not text:
            return None

        corpus_type = str(doc.get("corpus_type") or "live_news").strip().lower()
        if corpus_type not in VALID_CORPORA:
            corpus_type = "live_news"

        doc_id = str(doc.get("doc_id") or "").strip()
        if not doc_id:
            seed = f"{corpus_type}|{doc.get('url') or ''}|{text[:200]}"
            doc_id = hashlib.sha1(seed.encode("utf-8")).hexdigest()[:20]

        url_val = doc.get("url")
        url_str = str(url_val).strip() if url_val else None

        published_val = doc.get("published_at")
        published_str = str(published_val).strip() if published_val else None

        label_val = doc.get("known_label")
        label_str = str(label_val).strip() if label_val else None

        return {
            "doc_id": doc_id,
            "text": text,
            "corpus_type": corpus_type,
            "source_title": str(doc.get("source_title") or "Untitled").strip(),
            "source_name": str(doc.get("source_name") or "Unknown Source").strip(),
            "url": url_str,
            "published_at": published_str,
            "known_label": label_str,
        }

    def has_doc_id(self, doc_id: str) -> bool:
        with self._lock:
            return doc_id in self._doc_index_by_id

    def existing_doc_ids(self) -> set[str]:
        with self._lock:
            return set(self._doc_index_by_id.keys())

    def _rebuild_dense_embeddings(
        self,
        old_vectors_by_id: dict[str, np.ndarray],
        old_texts_by_id: dict[str, str],
    ) -> None:
        if self._dense_embedder is None or not self._documents:
            if self._dense_embedder is None:
                self._dense_matrix = None
                self._dense_mode = None
                self._embedding_mode = "tfidf_bm25"
            return

        can_reuse = self._dense_mode == self._dense_embedder.mode
        texts_to_embed: list[str] = []
        indices_to_embed: list[int] = []
        reused_map: dict[int, np.ndarray] = {}

        for idx, doc in enumerate(self._documents):
            did = doc["doc_id"]
            if (
                can_reuse
                and did in old_vectors_by_id
                and old_texts_by_id.get(did) == doc["text"]
            ):
                reused_map[idx] = old_vectors_by_id[did]
            else:
                indices_to_embed.append(idx)
                texts_to_embed.append(doc["text"])

        try:
            new_vecs: np.ndarray | None = None
            if texts_to_embed:
                new_vecs = self._dense_embedder.embed_texts(texts_to_embed)

            if new_vecs is not None and new_vecs.size > 0:
                dim = new_vecs.shape[1]
            elif reused_map:
                dim = next(iter(reused_map.values())).shape[0]
            else:
                return

            matrix = np.zeros((len(self._documents), dim), dtype=np.float32)
            for idx, vec in reused_map.items():
                if vec.shape[0] == dim:
                    matrix[idx] = vec
            if new_vecs is not None:
                for offset, idx in enumerate(indices_to_embed):
                    matrix[idx] = new_vecs[offset]

            self._dense_matrix = matrix
            self._dense_mode = self._dense_embedder.mode
            self._embedding_mode = f"hybrid:{self._dense_embedder.mode}+tfidf_bm25"
        except Exception as exc:
            logger.warning(
                "Dense embedding (%s) failed (%s); falling back to TF-IDF+BM25.",
                self._dense_embedder.mode,
                exc,
            )
            self._dense_matrix = None
            self._dense_mode = None
            self._embedding_mode = "tfidf_bm25"

    def upsert_documents(self, docs: list[dict[str, Any]]) -> int:
        """Upsert documents deduplicated by doc_id, rebuild index, and persist.

        Returns the number of unique valid documents inserted or updated.
        """
        if not docs:
            return 0

        with self._lock:
            # Snapshot old vectors/texts so unchanged dense vectors can be reused.
            old_vectors_by_id: dict[str, np.ndarray] = {}
            old_texts_by_id: dict[str, str] = {}
            if self._dense_matrix is not None and len(self._dense_matrix) == len(self._documents):
                for idx, d in enumerate(self._documents):
                    did = d["doc_id"]
                    old_vectors_by_id[did] = self._dense_matrix[idx]
                    old_texts_by_id[did] = d["text"]

            dedup_batch: dict[str, dict[str, Any]] = {}
            for raw in docs:
                if not isinstance(raw, dict):
                    continue
                sanitized = self._sanitize_doc(raw)
                if sanitized is not None:
                    dedup_batch[sanitized["doc_id"]] = sanitized

            if not dedup_batch:
                return 0

            changed = 0
            for doc_id, sanitized in dedup_batch.items():
                existing_idx = self._doc_index_by_id.get(doc_id)
                if existing_idx is None:
                    self._doc_index_by_id[doc_id] = len(self._documents)
                    self._documents.append(sanitized)
                    changed += 1
                else:
                    if self._documents[existing_idx] != sanitized:
                        self._documents[existing_idx] = sanitized
                        changed += 1

            if changed == 0:
                return 0

            texts = [d["text"] for d in self._documents]
            self._lexical.fit(texts)
            self._rebuild_dense_embeddings(old_vectors_by_id, old_texts_by_id)
            self._last_updated_at = datetime.now(timezone.utc).isoformat()
            self._persist_to_disk()
            return changed

    def search(
        self,
        query: str,
        top_k: int = 6,
        exclude_url: str | None = None,
        corpus_filter: str | None = None,
        min_score: float = 0.04,
    ) -> list[dict[str, Any]]:
        """Search the index and return ranked evidence dicts."""
        if not query or not query.strip() or top_k <= 0:
            return []

        norm_exclude = normalize_url_for_match(exclude_url)
        norm_corpus = corpus_filter.strip().lower() if corpus_filter else None

        with self._lock:
            if not self._documents:
                return []

            scores = self._lexical.score(query)

            # Blend dense cosine similarity if available and query embedding succeeds.
            if (
                self._dense_embedder is not None
                and self._dense_matrix is not None
                and self._dense_matrix.shape[0] == len(self._documents)
                and self._dense_mode == self._dense_embedder.mode
            ):
                try:
                    q_vec = self._dense_embedder.embed_query(query)
                    if q_vec.shape[0] == self._dense_matrix.shape[1]:
                        dense_scores = np.clip(self._dense_matrix @ q_vec, 0.0, 1.0)
                        scores = np.clip(0.55 * dense_scores + 0.45 * scores, 0.0, 1.0)
                except Exception as exc:
                    logger.warning(
                        "Dense query embedding failed (%s); using TF-IDF+BM25 scores.",
                        exc,
                    )

            order = np.argsort(scores)[::-1]
            results: list[dict[str, Any]] = []

            for idx in order:
                score = float(scores[idx])
                if score < min_score:
                    break

                doc = self._documents[int(idx)]
                if norm_corpus and doc.get("corpus_type") != norm_corpus:
                    continue
                if norm_exclude:
                    doc_url_norm = normalize_url_for_match(doc.get("url"))
                    if doc_url_norm and doc_url_norm == norm_exclude:
                        continue

                results.append(
                    {
                        "doc_id": doc["doc_id"],
                        "source_title": doc.get("source_title", "Untitled"),
                        "source_name": doc.get("source_name", "Unknown Source"),
                        "url": doc.get("url"),
                        "corpus_type": doc.get("corpus_type", "live_news"),
                        "published_at": doc.get("published_at"),
                        "snippet": doc.get("text", ""),
                        "similarity_score": round(max(0.0, min(1.0, score)), 4),
                        "known_label": doc.get("known_label"),
                    }
                )
                if len(results) >= top_k:
                    break

            return results

    def stats(self) -> dict[str, Any]:
        """Return summary statistics for the persisted evidence index."""
        with self._lock:
            liar_count = sum(1 for d in self._documents if d.get("corpus_type") == "liar_factcheck")
            news_count = sum(1 for d in self._documents if d.get("corpus_type") == "live_news")
            return {
                "total_chunks": len(self._documents),
                "liar_chunks": liar_count,
                "live_news_chunks": news_count,
                "last_updated_at": self._last_updated_at,
                "embedding_mode": self._embedding_mode,
            }

    def clear(self) -> None:
        """Clear all indexed documents from memory and disk."""
        with self._lock:
            self._documents = []
            self._doc_index_by_id = {}
            self._lexical = TfidfBM25Embedder()
            self._dense_matrix = None
            self._dense_mode = None
            self._last_updated_at = None
            self._embedding_mode = "tfidf_bm25"
            for p in (
                self._meta_path,
                self._docs_path,
                self._bm25_path,
                self._tfidf_matrix_path,
                self._tfidf_vectorizer_path,
                self._dense_matrix_path,
            ):
                if p.exists():
                    p.unlink(missing_ok=True)
