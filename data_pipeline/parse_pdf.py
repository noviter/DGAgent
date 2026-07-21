from __future__ import annotations

from pathlib import Path

import pdfplumber

from .common import clean_text, env_int, sanitize_sensitive, sensitivity_level, stable_id


def parse_pdf_chunks(path: Path, source_id: str) -> tuple[list[dict], dict]:
    page_limit = env_int("DG_DOC_PAGE_LIMIT", 80)
    max_chunks = env_int("DG_MAX_DOC_CHUNKS_PER_FILE", 120)
    chunks: list[dict] = []
    meta = {"pages_total": 0, "pages_parsed": 0, "parse_note": ""}
    try:
        with pdfplumber.open(path) as pdf:
            meta["pages_total"] = len(pdf.pages)
            pages = pdf.pages[:page_limit]
            for page_index, page in enumerate(pages, start=1):
                text = clean_text(page.extract_text() or "")
                if not text:
                    continue
                for part_index, part in enumerate(_split_text(text), start=1):
                    evidence_id = stable_id("EVD", source_id, "pdf", page_index, part_index, part[:80])
                    chunks.append(
                        {
                            "evidence_id": evidence_id,
                            "source_id": source_id,
                            "chunk_type": "PDF页片段",
                            "chunk_text": sanitize_sensitive(part),
                            "page_or_sheet": f"page-{page_index}",
                            "row_number": "",
                            "related_entity": "",
                            "confidentiality_level": sensitivity_level(part),
                            "embedding_id": stable_id("EMB", evidence_id),
                        }
                    )
                    if len(chunks) >= max_chunks:
                        break
                if len(chunks) >= max_chunks:
                    break
            meta["pages_parsed"] = min(len(pages), meta["pages_total"])
            if meta["pages_total"] > meta["pages_parsed"]:
                meta["parse_note"] = f"按 DG_DOC_PAGE_LIMIT 截取前 {meta['pages_parsed']} 页用于 MVP 索引"
    except Exception as exc:
        meta["parse_note"] = f"PDF解析失败：{exc}"
    return chunks, meta


def _split_text(text: str, limit: int = 700) -> list[str]:
    paragraphs = [clean_text(p) for p in text.split("\n") if clean_text(p)]
    parts: list[str] = []
    buf: list[str] = []
    for para in paragraphs:
        if sum(len(x) for x in buf) + len(para) > limit and buf:
            parts.append(clean_text("\n".join(buf)))
            buf = []
        buf.append(para)
    if buf:
        parts.append(clean_text("\n".join(buf)))
    return parts
