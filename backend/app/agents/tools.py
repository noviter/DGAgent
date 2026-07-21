from __future__ import annotations

import re
from collections import defaultdict
from typing import Any, Iterable

from backend.app.schemas.service import DataServiceCard, QuestionInterpretation
from backend.app.services.repository import KnowledgeRepository
from data_pipeline.common import stable_id


FUND_TABLES = [
    "GLCSGL.XM_ZJBF",
    "GLCSGL.XM_ZJDW",
    "GLCSGL.XM_ZJTJ",
    "GLCSGL.XM_ZT",
    "GONGLUJU.T_PROJECT",
    "GONGLUJU.T_PROJECT_PROGRESS",
    "GONGLUJU.XM_ZT_SJ",
    "GONGLUJU.T_JIAOGONG",
    "GONGLUJU.T_JUNGONG",
    "GLNCGL.XMGL_NCJCK",
    "GLNCGL.JHGL_NCGL",
    "GLNCGL.PLAN_ZJXD",
    "GLNCGL.GCGL_NCYB",
    "GLNCGL.GCGL_JGYS",
]

MAINTENANCE_TABLES = [
    "glyhjg.ghxmk_road",
    "glyhjg.ghxmk_bridge",
    "glyhjg.ghxmk_tunnel",
    "glyhjg.jh_road",
    "glyhjg.jh_bridge",
    "glyhjg.jh_tunnel",
    "glyhjg.ban_road",
    "glyhjg.ban_bridge",
    "glyhjg.ban_tunnel",
    "glyhjg.yhgc_kg",
    "glyhjg.yhgc_zj",
    "glyhjg.yhgc_wg",
    "glyhjg.yhgc_jg",
]

FUND_CONCEPTS = [
    "ProjectCode",
    "LocalProjectId",
    "PlanDocumentNumber",
    "PlanBatch",
    "Year",
    "AdministrativeDivision",
    "FundSource",
    "FundsReceived",
    "FundsDisbursed",
    "FundAdjustment",
    "MonthlyCompletedInvestment",
    "ProjectStatus",
    "AuditStatus",
    "ReturnReason",
]

MAINTENANCE_CONCEPTS = [
    "LocalProjectId",
    "PlanningProjectId",
    "AnnualPlanId",
    "Year",
    "RouteCode",
    "StartStake",
    "EndStake",
    "BridgeCode",
    "TunnelCode",
    "ProjectStatus",
    "AuditStatus",
]

CONCEPT_LABELS = {
    "ProjectCode": "项目编码",
    "LocalProjectId": "系统内部项目 ID",
    "PlanDocumentNumber": "计划下达文号",
    "PlanBatch": "计划批次",
    "Year": "年度",
    "AdministrativeDivision": "行政区划",
    "FundSource": "资金来源",
    "FundsReceived": "资金到位",
    "FundsDisbursed": "资金拨付",
    "FundAdjustment": "资金调剂",
    "MonthlyCompletedInvestment": "月报完成投资",
    "ProjectStatus": "项目建设状态",
    "AuditStatus": "审核状态",
    "ReturnReason": "退回原因",
    "RouteCode": "路线编码",
    "StartStake": "起点桩号",
    "EndStake": "终点桩号",
    "BridgeCode": "桥梁编码",
    "TunnelCode": "隧道编码",
    "PlanningProjectId": "规划项目 ID",
    "AnnualPlanId": "年度计划 ID",
}


