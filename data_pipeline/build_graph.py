from __future__ import annotations

import re

import yaml

from .common import GRAPH_DIR, stable_id, write_csv


ONTOLOGY = {
    "node_types": {
        "OrgUnit": "处室或单位",
        "Responsibility": "处室职责",
        "BusinessMatter": "业务事项",
        "Process": "业务流程",
        "ProcessNode": "流程节点",
        "Role": "用户角色",
        "System": "业务系统",
        "Module": "系统模块",
        "DataResource": "数据资源",
        "TableField": "表字段",
        "BusinessStage": "业务阶段",
        "EvidenceChunk": "证据片段",
    },
    "edge_types": {
        "HAS_RESPONSIBILITY": "处室拥有职责",
        "RESPONSIBLE_FOR": "处室主责事项",
        "PARTICIPATES_IN": "协同处室参与事项",
        "HAS_PROCESS": "事项包含流程",
        "HAS_NODE": "流程包含节点",
        "HANDLED_BY": "流程节点办理主体",
        "SUPPORTED_BY": "事项由系统支撑",
        "USES_SYSTEM_AT_STEP": "流程节点使用系统",
        "HAS_MODULE": "系统包含模块",
        "USES_DATA": "系统使用数据资源",
        "PRODUCES_DATA": "流程节点或事项产生数据资源",
        "CONSUMES_DATA": "流程节点或事项消费数据资源",
        "HAS_FIELD": "数据资源包含字段",
        "BELONGS_TO_STAGE": "事项、流程或节点属于业务阶段",
        "EVIDENCED_BY": "节点或关系由证据支撑",
    },
}

BUSINESS_STAGES = {
    "计划": ["规划", "计划", "年度", "项目库", "投资计划", "安排"],
    "申报": ["申报", "上报", "报送", "填报", "提交", "申请"],
    "审核": ["审核", "审查", "复核", "会签", "审定", "批复", "不通过", "退回", "许可"],
    "建设": ["建设", "施工", "工程", "开工", "进度", "质量", "安全", "项目管理"],
    "资金": ["资金", "财务", "预算", "补助", "拨付", "到位", "调度", "资产"],
    "绩效": ["绩效", "考核", "评价", "目标", "指标"],
    "验收": ["验收", "竣工", "交工", "备案"],
    "归档": ["归档", "档案", "存档"],
}


