from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path
from typing import Any

import pandas as pd

from .common import (
    DATA_DIR,
    clean_text,
    classify_domain,
    classify_matter_type,
    normalize_name,
    sanitize_sensitive,
    sensitivity_level,
    split_list,
    split_process_steps,
    stable_id,
)


def _cell(row: pd.Series, name: str) -> str:
    if name not in row:
        return ""
    return clean_text(row.get(name))


def _first_cell(row: pd.Series, names: list[str]) -> str:
    """Return the first populated value across compatible workbook headers."""

    for name in names:
        value = _cell(row, name)
        if value:
            return value
    return ""


def _append_unique_text(existing: str, value: str) -> str:
    """Keep all responsibility clauses when one office spans several Excel blocks."""

    parts = [part for part in existing.split("\n") if part]
    if value and value not in parts:
        parts.append(value)
    return "\n".join(parts)


def parse_org_workbook(path: Path, source_id: str) -> dict[str, list[dict]]:
    orgs: dict[str, dict] = {}
    matters: dict[str, dict] = {}
    processes: dict[str, dict] = {}
    nodes: list[dict] = []
    evidence: list[dict] = []

    excel = pd.ExcelFile(path)
    for sheet_name in excel.sheet_names:
        df = pd.read_excel(path, sheet_name=sheet_name, dtype=str)
        df = df.dropna(how="all")
        if df.empty or "事项" not in df.columns:
            continue

        parent_from_sheet = sheet_name.split("-", 1)[1] if "-" in sheet_name else ""
        first_col = df.columns[0]
        for col in [first_col, "处室名称", "职责"]:
            if col in df.columns:
                with pd.option_context("future.no_silent_downcasting", True):
                    df[col] = df[col].ffill()

        for excel_idx, row in df.iterrows():
            matter_name = clean_text(row.get("事项"))
            if not matter_name:
                continue
            # The newest workbook uses “处室名称” as the first column.  It is
            # not the parent organization; in that layout the parent is encoded
            # by the worksheet name, e.g. “规划处-交通运输厅”.
            parent_org = parent_from_sheet if first_col == "处室名称" else clean_text(row.get(first_col)) or parent_from_sheet
            org_name = normalize_name(row.get("处室名称")) or normalize_name(sheet_name.split("-", 1)[0])
            responsibility = clean_text(row.get("职责"))
            function_type = clean_text(row.get("职能类型"))
            digitalized = clean_text(row.get("有没有数字化"))
            process_text = _first_cell(row, ["流程", "流程/待确认问题"])
            swimlane = clean_text(row.get("泳道图"))
            systems_text = clean_text(row.get("系统（标号）"))
            basis = clean_text(row.get("流程依据"))
            review_issue = _first_cell(row, ["人工验核是否存在问题", "待核验问题", "待核验的问题"])
            status = clean_text(row.get("状态"))

            row_number = int(excel_idx) + 2
            evidence_id = stable_id("EVD", source_id, sheet_name, row_number, matter_name)
            org_id = stable_id("ORG", parent_org, org_name)
            matter_id = stable_id("MAT", org_id, matter_name)
            # “两清一图”只有“有”表示权威数字化流程。无、缺失、待确认
            # 仍保留为事项属性，但绝不能生成 matter -> workflow 事实。
            authoritative_workflow = digitalized == "有" and bool(process_text) and not process_text.startswith("缺失")
            process_id = stable_id("PRO", matter_id, process_text[:120]) if authoritative_workflow else ""

            existing_org = orgs.get(org_id)
            if existing_org:
                merged_responsibility = _append_unique_text(existing_org["responsibility_text"], responsibility)
                existing_org["responsibility_text"] = merged_responsibility
                existing_org["responsibility_summary"] = merged_responsibility[:300]
            else:
                orgs[org_id] = {
                    "org_id": org_id,
                    "org_name": org_name,
                    "org_alias": "",
                    "parent_org": parent_org,
                    "responsibility_text": responsibility,
                    "responsibility_summary": responsibility[:300],
                    "evidence_id": evidence_id,
                }

            system_names = split_list(systems_text)
            matters[matter_id] = {
                "matter_id": matter_id,
                "matter_name": matter_name,
                "matter_alias": "",
                "domain": classify_domain(" ".join([matter_name, responsibility, parent_org])),
                "org_id": org_id,
                "co_org_ids": "",
                "matter_type": classify_matter_type(matter_name),
                "digitalized": digitalized,
                "raw_process_text": process_text,
                "related_system_names": "|".join(system_names),
                "related_system_ids": "",
                "process_id": process_id,
                "policy_basis": basis,
                "function_type": function_type,
                "review_status": status,
                "review_issue": review_issue,
                "evidence_id": evidence_id,
            }

            if process_id:
                processes[process_id] = {
                    "process_id": process_id,
                    "process_name": f"{matter_name}流程",
                    "matter_id": matter_id,
                    "process_summary": process_text,
                    "swimlane_file": swimlane if not swimlane.startswith("=") else "embedded_excel_image",
                    "process_version": "v1",
                    "evidence_id": evidence_id,
                    "requires_review": "是" if process_text.startswith("缺失") else "否",
                }
                for order, step in enumerate(split_process_steps(process_text), start=1):
                    node_id = stable_id("NOD", process_id, order, step[:60])
                    nodes.append(
                        {
                            "node_id": node_id,
                            "process_id": process_id,
                            "node_order": order,
                            "node_name": _node_name(step),
                            "actor_role": _guess_actor_role(step),
                            "actor_org": _guess_actor_org(step, org_name),
                            "input_materials": _extract_phrase(step, ["材料", "信息", "申请"]),
                            "output_result": _extract_phrase(step, ["形成", "结果", "确认", "反馈", "结束"]),
                            "related_system": systems_text,
                            "rule_or_basis": basis[:300],
                            "evidence_id": evidence_id,
                        }
                    )

            chunk_text = (
                f"处室：{parent_org}/{org_name}\n职责：{responsibility}\n"
                f"职能类型：{function_type}\n事项：{matter_name}\n是否数字化：{digitalized}\n"
                f"流程：{process_text}\n系统：{systems_text}\n依据：{basis}"
            )
            evidence.append(
                {
                    "evidence_id": evidence_id,
                    "source_id": source_id,
                    "chunk_type": "Excel行",
                    "chunk_text": sanitize_sensitive(chunk_text),
                    "page_or_sheet": sheet_name,
                    "row_number": row_number,
                    "related_entity": matter_id,
                    "confidentiality_level": sensitivity_level(chunk_text),
                    "embedding_id": stable_id("EMB", evidence_id),
                }
            )

    return {
        "orgs": list(orgs.values()),
        "matters": list(matters.values()),
        "processes": list(processes.values()),
        "process_nodes": nodes,
        "evidence": evidence,
    }