def parse_business_question(question: str, target_user: str = "业务人员") -> QuestionInterpretation:
    text = question.strip()
    is_ranking = bool(re.search(r"最差|最好|排名|排行|第几|多少金额|资金异常|绩效结论", text))
    is_asset = "资产" in text and bool(re.search(r"形成|对应|关联|确认", text))
    if is_ranking:
        boundary = "out_of_scope"
    elif is_asset:
        boundary = "insufficient_evidence"
    else:
        boundary = "metadata_discovery"

    action = "发现并设计"
    for keyword in ["监督", "监管", "发现", "设计", "审核", "规划", "验收", "确认", "分析"]:
        if keyword in text:
            action = keyword
            break
    objects: list[str] = []
    object_rules = [
        ("公路项目", r"项目|工程"),
        ("省级补助资金", r"补助资金|资金|拨付|到位|调剂"),
        ("计划", r"计划|规划项目库|备案"),
        ("月报进度", r"月报|进度|完成投资"),
        ("资产", r"资产"),
        ("路线/桥梁/隧道", r"路线|路段|桥梁|隧道|养护"),
    ]
    for label, pattern in object_rules:
        if re.search(pattern, text):
            objects.append(label)
    if not objects:
        objects = ["公路业务对象"]

    scope: list[str] = []
    if re.search(r"农村公路|农路", text):
        scope.append("农村公路")
    if re.search(r"普通国省道|普通国省干线|国省干线|国省道", text):
        scope.append("普通国省道")
    if "养护" in text:
        scope.append("国省干线养护工程")

    return QuestionInterpretation(
        business_action=action,
        target_objects=objects,
        desired_result="发现所需元数据资源并生成有证据的数据服务设计",
        project_scope=scope,
        time_scope=_extract_time_scope(text),
        administrative_scope=_extract_admin_scope(text),
        target_user=target_user,
        boundary_classification=boundary,
    )


def match_ontology_concepts(question: str, interpretation: QuestionInterpretation) -> list[dict[str, str]]:
    text = question + " " + " ".join(interpretation.target_objects)
    concepts = FUND_CONCEPTS if re.search(r"资金|补助|拨付|到位|调剂|月报", text) else []
    if "养护" in text:
        concepts = MAINTENANCE_CONCEPTS
    if "资产" in text:
        concepts = ["ProjectCode", "LocalProjectId", "RouteCode"]
    return [{"id": concept, "label": CONCEPT_LABELS[concept]} for concept in concepts]


def find_business_matters(repo: KnowledgeRepository, question: str, scenario_type: str, limit: int = 6) -> list[dict]:
    if scenario_type in {"fund_supervision", "out_of_scope_ranking"}:
        keywords = ["补助资金", "使用管理情况监督", "资金的调度", "资金绩效目标", "农村公路建设计划"]
    elif scenario_type == "maintenance_lifecycle":
        keywords = ["养护工程项目备案", "养护工程", "年度计划", "竣工验收"]
    elif scenario_type == "project_asset_gap":
        keywords = ["公路基础设施国有资产", "竣工验收", "交工"]
    else:
        keywords = [question]

    scored: list[tuple[float, dict]] = []
    for matter in repo.matters:
        # Non-“有” items are retained but never returned as authoritative workflow matches.
        if matter.get("digitalized") != "有":
            continue
        haystack = " ".join(
            [matter.get("matter_name", ""), matter.get("domain", ""), matter.get("policy_basis", ""), matter.get("related_system_names", "")]
        )
        score = sum(8.0 if keyword in matter.get("matter_name", "") else 2.0 for keyword in keywords if keyword in haystack)
        score += sum(0.5 for token in _tokens(question) if token in haystack)
        if score > 0:
            item = dict(matter)
            item["match_score"] = round(score, 2)
            item["authoritative_workflow"] = bool(matter.get("process_id"))
            item["relationship"] = {
                "confidence_level": "A",
                "basis": "‘两清一图’原始行明确标记为‘有’",
                "evidence_ids": [matter.get("evidence_id", "")],
                "human_confirmation_status": "not_required",
            }
            scored.append((score, item))
    return [item for _, item in sorted(scored, key=lambda pair: pair[0], reverse=True)[:limit]]


def select_scenario_resources(repo: KnowledgeRepository, scenario_type: str) -> tuple[list[dict], list[str]]:
    if scenario_type in {"fund_supervision", "out_of_scope_ranking"}:
        requested = FUND_TABLES
    elif scenario_type == "maintenance_lifecycle":
        requested = MAINTENANCE_TABLES
    elif scenario_type == "project_asset_gap":
        requested = [
            "GONGLUJU.T_PROJECT",
            "GONGLUJU.T_JIAOGONG",
            "GONGLUJU.T_JUNGONG",
            "asset_jx.AS_INFRAST",
            "asset_jx.AS_INFRAST_CHANGE",
            "asset_jx.AS_INFRAST_LOG",
        ]
    else:
        requested = []
    existing_tables = repo.whitelist()["tables"]
    missing = [name for name in requested if name not in existing_tables]
    fields = repo.find_tables(name for name in requested if name in existing_tables)
    return fields, missing


