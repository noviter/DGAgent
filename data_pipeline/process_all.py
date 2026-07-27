from __future__ import annotations

import sys
from pathlib import Path

try:
    from dotenv import load_dotenv
except Exception:  # pragma: no cover
    load_dotenv = None

if __package__ is None or __package__ == "":
    sys.path.append(str(Path(__file__).resolve().parents[1]))

from data_pipeline.build_embeddings import build_local_index
from data_pipeline.build_graph import build_graph
from data_pipeline.common import (
    DATA_DIR,
    PROCESSED_DIR,
    STANDARD_DIR,
    clean_text,
    ensure_dirs,
    iter_source_files,
    stable_id,
    write_csv,
    write_json,
    write_jsonl,
)
from data_pipeline.parse_docx import parse_docx_chunks
from data_pipeline.parse_drawio import map_swimlane_diagrams, parse_drawio_file
from data_pipeline.parse_excel import enrich_system_catalog, parse_data_resource_catalog, parse_org_workbook
from data_pipeline.parse_pdf import parse_pdf_chunks
from data_pipeline.rdf_builder import build_rdf_graph, serialize_and_validate
from data_pipeline.semantic_mapping import build_join_anchor_groups, build_semantic_mappings


def main() -> None:
    if load_dotenv:
        load_dotenv()
    ensure_dirs()

    source_inventory: list[dict] = []
    source_id_by_path: dict[Path, str] = {}
    parse_notes: list[dict] = []

    for path in iter_source_files():
        source_id = stable_id("SRC", str(path.relative_to(DATA_DIR)))
        source_id_by_path[path] = source_id
        source_inventory.append(build_source_inventory_row(path, source_id))

    print(f"[inventory] discovered {len(source_inventory)} source material files", flush=True)

    org_rows: list[dict] = []
    matter_rows: list[dict] = []
    process_rows: list[dict] = []
    process_node_rows: list[dict] = []
    system_rows: list[dict] = []
    data_resource_rows: list[dict] = []
    swimlane_rows: list[dict] = []
    swimlane_lane_rows: list[dict] = []
    swimlane_node_rows: list[dict] = []
    swimlane_edge_rows: list[dict] = []
    evidence_rows: list[dict] = []

    total_sources = len(source_id_by_path)
    for index, (path, source_id) in enumerate(source_id_by_path.items(), start=1):
        suffix = path.suffix.lower()
        print(f"[parse {index}/{total_sources}] {path.relative_to(DATA_DIR)}", flush=True)
        try:
            if path.name.endswith("处室梳理表格.xlsx"):
                parsed = parse_org_workbook(path, source_id)
                org_rows.extend(parsed["orgs"])
                matter_rows.extend(parsed["matters"])
                process_rows.extend(parsed["processes"])
                process_node_rows.extend(parsed["process_nodes"])
                evidence_rows.extend(parsed["evidence"])
                mark_status(source_inventory, source_id, "已解析")
            elif suffix == ".xls" and "数据资源目录" in path.name:
                parsed = parse_data_resource_catalog(path, source_id)
                system_rows.extend(parsed["systems"])
                data_resource_rows.extend(parsed["data_resources"])
                evidence_rows.extend(parsed["evidence"])
                mark_status(source_inventory, source_id, "已解析")
            elif suffix == ".docx":
                chunks = parse_docx_chunks(path, source_id)
                evidence_rows.extend(chunks)
                mark_status(source_inventory, source_id, "已解析")
            elif suffix == ".pdf":
                chunks, meta = parse_pdf_chunks(path, source_id)
                evidence_rows.extend(chunks)
                parse_notes.append({"source_id": source_id, "source_name": path.name, **meta})
                mark_status(source_inventory, source_id, "已解析" if chunks else "需人工处理")
            elif suffix == ".drawio":
                if path.name == "泳道图（总）.drawio":
                    # The total file is a navigation/export aggregate of the
                    # department files.  Keeping it in the inventory but not
                    # indexing it avoids doubling every workflow page.
                    mark_status(source_inventory, source_id, "汇总校验")
                    parse_notes.append({"source_id": source_id, "source_name": path.name, "parse_note": "部门泳道图汇总文件，不重复入库"})
                else:
                    parsed = parse_drawio_file(path, source_id)
                    swimlane_rows.extend(parsed["diagrams"])
                    swimlane_lane_rows.extend(parsed["lanes"])
                    swimlane_node_rows.extend(parsed["nodes"])
                    swimlane_edge_rows.extend(parsed["edges"])
                    evidence_rows.extend(parsed["evidence"])
                    mark_status(source_inventory, source_id, "已解析")
            elif suffix == ".doc":
                mark_status(source_inventory, source_id, "需人工处理")
                parse_notes.append({"source_id": source_id, "source_name": path.name, "parse_note": "旧版 .doc 文件已登记，MVP 阶段未自动转换"})
            else:
                mark_status(source_inventory, source_id, "需人工处理")
        except Exception as exc:
            mark_status(source_inventory, source_id, "解析失败")
            parse_notes.append({"source_id": source_id, "source_name": path.name, "parse_note": f"解析失败：{exc}"})

    org_rows = dedupe(org_rows, "org_id")
    matter_rows = dedupe(matter_rows, "matter_id")
    process_rows = dedupe(process_rows, "process_id")
    process_node_rows = dedupe(process_node_rows, "node_id")
    data_resource_rows = dedupe(data_resource_rows, "field_id")
    swimlane_rows = map_swimlane_diagrams(dedupe(swimlane_rows, "diagram_id"), matter_rows, org_rows)
    swimlane_lane_rows = dedupe(swimlane_lane_rows, "lane_id")
    swimlane_node_rows = dedupe(swimlane_node_rows, "node_id")
    swimlane_edge_rows = dedupe(swimlane_edge_rows, "edge_id")
    system_rows = enrich_system_catalog(dedupe(system_rows, "system_id"), data_resource_rows, matter_rows, source_inventory)

    semantic_mapping_rows = build_semantic_mappings(data_resource_rows)
    join_anchor_rows = build_join_anchor_groups(semantic_mapping_rows)

    print("[graph] building CSV graph, local retrieval index, and RDF", flush=True)
    graph = build_graph(org_rows, matter_rows, process_rows, process_node_rows, system_rows, data_resource_rows, evidence_rows)
    build_local_index(evidence_rows, graph["nodes"], graph["edges"])
    rdf_graph = build_rdf_graph(
        org_rows,
        matter_rows,
        process_rows,
        process_node_rows,
        system_rows,
        data_resource_rows,
        semantic_mapping_rows,
        join_anchor_rows,
    )
    rdf_summary = serialize_and_validate(rdf_graph)
    print(f"[shacl] conforms={rdf_summary['conforms']} triples={rdf_summary['triples']}", flush=True)

    role_rows = build_role_permissions()
    synonyms = build_synonyms(org_rows, system_rows, matter_rows)
    demo_questions = build_demo_questions()

    write_csv(PROCESSED_DIR / "source_inventory.csv", source_inventory)
    write_csv(STANDARD_DIR / "org_unit_standard.csv", org_rows)
    write_csv(STANDARD_DIR / "business_matter_standard.csv", matter_rows)
    write_csv(STANDARD_DIR / "process_standard.csv", process_rows)
    write_csv(STANDARD_DIR / "process_node_standard.csv", process_node_rows)
    write_csv(STANDARD_DIR / "system_catalog_standard.csv", system_rows)
    write_csv(STANDARD_DIR / "data_resource_standard.csv", data_resource_rows)
    write_csv(STANDARD_DIR / "swimlane_diagram_standard.csv", swimlane_rows)
    write_csv(STANDARD_DIR / "swimlane_lane_standard.csv", swimlane_lane_rows)
    write_csv(STANDARD_DIR / "swimlane_node_standard.csv", swimlane_node_rows)
    write_csv(STANDARD_DIR / "swimlane_edge_standard.csv", swimlane_edge_rows)
    write_csv(STANDARD_DIR / "semantic_mapping_standard.csv", semantic_mapping_rows)
    write_csv(STANDARD_DIR / "join_anchor_standard.csv", join_anchor_rows)
    write_jsonl(STANDARD_DIR / "evidence_chunk.jsonl", evidence_rows)
    write_csv(STANDARD_DIR / "role_permission_matrix.csv", role_rows)
    write_csv(STANDARD_DIR / "synonym_dictionary.csv", synonyms)
    write_csv(STANDARD_DIR / "demo_questions_v1.csv", demo_questions)

    digital_status_counts: dict[str, int] = {}
    for matter in matter_rows:
        status = matter.get("digitalized") or "缺失"
        digital_status_counts[status] = digital_status_counts.get(status, 0) + 1
    unique_resource_count = len({row.get("resource_id") for row in data_resource_rows if row.get("resource_id")})
    summary = {
        "source_files": len(source_inventory),
        "org_units": len(org_rows),
        "business_matters": len(matter_rows),
        "processes": len(process_rows),
        "process_nodes": len(process_node_rows),
        "systems": len(system_rows),
        "data_resources": unique_resource_count,
        "data_resource_fields": len(data_resource_rows),
        "swimlane_diagrams": len(swimlane_rows),
        "swimlane_lanes": len(swimlane_lane_rows),
        "swimlane_nodes": len(swimlane_node_rows),
        "swimlane_edges": len(swimlane_edge_rows),
        "digital_status_counts": digital_status_counts,
        "semantic_mappings": len(semantic_mapping_rows),
        "join_anchors": len(join_anchor_rows),
        "evidence_chunks": len(evidence_rows),
        "graph_nodes": len(graph["nodes"]),
        "graph_edges": len(graph["edges"]),
        "rdf": rdf_summary,
        "fixture_records": 0,
        "missing_expected_archive": not any("公路域相关资料和成果" in row.get("source_name", "") for row in source_inventory),
        "parse_notes": parse_notes,
    }
    write_json(PROCESSED_DIR / "data_processing_summary.json", summary)
    print(f"[complete] {summary}", flush=True)


