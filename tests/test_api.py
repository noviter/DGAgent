from __future__ import annotations


def auth_headers(client) -> dict[str, str]:
    response = client.post("/api/v1/auth/login", json={"username": "demo", "password": "DGAgent@2026"})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_required_api_endpoints_and_exports(client, repo) -> None:
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["fields"] == 3275
    headers = auth_headers(client)

    response = client.post(
        "/api/v1/questions/analyze",
        json={"question": "养护工程从规划项目库到竣工需要哪些数据资源？", "target_user": "养护技术服务处", "mode": "service_discovery"},
        headers=headers,
    )
    assert response.status_code == 200
    run_id = response.json()["run_id"]
    run = client.get(f"/api/v1/runs/{run_id}", headers=headers)
    assert run.status_code == 200
    result = run.json()["result"]
    card_id = result["service_card"]["id"]

    token = headers["Authorization"].removeprefix("Bearer ")
    events = client.get(f"/api/v1/runs/{run_id}/events?access_token={token}")
    assert events.status_code == 200
    assert "event: agent_step" in events.text and "event: done" in events.text

    resource_id = result["service_card"]["source_resources"][0]["resource_id"]
    resource = client.get(f"/api/v1/resources/{resource_id}", headers=headers)
    assert resource.status_code == 200 and resource.json()["fields"]

    paths = client.post("/api/v1/graph/paths", json={"run_id": run_id, "confidence_levels": ["A", "B"], "max_depth": 8}, headers=headers)
    assert paths.status_code == 200 and paths.json()["edges"]

    card = client.get(f"/api/v1/service-cards/{card_id}", headers=headers)
    assert card.status_code == 200
    markdown = client.get(f"/api/v1/service-cards/{card_id}/export?format=markdown", headers=headers)
    assert markdown.status_code == 200 and "## 来源表" in markdown.text
    exported_json = client.get(f"/api/v1/service-cards/{card_id}/export?format=json", headers=headers)
    assert exported_json.status_code == 200 and exported_json.json()["id"] == card_id

    mapping_id = next(iter(repo.mapping_by_id))
    review = client.post(
        f"/api/v1/mappings/{mapping_id}/review",
        json={"decision": "approved", "comment": "测试确认"},
        headers={**headers, "X-User-Role": "reviewer"},
    )
    assert review.status_code == 200 and review.json()["human_confirmation_status"] == "confirmed"

    imported = client.post("/api/v1/imports", headers={**headers, "X-User-Role": "admin"})
    assert imported.status_code == 200
    job = client.get(imported.json()["status_url"], headers=headers)
    assert job.status_code == 200 and job.json()["summary"]["fixture_records"] == 0


def test_unknown_resource_and_mapping_are_rejected(client) -> None:
    headers = auth_headers(client)
    assert client.get("/api/v1/resources/not-real", headers=headers).status_code == 404
    response = client.post(
        "/api/v1/mappings/not-real/review",
        json={"decision": "approved"},
        headers={**headers, "X-User-Role": "reviewer"},
    )
    assert response.status_code == 404


def test_organization_consultation_returns_recorded_office_matters(client) -> None:
    headers = auth_headers(client)
    response = client.post(
        "/api/v1/consultations/organization",
        json={"question": "公路管理处主要负责哪些工作？"},
        headers=headers,
    )
    assert response.status_code == 200
    result = response.json()
    assert result["mode"] == "organization_consultation"
    assert any(row["org_name"] == "公路管理处" for row in result["organizations"])
    assert result["matched_matters"]
    assert result["source_evidence"]


def test_process_consultation_returns_recorded_nodes(client) -> None:
    headers = auth_headers(client)
    response = client.post(
        "/api/v1/consultations/process",
        json={"question": "养护工程项目备案需要经过哪些步骤？"},
        headers=headers,
    )
    assert response.status_code == 200
    result = response.json()
    assert result["mode"] == "process_consultation"
    assert result["processes"]
    assert result["processes"][0]["nodes"]
    assert result["source_evidence"]


def test_swimlane_search_only_returns_high_confidence_subset(client, repo) -> None:
    headers = auth_headers(client)
    empty = client.get("/api/v1/swimlanes", headers=headers)
    assert empty.status_code == 200
    assert empty.json()["total"] == 0
    assert empty.json()["catalog_total"] == 80
    assert empty.json()["items"] == []

    query = repo.swimlane_diagrams[0]["matter_name"]
    response = client.get("/api/v1/swimlanes", params={"query": query}, headers=headers)
    assert response.status_code == 200
    result = response.json()
    assert 1 <= len(result["items"]) <= 6
    assert result["total"] >= len(result["items"])
    first = result["items"][0]
    assert first["retrieval_confidence"] in {"高", "较高"}
    assert first["lane_count"] > 0 and first["node_count"] > 0
    detail = client.get(f"/api/v1/swimlanes/{first['diagram_id']}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["lanes"] and detail.json()["nodes"] and detail.json()["edges"]
    assert detail.json()["source_evidence"]


def test_mutating_endpoints_require_roles(client, repo) -> None:
    headers = auth_headers(client)
    mapping_id = next(iter(repo.mapping_by_id))
    assert client.post(f"/api/v1/mappings/{mapping_id}/review", json={"decision": "approved"}, headers=headers).status_code == 403
    assert client.post("/api/v1/imports", headers=headers).status_code == 403


def test_authentication_is_required(client) -> None:
    client.cookies.clear()
    assert client.get("/api/v1/health").status_code == 200
    assert client.post("/api/v1/questions/analyze", json={"question": "测试问题", "mode": "service_discovery"}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"username": "demo", "password": "wrong"}).status_code == 401
    assert client.get("/api/v1/auth/me", headers=auth_headers(client)).json()["username"] == "demo"
