from __future__ import annotations

from .common import VECTOR_DIR, write_json


def build_local_index(evidence: list[dict], graph_nodes: list[dict], graph_edges: list[dict]) -> dict:
    documents = []
    for chunk in evidence:
        documents.append(
            {
                "id": chunk.get("evidence_id", ""),
                "text": chunk.get("chunk_text", ""),
                "source_id": chunk.get("source_id", ""),
                "chunk_type": chunk.get("chunk_type", ""),
                "page_or_sheet": chunk.get("page_or_sheet", ""),
                "row_number": chunk.get("row_number", ""),
                "related_entity": chunk.get("related_entity", ""),
                "confidentiality_level": chunk.get("confidentiality_level", "一般"),
            }
        )
    index = {
        "kind": "tfidf-local",
        "document_count": len(documents),
        "documents": documents,
        "graph_node_count": len(graph_nodes),
        "graph_edge_count": len(graph_edges),
    }
    write_json(VECTOR_DIR / "vector_index.json", index)
    return index