def parse_data_resource_catalog(path: Path, source_id: str) -> dict[str, list[dict]]:
    resources: list[dict] = []
    evidence: list[dict] = []
    systems: dict[str, dict] = {}

    excel = pd.ExcelFile(path)
    target_sheets = [s for s in excel.sheet_names if "枚举" not in s]
    for sheet_name in target_sheets:
        df = pd.read_excel(path, sheet_name=sheet_name, header=None, dtype=str)
        if df.shape[0] < 4 or df.shape[1] < 52:
            continue
        data = df.iloc[3:].copy()
        metadata_cols = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 21, 22, 23, 25, 26, 27, 30, 31, 32, 33, 34, 35, 36, 40, 42, 44, 60, 63, 64, 65]
        for col in metadata_cols:
            if col < data.shape[1]:
                with pd.option_context("future.no_silent_downcasting", True):
                    data.iloc[:, col] = data.iloc[:, col].ffill()

        for idx, row in data.iterrows():
            field_name = clean_text(row.iloc[46] if len(row) > 46 else "")
            if not field_name:
                continue

            resource_name = clean_text(row.iloc[0])
            source_system = clean_text(row.iloc[10])
            database_name = clean_text(row.iloc[11])
            table_name = clean_text(row.iloc[23])
            summary = clean_text(row.iloc[12])
            owner_org = normalize_name(row.iloc[25])
            update_frequency = clean_text(row.iloc[36] if len(row) > 36 else row.iloc[60] if len(row) > 60 else "")
            field_comment = clean_text(row.iloc[51] if len(row) > 51 else "")
            data_type = clean_text(row.iloc[47] if len(row) > 47 else "")
            data_length = clean_text(row.iloc[48] if len(row) > 48 else "")
            data_level = clean_text(row.iloc[32] if len(row) > 32 else "")
            province_sensitive_level = clean_text(row.iloc[63] if len(row) > 63 else "")
            ministry_level = clean_text(row.iloc[64] if len(row) > 64 else "")
            quality_weight = clean_text(row.iloc[67] if len(row) > 67 else "")
            business_category = clean_text(row.iloc[3] if len(row) > 3 else "")
            usage_requirements = clean_text(row.iloc[31] if len(row) > 31 else "")
            resource_data_level = clean_text(row.iloc[32] if len(row) > 32 else "")
            open_type = clean_text(row.iloc[40] if len(row) > 40 else "")
            open_condition = clean_text(row.iloc[41] if len(row) > 41 else "")
            sharing_type = clean_text(row.iloc[42] if len(row) > 42 else "")
            sharing_condition = clean_text(row.iloc[43] if len(row) > 43 else "")
            sharing_method = clean_text(row.iloc[44] if len(row) > 44 else "")
            authorized_operation = clean_text(row.iloc[45] if len(row) > 45 else "")
            field_sharing_type = clean_text(row.iloc[52] if len(row) > 52 else "")
            field_sharing_condition = clean_text(row.iloc[53] if len(row) > 53 else "")
            field_sharing_scope = clean_text(row.iloc[54] if len(row) > 54 else "")
            field_open_to_public = clean_text(row.iloc[58] if len(row) > 58 else "")
            field_open_condition = clean_text(row.iloc[59] if len(row) > 59 else "")
            field_open_type = clean_text(row.iloc[62] if len(row) > 62 else "")

            schema_name, physical_table_name = "", table_name
            if "." in table_name:
                schema_name, physical_table_name = table_name.split(".", 1)

            system_id = stable_id("SYS", source_system)
            resource_id = stable_id("RES", source_system, resource_name, table_name)
            field_id = stable_id("FLD", resource_id, field_name)
            row_number = int(idx) + 1
            evidence_id = stable_id("EVD", source_id, sheet_name, row_number, field_name)
            sens = sensitivity_level(field_name, field_comment, data_level, province_sensitive_level, ministry_level)

            systems[system_id] = {
                "system_id": system_id,
                "system_name": source_system,
                "system_alias": "",
                "business_scope": business_category,
                "main_modules": "",
                "user_roles": "领导|处室负责人|经办人员|数据治理人员|公众",
                "related_matters": "",
                "data_resource_ids": "",
                "document_ids": source_id,
                "confidentiality_level": "内部",
            }

            resources.append(
                {
                    "resource_id": resource_id,
                    "field_id": field_id,
                    "resource_name": resource_name,
                    "system_id": system_id,
                    "system_name": source_system,
                    "database_name": database_name,
                    "table_name": table_name,
                    "qualified_table_name": table_name,
                    "schema_name": schema_name,
                    "physical_table_name": physical_table_name,
                    "field_name": field_name,
                    "field_comment": field_comment,
                    "field_type": data_type,
                    "field_length": data_length,
                    "data_standard": data_level,
                    "metric_definition": summary,
                    "update_frequency": update_frequency,
                    "data_owner": owner_org,
                    "sensitivity_level": sens,
                    "quality_weight": quality_weight,
                    "business_category": business_category,
                    "usage_requirements": usage_requirements,
                    "resource_data_level": resource_data_level,
                    "open_type": open_type,
                    "open_condition": open_condition,
                    "sharing_type": sharing_type,
                    "sharing_condition": sharing_condition,
                    "sharing_method": sharing_method,
                    "authorized_operation": authorized_operation,
                    "field_sharing_type": field_sharing_type,
                    "field_sharing_condition": field_sharing_condition,
                    "field_sharing_scope": field_sharing_scope,
                    "field_open_to_public": field_open_to_public,
                    "field_open_condition": field_open_condition,
                    "field_open_type": field_open_type,
                    "evidence_id": evidence_id,
                }
            )

            chunk_text = (
                f"系统：{source_system}\n数据资源：{resource_name}\n表：{table_name}\n字段：{field_name}\n"
                f"字段说明：{field_comment}\n摘要：{summary}\n业务分类：{business_category}\n"
                f"数据分级：{data_level}\n更新周期：{update_frequency}\n所属机构：{owner_org}\n"
                f"目录共享：{sharing_type}（{sharing_condition}）\n目录开放：{open_type}（{open_condition}）\n"
                f"字段共享：{field_sharing_type}；是否向社会开放：{field_open_to_public}"
            )
            evidence.append(
                {
                    "evidence_id": evidence_id,
                    "source_id": source_id,
                    "chunk_type": "数据资源字段",
                    "chunk_text": sanitize_sensitive(chunk_text),
                    "page_or_sheet": sheet_name,
                    "row_number": row_number,
                    "related_entity": field_id,
                    "confidentiality_level": sens,
                    "embedding_id": stable_id("EMB", evidence_id),
                }
            )

    return {"systems": list(systems.values()), "data_resources": resources, "evidence": evidence}


