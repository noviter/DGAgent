from __future__ import annotations

from copy import deepcopy
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from backend.app.services.repository import KnowledgeRepository
from data_pipeline.common import stable_id
from data_pipeline.parse_drawio import map_swimlane_diagrams, parse_drawio_file


class SwimlaneService:
    """Search and render business swimlanes from Draw.io or a published snapshot."""

    _raw_cache: dict[str, tuple[tuple[tuple[str, int, int], ...], dict[str, list[dict]]]] = {}
    DEFAULT_RESULT_LIMIT = 6
    MAX_RESULT_LIMIT = 12
    MIN_CONFIDENCE = 0.56

    def __init__(self, repo: KnowledgeRepository) -> None:
        self.repo = repo

    def search(self, query: str = "", limit: int = DEFAULT_RESULT_LIMIT) -> dict[str, Any]:
        catalog = self._catalog()
        diagrams = catalog["diagrams"]
        normalized_query = _normalize_query(query)
        safe_limit = max(1, min(limit, self.MAX_RESULT_LIMIT))
        if not normalized_query:
            return {
                "query": query,
                "total": 0,
                "catalog_total": len(diagrams),
                "items": [],
                "data_version": catalog["data_version"],
                "message": "请输入具体业务事项、处室或流程节点后再检索。",
            }

        scored = []
        for diagram in diagrams:
            confidence, reason = _retrieval_confidence(
                normalized_query,
                diagram,
                catalog["node_labels"].get(diagram.get("diagram_id", ""), []),
                catalog["lane_labels"].get(diagram.get("diagram_id", ""), []),
            )
            if confidence >= self.MIN_CONFIDENCE:
                scored.append((confidence, reason, diagram))
        scored.sort(key=lambda item: (-item[0], item[2].get("owner_org", ""), item[2].get("page_index", 0)))
        items = [self._summary(row, confidence, reason) for confidence, reason, row in scored[:safe_limit]]
        return {
            "query": query,
            "total": len(scored),
            "catalog_total": len(diagrams),
            "items": items,
            "data_version": catalog["data_version"],
            "message": "仅展示高置信候选；可用更具体的事项名称继续收窄结果。" if items else "未找到可确认的泳道图，请补充事项、处室或关键节点。",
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
        for diagram in diagrams:
            diagram_id = diagram.get("diagram_id", "")
            if not diagram_id or evidence_by_diagram.get(diagram_id):
                continue
            lane_labels = [
                row.get("lane_name", "")
                for row in lanes_by_diagram.get(diagram_id, [])
                if row.get("lane_name")
            ]
            node_labels = [
                row.get("label", "")
                for row in nodes_by_diagram.get(diagram_id, [])
                if row.get("label")
            ]
            evidence_by_diagram[diagram_id] = [
                {
                    "evidence_id": diagram.get("evidence_id", ""),
                    "chunk_text": "\n".join(
                        [
                            f"泳道图事项：{diagram.get('title', '')}",
                            f"页面：{diagram.get('page_name', '')}",
                            f"泳道：{'；'.join(lane_labels)}",
                            f"节点：{' → '.join(node_labels)}",
                        ]
                    )[:10000],
                    "page_or_sheet": diagram.get("page_name", ""),
                    "row_number": diagram.get("page_index", ""),
                    "source_name": diagram.get("source_file", ""),
                }
            ]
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
    def _summary(diagram: dict, score: float, reason: str = "页面详情") -> dict:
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
            "retrieval_confidence": _confidence_label(score),
            "retrieval_reason": reason,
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


def _normalize_query(query: str) -> str:
    value = "".join(ch for ch in str(query or "") if not ch.isspace() and ch not in "，。；;、？?！!（）()")
    for phrase in [
        "请帮我",
        "请问",
        "我想知道",
        "泳道图",
        "流程图",
        "业务流程",
        "流程是什么",
        "是什么",
        "有哪些",
        "需要哪些",
        "怎么办理",
        "如何办理",
        "怎么办",
        "怎么做",
        "步骤",
        "流程",
    ]:
        value = value.replace(phrase, "")
    return value


def _retrieval_confidence(query: str, diagram: dict, node_labels: list[str], lane_labels: list[str]) -> tuple[float, str]:
    title_score = max(
        _phrase_similarity(query, diagram.get("title", "")),
        _phrase_similarity(query, diagram.get("matter_name", "")),
    )
    if title_score >= 0.88:
        return title_score, "事项名称/已映射事项高置信匹配"

    owner_score = max(
        _phrase_similarity(query, diagram.get("owner_org", "")),
        _phrase_similarity(query, diagram.get("owner_parent_org", "")),
    )
    if owner_score >= 0.95:
        return 0.82, "处室名称匹配"

    node_score = max([_phrase_similarity(query, label) for label in node_labels] or [0.0])
    lane_score = max([_phrase_similarity(query, label) for label in lane_labels] or [0.0])
    if node_score >= 0.78:
        return min(0.8, node_score * 0.88), "流程节点匹配"
    if lane_score >= 0.8:
        return min(0.74, lane_score * 0.84), "泳道参与主体匹配"
    if title_score >= 0.62:
        return title_score * 0.9, "事项名称候选匹配"
    return 0.0, ""


def _phrase_similarity(left: str, right: str) -> float:
    a = _compact(left)
    b = _compact(right)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    if a in b or b in a:
        return 0.98
    ratio = SequenceMatcher(None, a, b).ratio()
    longest_common = _longest_common_substring_length(a, b)
    coverage = longest_common / min(len(a), len(b))
    gram_coverage = _ngram_coverage(a, b)
    return max(ratio, coverage * 0.9, gram_coverage)


def _longest_common_substring_length(left: str, right: str) -> int:
    previous = [0] * (len(right) + 1)
    longest = 0
    for left_char in left:
        current = [0]
        for index, right_char in enumerate(right, start=1):
            value = previous[index - 1] + 1 if left_char == right_char else 0
            current.append(value)
            longest = max(longest, value)
        previous = current
    return longest


def _ngram_coverage(query: str, candidate: str) -> float:
    """Recognize an interrupted business phrase such as “公路工程施工许可”."""

    n = 3 if len(query) >= 6 else 2
    grams = {query[index : index + n] for index in range(0, len(query) - n + 1)}
    if not grams:
        return 0.0
    return len([gram for gram in grams if gram in candidate]) / len(grams)


def _compact(value: str) -> str:
    return "".join(ch for ch in str(value or "") if not ch.isspace() and ch not in "，。；;、（）()")


def _confidence_label(score: float) -> str:
    if score >= 0.88:
        return "高"
    if score >= 0.7:
        return "较高"
    return "候选"