def build_graph(
    orgs: list[dict],
    matters: list[dict],
    processes: list[dict],
    process_nodes: list[dict],
    systems: list[dict],
    data_resources: list[dict],
    evidence: list[dict],
) -> dict[str, list[dict]]:
    nodes: dict[str, dict] = {}
    edges: dict[str, dict] = {}
    mappings: list[dict] = []

    def add_node(node_id: str, node_type: str, name: str, **props: str) -> None:
        if not node_id:
            return
        incoming = {"node_id": node_id, "node_type": node_type, "name": name, **props}
        if node_id not in nodes:
            nodes[node_id] = incoming
            return
        current = nodes[node_id]
        for key, value in incoming.items():
            if value and not current.get(key):
                current[key] = value

    def add_edge(source: str, target: str, edge_type: str, evidence_id: str = "", confidence: float = 0.8, **props: str) -> None:
        if not source or not target:
            return
        edge_id = stable_id("EDG", source, edge_type, target)
        edges[edge_id] = {
            "edge_id": edge_id,
            "source_id": source,
            "target_id": target,
            "edge_type": edge_type,
            "confidence": confidence,
            "evidence_id": evidence_id,
            **props,
        }
        if evidence_id:
            mappings.append({"graph_element_id": edge_id, "evidence_id": evidence_id, "element_type": "edge"})

    system_by_name = {s.get("system_name", ""): s.get("system_id", "") for s in systems}
    org_name_to_ids: dict[str, list[str]] = {}
    for org in orgs:
        org_name_to_ids.setdefault(org.get("org_name", ""), []).append(org.get("org_id", ""))

    resource_by_system: dict[str, list[dict]] = {}
    resource_seen_by_system: set[tuple[str, str]] = set()
    for item in data_resources:
        key = (item.get("system_id", ""), item.get("resource_id", ""))
        if not key[0] or not key[1] or key in resource_seen_by_system:
            continue
        resource_seen_by_system.add(key)
        resource_by_system.setdefault(key[0], []).append(item)

    process_by_id = {row.get("process_id", ""): row for row in processes}
    matter_by_id = {row.get("matter_id", ""): row for row in matters}

    for stage in BUSINESS_STAGES:
        add_node(stage_id(stage), "BusinessStage", stage, stage_label=stage)

    for org in orgs:
        add_node(org["org_id"], "OrgUnit", org["org_name"], parent_org=org.get("parent_org", ""))
        if org.get("responsibility_text"):
            resp_id = stable_id("RSP", org["org_id"], org.get("responsibility_text", "")[:160])
            add_node(resp_id, "Responsibility", org["responsibility_summary"], text=org.get("responsibility_text", ""))
            add_edge(org["org_id"], resp_id, "HAS_RESPONSIBILITY", org.get("evidence_id", ""), 0.8)

    for matter in matters:
        add_node(matter["matter_id"], "BusinessMatter", matter["matter_name"], domain=matter.get("domain", ""), matter_type=matter.get("matter_type", ""))
        add_edge(
            matter.get("org_id", ""),
            matter["matter_id"],
            "RESPONSIBLE_FOR",
            matter.get("evidence_id", ""),
            0.8,
            reason="标准事项表主责处室",
            inference_method="standard_table",
        )
        for co_org_id in split_multi(matter.get("co_org_ids", "")):
            add_edge(
                co_org_id,
                matter["matter_id"],
                "PARTICIPATES_IN",
                matter.get("evidence_id", ""),
                0.8,
                reason="标准事项表协同处室",
                inference_method="standard_table",
            )
        for inferred in infer_stages(
            name=matter.get("matter_name", ""),
            domain=matter.get("domain", ""),
            matter_type=matter.get("matter_type", ""),
            summary=matter.get("policy_basis", ""),
        ):
            add_edge(
                matter["matter_id"],
                stage_id(inferred["stage"]),
                "BELONGS_TO_STAGE",
                matter.get("evidence_id", ""),
                inferred["confidence"],
                reason=inferred["reason"],
                inference_method="stage_keyword_rule",
            )

        related_system_ids = set(split_multi(matter.get("related_system_ids", "")))
        explicit_related = False
        for system_name in split_multi(matter.get("related_system_names", "")):
            for sid in resolve_system_ids(system_name, systems):
                related_system_ids.add(sid)
                explicit_related = True
        inferred_ids = set(infer_system_ids(matter, systems))
        for sid in inferred_ids:
            related_system_ids.add(sid)
        matter["related_system_ids"] = "|".join(sorted(related_system_ids))
        for sid in related_system_ids:
            is_inferred = sid in inferred_ids and not explicit_related
            add_edge(
                matter["matter_id"],
                sid,
                "SUPPORTED_BY",
                matter.get("evidence_id", ""),
                0.6 if is_inferred else 0.8,
                reason="由事项字段显式关联" if not is_inferred else "由事项名称、领域和政策依据规则推断",
                inference_method="standard_table" if not is_inferred else "system_keyword_rule",
            )
            for resource, score in select_resources_for_text(
                " ".join([matter.get("matter_name", ""), matter.get("domain", ""), matter.get("matter_type", "")]),
                resource_by_system.get(sid, []),
                limit=3,
            ):
                confidence = 0.62 if score > 0 else 0.48
                add_edge(
                    matter["matter_id"],
                    resource.get("resource_id", ""),
                    "CONSUMES_DATA",
                    resource.get("evidence_id", matter.get("evidence_id", "")),
                    confidence,
                    reason="由事项-系统-资源关联推断数据消费",
                    inference_method="matter_system_resource_rule",
                )

    for process in processes:
        add_node(process["process_id"], "Process", process["process_name"], requires_review=process.get("requires_review", "否"))
        add_edge(
            process.get("matter_id", ""),
            process["process_id"],
            "HAS_PROCESS",
            process.get("evidence_id", ""),
            0.8,
            reason="标准流程表绑定事项",
            inference_method="standard_table",
        )
        for inferred in infer_stages(
            name=process.get("process_name", ""),
            summary=process.get("process_summary", ""),
            matter_type=matter_by_id.get(process.get("matter_id", ""), {}).get("matter_type", ""),
            domain=matter_by_id.get(process.get("matter_id", ""), {}).get("domain", ""),
        ):
            add_edge(
                process["process_id"],
                stage_id(inferred["stage"]),
                "BELONGS_TO_STAGE",
                process.get("evidence_id", ""),
                inferred["confidence"],
                reason=inferred["reason"],
                inference_method="stage_keyword_rule",
            )

    for node in process_nodes:
        add_node(
            node["node_id"],
            "ProcessNode",
            node["node_name"],
            order=str(node.get("node_order", "")),
            actor_role=node.get("actor_role", ""),
            actor_org=node.get("actor_org", ""),
        )
        add_edge(
            node.get("process_id", ""),
            node["node_id"],
            "HAS_NODE",
            node.get("evidence_id", ""),
            0.8,
            reason="标准流程节点表",
            inference_method="standard_table",
        )

        seen_actor_targets: set[str] = set()
        for actor_value, actor_source in ((node.get("actor_org", ""), "actor_org"), (node.get("actor_role", ""), "actor_role")):
            for actor in resolve_actor_targets(actor_value, actor_source, org_name_to_ids):
                if actor["id"] in seen_actor_targets:
                    continue
                seen_actor_targets.add(actor["id"])
                add_node(actor["id"], actor["type"], actor["name"], derived_from=actor.get("derived_from", ""))
                add_edge(
                    node["node_id"],
                    actor["id"],
                    "HANDLED_BY",
                    node.get("evidence_id", ""),
                    actor["confidence"],
                    actor_type=actor["type"],
                    reason=actor["reason"],
                    inference_method=actor["inference_method"],
                )
                process = process_by_id.get(node.get("process_id", ""), {})
                matter = matter_by_id.get(process.get("matter_id", ""), {})
                if actor["type"] == "OrgUnit" and matter and actor["id"] != matter.get("org_id", ""):
                    add_edge(
                        actor["id"],
                        matter.get("matter_id", ""),
                        "PARTICIPATES_IN",
                        node.get("evidence_id", ""),
                        0.64,
                        reason="由流程节点办理机构推断协同参与事项",
                        inference_method="process_actor_collaboration_rule",
                    )

        for inferred in infer_stages(
            name=node.get("node_name", ""),
            summary=" ".join([node.get("input_materials", ""), node.get("output_result", ""), node.get("rule_or_basis", "")]),
            matter_type=matter_by_id.get(process_by_id.get(node.get("process_id", ""), {}).get("matter_id", ""), {}).get("matter_type", ""),
            domain=matter_by_id.get(process_by_id.get(node.get("process_id", ""), {}).get("matter_id", ""), {}).get("domain", ""),
        ):
            add_edge(
                node["node_id"],
                stage_id(inferred["stage"]),
                "BELONGS_TO_STAGE",
                node.get("evidence_id", ""),
                inferred["confidence"],
                reason=inferred["reason"],
                inference_method="stage_keyword_rule",
            )

        node_system_ids: set[str] = set()
        for system_name in split_multi(node.get("related_system", "")):
            node_system_ids.update(resolve_system_ids(system_name, systems))
        node_text = " ".join(
            [
                node.get("node_name", ""),
                node.get("input_materials", ""),
                node.get("output_result", ""),
                node.get("rule_or_basis", ""),
            ]
        )
        for sid in node_system_ids:
            add_edge(
                node["node_id"],
                sid,
                "USES_SYSTEM_AT_STEP",
                node.get("evidence_id", ""),
                0.78,
                reason="流程节点 related_system 字段",
                inference_method="standard_table",
            )
            for resource, score in select_resources_for_text(node_text, resource_by_system.get(sid, []), limit=4):
                confidence = 0.68 if score > 0 else 0.5
                relation_types = data_relations_for_node(node)
                for relation_type in relation_types:
                    add_edge(
                        node["node_id"],
                        resource.get("resource_id", ""),
                        relation_type,
                        resource.get("evidence_id", node.get("evidence_id", "")),
                        confidence,
                        reason=f"由流程节点、支撑系统和资源目录推断{EDGE_VERB[relation_type]}",
                        inference_method="node_system_resource_rule",
                    )

    for system in systems:
        sid = system["system_id"]
        add_node(sid, "System", system["system_name"], business_scope=system.get("business_scope", ""))
        for module in split_multi(system.get("main_modules", "")):
            module_id = stable_id("MOD", sid, module)
            add_node(module_id, "Module", module)
            add_edge(sid, module_id, "HAS_MODULE", "", 0.7)

    resource_seen: set[str] = set()
    for item in data_resources:
        rid = item["resource_id"]
        if rid not in resource_seen:
            resource_seen.add(rid)
            add_node(
                rid,
                "DataResource",
                item.get("resource_name", ""),
                table_name=item.get("table_name", ""),
                business_category=item.get("business_category", ""),
                sensitivity_level=item.get("sensitivity_level", ""),
            )
            add_edge(
                item.get("system_id", ""),
                rid,
                "USES_DATA",
                item.get("evidence_id", ""),
                0.8,
                reason="资源目录绑定系统",
                inference_method="standard_table",
            )
        field_id = item.get("field_id", "")
        if field_id:
            add_node(field_id, "TableField", item.get("field_name", ""), field_comment=item.get("field_comment", ""), sensitivity_level=item.get("sensitivity_level", ""))
            add_edge(
                rid,
                field_id,
                "HAS_FIELD",
                item.get("evidence_id", ""),
                0.8,
                reason="资源目录字段明细",
                inference_method="standard_table",
            )

    for chunk in evidence:
        eid = chunk["evidence_id"]
        add_node(eid, "EvidenceChunk", eid, chunk_type=chunk.get("chunk_type", ""), confidentiality_level=chunk.get("confidentiality_level", ""))
        related = chunk.get("related_entity", "")
        if related and related in nodes:
            add_edge(related, eid, "EVIDENCED_BY", eid, 1.0)
            mappings.append({"graph_element_id": related, "evidence_id": eid, "element_type": "node"})

    ontology_path = GRAPH_DIR / "ontology.yaml"
    ontology_path.write_text(yaml.safe_dump(ONTOLOGY, allow_unicode=True, sort_keys=False), encoding="utf-8")
    write_csv(GRAPH_DIR / "graph_nodes.csv", list(nodes.values()))
    write_csv(GRAPH_DIR / "graph_edges.csv", list(edges.values()))
    write_csv(GRAPH_DIR / "graph_evidence_mapping.csv", mappings)
    return {"nodes": list(nodes.values()), "edges": list(edges.values()), "mappings": mappings}


