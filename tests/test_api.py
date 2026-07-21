from __future__ import annotations


def test_required_api_endpoints_and_exports(client, repo) -> None:
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["fields"] == 3275

    response = client.post(
        "/api/v1/questions/analyze",
        json={"question": "养护工程从规划项目库到竣工需要哪些数据资源？", "target_user": "养护技术服务处", "mode": "service_discovery"},
    )
    assert response.status_code == 200
    run_id = response.json()["run_id"]
    run = client.get(f"/api/v1/runs/{run_id}")
    assert run.status_code == 200
    result = run.json()["result"]
    card_id = result["service_card"]["id"]

    events = client.get(f"/api/v1/runs/{run_id}/events")
    assert events.status_code == 200
    assert "event: agent_step" in events.text and "event: done" in events.text

    resource_id = result["service_card"]["source_resources"][0]["resource_id"]
    resource = client.get(f"/api/v1/resources/{resource_id}")
    assert resource.status_code == 200 and resource.json()["fields"]

    paths = client.post("/api/v1/graph/paths", json={"run_id": run_id, "confidence_levels": ["A", "B"], "max_depth": 8})
    assert paths.status_code == 200 and paths.json()["edges"]

    card = client.get(f"/api/v1/service-cards/{card_id}")
    assert card.status_code == 200
    markdown = client.get(f"/api/v1/service-cards/{card_id}/export?format=markdown")
    assert markdown.status_code == 200 and "## 来源表" in markdown.text
    exported_json = client.get(f"/api/v1/service-cards/{card_id}/export?format=json")
    assert exported_json.status_code == 200 and exported_json.json()["id"] == card_id

    mapping_id = next(iter(repo.mapping_by_id))
    review = client.post(
        f"/api/v1/mappings/{mapping_id}/review",
        json={"decision": "approved", "comment": "测试确认"},
        headers={"X-User-Role": "reviewer"},
    )
    assert review.status_code == 200 and review.json()["human_confirmation_status"] == "confirmed"

    imported = client.post("/api/v1/imports", headers={"X-User-Role": "admin"})
    assert imported.status_code == 200
    job = client.get(imported.json()["status_url"])
    assert job.status_code == 200 and job.json()["summary"]["fixture_records"] == 0


def test_unknown_resource_and_mapping_are_rejected(client) -> None:
    assert client.get("/api/v1/resources/not-real").status_code == 404
    response = client.post(
        "/api/v1/mappings/not-real/review",
        json={"decision": "approved"},
        headers={"X-User-Role": "reviewer"},
    )
    assert response.status_code == 404


def test_mutating_endpoints_require_roles(client, repo) -> None:
    mapping_id = next(iter(repo.mapping_by_id))
    assert client.post(f"/api/v1/mappings/{mapping_id}/review", json={"decision": "approved"}).status_code == 403
    assert client.post("/api/v1/imports").status_code == 403