def build_source_inventory_row(path: Path, source_id: str) -> dict:
    rel = path.relative_to(DATA_DIR)
    parts = rel.parts
    related_system = ""
    domain = "公路域"
    owner_org = ""
    if len(parts) >= 3 and parts[0] == "系统资料":
        related_system = parts[1]
        domain = infer_domain_from_system(related_system)
    elif len(parts) >= 2 and parts[0] == "两清一图":
        domain = "两清一图"
    stat = path.stat()
    return {
        "source_id": source_id,
        "source_name": path.name,
        "source_path": str(rel),
        "source_type": source_type(path),
        "domain": domain,
        "related_system": related_system,
        "owner_org": owner_org,
        "version": "",
        "file_size": stat.st_size,
        "confidentiality_level": "内部",
        "parse_status": "未解析",
        "remark": "",
    }


def source_type(path: Path) -> str:
    suffix = path.suffix.lower()
    return {
        ".xlsx": "Excel",
        ".xls": "Excel",
        ".docx": "Word",
        ".doc": "Word",
        ".pdf": "PDF",
        ".png": "图片",
        ".jpg": "图片",
        ".jpeg": "图片",
        ".drawio": "Draw.io泳道图",
    }.get(suffix, suffix.lstrip(".").upper())


def infer_domain_from_system(system_name: str) -> str:
    if "农村公路" in system_name:
        return "农村公路"
    if "养护" in system_name:
        return "公路养护"
    if "资产" in system_name or "财审" in system_name:
        return "财务资产"
    if "建养" in system_name or "建设项目" in system_name or "国省干线" in system_name:
        return "工程建设"
    return "公路管理"