def find_evidence_paths(
    repo: KnowledgeRepository,
    question: str,
    scenario_type: str,
    matters: list[dict],
    selected_fields: list[dict],
    service_id: str,
) -> dict[str, list[dict]]:
    nodes: dict[str, dict] = {}
    edges: dict[str, dict] = {}

    def node(node_id: str, node_type: str, label: str, evidence_id: str = "", **props: Any) -> None:
        nodes.setdefault(node_id, {"id": node_id, "type": node_type, "label": label, "evidence_id": evidence_id, "properties": props})

    def edge(source: str, target: str, relation: str, level: str, basis: str, evidence_ids: Iterable[str], confirmed: str = "not_required") -> None:
        ids = [value for value in dict.fromkeys(evidence_ids) if value]
        if not ids:
            return
        edge_id = stable_id("GED", source, relation, target)
        edges.setdefault(
            edge_id,
            {
                "id": edge_id,
                "source": source,
                "target": target,
                "relation": relation,
                "confidence_level": level,
                "basis": basis,
                "evidence_ids": ids,
                "human_confirmation_status": confirmed,
                "line_style": "solid" if level == "A" else "dashed",
            },
        )

    question_id = stable_id("QUE", question)
    scenario_id = stable_id("SCN", scenario_type)
    node(question_id, "BusinessQuestion", question)
    scenario_label = {
        "fund_supervision": "公路项目省级补助资金使用监督",
        "maintenance_lifecycle": "养护工程全生命周期",
        "project_asset_gap": "建设项目形成资产（证据不足）",
        "out_of_scope_ranking": "资金使用排名（超出元数据边界）",
    }.get(scenario_type, "不足以确认")
    first_evidence = next((field.get("evidence_id", "") for field in selected_fields if field.get("evidence_id")), "")
    node(scenario_id, "Scenario", scenario_label, first_evidence)
    if first_evidence:
        edge(question_id, scenario_id, "questionClassifiedAsScenario", "B", "确定性规则识别业务动作和对象", [first_evidence], "pending")

    for matter in matters:
        matter_id = matter["matter_id"]
        node(matter_id, "BusinessMatter", matter.get("matter_name", ""), matter.get("evidence_id", ""), digital_status="有")
        edge(scenario_id, matter_id, "questionMatchesMatter", "A", "‘两清一图’已确认数字化事项与问题语义匹配", [matter.get("evidence_id", "")])
        process_id = matter.get("process_id", "")
        if process_id and process_id in repo.process_by_id:
            process = repo.process_by_id[process_id]
            node(process_id, "Workflow", process.get("process_name", ""), process.get("evidence_id", ""))
            edge(matter_id, process_id, "matterHasWorkflow", "A", "事项原始行数字化状态为‘有’且含流程文本", [process.get("evidence_id", "")])
            for process_node in repo.process_nodes_by_process_id.get(process_id, []):
                node(
                    process_node["node_id"],
                    "ProcessNode",
                    process_node.get("node_name", ""),
                    process_node.get("evidence_id", ""),
                    actor_role=process_node.get("actor_role", ""),
                    actor_org=process_node.get("actor_org", ""),
                )
                edge(process_id, process_node["node_id"], "workflowHasNode", "A", "流程文本解析出的顺序节点", [process_node.get("evidence_id", "")])

    resources: dict[str, dict] = {}
    systems: dict[str, dict] = {}
    tables: dict[str, dict] = {}
    for field in selected_fields:
        resources.setdefault(field["resource_id"], field)
        systems.setdefault(field["system_id"], field)
        tables.setdefault(field["table_name"], field)
    for system_id, row in systems.items():
        node(system_id, "InformationSystem", row.get("system_name", ""), row.get("evidence_id", ""))
    for resource_id, row in resources.items():
        node(resource_id, "DataResource", row.get("resource_name", ""), row.get("evidence_id", ""), table_name=row.get("table_name", ""))
        edge(row["system_id"], resource_id, "systemContainsResource", "A", "数据资源目录明确记录来源系统", [row.get("evidence_id", "")])
        edge(scenario_id, resource_id, "scenarioRequiresResource", "B", "资源的表字段覆盖场景所需业务概念", [row.get("evidence_id", "")], "pending")
    for table_name, row in tables.items():
        table_id = stable_id("TBL", row["system_id"], table_name)
        node(table_id, "DataTable", table_name, row.get("evidence_id", ""))
        edge(row["resource_id"], table_id, "resourceImplementedByTable", "A", "数据资源目录明确记录物理表", [row.get("evidence_id", "")])

    relevant_fields = _representative_fields(repo, selected_fields, per_table=5)
    for field in relevant_fields:
        table_id = stable_id("TBL", field["system_id"], field["table_name"])
        node(field["field_id"], "DataField", field.get("field_name", ""), field.get("evidence_id", ""), comment=field.get("field_comment", ""))
        edge(table_id, field["field_id"], "tableContainsField", "A", "数据资源目录字段行", [field.get("evidence_id", "")])
        for mapping in repo.mappings_by_field_id.get(field["field_id"], [])[:2]:
            concept_id = f"concept:{mapping['concept']}"
            node(concept_id, "BusinessConcept", mapping.get("concept_label", mapping["concept"]), mapping.get("evidence_id", ""))
            edge(
                field["field_id"],
                concept_id,
                "fieldMapsToConcept",
                mapping.get("confidence_level", "B"),
                mapping.get("reason", "字段语义候选映射"),
                [mapping.get("evidence_id", "")],
                mapping.get("human_status", "pending"),
            )

    node(service_id, "DataService", "候选数据服务卡", first_evidence)
    for resource_id, row in resources.items():
        edge(resource_id, service_id, "claimSupportedByEvidence", "A", "服务来源资源由目录白名单校验", [row.get("evidence_id", "")])
    return {"nodes": list(nodes.values()), "edges": list(edges.values())}


