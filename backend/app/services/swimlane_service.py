from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

from backend.app.services.repository import KnowledgeRepository, _score_text
from data_pipeline.common import stable_id
from data_pipeline.parse_drawio import map_swimlane_diagrams, parse_drawio_file


class SwimlaneService:
    """Search and render business swimlanes from Draw.io or a published snapshot."""

    _raw_cache: dict[str, tuple[tuple[tuple[str, int, int], ...], dict[str, list[dict]]]] = {}

    def __init__(self, repo: KnowledgeRepository) -> None:
        self.repo = repo

    def search(self, query: str = "", limit: int = 80) -> dict[str, Any]:
        catalog = self._catalog()
        diagrams = catalog["diagrams"]
        scored = []
        for diagram in diagrams:
            text = " ".join(
                [
                    diagram.get("title", ""),
                    diagram.get("page_name", ""),
                    diagram.get("owner_org", ""),
                    diagram.get("owner_parent_org", ""),
                    diagram.get("matter_name", ""),
                    " ".join(catalog["node_labels"].get(diagram.get("diagram_id", ""), [])),
                    " ".join(catalog["lane_labels"].get(diagram.get("diagram_id", ""), [])),
                ]
            )
            score = _score_text(query, text) if query else 1.0
            if score > 0:
                scored.append((score, diagram))
        scored.sort(key=lambda item: (-item[0], item[1].get("owner_org", ""), item[1].get("page_index", 0)))
        items = [self._summary(row, score) for score, row in scored[:limit]]
        return {
            "query": query,
            "total": len(scored),
            "items": items,
            "data_version": catalog["data_version"],
        }

    def detail(self, diagram_id: str) -> dict | None:
        catalog = self._catalog()
        diagram = next((row for row in catalog["diagrams"] if row.get("diagram_id") == diagram_id), None)
        if not diagram:
            return None
        return {
            "diagram": self._summary(diagram, 1.0),
            "lanes": catalog["lanes_by_diagram"].get(diagram_id, []),
            "nodes": catalog["nodes_by_diagram"].get(diagram_id, []),
            "edges": catalog["edges_by_diagram"].get(diagram_id, []),
            "source_evidence": catalog["evidence_by_diagram"].get(diagram_id, []),
            "data_version": catalog["data_version"],
        }

    def _catalog(self) -> dict[str, Any]:
        source_paths = sorted(
            [path for path in self.repo.data_dir.rglob("*.drawio") if path.name != "泳道图（总）.drawio"],
            key=lambda path: str(path).lower(),
        )
        if source_paths:
            parsed = self._raw_catalog(source_paths)
            snapshot = self.repo.organization_consultation_snapshot()
            diagrams = map_swimlane_diagrams(deepcopy(parsed["diagrams"]), snapshot["matters"], snapshot["orgs"])
            evidence = deepcopy(parsed["evidence"])
            data_version = {
                "source_mode": "workspace_drawio",
                "uses_latest_workbook": snapshot["is_latest_workbook"],
                "diagram_files": len(source_paths),
                "aggregate_file_excluded": True,
            }
        else:
            diagrams = deepcopy(self.repo.swimlane_diagrams)
            evidence = [row for row in self.repo.evidence if row.get("related_entity", "") in {diagram.get("diagram_id", "") for diagram in diagrams}]
            parsed = {
                "lanes": deepcopy(self.repo.swimlane_lanes),
                "nodes": deepcopy(self.repo.swimlane_nodes),
                "edges": deepcopy(self.repo.swimlane_edges),
            }
            data_version = {
                "source_mode": "published_standard_snapshot",
                "uses_latest_workbook": False,
                "diagram_files": 0,
                "aggregate_file_excluded": True,
            }

        lanes_by_diagram = _group_by(parsed["lanes"], "diagram_id")
        nodes_by_diagram = _group_by(parsed["nodes"], "diagram_id")
        edges_by_diagram = _group_by(parsed["edges"], "diagram_id")
        evidence_by_diagram: dict[str, list[dict]] = {}
        for row in evidence:
            diagram_id = row.get("related_entity", "")
            if not diagram_id:
                continue
            evidence_by_diagram.setdefault(diagram_id, []).append(
                {
                    "evidence_id": row.get("evidence_id", ""),
                    "chunk_text": row.get("chunk_text", ""),
                    "page_or_sheet": row.get("page_or_sheet", ""),
                    "row_number": row.get("row_number", ""),
                    "source_name": _source_name_for_diagram(diagram_id, diagrams),
                }
            )
        return {
            "diagrams": diagrams,
            "lanes_by_diagram": lanes_by_diagram,
            "nodes_by_diagram": nodes_by_diagram,
            "edges_by_diagram": edges_by_diagram,
            "evidence_by_diagram": evidence_by_diagram,
            "node_labels": {key: [row.get("label", "") for row in rows if row.get("label")] for key, rows in nodes_by_diagram.items()},
            "lane_labels": {key: [row.get("lane_name", "") for row in rows if row.get("lane_name")] for key, rows in lanes_by_diagram.items()},
            "data_version": data_version,
        }

    def _raw_catalog(self, paths: list[Path]) -> dict[str, list[dict]]:
        fingerprint = tuple((str(path), path.stat().st_mtime_ns, path.stat().st_size) for path in paths)
        cache_key = str(self.repo.data_dir.resolve())
        cached = self._raw_cache.get(cache_key)
        if cached and cached[0] == fingerprint:
            return cached[1]
        result = {"diagrams": [], "lanes": [], "nodes": [], "edges": [], "evidence": []}
        for path in paths:
            source_id = stable_id("SRC", str(path.relative_to(self.repo.data_dir)))
            try:
                parsed = parse_drawio_file(path, source_id)
            except Exception:
                continue
            for key in result:
                result[key].extend(parsed[key])
        self._raw_cache[cache_key] = (fingerprint, result)
        return result

    @staticmethod
    def _summary(diagram: dict, score: float) -> dict:
        return {
            "diagram_id": diagram.get("diagram_id", ""),
            "title": diagram.get("title", ""),
            "page_name": diagram.get("page_name", ""),
            "source_file": diagram.get("source_file", ""),
            "owner_org": diagram.get("owner_org", ""),
            "owner_parent_org": diagram.get("owner_parent_org", ""),
            "matter_id": diagram.get("matter_id", ""),
            "matter_name": diagram.get("matter_name", ""),
            "mapping_confidence": diagram.get("mapping_confidence", "unmapped"),
            "lane_count": _number(diagram.get("lane_count", 0)),
            "node_count": _number(diagram.get("node_count", 0)),
            "edge_count": _number(diagram.get("edge_count", 0)),
            "canvas_width": _number(diagram.get("canvas_width", 0)),
            "canvas_height": _number(diagram.get("canvas_height", 0)),
            "evidence_id": diagram.get("evidence_id", ""),
            "score": round(score, 3),
        }


def _group_by(rows: list[dict], key: str) -> dict[str, list[dict]]:
    result: dict[str, list[dict]] = {}
    for row in rows:
        value = row.get(key, "")
        if value:
            result.setdefault(value, []).append(row)
    return result


def _source_name_for_diagram(diagram_id: str, diagrams: list[dict]) -> str:
    diagram = next((row for row in diagrams if row.get("diagram_id") == diagram_id), {})
    return diagram.get("source_file", "")


def _number(value: Any) -> int | float:
    try:
        numeric = float(value)
        return int(numeric) if numeric.is_integer() else numeric
    except (TypeError, ValueError):
        return 0