def _node_name(step: str) -> str:
    match = re.search(r"【([^】]+)】", step)
    if match:
        return match.group(1)[:80]
    return re.split(r"[，,；;。]", step, maxsplit=1)[0][:80]


def _guess_actor_role(step: str) -> str:
    for role in ["领导", "经办人员", "处室负责人", "市级公路管理部门", "省级管理部门", "养护单位", "项目单位", "公众"]:
        if role in step:
            return role
    if "审核" in step or "复核" in step:
        return "审核人员"
    if "填报" in step or "提交" in step:
        return "经办人员"
    return ""


def _guess_actor_org(step: str, fallback_org: str) -> str:
    for org in ["农村公路处", "公路管理处", "财务审计处", "工程建设处", "基本建设监管处", "养护技术服务处", "规划处", "发展协调处"]:
        if org in step:
            return org
    if "市级" in step:
        return "市级公路管理部门"
    if "省级" in step:
        return fallback_org
    return ""


def _extract_phrase(step: str, markers: list[str]) -> str:
    for marker in markers:
        if marker in step:
            pos = step.find(marker)
            return step[max(0, pos - 20) : pos + 80]
    return ""


def enrich_system_catalog(systems: list[dict], data_resources: list[dict], matters: list[dict], source_inventory: list[dict]) -> list[dict]:
    by_system: dict[str, dict] = {s["system_id"]: dict(s) for s in systems if s.get("system_id")}
    resource_ids: dict[str, set[str]] = defaultdict(set)
    modules: dict[str, set[str]] = defaultdict(set)
    related_matters: dict[str, set[str]] = defaultdict(set)
    document_ids: dict[str, set[str]] = defaultdict(set)

    for item in data_resources:
        sid = item.get("system_id", "")
        if not sid:
            continue
        resource_ids[sid].add(item.get("resource_id", ""))
        module = infer_module(item.get("resource_name", ""), item.get("business_category", ""))
        if module:
            modules[sid].add(module)

    system_names = [(sid, s.get("system_name", "")) for sid, s in by_system.items()]
    for matter in matters:
        text = " ".join([matter.get("matter_name", ""), matter.get("domain", ""), matter.get("related_system_names", "")])
        for sid, system_name in system_names:
            if system_name and (system_name in text or _system_match(system_name, text)):
                related_matters[sid].add(matter.get("matter_id", ""))

    for src in source_inventory:
        related = src.get("related_system", "")
        for sid, system_name in system_names:
            if related and system_name and (related == system_name or system_name in related or related in system_name):
                document_ids[sid].add(src.get("source_id", ""))

    for sid, system in by_system.items():
        system["data_resource_ids"] = "|".join(sorted(x for x in resource_ids[sid] if x))
        system["main_modules"] = "|".join(sorted(modules[sid]))[:1000]
        system["related_matters"] = "|".join(sorted(x for x in related_matters[sid] if x))
        docs = set(split_list(system.get("document_ids", ""))) | document_ids[sid]
        system["document_ids"] = "|".join(sorted(x for x in docs if x))
        scopes = sorted({r.get("business_category", "") for r in data_resources if r.get("system_id") == sid and r.get("business_category")})
        if scopes:
            system["business_scope"] = "|".join(scopes[:8])
    return sorted(by_system.values(), key=lambda x: x.get("system_name", ""))