def infer_system_ids(matter: dict, systems: list[dict]) -> list[str]:
    text = " ".join([matter.get("matter_name", ""), matter.get("domain", ""), matter.get("policy_basis", "")])
    rules = {
        "农村公路": ["农村公路"],
        "养护": ["养护综合监管", "建养业务"],
        "国省干线|建设|工程": ["国省干线", "建养业务"],
        "财务|资金|审计|绩效": ["财审", "资产管理"],
        "资产": ["资产管理"],
        "规划|计划|统计": ["建养业务", "农村公路"],
    }
    matched: list[str] = []
    for pattern, keys in rules.items():
        if re.search(pattern, text):
            for system in systems:
                name = system.get("system_name", "")
                if any(key in name for key in keys):
                    matched.append(system["system_id"])
    return matched


EDGE_VERB = {
    "PRODUCES_DATA": "数据产出",
    "CONSUMES_DATA": "数据消费",
}


def stage_id(stage: str) -> str:
    return stable_id("STG", stage)


def infer_stages(name: str = "", domain: str = "", matter_type: str = "", summary: str = "") -> list[dict]:
    fields = {
        "名称": name or "",
        "类型": matter_type or "",
        "领域": domain or "",
        "说明": summary or "",
    }
    results: list[dict] = []
    for stage, keywords in BUSINESS_STAGES.items():
        best_confidence = 0.0
        matched_field = ""
        matched_keyword = ""
        for field_name, text in fields.items():
            if not text:
                continue
            for keyword in keywords:
                if keyword in text:
                    confidence = 0.84 if field_name == "名称" else 0.72 if field_name in {"类型", "领域"} else 0.64
                    if confidence > best_confidence:
                        best_confidence = confidence
                        matched_field = field_name
                        matched_keyword = keyword
        if best_confidence:
            results.append(
                {
                    "stage": stage,
                    "confidence": best_confidence,
                    "reason": f"{matched_field}命中关键词“{matched_keyword}”",
                }
            )
    return sorted(results, key=lambda item: item["confidence"], reverse=True)[:3]


