from __future__ import annotations

from collections.abc import Callable
from typing import Any

from backend.app.agents.tools import (
    build_data_service_card,
    find_business_matters,
    find_evidence_paths,
    find_join_anchors,
    match_ontology_concepts,
    parse_business_question,
    select_scenario_resources,
    validate_agent_result,
)
from backend.app.core.config import get_settings
from backend.app.services.repository import KnowledgeRepository
from data_pipeline.common import stable_id


EventCallback = Callable[[str, str, dict[str, Any]], None]


class ServiceDiscoveryOrchestrator:
    """One main agent that delegates facts to six deterministic tools."""

    def __init__(self, repo: KnowledgeRepository) -> None:
        self.repo = repo
        self.settings = get_settings()

    def analyze(self, question: str, target_user: str, on_event: EventCallback | None = None) -> dict[str, Any]:
        emit = on_event or (lambda _step, _message, _payload: None)

        emit("parse_business_question", "正在解析业务动作、对象、范围和能力边界", {})
        interpretation = parse_business_question(question, target_user)
        scenario_type = self._classify_scenario(question, interpretation.boundary_classification)
        emit(
            "parse_business_question",
            "问题解析完成",
            {"scenario_type": scenario_type, "boundary": interpretation.boundary_classification},
        )

        emit("match_ontology_concepts", "正在匹配公路业务本体概念", {})
        concepts = match_ontology_concepts(question, interpretation)
        emit("match_ontology_concepts", f"已匹配 {len(concepts)} 个业务概念", {"concepts": concepts})

        emit("find_business_matters", "正在查询已确认数字化业务事项", {})
        matters = find_business_matters(self.repo, question, scenario_type)
        emit("find_business_matters", f"已找到 {len(matters)} 个状态为‘有’的候选事项", {"matter_ids": [m["matter_id"] for m in matters]})

        emit("find_evidence_paths", "正在从图谱白名单检索系统、资源、表和字段", {})
        selected_fields, missing_tables = select_scenario_resources(self.repo, scenario_type)
        service_id = stable_id("SVC", scenario_type, question)

        emit("find_join_anchors", "正在评估跨系统候选锚点和内部 ID 边界", {})
        anchors = find_join_anchors(self.repo, selected_fields, [item["id"] for item in concepts])
        emit("find_join_anchors", f"已形成 {len(anchors)} 组有证据的锚点评估", {"anchor_ids": [a["mapping_id"] for a in anchors]})

        graph = find_evidence_paths(self.repo, question, scenario_type, matters, selected_fields, service_id)
        emit(
            "find_evidence_paths",
            f"证据链包含 {len(graph['nodes'])} 个节点、{len(graph['edges'])} 条关系",
            {"missing_tables": missing_tables},
        )

        emit("build_data_service_card", "正在生成结构化数据服务卡", {})
        card = build_data_service_card(self.repo, scenario_type, interpretation, matters, selected_fields, anchors, service_id)
        if card is None:
            result = self._insufficient_result(question, interpretation, scenario_type, concepts, matters, missing_tables)
        else:
            resource_ids = list(dict.fromkeys(field["resource_id"] for field in selected_fields))
            resources = [self.repo.get_resource(resource_id) for resource_id in resource_ids]
            resources = [item for item in resources if item]
            evidence_ids = card.evidence_ids
            result = {
                "question_interpretation": interpretation.model_dump(),
                "scenario": self._scenario_payload(scenario_type, interpretation.boundary_classification),
                "matched_concepts": concepts,
                "matched_matters": card.matched_matters,
                "service_card": card.model_dump(),
                "evidence_chain": graph,
                "resources": resources,
                "join_anchors": card.model_dump()["join_anchors"],
                "business_confirmations": card.business_confirmations,
                "source_evidence": self.repo.get_evidence_many(evidence_ids, limit=80),
                "capability_boundary": card.limitations,
                "required_table_coverage": {
                    "found": [row["table_name"] for row in card.source_tables_and_fields],
                    "missing": missing_tables,
                },
                "data_provenance": {
                    "mode": "real_parsed_metadata",
                    "fixture_records": self.repo.processing_summary.get("fixture_records", 0),
                    "statistics": self.repo.processing_summary,
                    "missing_expected_archive": self.repo.processing_summary.get("missing_expected_archive", True),
                },
                "model_mode": "deterministic_fallback",
                "model_available": bool(self.settings.openai_api_key),
            }

        emit("fact_validation", "正在执行表、字段、关系和证据强校验", {})
        errors = validate_agent_result(self.repo, result)
        if errors:
            raise ValueError("；".join(errors[:20]))
        result["validation"] = {"passed": True, "errors": []}
        emit("fact_validation", "事实校验通过，未发现白名单外表字段或无证据关系", {"passed": True})
        return result

    @staticmethod
    def _classify_scenario(question: str, boundary: str) -> str:
        if boundary == "out_of_scope":
            return "out_of_scope_ranking"
        if boundary == "insufficient_evidence" and "资产" in question:
            return "project_asset_gap"
        if "养护" in question and any(token in question for token in ["规划", "项目库", "竣工", "全生命周期", "备案", "开工"]):
            return "maintenance_lifecycle"
        if any(token in question for token in ["资金", "补助", "拨付", "到位", "调剂", "月报"]):
            return "fund_supervision"
        return "insufficient_evidence"

    @staticmethod
    def _scenario_payload(scenario_type: str, boundary: str) -> dict[str, Any]:
        labels = {
            "fund_supervision": "公路项目省级补助资金使用监督",
            "maintenance_lifecycle": "养护工程全生命周期证据链",
            "project_asset_gap": "建设项目形成资产（当前证据不足）",
            "out_of_scope_ranking": "真实资金排名（超出当前数据边界）",
            "insufficient_evidence": "不足以确认",
        }
        return {
            "type": scenario_type,
            "name": labels[scenario_type],
            "boundary_classification": boundary,
            "decision": "拒绝生成真实排名" if scenario_type == "out_of_scope_ranking" else "元数据服务发现",
        }

    def _insufficient_result(
        self,
        question: str,
        interpretation: Any,
        scenario_type: str,
        concepts: list[dict],
        matters: list[dict],
        missing_tables: list[str],
    ) -> dict[str, Any]:
        return {
            "question_interpretation": interpretation.model_dump(),
            "scenario": self._scenario_payload(scenario_type, interpretation.boundary_classification),
            "matched_concepts": concepts,
            "matched_matters": matters,
            "service_card": None,
            "evidence_chain": {"nodes": [], "edges": []},
            "resources": [],
            "join_anchors": [],
            "business_confirmations": ["当前资料中未发现足以支持该问题的数据资源关系，请补充业务范围或原始材料"],
            "source_evidence": [],
            "capability_boundary": ["不足以确认：没有证据时系统不会生成系统、表、字段或业务结论"],
            "required_table_coverage": {"found": [], "missing": missing_tables},
            "data_provenance": {"mode": "real_parsed_metadata", "statistics": self.repo.processing_summary},
            "model_mode": "deterministic_fallback",
        }
