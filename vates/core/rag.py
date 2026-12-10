"""100% local document parsing, embedding, and vector retrieval for RAG."""

from __future__ import annotations

import hashlib
import io
import math
import re
from pathlib import Path

from docx import Document as DocxDocument
from pypdf import PdfReader

from vates.core.storage import StorageManager

EMBED_DIM = 256
TOKEN_RE = re.compile(r"[A-Za-z0-9\u0600-\u06FF_]{2,}")


def extract_text_from_bytes(filename: str, content: bytes) -> tuple[str, str]:
    """Extract plain text and file_type from PDF, DOCX, MD, or TXT bytes."""
    ext = Path(filename).suffix.lower().lstrip(".")
    if ext == "pdf":
        reader = PdfReader(io.BytesIO(content))
        pages = []
        for idx, page in enumerate(reader.pages, start=1):
            txt = (page.extract_text() or "").strip()
            if txt:
                pages.append(f"[Page {idx}]\n{txt}")
        return "\n\n".join(pages), "pdf"
    if ext == "docx":
        doc = DocxDocument(io.BytesIO(content))
        paras = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        return "\n\n".join(paras), "docx"
    if ext in {"md", "markdown", "txt", "csv", "json", "py", "ts", "js", "rst"}:
        return content.decode("utf-8", errors="replace"), ext or "txt"
    raise ValueError(f"Unsupported document format '.{ext}'. Supported: PDF, DOCX, MD, TXT.")


def chunk_text(text: str, chunk_size: int = 750, overlap: int = 120) -> list[str]:
    """Split text into overlapping character chunks respecting line/word boundaries."""
    cleaned = re.sub(r"\n{3,}", "\n\n", text.strip())
    if not cleaned:
        return []
    chunks: list[str] = []
    start = 0
    length = len(cleaned)
    while start < length:
        end = min(length, start + chunk_size)
        if end < length:
            split_at = cleaned.rfind(" ", start + chunk_size // 2, end)
            if split_at != -1:
                end = split_at
        piece = cleaned[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= length:
            break
        start = max(end - overlap, start + 1)
    return chunks


def embed_text_local(text: str, dim: int = EMBED_DIM) -> list[float]:
    """Compute a deterministic, 100%-offline normalized feature-hash embedding vector."""
    vec = [0.0] * dim
    tokens = TOKEN_RE.findall(text.lower())
    if not tokens:
        return vec
    # Unigrams + character trigrams for robust multilingual/typo matching
    features: list[tuple[str, float]] = [(t, 1.0) for t in tokens]
    for i in range(len(tokens) - 1):
        features.append((f"{tokens[i]}_{tokens[i + 1]}", 1.3))

    for feat, weight in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "little") % dim
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[idx] += sign * weight

    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0:
        vec = [round(v / norm, 5) for v in vec]
    return vec


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """Compute cosine similarity between two equal-length vectors."""
    if not a or not b or len(a) != len(b):
        return 0.0
    return sum(x * y for x, y in zip(a, b, strict=True))


class LocalRAGEngine:
    """Indexes local documents into SQLite and retrieves cited passages."""

    def __init__(self, storage: StorageManager) -> None:
        self.storage = storage

    def ingest_bytes(self, filename: str, content: bytes) -> dict:
        text, file_type = extract_text_from_bytes(filename, content)
        chunks = chunk_text(text)
        if not chunks:
            raise ValueError(f"No readable text found in '{filename}'.")
        embedded = [(c, embed_text_local(c)) for c in chunks]
        return self.storage.add_rag_document(
            filename=Path(filename).name,
            file_type=file_type,
            size_bytes=len(content),
            chunks=embedded,
        )

    def retrieve(
        self, query: str, doc_ids: list[str] | None = None, top_k: int = 4
    ) -> list[dict]:
        """Return top-k matching chunks with similarity score and citation metadata."""
        all_chunks = self.storage.get_rag_chunks(doc_ids=doc_ids)
        if not all_chunks:
            return []
        q_vec = embed_text_local(query)
        q_terms = set(TOKEN_RE.findall(query.lower()))

        scored: list[tuple[float, dict]] = []
        for ch in all_chunks:
            sim = cosine_similarity(q_vec, ch["vector"])
            # Lexical overlap boost
            if q_terms:
                c_terms = set(TOKEN_RE.findall(ch["text"].lower()))
                overlap = len(q_terms & c_terms) / max(1, len(q_terms))
                score = 0.65 * sim + 0.35 * overlap
            else:
                score = sim
            if score > 0.05:
                scored.append(
                    (
                        round(score, 4),
                        {
                            "document_id": ch["document_id"],
                            "filename": ch["filename"],
                            "chunk_index": ch["chunk_index"],
                            "score": round(score, 4),
                            "excerpt": ch["text"],
                        },
                    )
                )
        scored.sort(key=lambda item: item[0], reverse=True)
        return [item[1] for item in scored[:top_k]]
