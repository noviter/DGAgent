from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Iterable

from backend.app.core.config import DATA_DIR
from data_pipeline.common import stable_id
from data_pipeline.parse_excel import parse_org_workbook


class KnowledgeRepository:
    def __init__(self, data_dir: Path = DATA_DIR) -> None:
        self.data_dir = data_dir
        self.standard_dir = data_dir / "standard"
        self.processed_dir = data_dir / "processed"
        self.graph_dir = data_dir / "graph"
        self.vector_dir = data_dir / "vector"
        self.reload()

    def reload(self) -> None:
        self.sources = self._read_csv(self.processed_dir / "source_inventory.csv")
        self.orgs = self._read_csv(self.standard_dir / "org_unit_standard.csv")
        self.matters = self._read_csv(self.standard_dir / "business_matter_standard.csv")
        self.processes = self._read_csv(self.standard_dir / "process_standard.csv")
        self.process_nodes = self._read_csv(self.standard_dir / "process_node_standard.csv")
        self.systems = self._read_csv(self.standard_dir / "system_catalog_standard.csv")
        self.data_resources = self._read_csv(self.standard_dir / "data_resource_standard.csv")
        self.swimlane_diagrams = self._read_csv(self.standard_dir / "swimlane_diagram_standard.csv")
        self.swimlane_lanes = self._read_csv(self.standard_dir / "swimlane_lane_standard.csv")
        self.swimlane_nodes = self._read_csv(self.standard_dir / "swimlane_node_standard.csv")
        self.swimlane_edges = self._read_csv(self.standard_dir / "swimlane_edge_standard.csv")
        self.semantic_mappings = self._read_csv(self.standard_dir / "semantic_mapping_standard.csv")
        self.join_anchors = self._read_csv(self.standard_dir / "join_anchor_standard.csv")
        self.roles = self._read_csv(self.standard_dir / "role_permission_matrix.csv")
        self.demo_questions = self._read_csv(self.standard_dir / "demo_questions_v1.csv")
        self.graph_nodes = self._read_csv(self.graph_dir / "graph_nodes.csv")
        self.graph_edges = self._read_csv(self.graph_dir / "graph_edges.csv")
        self.evidence = self._read_jsonl(self.standard_dir / "evidence_chunk.jsonl")
        self.vector_index = self._read_json(self.vector_dir / "vector_index.json", default={"documents": []})
        self.processing_summary = self._read_json(self.processed_dir / "data_processing_summary.json", default={})

        self.source_by_id = {row["source_id"]: row for row in self.sources}
        self.evidence_by_id = {row["evidence_id"]: row for row in self.evidence}
        self.org_by_id = {row["org_id"]: row for row in self.orgs}
        self.matter_by_id = {row["matter_id"]: row for row in self.matters}
        self.process_by_id = {row["process_id"]: row for row in self.processes}
        self.system_by_id = {row["system_id"]: row for row in self.systems}
        self.graph_node_by_id = {row["node_id"]: row for row in self.graph_nodes}
        self.resource_by_id: dict[str, dict] = {}
        self.fields_by_resource_id: dict[str, list[dict]] = {}
        self.fields_by_table: dict[str, list[dict]] = {}
        self.field_by_id = {row.get("field_id", ""): row for row in self.data_resources if row.get("field_id")}
        for row in self.data_resources:
            resource_id = row.get("resource_id", "")
            table_name = row.get("table_name", "")
            if resource_id:
                self.resource_by_id.setdefault(resource_id, row)
                self.fields_by_resource_id.setdefault(resource_id, []).append(row)
            if table_name:
                self.fields_by_table.setdefault(table_name.lower(), []).append(row)
        self.mapping_by_id = {row.get("mapping_id", ""): row for row in self.semantic_mappings if row.get("mapping_id")}
        self.mappings_by_field_id: dict[str, list[dict]] = {}
        self.mappings_by_concept: dict[str, list[dict]] = {}
        for row in self.semantic_mappings:
            self.mappings_by_field_id.setdefault(row.get("field_id", ""), []).append(row)
            self.mappings_by_concept.setdefault(row.get("concept", ""), []).append(row)
        self.process_nodes_by_process_id: dict[str, list[dict]] = {}
        for node in self.process_nodes:
            self.process_nodes_by_process_id.setdefault(node.get("process_id", ""), []).append(node)
        for nodes in self.process_nodes_by_process_id.values():
            nodes.sort(key=lambda row: int(row.get("node_order") or 0))

        self._latest_org_snapshot: dict | None = None

    def organization_consultation_snapshot(self) -> dict:
        """Return the newest office workbook when it is available in the workspace.

        The source materials directory is deliberately git-ignored.  A clone can
        still run from the standardized CSV snapshot, while a deployment that has
        received the newest “两清一图” workbook immediately answers from it without
        requiring a manual re-export first.
        """

        if self._latest_org_snapshot is not None:
            return self._latest_org_snapshot

        workbook = next(
            (
                path
                for path in self.data_dir.rglob("*.xlsx")
                if path.name == "处室梳理表格.xlsx"
            ),
            None,
        )
        if workbook is None:
            self._latest_org_snapshot = {
                "orgs": self.orgs,
                "matters": self.matters,
                "processes": self.processes,
                "process_nodes": self.process_nodes,
                "evidence": self.evidence,
                "source": None,
                "is_latest_workbook": False,
            }
            return self._latest_org_snapshot

        source_id = stable_id("SRC", str(workbook.relative_to(self.data_dir)))
        try:
            parsed = parse_org_workbook(workbook, source_id)
        except Exception:
            # A malformed replacement workbook must not make the application
            # unavailable.  The previously validated standard snapshot remains
            # a safe fallback until the source is corrected.
            self._latest_org_snapshot = {
                "orgs": self.orgs,
                "matters": self.matters,
                "processes": self.processes,
                "process_nodes": self.process_nodes,
                "evidence": self.evidence,
                "source": None,
                "is_latest_workbook": False,
            }
            return self._latest_org_snapshot

        self._latest_org_snapshot = {
            **parsed,
            "source": {
                "source_id": source_id,
                "source_name": workbook.name,
                "source_path": str(workbook.relative_to(self.data_dir)).replace("\\", "/"),
            },
            "is_latest_workbook": True,
        }
        return self._latest_org_snapshot

    def enrich_evidence(self, row: dict, score: float = 0.0) -> dict:
        source = self.source_by_id.get(row.get("source_id", ""), {})
        return {
            "evidence_id": row.get("evidence_id", ""),
            "chunk_type": row.get("chunk_type", ""),
            "chunk_text": row.get("chunk_text", ""),
            "source_id": row.get("source_id", ""),
            "source_name": source.get("source_name", ""),
            "source_path": source.get("source_path", ""),
            "page_or_sheet": row.get("page_or_sheet", ""),
            "row_number": row.get("row_number", ""),
            "related_entity": row.get("related_entity", ""),
            "confidentiality_level": row.get("confidentiality_level", "一般"),
            "score": float(score or 0.0),
        }

    def get_evidence(self, evidence_id: str) -> dict | None:
        row = self.evidence_by_id.get(evidence_id)
        if not row:
            return None
        return self.enrich_evidence(row, 1.0)

    def get_evidence_many(self, evidence_ids: Iterable[str], limit: int = 20) -> list[dict]:
        rows: list[dict] = []
        seen: set[str] = set()
        for evidence_id in evidence_ids:
            if not evidence_id or evidence_id in seen:
                continue
            evidence = self.get_evidence(evidence_id)
            if evidence:
                rows.append(evidence)
                seen.add(evidence_id)
            if len(rows) >= limit:
                break
        return rows

    def get_resource(self, resource_id: str) -> dict | None:
        resource = self.resource_by_id.get(resource_id)
        if not resource:
            return None
        result = dict(resource)
        result["fields"] = [self.enrich_field(row) for row in self.fields_by_resource_id.get(resource_id, [])]
        return result

    def enrich_field(self, row: dict) -> dict:
        item = dict(row)
        mappings = self.mappings_by_field_id.get(row.get("field_id", ""), [])
        item["concept_mappings"] = mappings
        return item

    def find_tables(self, table_names: Iterable[str]) -> list[dict]:
        rows: list[dict] = []
        for name in table_names:
            rows.extend(self.fields_by_table.get(str(name).lower(), []))
        return _dedupe(rows, "field_id")

    def fields_for_concepts(self, concepts: Iterable[str], table_names: Iterable[str] | None = None) -> list[dict]:
        allowed_tables = {str(name).lower() for name in table_names or []}
        rows: list[dict] = []
        for concept in concepts:
            for mapping in self.mappings_by_concept.get(concept, []):
                field = self.field_by_id.get(mapping.get("field_id", ""))
                if not field:
                    continue
                if allowed_tables and field.get("table_name", "").lower() not in allowed_tables:
                    continue
                item = self.enrich_field(field)
                item["selected_mapping"] = mapping
                rows.append(item)
        return _dedupe(rows, "field_id")

    def whitelist(self) -> dict[str, set[str]]:
        return {
            "systems": {row.get("system_name", "") for row in self.systems if row.get("system_name")},
            "resources": {row.get("resource_id", "") for row in self.data_resources if row.get("resource_id")},
            "tables": {row.get("table_name", "") for row in self.data_resources if row.get("table_name")},
            "fields": {row.get("field_id", "") for row in self.data_resources if row.get("field_id")},
        }

    def validate_facts(self, systems: Iterable[str], resource_ids: Iterable[str], fields: Iterable[dict]) -> list[str]:
        whitelist = self.whitelist()
        errors: list[str] = []
        for system in systems:
            if system not in whitelist["systems"]:
                errors.append(f"系统不在图谱白名单：{system}")
        for resource_id in resource_ids:
            if resource_id not in whitelist["resources"]:
                errors.append(f"资源不在图谱白名单：{resource_id}")
        for field in fields:
            if field.get("field_id") not in whitelist["fields"]:
                errors.append(f"字段不在图谱白名单：{field.get('field_id', '')}")
            if field.get("table_name") not in whitelist["tables"]:
                errors.append(f"表不在图谱白名单：{field.get('table_name', '')}")
        return errors

    def search_orgs(self, query: str, limit: int = 10) -> list[dict]:
        return _rank_rows(
            query,
            self.orgs,
            fields=["org_name", "org_alias", "responsibility_text", "responsibility_summary"],
            limit=limit,
        )

    def search_matters(self, query: str, limit: int = 20) -> list[dict]:
        return _rank_rows(
            query,
            self.matters,
            fields=["matter_name", "matter_alias", "domain", "matter_type", "policy_basis", "function_type"],
            limit=limit,
        )

    def search_processes(self, query: str, limit: int = 20) -> list[dict]:
        return _rank_rows(
            query,
            self.processes,
            fields=["process_name", "process_summary", "requires_review"],
            limit=limit,
        )

    def find_process_nodes(self, process_id: str = "", query: str = "", limit: int = 20) -> list[dict]:
        if process_id:
            return self.process_nodes_by_process_id.get(process_id, [])[:limit]
        if not query:
            return self.process_nodes[:limit]

        process_ids = {row["process_id"] for row in self.search_processes(query, limit=10)}
        for matter in self.search_matters(query, limit=10):
            process_id_value = matter.get("process_id", "")
            if process_id_value:
                process_ids.add(process_id_value)
            process_ids.update(p["process_id"] for p in self.processes if p.get("matter_id") == matter.get("matter_id"))

        rows: list[dict] = []
        for process_id_value in process_ids:
            rows.extend(self.process_nodes_by_process_id.get(process_id_value, []))
        if rows:
            return sorted(rows, key=lambda row: (row.get("process_id", ""), int(row.get("node_order") or 0)))[:limit]

        return _rank_rows(
            query,
            self.process_nodes,
            fields=["node_name", "actor_role", "actor_org", "input_materials", "output_result", "related_system", "rule_or_basis"],
            limit=limit,
        )

    def search_data_resources(self, query: str, limit: int = 20) -> list[dict]:
        return _rank_rows(
            query,
            self.data_resources,
            fields=[
                "system_name",
                "resource_name",
                "database_name",
                "table_name",
                "field_name",
                "field_comment",
                "metric_definition",
                "business_category",
                "data_owner",
            ],
            limit=limit,
            attach_score=True,
        )

    def search_systems(self, query: str, limit: int = 10) -> list[dict]:
        return _rank_rows(
            query,
            self.systems,
            fields=["system_name", "system_alias", "business_scope", "main_modules", "related_matters", "confidentiality_level"],
            limit=limit,
        )

    def search_orgs_and_matters(self, query: str, limit: int = 20) -> dict[str, list[dict]]:
        return {"orgs": self.search_orgs(query, limit), "matters": self.search_matters(query, limit)}

    def processes_for_matters(self, matters: Iterable[dict], limit: int = 20) -> list[dict]:
        matter_ids = {row.get("matter_id") for row in matters if row.get("matter_id")}
        process_ids = {row.get("process_id") for row in matters if row.get("process_id")}
        rows = [
            row
            for row in self.processes
            if row.get("process_id") in process_ids or row.get("matter_id") in matter_ids
        ]
        return _dedupe(rows, "process_id")[:limit]

    def process_nodes_for_processes(self, processes: Iterable[dict], limit: int = 30) -> list[dict]:
        rows: list[dict] = []
        for process in processes:
            rows.extend(self.process_nodes_by_process_id.get(process.get("process_id", ""), []))
        return _dedupe(rows, "node_id")[:limit]

    def systems_for_matters(self, matters: Iterable[dict], limit: int = 10) -> list[dict]:
        systems: list[dict] = []
        for matter in matters:
            for system_id in _split_ids(matter.get("related_system_ids", "")):
                system = self.system_by_id.get(system_id)
                if system:
                    systems.append(system)
            if matter.get("related_system_names"):
                for name in re.split(r"[|；;、,，]", matter.get("related_system_names", "")):
                    systems.extend(self.search_systems(name, limit=2))
        return _dedupe(systems, "system_id")[:limit]

    def matters_for_systems(self, systems: Iterable[dict], limit: int = 30) -> list[dict]:
        rows: list[dict] = []
        for system in systems:
            related_ids = _split_ids(system.get("related_matters", ""))
            for matter_id in related_ids:
                matter = self.matter_by_id.get(matter_id)
                if matter:
                    rows.append(matter)
        return _dedupe(rows, "matter_id")[:limit]

    def data_resources_for_systems(self, systems: Iterable[dict], limit: int = 40) -> list[dict]:
        system_ids = {row.get("system_id") for row in systems if row.get("system_id")}
        resource_ids: set[str] = set()
        for system in systems:
            resource_ids.update(_split_ids(system.get("data_resource_ids", "")))
        rows = [
            row
            for row in self.data_resources
            if row.get("system_id") in system_ids or row.get("resource_id") in resource_ids
        ]
        return _dedupe(rows, "field_id")[:limit]

    def data_resources_for_matters(self, matters: Iterable[dict], limit: int = 40) -> list[dict]:
        systems = self.systems_for_matters(matters, limit=10)
        rows = self.data_resources_for_systems(systems, limit=limit)
        if rows:
            return rows[:limit]
        query = " ".join(row.get("matter_name", "") for row in matters)
        return self.search_data_resources(query, limit)

    def _read_csv(self, path: Path) -> list[dict]:
        if not path.exists():
            return []
        with path.open("r", encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))

    def _read_jsonl(self, path: Path) -> list[dict]:
        if not path.exists():
            return []
        rows = []
        with path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    rows.append(json.loads(line))
        return rows

    def _read_json(self, path: Path, default: dict | None = None) -> dict:
        if not path.exists():
            return default or {}
        return json.loads(path.read_text(encoding="utf-8"))


