"""High-level RAG retrieval, LIAR corpus indexing, and live-news ingestion."""

from __future__ import annotations

import csv
import hashlib
import logging
import re
import threading
from pathlib import Path
from typing import Any

from .chunker import chunk_text
from .store import HybridEvidenceStore, normalize_url_for_match

logger = logging.getLogger(__name__)

_singleton_lock = threading.Lock()
_default_store: HybridEvidenceStore | None = None


def get_evidence_store(index_dir: str | Path | None = None) -> HybridEvidenceStore:
    """Return the thread-safe singleton HybridEvidenceStore (or a scoped store if index_dir given)."""
    if index_dir is not None:
        return HybridEvidenceStore(index_dir=index_dir)

    global _default_store
    if _default_store is None:
        with _singleton_lock:
            if _default_store is None:
                _default_store = HybridEvidenceStore()
    return _default_store


_ACRONYMS = {
    "gop": "GOP",
    "dnc": "DNC",
    "rnc": "RNC",
    "nra": "NRA",
    "cdc": "CDC",
    "fda": "FDA",
    "epa": "EPA",
    "irs": "IRS",
    "fbi": "FBI",
    "cia": "CIA",
    "usa": "USA",
    "us": "US",
    "uk": "UK",
    "un": "UN",
    "eu": "EU",
    "gdp": "GDP",
    "pac": "PAC",
    "aclu": "ACLU",
    "aarp": "AARP",
}

_LIAR_LABEL_DISPLAY = {
    "true": "True",
    "mostly-true": "Mostly True",
    "half-true": "Half True",
    "barely-true": "Barely True",
    "false": "False",
    "pants-fire": "Pants on Fire",
}

_LIAR_LEGACY_TITLE_RE = re.compile(r"^Fact-Check Statement by\s+(.+)$")
_LIAR_PARTY_RE = re.compile(r"^([^(]+?)(?:\s*\(([^)]+)\))?$")


def _humanize_slug(value: str) -> str:
    """Convert kebab/snake-case LIAR metadata slugs into readable display text."""
    raw = (value or "").strip()
    if not raw:
        return ""
    if raw.lower() in _LIAR_LABEL_DISPLAY:
        return _LIAR_LABEL_DISPLAY[raw.lower()]
    spaced = re.sub(r"[-_]+", " ", raw)
    spaced = re.sub(r"\s{2,}", " ", spaced).strip()
    words: list[str] = []
    for token in spaced.split(" "):
        low = token.lower()
        if low in _ACRONYMS:
            words.append(_ACRONYMS[low])
        elif token.islower() or token.isupper() and len(token) > 3:
            words.append(token.capitalize())
        else:
            words.append(token)
    return " ".join(words)


def _format_liar_title(speaker: str) -> str:
    clean = _humanize_slug(speaker)
    return f"Fact-Check Statement by {clean}" if clean else "LIAR Fact-Check Statement"


def _format_liar_snippet(
    statement: str,
    speaker: str = "",
    party: str = "",
    subject: str = "",
    context: str = "",
) -> str:
    """Format a LIAR statement + metadata with clean em-dash and dot separators."""
    meta_parts: list[str] = []
    clean_speaker = _humanize_slug(speaker)
    clean_party = _humanize_slug(party) if party and party.strip().lower() not in ("none", "n/a") else ""
    if clean_speaker:
        meta_parts.append(f"{clean_speaker} ({clean_party})" if clean_party else clean_speaker)
    elif clean_party:
        meta_parts.append(clean_party)

    if subject:
        subjects = [_humanize_slug(item) for item in subject.split(",") if item.strip()]
        if subjects:
            meta_parts.append(", ".join(subjects))

    if context:
        meta_parts.append(context.strip())

    if not meta_parts:
        return statement.strip()
    return f"{statement.strip()} — {' · '.join(meta_parts)}"