def infer_module(resource_name: str, business_category: str = "") -> str:
    text = f"{resource_name} {business_category}"
    rules = [
        ("项目|工程|建设|竣工|交工", "项目工程管理"),
        ("计划|规划|备案|建议", "计划备案管理"),
        ("资金|拨付|财审|资产|变更|下账", "资金资产管理"),
        ("养护|巡查|病害|路况", "养护运行管理"),
        ("桥|隧|路线|路段|地图|GPS|轨迹", "路网空间管理"),
        ("督查|事故|安全|信用|评价", "监管评价管理"),
        ("月报|进度|统计", "统计分析"),
        ("字典|用户|角色|配置", "系统管理"),
    ]
    for pattern, module in rules:
        if re.search(pattern, text):
            return module
    return business_category or "综合信息管理"


def _system_match(system_name: str, text: str) -> bool:
    keywords = {
        "江西省农村公路综合管理系统": ["农村公路", "危桥", "建制村"],
        "江西省公路养护综合监管系统": ["养护", "路况", "病害"],
        "江西省普通公路建养业务数据支撑系统": ["建养", "日常养护", "普通公路"],
        "江西省公路水路资产管理系统": ["资产", "公共基础设施"],
        "江西省普通公路财审管理系统": ["财审", "资金", "拨付"],
        "江西省普通国省干线公路建设项目管理系统": ["国省干线", "建设项目", "施工许可"],
    }
    return any(keyword in text for keyword in keywords.get(system_name, []))
