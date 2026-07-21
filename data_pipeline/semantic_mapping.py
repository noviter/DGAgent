from __future__ import annotations

import re
from collections import defaultdict

from data_pipeline.common import stable_id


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


def map_field_to_concepts(row: dict) -> list[dict]:
    """Return deterministic candidates derived only from parsed field metadata."""
    name = str(row.get("field_name", "") or "").strip()
    upper = name.upper()
    comment = str(row.get("field_comment", "") or "")
    table = str(row.get("table_name", "") or "")
    text = f"{name} {comment} {table}"
    candidates: list[tuple[str, str, float, bool]] = []

    def add(concept: str, reason: str, confidence: float = 0.82, cross_system: bool = True) -> None:
        candidates.append((concept, reason, confidence, cross_system))

    if upper == "XMBM" or "项目编码" in comment:
        add("ProjectCode", "字段名/说明明确为项目编码；跨系统仍需真实数据验证", 0.88, True)
    if upper in {"XMID", "PROJECTID", "PROJID"}:
        add("LocalProjectId", "字段名为系统内部项目 ID，禁止直接作为跨系统主键", 0.98, False)
    if upper in {"JHXDWH", "XDWH"} or "计划下达文号" in comment:
        add("PlanDocumentNumber", "字段名或说明指向计划下达文号", 0.9, True)
    if upper == "JHPC" or "计划批次" in comment:
        add("PlanBatch", "字段名或说明指向计划批次", 0.9, True)
    if upper in {"NF", "JHNF", "XDNF", "JHND", "GHNF", "YEAR", "YEARMONTH", "SBNF"} or re.search(r"年度|年份|年月", comment):
        add("Year", "字段名或说明指向年度/年月", 0.84, True)
    if re.search(r"XZQH|XZQHDM|XZQHBM|QXBM|AREACODE", upper) or "行政区划" in comment:
        add("AdministrativeDivision", "字段名或说明指向行政区划", 0.86, True)
    if upper == "LXBM" or "路线编码" in comment:
        add("RouteCode", "字段名或说明明确为路线编码", 0.9, True)
    if upper in {"QDZH", "STARTSTAKE"} or "起点桩号" in comment:
        add("StartStake", "字段名或说明指向起点桩号", 0.9, True)
    if upper in {"ZDZH", "ENDSTAKE"} or "终点桩号" in comment:
        add("EndStake", "字段名或说明指向终点桩号", 0.9, True)
    if upper == "QLBM" or "桥梁编码" in comment:
        add("BridgeCode", "字段名或说明明确为桥梁编码", 0.9, True)
    if upper == "SDBM" or "隧道编码" in comment:
        add("TunnelCode", "字段名或说明明确为隧道编码", 0.9, True)
    if upper == "GHID" or "规划项目ID" in comment.replace(" ", ""):
        add("PlanningProjectId", "字段名/说明指向规划项目 ID，仅在已核实流程内使用", 0.82, False)
    if upper == "NDJHID" or "年度计划ID" in comment.replace(" ", ""):
        add("AnnualPlanId", "字段名/说明指向年度计划 ID，仅在已核实流程内使用", 0.82, False)
    if upper in {"SHZT", "FLOWSTATUS", "XSBZT", "SSBZT", "SBZT", "AUDITSTATUS"} or re.search(r"审核状态|上报状态|审批状态", comment):
        add("AuditStatus", "字段名或说明指向审核/上报状态", 0.88, False)
    if upper == "THYY" or "退回原因" in comment:
        add("ReturnReason", "字段名或说明明确为退回原因", 0.94, False)
    if upper in {"XMZT", "JSZT", "GCZT", "ZT"} or re.search(r"项目状态|建设状态|工程状态", comment):
        add("ProjectStatus", "字段名或说明指向项目/建设状态", 0.82, False)
    if upper in {"MONEY", "BYWCTZ"} or "本月完成投资" in comment or "完成投资" in comment:
        add("MonthlyCompletedInvestment", "字段名/说明指向月报完成投资", 0.86, False)
    if "XM_ZJDW" in table.upper() and re.search(r"资金|到位|补助|车购税|省补|国补", text):
        add("FundsReceived", "资金到位资源中的资金字段", 0.82, False)
    if "XM_ZJBF" in table.upper() and re.search(r"资金|拨付|补助|车购税|省补|国补", text):
        add("FundsDisbursed", "资金拨付资源中的资金字段", 0.82, False)
    if "XM_ZJTJ" in table.upper() and re.search(r"资金|调剂|补助|车购税|省补|国补", text):
        add("FundAdjustment", "资金调剂资源中的项目/资金字段", 0.82, False)
    if re.search(r"资金来源|资金渠道|省补|国补|车购税|中央投资", comment):
        add("FundSource", "字段说明指向资金来源/渠道", 0.78, False)

    seen: set[str] = set()
    rows: list[dict] = []
    for concept, reason, confidence, cross_system in candidates:
        if concept in seen:
            continue
        seen.add(concept)
        rows.append(
            {
                "mapping_id": stable_id("MAP", row.get("field_id", ""), concept),
                "field_id": row.get("field_id", ""),
                "resource_id": row.get("resource_id", ""),
                "system_id": row.get("system_id", ""),
                "table_name": table,
                "field_name": name,
                "concept": concept,
                "concept_label": CONCEPT_LABELS[concept],
                "confidence_level": "B" if confidence < 0.95 else "A",
                "confidence": confidence,
                "reason": reason,
                "cross_system_candidate": "是" if cross_system else "否",
                "human_status": "pending" if confidence < 0.95 else "not_required",
                "evidence_id": row.get("evidence_id", ""),
            }
        )
    return rows


def build_semantic_mappings(data_resource_rows: list[dict]) -> list[dict]:
    result: list[dict] = []
    for row in data_resource_rows:
        result.extend(map_field_to_concepts(row))
    return result


def build_join_anchor_groups(mappings: list[dict]) -> list[dict]:
    groups: dict[str, list[dict]] = defaultdict(list)
    for row in mappings:
        if row.get("cross_system_candidate") == "是":
            groups[row["concept"]].append(row)

    anchors: list[dict] = []
    for concept, rows in groups.items():
        systems = {row.get("system_id", "") for row in rows}
        if len(systems) < 2:
            continue
        anchors.append(
            {
                "anchor_id": stable_id("ANC", concept),
                "concept": concept,
                "concept_label": CONCEPT_LABELS.get(concept, concept),
                "field_ids": "|".join(row["field_id"] for row in rows),
                "confidence_level": "B",
                "basis": "多个系统的真实目录字段映射到同一业务概念，尚未使用真实业务数据验证",
                "human_status": "pending",
                "evidence_ids": "|".join(dict.fromkeys(row.get("evidence_id", "") for row in rows if row.get("evidence_id"))),
            }
        )
    return anchors