def _humanize_liar_hit(source_title: str, snippet: str) -> tuple[str, str]:
    """Humanize legacy pipe-delimited LIAR title/snippet at retrieval time."""
    title = source_title
    m_title = _LIAR_LEGACY_TITLE_RE.match(source_title.strip())
    if m_title:
        title = _format_liar_title(m_title.group(1))

    if " | Speaker:" not in snippet and " | Subject:" not in snippet and " | Context:" not in snippet:
        return title, snippet

    segments = [seg.strip() for seg in snippet.split(" | ") if seg.strip()]
    statement = segments[0]
    speaker = party = subject = context = ""
    for seg in segments[1:]:
        if seg.startswith("Speaker:"):
            val = seg[len("Speaker:") :].strip()
            m_party = _LIAR_PARTY_RE.match(val)
            if m_party:
                speaker = m_party.group(1).strip()
                party = (m_party.group(2) or "").strip()
            else:
                speaker = val
        elif seg.startswith("Subject:"):
            subject = seg[len("Subject:") :].strip()
        elif seg.startswith("Context:"):
            context = seg[len("Context:") :].strip()
    return title, _format_liar_snippet(statement, speaker, party, subject, context)


def _pick(row: dict[str, Any], *keys: str) -> str:
    for key in keys:
        val = row.get(key)
        if val is not None:
            s = str(val).strip()
            if s and s.lower() not in ("nan", "none"):
                return s
    return ""


def index_liar_corpus(
    csv_path: str | Path,
    max_rows: int = 10500,
    store: HybridEvidenceStore | None = None,
    force: bool = False,
) -> int:
    """Idempotently index the cleaned LIAR CSV corpus into the evidence store.

    Indexes the statement, speaker, subject, and context (while storing the
    original 6-class label in `known_label`). Returns the number of newly
    indexed or updated documents.
    """
    path = Path(csv_path)
    if not path.exists():
        logger.warning("LIAR CSV not found at %s; skipping indexing.", path)
        return 0

    target_store = store or get_evidence_store()
    existing_ids = set() if force else target_store.existing_doc_ids()

    docs: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8", errors="replace", newline="") as fh:
        reader = csv.DictReader(fh)
        for row_idx, row in enumerate(reader):
            if max_rows > 0 and row_idx >= max_rows:
                break

            statement = _pick(row, "statement", "Statement", "text")
            if not statement:
                continue

            original_label = _pick(row, "original_label", "label_6", "label", "Label")
            speaker = _pick(row, "speaker", "Speaker")
            subject = _pick(row, "subject", "Subject")
            context = _pick(row, "context", "Context")
            party = _pick(row, "party", "party_affiliation")
            row_id = _pick(row, "id", "ID")

            digest = hashlib.sha1(f"{row_id}|{statement}".encode("utf-8")).hexdigest()[:12]
            doc_id = f"liar:{digest}"
            if doc_id in existing_ids:
                continue

            doc_text = _format_liar_snippet(
                statement=statement,
                speaker=speaker,
                party=party,
                subject=subject,
                context=context,
            )
            title = _format_liar_title(speaker)
            docs.append(
                {
                    "doc_id": doc_id,
                    "text": doc_text,
                    "corpus_type": "liar_factcheck",
                    "source_title": title,
                    "source_name": "PolitiFact / LIAR Corpus",
                    "url": None,
                    "published_at": None,
                    "known_label": original_label or None,
                }
            )

    if not docs:
        return 0

    upserted = target_store.upsert_documents(docs)
    logger.info("Indexed %d LIAR fact-check documents from %s", upserted, path)
    return upserted


def _get_field(article: Any, *names: str, default: Any = None) -> Any:
    for name in names:
        if isinstance(article, dict):
            val = article.get(name)
        else:
            val = getattr(article, name, None)
        if val is not None and val != "":
            return val
    return default


