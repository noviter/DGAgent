from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import quote

from rdflib import Graph, Literal, Namespace, RDF, RDFS, URIRef, XSD
from pyshacl import validate

from data_pipeline.common import GRAPH_DIR, PROJECT_ROOT, stable_id


HWY = Namespace("https://example.org/highway#")
URN = "urn:hwy:"
ONTOLOGY_DIR = PROJECT_ROOT / "ontology"


def _uri(kind: str, value: str) -> URIRef:
    return URIRef(f"{URN}{kind}:{quote(str(value), safe='-_.~')}")


def _literal(value: object) -> Literal:
    return Literal("" if value is None else str(value))


def build_rdf_graph(
    orgs: list[dict],
    matters: list[dict],
    processes: list[dict],
    process_nodes: list[dict],
    systems: list[dict],
    resources: list[dict],
    mappings: list[dict],
    anchors: list[dict],
) -> Graph:
    graph = Graph()
    graph.bind("hwy", HWY)
    ontology_path = ONTOLOGY_DIR / "highway-ontology.ttl"
    if ontology_path.exists():
        graph.parse(ontology_path, format="turtle")

    for org in orgs:
        subject = _uri("department", org["org_id"])
        graph.add((subject, RDF.type, HWY.Department))
        graph.add((subject, RDFS.label, _literal(org.get("org_name"))))
        graph.add((subject, HWY.evidenceId, _literal(org.get("evidence_id"))))

    process_by_matter = {row.get("matter_id"): row for row in processes}
    for matter in matters:
        subject = _uri("matter", matter["matter_id"])
        graph.add((subject, RDF.type, HWY.BusinessMatter))
        graph.add((subject, RDFS.label, _literal(matter.get("matter_name"))))
        graph.add((subject, HWY.digitalStatus, _literal(matter.get("digitalized"))))
        graph.add((subject, HWY.evidenceId, _literal(matter.get("evidence_id"))))
        if matter.get("org_id"):
            graph.add((_uri("department", matter["org_id"]), HWY.departmentResponsibleForMatter, subject))
        # Guardrail duplicated here: only exact “有” can become an authoritative workflow.
        process = process_by_matter.get(matter.get("matter_id"))
        if matter.get("digitalized") == "有" and process:
            process_uri = _uri("workflow", process["process_id"])
            graph.add((process_uri, RDF.type, HWY.Workflow))
            graph.add((process_uri, RDFS.label, _literal(process.get("process_name"))))
            graph.add((process_uri, HWY.evidenceId, _literal(process.get("evidence_id"))))
            graph.add((subject, HWY.matterHasWorkflow, process_uri))

    for node in process_nodes:
        process_uri = _uri("workflow", node.get("process_id", ""))
        node_uri = _uri("process-node", node["node_id"])
        graph.add((node_uri, RDF.type, HWY.ProcessNode))
        graph.add((node_uri, RDFS.label, _literal(node.get("node_name"))))
        graph.add((node_uri, HWY.nodeOrder, Literal(int(node.get("node_order") or 0), datatype=XSD.integer)))
        graph.add((node_uri, HWY.evidenceId, _literal(node.get("evidence_id"))))
        graph.add((process_uri, HWY.workflowHasNode, node_uri))
        if node.get("actor_role"):
            role_uri = _uri("role", stable_id("ROLE", node["actor_role"]))
            graph.add((role_uri, RDF.type, HWY.ActorRole))
            graph.add((role_uri, RDFS.label, _literal(node["actor_role"])))
            graph.add((node_uri, HWY.nodePerformedByRole, role_uri))

    for system in systems:
        subject = _uri("system", system["system_id"])
        graph.add((subject, RDF.type, HWY.InformationSystem))
        graph.add((subject, RDFS.label, _literal(system.get("system_name"))))

    unique_resources: dict[str, dict] = {}
    unique_tables: dict[tuple[str, str], dict] = {}
    for row in resources:
        unique_resources.setdefault(row["resource_id"], row)
        unique_tables.setdefault((row["system_id"], row.get("table_name", "")), row)

    for resource in unique_resources.values():
        resource_uri = _uri("resource", resource["resource_id"])
        system_uri = _uri("system", resource["system_id"])
        graph.add((resource_uri, RDF.type, HWY.DataResource))
        graph.add((resource_uri, RDFS.label, _literal(resource.get("resource_name"))))
        graph.add((resource_uri, HWY.tableName, _literal(resource.get("table_name"))))
        graph.add((resource_uri, HWY.sharingType, _literal(resource.get("sharing_type"))))
        graph.add((resource_uri, HWY.openType, _literal(resource.get("open_type"))))
        graph.add((resource_uri, HWY.evidenceId, _literal(resource.get("evidence_id"))))
        graph.add((system_uri, HWY.systemContainsResource, resource_uri))
        table_uri = _uri("table", stable_id("TBL", resource["system_id"], resource.get("table_name", "")))
        graph.add((table_uri, RDF.type, HWY.DataTable))
        graph.add((table_uri, RDFS.label, _literal(resource.get("table_name"))))
        graph.add((resource_uri, HWY.resourceImplementedByTable, table_uri))

    for row in resources:
        table_uri = _uri("table", stable_id("TBL", row["system_id"], row.get("table_name", "")))
        field_uri = _uri("field", row["field_id"])
        graph.add((field_uri, RDF.type, HWY.DataField))
        graph.add((field_uri, RDFS.label, _literal(row.get("field_name"))))
        graph.add((field_uri, HWY.fieldDescription, _literal(row.get("field_comment"))))
        graph.add((field_uri, HWY.evidenceId, _literal(row.get("evidence_id"))))
        graph.add((table_uri, HWY.tableContainsField, field_uri))

    for mapping in mappings:
        field_uri = _uri("field", mapping["field_id"])
        concept_uri = _uri("concept", mapping["concept"])
        graph.add((concept_uri, RDF.type, HWY.BusinessConcept))
        graph.add((concept_uri, RDFS.label, _literal(mapping.get("concept_label"))))
        graph.add((field_uri, HWY.fieldMapsToConcept, concept_uri))
        relation_uri = _uri("relation", mapping["mapping_id"])
        _add_relation(graph, relation_uri, field_uri, concept_uri, "fieldMapsToConcept", mapping)

    mapping_by_field = {row["field_id"]: row for row in mappings}
    for anchor in anchors:
        anchor_uri = _uri("anchor", anchor["anchor_id"])
        graph.add((anchor_uri, RDF.type, HWY.MasterDataAnchor))
        graph.add((anchor_uri, RDFS.label, _literal(anchor.get("concept_label"))))
        graph.add((anchor_uri, HWY.confidenceLevel, _literal(anchor.get("confidence_level"))))
        graph.add((anchor_uri, HWY.relationBasis, _literal(anchor.get("basis"))))
        for field_id in str(anchor.get("field_ids", "")).split("|"):
            if field_id and field_id in mapping_by_field:
                graph.add((_uri("field", field_id), HWY.candidateJoinBy, anchor_uri))

    return graph


