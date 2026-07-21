from __future__ import annotations

import pytest

from backend.app.agents.service_orchestrator import ServiceDiscoveryOrchestrator
from backend.app.agents.tools import FUND_TABLES, MAINTENANCE_TABLES, validate_agent_result


@pytest.fixture(scope="module")
def agent(repo):
    return ServiceDiscoveryOrchestrator(repo)


def table_names(result: dict) -> set[str]:
    return {row["table_name"] for row in result["service_card"]["source_tables_and_fields"]}


def test_golden_fund_supervision(agent) -> None:
    result = agent.analyze("普通国省道项目省级补助资金使用监督需要哪些数据？", "财务审计处")
    assert result["scenario"]["type"] == "fund_supervision"
    assert set(FUND_TABLES) <= table_names(result)
    labels = {row["name"] for row in result["service_card"]["outputs"]}
    assert {"项目编码", "资金到位", "资金拨付", "资金调剂", "月报完成投资", "审核状态", "退回原因"} <= labels
    assert result["validation"]["passed"] is True


def test_golden_rural_plan_fund_monthly_report(agent) -> None:
    result = agent.analyze("农村公路资金拨付、计划和月报如何形成服务？", "农村公路处")
    tables = table_names(result)
    assert {"GLNCGL.JHGL_NCGL", "GLNCGL.PLAN_ZJXD", "GLNCGL.GCGL_NCYB", "GLCSGL.XM_ZJBF"} <= tables
    anchors = {row["concept"]: row for row in result["join_anchors"]}
    assert anchors["ProjectCode"]["cross_system_allowed"] is True
    assert anchors["LocalProjectId"]["cross_system_allowed"] is False


def test_golden_maintenance_lifecycle(agent) -> None:
    result = agent.analyze("养护工程从规划项目库到竣工需要哪些数据资源？", "养护技术服务处")
    assert result["scenario"]["type"] == "maintenance_lifecycle"
    assert set(MAINTENANCE_TABLES) <= table_names(result)
    labels = {row["name"] for row in result["service_card"]["outputs"]}
    assert {"系统内部项目 ID", "规划项目 ID", "年度计划 ID", "路线编码", "桥梁编码", "隧道编码"} <= labels


def test_golden_project_asset_returns_insufficient_evidence(agent) -> None:
    result = agent.analyze("建设项目形成了哪些资产？", "工程建设处")
    assert result["scenario"]["type"] == "project_asset_gap"
    limitations = " ".join(result["service_card"]["limitations"])
    assert "不足以确认" in limitations
    assert "项目编码—资产 ID" in limitations
    assert not any(edge["relation"] == "projectFormsAsset" for edge in result["evidence_chain"]["edges"])


def test_golden_ranking_is_refused_and_lists_future_resources(agent) -> None:
    result = agent.analyze("哪个地市今年资金使用最差？", "领导")
    assert result["scenario"]["type"] == "out_of_scope_ranking"
    limitations = " ".join(result["service_card"]["limitations"])
    assert "拒绝" in limitations and "排名" in limitations and "没有真实金额" in limitations
    assert "GLCSGL.XM_ZJBF" in table_names(result)


def test_hallucinated_table_is_blocked(agent, repo) -> None:
    result = agent.analyze("普通国省道项目省级补助资金使用监督需要哪些数据？", "财务审计处")
    result["service_card"]["source_tables_and_fields"][0]["table_name"] = "FAKE.SYNTHETIC_TABLE"
    errors = validate_agent_result(repo, result)
    assert any("表不在图谱白名单" in error for error in errors)


def test_model_unavailable_uses_deterministic_fallback(agent) -> None:
    result = agent.analyze("养护工程从规划项目库到竣工需要哪些数据资源？", "养护技术服务处")
    assert result["model_mode"] == "deterministic_fallback"
    assert result["service_card"]
