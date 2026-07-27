from __future__ import annotations

import json
from collections import Counter

from data_pipeline.common import DATA_DIR, PROCESSED_DIR, iter_source_files
from data_pipeline.parse_excel import parse_org_workbook


def test_real_processing_summary_uses_actual_counts() -> None:
    summary = json.loads((PROCESSED_DIR / "data_processing_summary.json").read_text(encoding="utf-8"))
    assert summary["source_files"] == 35
    assert summary["business_matters"] == 278
    assert summary["data_resources"] == 118
    assert summary["data_resource_fields"] == 3275
    assert summary["fixture_records"] == 0
    assert summary["missing_expected_archive"] is True
    assert summary["digital_status_counts"] == {"无": 119, "有": 35, "缺失": 121, "待确认": 3}


def test_two_clear_one_graph_parser_only_builds_authoritative_workflows() -> None:
    workbook = next(DATA_DIR.rglob("处室梳理表格.xlsx"))
    parsed = parse_org_workbook(workbook, "TEST_SOURCE")
    assert len(parsed["matters"]) == 326
    statuses = Counter(row["digitalized"] for row in parsed["matters"])
    assert statuses == Counter({"待确认": 103, "无": 101, "有": 80, "不纳入本次梳理范畴": 42})
    matter_by_id = {row["matter_id"]: row for row in parsed["matters"]}
    assert len(parsed["processes"]) == 80
    assert all(matter_by_id[row["matter_id"]]["digitalized"] == "有" for row in parsed["processes"])
    assert all(not matter_by_id[row["matter_id"]]["process_id"] for row in parsed["matters"] if row["digitalized"] != "有")


def test_resource_catalog_constraints_are_preserved(repo) -> None:
    assert len(repo.resource_by_id) == 118
    assert len(repo.data_resources) == 3275
    sample = repo.fields_by_table["glcsgl.xm_zjbf"][0]
    assert sample["sharing_type"] == "有条件共享"
    assert sample["open_type"] == "不予开放"
    assert sample["authorized_operation"] == "否"
    assert sample["field_open_to_public"] == "否"


def test_source_inventory_excludes_runtime_database_and_generated_files() -> None:
    sources = iter_source_files()
    assert sources
    assert all(path.suffix.lower() in {".xlsx", ".xls", ".docx", ".doc", ".pdf", ".drawio", ".zip"} for path in sources)
    assert all(path.name != "app.db" for path in sources)