def _add_relation(graph: Graph, relation_uri: URIRef, source: URIRef, target: URIRef, predicate: str, row: dict) -> None:
    graph.add((relation_uri, RDF.type, HWY.CandidateRelation))
    graph.add((relation_uri, HWY.relationSource, source))
    graph.add((relation_uri, HWY.relationTarget, target))
    graph.add((relation_uri, HWY.relationPredicate, _literal(predicate)))
    graph.add((relation_uri, HWY.confidenceLevel, _literal(row.get("confidence_level", "B"))))
    graph.add((relation_uri, HWY.relationBasis, _literal(row.get("reason", row.get("basis", "")))))
    graph.add((relation_uri, HWY.humanConfirmationStatus, _literal(row.get("human_status", "pending"))))
    graph.add((relation_uri, HWY.evidenceId, _literal(row.get("evidence_id", ""))))


def serialize_and_validate(graph: Graph) -> dict:
    GRAPH_DIR.mkdir(parents=True, exist_ok=True)
    output = GRAPH_DIR / "highway-knowledge.ttl"
    graph.serialize(output, format="turtle")
    shapes = Graph().parse(ONTOLOGY_DIR / "highway-shapes.ttl", format="turtle")
    conforms, report_graph, report_text = validate(graph, shacl_graph=shapes, inference="rdfs", abort_on_first=False)
    (GRAPH_DIR / "shacl-report.ttl").write_text(report_graph.serialize(format="turtle"), encoding="utf-8")
    (GRAPH_DIR / "shacl-report.txt").write_text(str(report_text), encoding="utf-8")
    result = {
        "conforms": bool(conforms),
        "triples": len(graph),
        "graph_file": str(output.name),
        "report_file": "shacl-report.txt",
    }
    (GRAPH_DIR / "rdf-summary.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result