DOMAIN_PHRASES = [
    "农村公路",
    "普通公路",
    "国省干线",
    "建设项目",
    "项目管理",
    "绩效考核",
    "资金绩效",
    "资金拨付",
    "资金管理",
    "财审管理",
    "建养业务",
    "数据支撑",
    "数据资源",
    "表字段",
    "流程节点",
    "项目审核",
    "退回",
    "计划",
    "建设",
    "资金",
    "验收",
    "系统",
]

QUESTION_STOP = {
    "哪个",
    "哪些",
    "什么",
    "怎么",
    "如何",
    "是否",
    "能不能",
    "有没有",
    "应该",
    "下一步",
    "负责",
    "涉及",
    "支撑",
    "业务",
    "数据",
    "来自",
    "如果",
    "一个",
}


def _rank_rows(
    query: str,
    rows: Iterable[dict],
    fields: list[str],
    limit: int,
    attach_score: bool = False,
) -> list[dict]:
    scored: list[tuple[float, dict]] = []
    for row in rows:
        text = " ".join(str(row.get(field, "") or "") for field in fields)
        score = _score_text(query, text)
        if score <= 0:
            continue
        item = dict(row) if attach_score else row
        if attach_score:
            item["score"] = round(score, 3)
        scored.append((score, item))
    return [row for _, row in sorted(scored, key=lambda item: item[0], reverse=True)[:limit]]