def find_join_anchors(repo: KnowledgeRepository, selected_fields: list[dict], concepts: Iterable[str]) -> list[dict]:
    selected_ids = {field["field_id"] for field in selected_fields}
    allowed_concepts = set(concepts)
    grouped: dict[str, list[dict]] = defaultdict(list)
    for mapping in repo.semantic_mappings:
        if mapping.get("field_id") in selected_ids and mapping.get("concept") in allowed_concepts:
            grouped[mapping["concept"]].append(mapping)

    anchors: list[dict] = []
    for concept, mappings in grouped.items():
        fields = [_source_field(repo, mapping) for mapping in mappings if repo.field_by_id.get(mapping.get("field_id", ""))]
        systems = {repo.field_by_id[mapping["field_id"]].get("system_id", "") for mapping in mappings if mapping["field_id"] in repo.field_by_id}
        cross_system_allowed = concept not in {"LocalProjectId", "PlanningProjectId", "AnnualPlanId"}
        if cross_system_allowed and len(systems) < 2:
            continue
        if not cross_system_allowed and not fields:
            continue
        evidence_ids = [field["evidence_id"] for field in fields if field.get("evidence_id")]
        reason = (
            "多个系统的目录字段都明确指向同一业务概念，但尚未通过真实数据验证"
            if cross_system_allowed
            else "该类字段是系统内部 ID，只能用于已确认的系统内关系，禁止直接作为跨系统主键"
        )
        anchors.append(
            {
                "mapping_id": stable_id("ANC", concept, *sorted(field["field_id"] for field in fields)),
                "concept": concept,
                "concept_label": CONCEPT_LABELS.get(concept, concept),
                "fields": fields[:30],
                "confidence_level": "B" if cross_system_allowed else "A",
                "reason": reason,
                "evidence_ids": list(dict.fromkeys(evidence_ids)),
                "human_confirmation_status": "pending" if cross_system_allowed else "not_required",
                "cross_system_allowed": cross_system_allowed,
            }
        )
    return anchors