def split_multi(value: object) -> list[str]:
    text = str(value or "").strip()
    if not text:
        return []
    return [item.strip() for item in re.split(r"[|,，;；、\n]+", text) if item.strip()]


def resolve_system_ids(value: str, systems: list[dict]) -> list[str]:
    if not value:
        return []
    normalized = normalize_lookup(value)
    matched: list[str] = []
    for system in systems:
        name = system.get("system_name", "")
        alias = system.get("system_alias", "")
        candidates = {normalize_lookup(name), normalize_lookup(alias), normalize_lookup(name.replace("江西省", ""))}
        if normalized in candidates or any(candidate and (candidate in normalized or normalized in candidate) for candidate in candidates):
            matched.append(system.get("system_id", ""))
    return [item for item in matched if item]


def normalize_lookup(value: str) -> str:
    return re.sub(r"[\s（）()《》<>“”\"'、，,；;|/]+", "", value or "").lower()


def resolve_actor_targets(actor_text: str, source_field: str, org_name_to_ids: dict[str, list[str]]) -> list[dict]:
    targets: list[dict] = []
    for actor in split_actor_text(actor_text):
        for org_name, org_ids in org_name_to_ids.items():
            if org_name and org_name in actor:
                for org_id in org_ids:
                    targets.append(
                        {
                            "id": org_id,
                            "type": "OrgUnit",
                            "name": org_name,
                            "confidence": 0.82,
                            "reason": f"{source_field} 匹配标准处室“{org_name}”",
                            "inference_method": "actor_org_match",
                        }
                    )
                break
        else:
            if is_role_like(actor):
                targets.append(
                    {
                        "id": stable_id("ROL", actor),
                        "type": "Role",
                        "name": actor,
                        "confidence": 0.62,
                        "reason": f"{source_field} 识别为办理身份",
                        "inference_method": "actor_role_rule",
                    }
                )
            elif is_org_like(actor):
                targets.append(
                    {
                        "id": stable_id("ORG", actor),
                        "type": "OrgUnit",
                        "name": actor,
                        "confidence": 0.66,
                        "reason": f"{source_field} 识别为机构或部门",
                        "inference_method": "actor_org_rule",
                        "derived_from": "process_actor",
                    }
                )
    return targets