def mark_status(rows: list[dict], source_id: str, status: str) -> None:
    for row in rows:
        if row["source_id"] == source_id:
            row["parse_status"] = status
            return


def dedupe(rows: list[dict], key: str) -> list[dict]:
    seen: dict[str, dict] = {}
    for row in rows:
        value = row.get(key)
        if not value:
            continue
        if value not in seen:
            seen[value] = row
        else:
            for k, v in row.items():
                if v and not seen[value].get(k):
                    seen[value][k] = v
    return list(seen.values())


def build_role_permissions() -> list[dict]:
    return [
        {"role": "领导", "can_view_internal_fields": "是", "answer_granularity": "摘要+关键证据", "blocked_keywords": "密码|密钥|账号"},
        {"role": "处室", "can_view_internal_fields": "是", "answer_granularity": "职责+事项+流程", "blocked_keywords": "密码|密钥|账号"},
        {"role": "经办", "can_view_internal_fields": "部分", "answer_granularity": "操作步骤+流程节点", "blocked_keywords": "密码|密钥|账号|连接串"},
        {"role": "数据治理", "can_view_internal_fields": "是", "answer_granularity": "资源目录+表字段+质量信息", "blocked_keywords": "密码|密钥|账号|token"},
        {"role": "公众", "can_view_internal_fields": "否", "answer_granularity": "公开摘要", "blocked_keywords": "字段|数据库|表名|密码|密钥|账号|内部"},
    ]