def build_data_service_card(
    repo: KnowledgeRepository,
    scenario_type: str,
    interpretation: QuestionInterpretation,
    matters: list[dict],
    selected_fields: list[dict],
    anchors: list[dict],
    service_id: str,
) -> DataServiceCard | None:
    if not selected_fields:
        return None
    concepts = FUND_CONCEPTS if scenario_type in {"fund_supervision", "out_of_scope_ranking"} else MAINTENANCE_CONCEPTS
    if scenario_type == "project_asset_gap":
        concepts = ["ProjectCode", "LocalProjectId", "RouteCode"]
    selected_tables = {field["table_name"] for field in selected_fields}
    concept_fields = {concept: repo.fields_for_concepts([concept], selected_tables) for concept in concepts}

    if scenario_type in {"fund_supervision", "out_of_scope_ranking"}:
        input_concepts = ["ProjectCode", "PlanDocumentNumber", "Year", "AdministrativeDivision"]
        output_concepts = concepts
        service_name = "公路项目省级补助资金使用监督元数据服务"
        goal = "发现项目、计划、资金、月报、建设状态和审核元数据，形成可申请的数据服务设计"
        objects = ["公路项目", "项目计划", "补助资金", "月报进度", "审核流程"]
    elif scenario_type == "maintenance_lifecycle":
        input_concepts = ["LocalProjectId", "RouteCode", "BridgeCode", "TunnelCode", "Year"]
        output_concepts = concepts
        service_name = "国省干线养护工程全生命周期元数据服务"
        goal = "发现规划项目库—年度建议计划—备案—开工—在建—完工—竣工的数据资源和候选关联"
        objects = ["养护工程", "路线", "桥梁", "隧道", "年度计划"]
    else:
        input_concepts = ["ProjectCode", "LocalProjectId", "RouteCode"]
        output_concepts = concepts
        service_name = "建设项目与资产形成依据发现服务（证据不足）"
        goal = "展示项目交竣工与资产资源，并明确当前元数据无法确认直接项目—资产关系"
        objects = ["建设项目", "交竣工", "基础设施资产"]

    inputs = []
    for concept in input_concepts:
        fields = [_field_payload(row, concept) for row in concept_fields.get(concept, [])[:20]]
        if fields:
            inputs.append({"name": CONCEPT_LABELS[concept], "business_concept": concept, "required": concept in {"ProjectCode", "LocalProjectId"}, "candidate_fields": fields})
    outputs = []
    for concept in output_concepts:
        rows = concept_fields.get(concept, [])
        if not rows:
            continue
        outputs.append(
            {
                "name": CONCEPT_LABELS[concept],
                "business_concept": concept,
                "source_resources": list(dict.fromkeys(row["resource_id"] for row in rows)),
                "source_fields": [_field_payload(row, concept) for row in rows[:30]],
            }
        )
    # Asset-gap metadata can lack a cross-system input; keep a real system-local ID input.
    if not inputs:
        representative = selected_fields[0]
        inputs.append(
            {
                "name": "系统内查询标识",
                "business_concept": "LocalProjectId",
                "required": True,
                "candidate_fields": [_field_payload(representative, "LocalProjectId")],
            }
        )
    if not outputs:
        representative = selected_fields[0]
        outputs.append(
            {
                "name": "来源元数据",
                "business_concept": "MetadataEvidence",
                "source_resources": [representative["resource_id"]],
                "source_fields": [_field_payload(representative, "")],
            }
        )

    resources_by_id: dict[str, dict] = {}
    systems_by_id: dict[str, dict] = {}
    tables: dict[str, list[dict]] = defaultdict(list)
    for row in selected_fields:
        resources_by_id.setdefault(row["resource_id"], row)
        systems_by_id.setdefault(row["system_id"], row)
        tables[row["table_name"]].append(row)
    source_resources = [_resource_payload(row) for row in resources_by_id.values()]
    source_systems = [
        {"system_id": system_id, "system_name": row.get("system_name", ""), "evidence_id": row.get("evidence_id", "")}
        for system_id, row in systems_by_id.items()
    ]
    source_tables = []
    for table_name, rows in tables.items():
        representative = rows[0]
        source_tables.append(
            {
                "table_name": table_name,
                "resource_id": representative["resource_id"],
                "resource_name": representative.get("resource_name", ""),
                "fields": [_field_payload(row, _first_concept(repo, row["field_id"])) for row in _representative_fields(repo, rows, per_table=12)],
                "evidence_ids": list(dict.fromkeys(row.get("evidence_id", "") for row in rows if row.get("evidence_id"))),
            }
        )

    frequencies = list(dict.fromkeys(row.get("update_frequency", "") for row in resources_by_id.values() if row.get("update_frequency")))
    sharing = list(
        dict.fromkeys(
            f"{row.get('sharing_type') or '未标注'}：{row.get('sharing_condition') or row.get('usage_requirements') or '需依申请审批'}"
            for row in resources_by_id.values()
        )
    )
    opening = list(
        dict.fromkeys(
            f"{row.get('open_type') or '未标注'}：{row.get('open_condition') or '以目录审批结果为准'}"
            for row in resources_by_id.values()
        )
    )
    confirmations = _confirmations(scenario_type)
    limitations = [
        "当前仅使用元数据、流程和关系证据，不连接真实生产明细数据",
        "不提供真实金额、进度、风险、绩效结论或地市排名",
        "B/C 级关系仅为候选，必须经过业务或真实数据验证",
        "同名表按来源系统分别管理，默认不合并",
    ]
    if scenario_type == "project_asset_gap":
        limitations.insert(0, "不足以确认：现有元数据未提供稳定的项目编码—资产 ID 直接关系")
    if scenario_type == "out_of_scope_ranking":
        limitations.insert(0, "已拒绝生成‘哪个地市资金使用最差’排名：当前没有真实金额、统计口径和完整时间范围数据")

    evidence_ids = list(
        dict.fromkeys(
            [matter.get("evidence_id", "") for matter in matters]
            + [row.get("evidence_id", "") for row in selected_fields]
            + [evidence for anchor in anchors for evidence in anchor.get("evidence_ids", [])]
        )
    )
    card = DataServiceCard(
        id=service_id,
        service_name=service_name,
        target_users=list(dict.fromkeys([interpretation.target_user, "数据治理人员", "系统开发人员"])),
        business_goal=goal,
        business_objects=objects,
        matched_matters=[_matter_payload(row, repo) for row in matters],
        inputs=inputs,
        outputs=outputs,
        source_systems=source_systems,
        source_resources=source_resources,
        source_tables_and_fields=source_tables,
        join_anchors=anchors,
        relationship_confidence_levels=list(dict.fromkeys(anchor["confidence_level"] for anchor in anchors)) or ["A"],
        workflow_evidence=_workflow_payload(repo, matters),
        update_frequency=frequencies or ["以来源目录为准"],
        sharing_constraints=sharing,
        open_constraints=opening,
        security_constraints=[
            "服务设计不等于数据开放，调用前必须完成审批、授权和安全审查",
            "字段级是否向社会开放以原始目录标识为准",
            "不得在日志、导出或模型上下文中暴露密钥、账号或连接串",
        ],
        business_confirmations=confirmations,
        limitations=limitations,
        evidence_ids=[value for value in evidence_ids if value],
    )
    return card