def split_actor_text(value: str) -> list[str]:
    text = str(value or "").strip()
    if not text:
        return []
    return [item.strip() for item in re.split(r"[/、，,；;]|\s+或\s+|\s+和\s+|\s+及\s+", text) if item.strip()]


def is_role_like(value: str) -> bool:
    return bool(re.search(r"经办|审核|领导|人员|用户|项目单位|项目用户|项目办|养护单位|责任单位", value or ""))


def is_org_like(value: str) -> bool:
    return bool(re.search(r"处|局|厅|中心|部门|主管部门|管理部门|管理单位", value or ""))


def select_resources_for_text(text: str, resources: list[dict], limit: int = 4) -> list[tuple[dict, float]]:
    if not resources:
        return []
    scored: list[tuple[float, dict]] = []
    tokens = meaningful_tokens(text)
    for resource in resources:
        resource_text = " ".join(
            [
                resource.get("resource_name", ""),
                resource.get("table_name", ""),
                resource.get("business_category", ""),
                resource.get("metric_definition", ""),
                resource.get("field_comment", ""),
            ]
        )
        score = sum(1.0 for token in tokens if token and token in resource_text)
        if resource.get("resource_name", "") and resource.get("resource_name", "") in text:
            score += 3.0
        scored.append((score, resource))
    positive = [(resource, score) for score, resource in sorted(scored, key=lambda item: item[0], reverse=True) if score > 0]
    if positive:
        return positive[:limit]
    return [(resource, 0.0) for resource in resources[: min(limit, 2)]]


def meaningful_tokens(text: str) -> list[str]:
    raw = re.split(r"[\s，,；;、。:：/（）()]+", text or "")
    tokens: list[str] = []
    for item in raw:
        item = item.strip()
        if len(item) >= 2:
            tokens.append(item)
        if len(item) >= 4:
            tokens.extend(item[i : i + 2] for i in range(0, len(item) - 1))
            tokens.extend(item[i : i + 3] for i in range(0, len(item) - 2))
    stop = {"流程", "事项", "工作", "进行", "相关", "系统", "数据", "项目"}
    result: list[str] = []
    seen: set[str] = set()
    for token in tokens:
        if token in stop or token in seen:
            continue
        result.append(token)
        seen.add(token)
    return result[:80]


def data_relations_for_node(node: dict) -> list[str]:
    text = " ".join([node.get("node_name", ""), node.get("input_materials", ""), node.get("output_result", "")])
    relations: list[str] = []
    if node.get("input_materials") or re.search(r"审核|复核|核实|查询|统计|分析|备案|考核|评价", text):
        relations.append("CONSUMES_DATA")
    if node.get("output_result") or re.search(r"填报|上报|提交|形成|下达|生成|汇总|录入|退回|报送|拨付", text):
        relations.append("PRODUCES_DATA")
    return relations or ["CONSUMES_DATA"]
