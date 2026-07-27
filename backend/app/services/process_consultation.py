from __future__ import annotations

import re
from collections import defaultdict
from typing import Any

from backend.app.services.repository import KnowledgeRepository, _dedupe, _rank_rows


class ProcessConsultationService:
    """Answer procedural questions only with recorded workflow steps and evidence."""

    def __init__(self, repo: KnowledgeRepository) -> None:
        self.repo = repo

    def answer(self, question: str) -> dict[str, Any]:
        snapshot = self.repo.organization_consultation_snapshot()
        matters = snapshot["matters"]
        processes = snapshot["processes"]
        process_nodes = snapshot["process_nodes"]
        orgs = {row.get("org_id", ""): row for row in snapshot["orgs"]}
        evidence = snapshot["evidence"]
        matter_by_id = {row.get("matter_id", ""): row for row in matters}
        nodes_by_process: dict[str, list[dict]] = defaultdict(list)
        for node in process_nodes:
            nodes_by_process[node.get("process_id", "")].append(node)
        for rows in nodes_by_process.values():
            rows.sort(key=lambda row: int(row.get("node_order") or 0))

        selected_processes = self._match_processes(question, matters, processes)
        if not selected_processes:
            return {
                "mode": "process_consultation",
                "question": question,
                "answer": "当前资料中未找到可确认的数字化业务流程。请补充业务事项、处室或流程关键词。",
                "processes": [],
                "source_evidence": [],
                "limitations": ["仅展示处室梳理表中标注为“有”且已填写流程内容的事项。"],
                "data_version": {"uses_latest_workbook": snapshot["is_latest_workbook"]},
            }

        serialized = []
        for process in selected_processes[:6]:
            matter = matter_by_id.get(process.get("matter_id", ""), {})
            org = orgs.get(matter.get("org_id", ""), {})
            nodes = nodes_by_process.get(process.get("process_id", ""), [])
            serialized.append(self._serialize_process(process, matter, org, nodes))

        evidence_rows = self._select_evidence(serialized, evidence, snapshot.get("source"))
        return {
            "mode": "process_consultation",
            "question": question,
            "answer": self._summary(serialized),
            "processes": serialized,
            "source_evidence": evidence_rows,
            "limitations": [
                "节点顺序、材料和规则只依据已记录的流程文字与流程依据展示。",
                "对于“待确认”或“缺失”事项，系统不会补写审批主体、时限或材料清单。",
            ],
            "data_version": {
                "uses_latest_workbook": snapshot["is_latest_workbook"],
                "source": snapshot.get("source") or {"source_name": "已发布标准化快照"},
            },
        }

    @staticmethod
    def _match_processes(question: str, matters: list[dict], processes: list[dict]) -> list[dict]:
        process_by_id = {row.get("process_id", ""): row for row in processes}
        matter_matches = _rank_rows(
            question,
            matters,
            fields=["matter_name", "domain", "matter_type", "raw_process_text", "related_system_names", "policy_basis"],
            limit=12,
        )
        from_matters = [process_by_id[row.get("process_id", "")] for row in matter_matches if row.get("process_id", "") in process_by_id]
        direct_matches = _rank_rows(
            question,
            processes,
            fields=["process_name", "process_summary", "swimlane_file"],
            limit=12,
        )
        return _dedupe(from_matters + direct_matches, "process_id")

    @staticmethod
    def _serialize_process(process: dict, matter: dict, org: dict, nodes: list[dict]) -> dict:
        materials = _dedupe_values(
            [node.get("input_materials", "") for node in nodes if node.get("input_materials", "")]
            + _extract_sentences(process.get("process_summary", ""), r"材料|文件|上传|提交")
        )[:12]
        rules = _dedupe_values(
            [node.get("rule_or_basis", "") for node in nodes if node.get("rule_or_basis", "")]
            + _extract_sentences(matter.get("policy_basis", ""), r"依据|支持|审核|退回|补正|上报")
        )[:12]
        return {
            "process_id": process.get("process_id", ""),
            "process_name": process.get("process_name", ""),
            "matter_name": matter.get("matter_name", ""),
            "owner_org": org.get("org_name", ""),
            "parent_org": org.get("parent_org", ""),
            "digitalized": matter.get("digitalized", ""),
            "review_status": matter.get("review_status", ""),
            "review_issue": matter.get("review_issue", ""),
            "summary": process.get("process_summary", ""),
            "materials": materials,
            "rules": rules,
            "nodes": [
                {
                    "node_id": node.get("node_id", ""),
                    "node_order": node.get("node_order", ""),
                    "node_name": node.get("node_name", ""),
                    "actor_role": node.get("actor_role", ""),
                    "actor_org": node.get("actor_org", ""),
                    "input_materials": node.get("input_materials", ""),
                    "output_result": node.get("output_result", ""),
                    "rule_or_basis": node.get("rule_or_basis", ""),
                    "evidence_id": node.get("evidence_id", ""),
                }
                for node in nodes
            ],
            "evidence_id": process.get("evidence_id", "") or matter.get("evidence_id", ""),
        }

    @staticmethod
    def _select_evidence(processes: list[dict], evidence: list[dict], source: dict | None) -> list[dict]:
        ids = {process.get("evidence_id", "") for process in processes}
        for process in processes:
            ids.update(node.get("evidence_id", "") for node in process.get("nodes", []))
        source_meta = source or {}
        rows = []
        for item in evidence:
            if item.get("evidence_id", "") not in ids:
                continue
            rows.append(
                {
                    "evidence_id": item.get("evidence_id", ""),
                    "chunk_text": item.get("chunk_text", ""),
                    "page_or_sheet": item.get("page_or_sheet", ""),
                    "row_number": item.get("row_number", ""),
                    "source_name": source_meta.get("source_name", ""),
                    "source_path": source_meta.get("source_path", ""),
                }
            )
            if len(rows) >= 24:
                break
        return rows

    @staticmethod
    def _summary(processes: list[dict]) -> str:
        first = processes[0]
        node_count = len(first["nodes"])
        owner = f"{first['owner_org']}（{first['parent_org']}）" if first.get("parent_org") else first.get("owner_org", "")
        text = f"已匹配“{first['matter_name']}”，主责处室为{owner}。"
        text += f"当前资料可确认 {node_count} 个流程节点。"
        if len(processes) > 1:
            text += f"另找到 {len(processes) - 1} 个相关流程，已一并列出。"
        return text


def _extract_sentences(text: str, marker_pattern: str) -> list[str]:
    if not text:
        return []
    sentences = [part.strip() for part in re.split(r"[。；;\n]+", text) if part.strip()]
    return [sentence for sentence in sentences if re.search(marker_pattern, sentence)][:8]


def _dedupe_values(values: list[str]) -> list[str]:
    result = []
    seen = set()
    for value in values:
        clean = " ".join(str(value or "").split())
        if clean and clean not in seen:
            result.append(clean)
            seen.add(clean)
    return result
