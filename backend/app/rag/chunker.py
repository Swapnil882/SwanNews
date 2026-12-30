"""Sentence-aware sliding window chunking for headlines, claims, and articles."""

from __future__ import annotations

import re

# Common abbreviations that should not trigger sentence splits.
_ABBREVIATIONS = {
    "mr", "mrs", "ms", "dr", "prof", "sr", "jr", "vs", "etc", "inc", "ltd",
    "co", "corp", "st", "ave", "blvd", "rd", "no", "fig", "jan", "feb", "mar",
    "apr", "jun", "jul", "aug", "sep", "sept", "oct", "nov", "dec", "sen",
    "rep", "gov", "pres", "gen", "col", "lt", "sgt", "dept", "univ", "est",
    "al", "e.g", "i.e", "u.s", "u.k", "u.n", "a.m", "p.m",
}

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")
_PARAGRAPH_SPLIT_RE = re.compile(r"\n{2,}")
_MULTISPACE_RE = re.compile(r"[ \t\r\f\v]+")
_MULTINEWLINE_RE = re.compile(r"\n{3,}")


def _normalize_text(text: str) -> str:
    """Collapse noisy horizontal whitespace while keeping paragraph breaks."""
    cleaned = text.replace("\r\n", "\n").replace("\r", "\n")
    cleaned = _MULTISPACE_RE.sub(" ", cleaned)
    lines = [line.strip() for line in cleaned.split("\n")]
    cleaned = "\n".join(lines)
    cleaned = _MULTINEWLINE_RE.sub("\n\n", cleaned)
    return cleaned.strip()


def split_sentences(text: str) -> list[str]:
    """Split text into sentences while respecting paragraphs and abbreviations."""
    if not text or not isinstance(text, str):
        return []

    normalized = _normalize_text(text)
    if not normalized:
        return []

    sentences: list[str] = []
    for paragraph in _PARAGRAPH_SPLIT_RE.split(normalized):
        # Single line breaks inside a paragraph usually represent wrapped lines.
        para = " ".join(part.strip() for part in paragraph.split("\n") if part.strip())
        if not para:
            continue

        parts = _SENTENCE_SPLIT_RE.split(para)
        buffer = ""
        for part in parts:
            part = part.strip()
            if not part:
                continue
            if not buffer:
                buffer = part
                continue

            prev_word = buffer.rstrip(".").split()[-1].lower().strip("\"'([{")
            if prev_word in _ABBREVIATIONS or (len(prev_word) == 1 and prev_word.isalpha()):
                buffer = f"{buffer} {part}"
            else:
                sentences.append(buffer)
                buffer = part

        if buffer:
            sentences.append(buffer)

    return sentences


def _split_long_segment(segment: str, max_chars: int, overlap: int) -> list[str]:
    """Split an oversized single sentence on word boundaries with character overlap."""
    words = segment.split()
    if not words:
        return []

    chunks: list[str] = []
    current_words: list[str] = []
    current_len = 0

    for word in words:
        # Handle a single unbroken token longer than max_chars.
        if len(word) > max_chars:
            if current_words:
                chunks.append(" ".join(current_words))
                current_words = []
                current_len = 0
            step = max(1, max_chars - overlap)
            for start in range(0, len(word), step):
                piece = word[start : start + max_chars].strip()
                if piece:
                    chunks.append(piece)
                if start + max_chars >= len(word):
                    break
            continue

        added_len = len(word) + (1 if current_words else 0)
        if current_len + added_len <= max_chars:
            current_words.append(word)
            current_len += added_len
        else:
            if current_words:
                chunks.append(" ".join(current_words))
            # Build overlap tail from previous words.
            tail_words: list[str] = []
            tail_len = 0
            if overlap > 0:
                for prev in reversed(current_words):
                    cand_len = len(prev) + (1 if tail_words else 0)
                    if tail_len + cand_len > overlap:
                        break
                    tail_words.append(prev)
                    tail_len += cand_len
                tail_words.reverse()
            current_words = tail_words + [word]
            current_len = len(" ".join(current_words))

            # Guarantee forward progress even if overlap + word slightly exceeds max_chars.
            if current_len > max_chars:
                current_words = [word]
                current_len = len(word)

    if current_words:
        chunks.append(" ".join(current_words))

    return chunks


def chunk_text(text: str, max_chars: int = 700, overlap: int = 120) -> list[str]:
    """Chunk text using a sentence-aware sliding window.

    Handles empty strings, headlines, short claims, and long multi-paragraph
    articles cleanly without breaking words or sentences unnecessarily.
    """
    if not text or not isinstance(text, str):
        return []

    max_chars = max(1, int(max_chars))
    overlap = max(0, min(int(overlap), max(0, max_chars - 1)))

    normalized = _normalize_text(text)
    if not normalized:
        return []

    # Fast path for headlines and short claims.
    flat = " ".join(part.strip() for part in normalized.split("\n") if part.strip())
    if len(flat) <= max_chars:
        return [flat]

    sentences = split_sentences(normalized)
    if not sentences:
        return _split_long_segment(flat, max_chars, overlap)

    # Expand any individual sentence longer than max_chars first.
    units: list[str] = []
    for sentence in sentences:
        if len(sentence) <= max_chars:
            units.append(sentence)
        else:
            units.extend(_split_long_segment(sentence, max_chars, overlap))

    chunks: list[str] = []
    current_units: list[str] = []
    current_len = 0

    for unit in units:
        added_len = len(unit) + (1 if current_units else 0)
        if current_len + added_len <= max_chars:
            current_units.append(unit)
            current_len += added_len
            continue

        if current_units:
            chunk = " ".join(current_units).strip()
            if chunk:
                chunks.append(chunk)

        # Retain trailing units within the overlap window.
        tail: list[str] = []
        tail_len = 0
        if overlap > 0:
            for prev in reversed(current_units):
                cand_len = len(prev) + (1 if tail else 0)
                if tail_len + cand_len > overlap:
                    break
                tail.append(prev)
                tail_len += cand_len
            tail.reverse()

            # If no whole sentence fit in the overlap budget, take trailing words
            # from the last sentence so context still bridges across chunks.
            if not tail and current_units:
                prev_words = current_units[-1].split()
                word_tail: list[str] = []
                word_len = 0
                for w in reversed(prev_words):
                    cand = len(w) + (1 if word_tail else 0)
                    if word_len + cand > overlap:
                        break
                    word_tail.append(w)
                    word_len += cand
                if word_tail:
                    word_tail.reverse()
                    tail = [" ".join(word_tail)]
                    tail_len = len(tail[0])

        candidate = tail + [unit]
        candidate_len = len(" ".join(candidate))
        if candidate_len <= max_chars:
            current_units = candidate
            current_len = candidate_len
        else:
            current_units = [unit]
            current_len = len(unit)

    if current_units:
        chunk = " ".join(current_units).strip()
        if chunk:
            chunks.append(chunk)

    return chunks