def validate_agent_result(repo: KnowledgeRepository, result: dict) -> list[str]:
    card = result.get("service_card") or {}
    systems = [row.get("system_name", "") for row in card.get("source_systems", [])]
    resource_ids = [row.get("resource_id", "") for row in card.get("source_resources", [])]
    fields = [field for table in card.get("source_tables_and_fields", []) for field in table.get("fields", [])]
    errors = repo.validate_facts(systems, resource_ids, fields)
    known_tables = repo.whitelist()["tables"]
    for table in card.get("source_tables_and_fields", []):
        if table.get("table_name") not in known_tables:
            errors.append(f"表不在图谱白名单：{table.get('table_name', '')}")
    for edge in result.get("evidence_chain", {}).get("edges", []):
        if not edge.get("evidence_ids"):
            errors.append(f"关系缺少证据：{edge.get('id', '')}")
        if edge.get("confidence_level") in {"B", "C"} and edge.get("human_confirmation_status") == "confirmed":
            errors.append(f"候选关系被错误标为已确认：{edge.get('id', '')}")
    for node in result.get("evidence_chain", {}).get("nodes", []):
        if node.get("type") in {"InformationSystem", "DataResource", "DataTable", "DataField"} and not node.get("evidence_id"):
            errors.append(f"事实节点缺少证据：{node.get('id', '')}")
    return errors


def _source_field(repo: KnowledgeRepository, mapping: dict) -> dict:
    field = repo.field_by_id[mapping["field_id"]]
    return _field_payload(field, mapping.get("concept", ""), mapping.get("concept_label", ""))


def _field_payload(row: dict, concept: str = "", concept_label: str = "") -> dict:
    return {
        "field_id": row.get("field_id", ""),
        "table_name": row.get("table_name", ""),
        "field_name": row.get("field_name", ""),
        "field_comment": row.get("field_comment", ""),
        "concept": concept,
        "concept_label": concept_label or CONCEPT_LABELS.get(concept, concept),
        "evidence_id": row.get("evidence_id", ""),
    }