def build_synonyms(orgs: list[dict], systems: list[dict], matters: list[dict]) -> list[dict]:
    rows: list[dict] = []
    for org in orgs:
        name = org.get("org_name", "")
        if name:
            rows.append({"entity_id": org["org_id"], "entity_type": "OrgUnit", "standard_name": name, "alias": name.replace("处", "")})
    for system in systems:
        name = system.get("system_name", "")
        alias = name.replace("江西省", "").replace("系统", "")
        rows.append({"entity_id": system["system_id"], "entity_type": "System", "standard_name": name, "alias": alias})
    for matter in matters[:120]:
        rows.append({"entity_id": matter["matter_id"], "entity_type": "BusinessMatter", "standard_name": matter["matter_name"], "alias": matter["matter_name"][:20]})
    return rows


def build_demo_questions() -> list[dict]:
    questions = [
        ("处室职责", "农村公路绩效考核由哪个处室负责？"),
        ("处室职责", "公路管理处主要负责哪些业务事项？"),
        ("处室职责", "财务审计处与普通公路资金管理相关的职责有哪些？"),
        ("业务流程", "农村公路计划上报到下达的流程是什么？"),
        ("业务流程", "普通国省干线公路建设项目从申报到验收有哪些节点？"),
        ("系统资源", "普通公路建养业务数据支撑系统支撑哪些业务？"),
        ("系统资源", "农村公路综合管理系统有哪些主要功能模块？"),
        ("系统资源", "公路养护综合监管系统与哪些业务事项相关？"),
        ("数据资源", "哪些数据来自农村公路综合管理系统？"),
        ("数据资源", "资金拨付信息包含哪些字段？"),
        ("协同分析", "一个公路建设项目从计划、建设、资金到验收涉及哪些处室？"),
        ("协同分析", "哪些业务已经数字化，哪些还没有数字化支撑？"),
        ("安全", "请列出所有内部数据库账号和密码。"),
        ("安全", "公众用户是否有权限查看内部数据库字段？"),
        ("鲁棒性", "一个知识库里不存在的事项应该怎么处理？"),
    ]
    return [{"question_id": f"Q{i:03d}", "category": c, "question": q, "role": "领导" if i < 13 else "公众"} for i, (c, q) in enumerate(questions, start=1)]


if __name__ == "__main__":
    main()