def _score_text(query: str, text: str) -> float:
    q = _compact(query)
    t = _compact(text)
    if not q or not t:
        return 0.0

    score = 0.0
    if q in t:
        score += 20.0

    for phrase in DOMAIN_PHRASES:
        if phrase in q and phrase in t:
            score += max(3.0, len(phrase) * 1.8)

    for token in _query_tokens(query):
        if token in t:
            score += min(len(token), 5) * 0.8

    for gram in _char_ngrams(q, min_n=2, max_n=5):
        if gram in QUESTION_STOP:
            continue
        if gram in t:
            score += min(len(gram), 4) * 0.18

    return round(score, 4)


def _query_tokens(query: str) -> list[str]:
    tokens = [token for token in re.split(r"[\s，。；;、？?（）()\[\]【】]+", query) if token]
    result: list[str] = []
    for token in tokens:
        compact = _compact(token)
        if not compact or compact in QUESTION_STOP:
            continue
        result.append(compact)
        if len(compact) > 6:
            result.extend(_char_ngrams(compact, min_n=3, max_n=4))
    return _dedupe_values([token for token in result if len(token) >= 2])


def _char_ngrams(text: str, min_n: int = 2, max_n: int = 5) -> list[str]:
    grams: list[str] = []
    max_n = min(max_n, len(text))
    for n in range(min_n, max_n + 1):
        grams.extend(text[i : i + n] for i in range(0, len(text) - n + 1))
    return grams


def _compact(text: str) -> str:
    return "".join(ch.lower() for ch in str(text or "") if not ch.isspace() and ch not in "，。；;、？?（）()[]【】")


def _split_ids(value: str) -> list[str]:
    return [item.strip() for item in re.split(r"[|,，;；、\s]+", value or "") if item.strip()]


def _dedupe(rows: Iterable[dict], key: str) -> list[dict]:
    result: list[dict] = []
    seen: set[str] = set()
    for row in rows:
        value = row.get(key, "")
        if not value or value in seen:
            continue
        result.append(row)
        seen.add(value)
    return result


def _dedupe_values(values: Iterable[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        if value and value not in seen:
            result.append(value)
            seen.add(value)
    return result