def _resource_payload(row: dict) -> dict:
    return {
        "resource_id": row.get("resource_id", ""),
        "resource_name": row.get("resource_name", ""),
        "system_id": row.get("system_id", ""),
        "system_name": row.get("system_name", ""),
        "table_name": row.get("table_name", ""),
        "update_frequency": row.get("update_frequency", ""),
        "sharing_type": row.get("sharing_type", ""),
        "sharing_condition": row.get("sharing_condition", ""),
        "open_type": row.get("open_type", ""),
        "open_condition": row.get("open_condition", ""),
        "authorized_operation": row.get("authorized_operation", ""),
        "usage_requirements": row.get("usage_requirements", ""),
        "evidence_id": row.get("evidence_id", ""),
    }


def _matter_payload(row: dict, repo: KnowledgeRepository) -> dict:
    org = repo.org_by_id.get(row.get("org_id", ""), {})
    return {
        "matter_id": row.get("matter_id", ""),
        "matter_name": row.get("matter_name", ""),
        "department": org.get("org_name", ""),
        "digital_status": row.get("digitalized", ""),
        "workflow_id": row.get("process_id", ""),
        "evidence_id": row.get("evidence_id", ""),
        "confidence_level": "A",
    }


def _workflow_payload(repo: KnowledgeRepository, matters: list[dict]) -> list[dict]:
    result = []
    for matter in matters:
        process_id = matter.get("process_id", "")
        process = repo.process_by_id.get(process_id)
        if not process:
            continue
        result.append(
            {
                "workflow_id": process_id,
                "workflow_name": process.get("process_name", ""),
                "summary": process.get("process_summary", ""),
                "nodes": repo.process_nodes_by_process_id.get(process_id, []),
                "confidence_level": "A",
                "evidence_id": process.get("evidence_id", ""),
            }
        )
    return result


def _representative_fields(repo: KnowledgeRepository, rows: list[dict], per_table: int = 6) -> list[dict]:
    by_table: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        by_table[row.get("table_name", "")].append(row)
    result: list[dict] = []
    for table_rows in by_table.values():
        mapped = [row for row in table_rows if repo.mappings_by_field_id.get(row.get("field_id", ""))]
        fallback = [row for row in table_rows if row not in mapped]
        result.extend((mapped + fallback)[:per_table])
    return result


def _first_concept(repo: KnowledgeRepository, field_id: str) -> str:
    mappings = repo.mappings_by_field_id.get(field_id, [])
    return mappings[0].get("concept", "") if mappings else ""


def _confirmations(scenario_type: str) -> list[str]:
    if scenario_type in {"fund_supervision", "out_of_scope_ranking"}:
        return [
            "确认财审系统 XMBM 与普通国省干线 T_PROJECT.xmbm 是否采用同一编码体系",
            "确认财审系统 XMBM 与农村公路 JHGL_NCGL.XMBM 是否采用同一编码体系",
            "确认计划下达文号在财审与农村公路系统中是否保持完全一致",
            "确认 GLQXMBM/TRXMBM/THXMBM 的编码演变含义",
            "确认 GCGL_NCYB.XMID 的具体系统内目标表；不得将其当作跨系统主键",
        ]
    if scenario_type == "maintenance_lifecycle":
        return [
            "确认 ghxmk_*.ndjhid 指向的年度计划表及主键",
            "确认 ban_*.ghid 是否稳定指向规划项目库记录",
            "确认 yhgc_*.xmid 指向备案项目还是统一项目主表",
            "确认路、桥、隧是否共用统一养护工程项目主表",
        ]
    return [
        "确认资产主表是否存在未进入当前资源目录的项目编码或来源业务 ID",
        "确认资产登记是否记录建设项目、养护项目或交竣工依据",
        "确认路线、桥梁、隧道编码与资产记录的关联规则",
    ]


def _extract_time_scope(text: str) -> str | None:
    match = re.search(r"(20\d{2}年|今年|本年度|近\d+年)", text)
    return match.group(1) if match else None


def _extract_admin_scope(text: str) -> str | None:
    match = re.search(r"([\u4e00-\u9fa5]{2,8}(?:市|县|区))", text)
    return match.group(1) if match else None


def _tokens(text: str) -> list[str]:
    words = re.split(r"[\s，。；、？！,.!?()（）]+", text)
    return [word for word in words if len(word) >= 2]
