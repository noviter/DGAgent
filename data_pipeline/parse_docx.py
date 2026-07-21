from __future__ import annotations

from pathlib import Path

import docx

from .common import clean_text, env_int, sanitize_sensitive, sensitivity_level, stable_id


def parse_docx_chunks(path: Path, source_id: str) -> list[dict]:
    max_chunks = env_int("DG_MAX_DOC_CHUNKS_PER_FILE", 120)
    document = docx.Document(path)
    paragraphs = [clean_text(p.text) for p in document.paragraphs if clean_text(p.text)]
    chunks: list[dict] = []
    buffer: list[str] = []
    cursor = 0

    def flush() -> None:
        nonlocal buffer, cursor
        text = clean_text("\n".join(buffer))
        if not text:
            buffer = []
            return
        cursor += 1
        evidence_id = stable_id("EVD", source_id, "docx", cursor, text[:80])
        chunks.append(
            {
                "evidence_id": evidence_id,
                "source_id": source_id,
                "chunk_type": "Word段落",
                "chunk_text": sanitize_sensitive(text),
                "page_or_sheet": f"chunk-{cursor}",
                "row_number": "",
                "related_entity": "",
                "confidentiality_level": sensitivity_level(text),
                "embedding_id": stable_id("EMB", evidence_id),
            }
        )
        buffer = []

    for paragraph in paragraphs:
        if sum(len(x) for x in buffer) + len(paragraph) > 700:
            flush()
        buffer.append(paragraph)
        if len(chunks) >= max_chunks:
            break
    flush()
    return chunks[:max_chunks]