def index_articles(
    articles: list[Any],
    store: HybridEvidenceStore | None = None,
    max_chars: int = 700,
    overlap: int = 120,
) -> int:
    """Chunk news articles (title + summary/full_text) and upsert as `live_news`.

    Accepts either dicts or ORM Article objects. Returns the number of newly
    indexed or updated chunks.
    """
    if not articles:
        return 0

    target_store = store or get_evidence_store()
    docs: list[dict[str, Any]] = []

    for article in articles:
        title = str(_get_field(article, "title", default="")).strip()
        summary = str(_get_field(article, "summary", default="")).strip()
        full_text = str(_get_field(article, "full_text", "text", default="")).strip()
        url = _get_field(article, "url", default=None)
        published_at = _get_field(article, "published_at", default=None)
        if published_at is not None and not isinstance(published_at, str):
            try:
                published_at = published_at.isoformat()
            except Exception:
                published_at = str(published_at)

        source_name = _get_field(article, "source_name", "channel_name", default=None)
        if not source_name:
            channel_obj = _get_field(article, "channel", default=None)
            if channel_obj is not None:
                source_name = _get_field(channel_obj, "name", default=None)
        source_name = str(source_name or "Live News Source").strip()

        body = full_text if len(full_text) >= len(summary) and full_text else summary
        combined = f"{title}. {body}".strip(". ").strip() if title and body else (title or body)
        if not combined:
            continue

        chunks = chunk_text(combined, max_chars=max_chars, overlap=overlap)
        url_seed = str(url or title or combined[:120])
        article_hash = hashlib.sha1(url_seed.encode("utf-8")).hexdigest()[:16]

        for chunk_idx, chunk in enumerate(chunks):
            docs.append(
                {
                    "doc_id": f"news:{article_hash}:{chunk_idx}",
                    "text": chunk,
                    "corpus_type": "live_news",
                    "source_title": title or source_name,
                    "source_name": source_name,
                    "url": str(url).strip() if url else None,
                    "published_at": published_at,
                    "known_label": None,
                }
            )

    if not docs:
        return 0

    upserted = target_store.upsert_documents(docs)
    logger.info("Indexed %d live_news chunks from %d articles", upserted, len(articles))
    return upserted


def retrieve(
    query: str,
    top_k: int = 6,
    exclude_url: str | None = None,
    corpus_filter: str | None = None,
    store: HybridEvidenceStore | None = None,
    max_per_source: int = 2,
) -> list[dict[str, Any]]:
    """Retrieve diverse, ranked evidence chunks matching `query`.

    Applies a source diversity cap (default max 2 chunks per URL/source) so
    no single article or outlet dominates the evidence list.
    """
    if not query or not query.strip() or top_k <= 0:
        return []

    target_store = store or get_evidence_store()
    candidate_k = max(top_k * 5, 30)
    raw_hits = target_store.search(
        query=query,
        top_k=candidate_k,
        exclude_url=exclude_url,
        corpus_filter=corpus_filter,
    )

    url_counts: dict[str, int] = {}
    source_counts: dict[str, int] = {}
    selected: list[dict[str, Any]] = []

    for hit in raw_hits:
        corpus_type = hit.get("corpus_type", "live_news")
        norm_url = normalize_url_for_match(hit.get("url"))

        if norm_url:
            if url_counts.get(norm_url, 0) >= max_per_source:
                continue

        if corpus_type == "live_news":
            source_key = f"news:{hit.get('source_name', '').strip().lower()}"
            if source_key != "news:" and source_counts.get(source_key, 0) >= max_per_source:
                continue
        else:
            # For LIAR fact-checks all rows share one corpus source_name, so
            # diversify by speaker/title rather than blocking >2 fact-checks.
            source_key = f"liar:{hit.get('source_title', '').strip().lower()}"
            if source_key != "liar:" and source_counts.get(source_key, 0) >= max_per_source:
                continue

        if norm_url:
            url_counts[norm_url] = url_counts.get(norm_url, 0) + 1
        source_counts[source_key] = source_counts.get(source_key, 0) + 1

        out_title = hit.get("source_title", "Untitled")
        out_snippet = hit.get("snippet", "")
        if corpus_type == "liar_factcheck":
            out_title, out_snippet = _humanize_liar_hit(out_title, out_snippet)

        selected.append(
            {
                "source_title": out_title,
                "source_name": hit.get("source_name", "Unknown Source"),
                "url": hit.get("url"),
                "corpus_type": corpus_type,
                "published_at": hit.get("published_at"),
                "snippet": out_snippet,
                "similarity_score": float(hit.get("similarity_score", 0.0)),
                "known_label": hit.get("known_label"),
            }
        )
        if len(selected) >= top_k:
            break

    return selected
