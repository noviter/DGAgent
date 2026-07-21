from __future__ import annotations

import json

from rdflib import Graph

from data_pipeline.common import GRAPH_DIR


def test_field_concept_mapping_and_internal_id_boundary(repo) -> None:
    project_code = repo.mappings_by_concept["ProjectCode"]
    assert any(row["field_name"].upper() == "XMBM" and row["cross_system_candidate"] == "是" for row in project_code)
    local_ids = repo.mappings_by_concept["LocalProjectId"]
    assert {row["field_name"].upper() for row in local_ids} >= {"XMID", "PROJID", "PROJECTID"}
    assert all(row["cross_system_candidate"] == "否" for row in local_ids)
    for concept in ["PlanDocumentNumber", "AuditStatus", "ReturnReason", "RouteCode", "BridgeCode", "TunnelCode"]:
        assert repo.mappings_by_concept[concept]


def test_rdf_generation_shacl_and_sparql() -> None:
    summary = json.loads((GRAPH_DIR / "rdf-summary.json").read_text(encoding="utf-8"))
    assert summary["conforms"] is True
    assert summary["triples"] > 25000
    graph = Graph().parse(GRAPH_DIR / "highway-knowledge.ttl", format="turtle")
    count = list(
        graph.query(
            """
            PREFIX hwy: <https://example.org/highway#>
            SELECT (COUNT(DISTINCT ?resource) AS ?count)
            WHERE { ?resource a hwy:DataResource . }
            """
        )
    )[0][0]
    assert int(count) == 118
    required = list(
        graph.query(
            """
            PREFIX hwy: <https://example.org/highway#>
            SELECT ?resource WHERE {
              ?resource a hwy:DataResource ; hwy:tableName "GLCSGL.XM_ZJBF" .
            }
            """
        )
    )
    assert required


def test_non_yes_matters_have_no_authoritative_workflow_in_rdf() -> None:
    graph = Graph().parse(GRAPH_DIR / "highway-knowledge.ttl", format="turtle")
    violations = list(
        graph.query(
            """
            PREFIX hwy: <https://example.org/highway#>
            SELECT ?matter ?status WHERE {
              ?matter hwy:matterHasWorkflow ?workflow ; hwy:digitalStatus ?status .
              FILTER(?status != "有")
            }
            """
        )
    )
    assert violations == []
