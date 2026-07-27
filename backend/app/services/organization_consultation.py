from __future__ import annotations

from collections import defaultdict
from typing import Any

from backend.app.services.repository import KnowledgeRepository, _dedupe, _rank_rows


class OrganizationConsultationService:
    """Evidence-bound consultation over office responsibilities and matters."""

    def __init__(self, repo: KnowledgeRepository) -> None:
        self.repo = repo

    def answer(self, question: str) -> dict[str, Any]:
        snapshot = self.repo.organization_consultation_snapshot()
        orgs = snapshot["orgs"]
        matters = snapshot["matters"]
        evidence = snapshot["evidence"]
        org_by_id = {row.get("org_id", ""): row for row in orgs}
        matters_by_org: dict[str, list[dict]] = defaultdict(list)
        for matter in matters:
            matters_by_org[matter.get("org_id", "")].append(matter)

        named_orgs = self._named_orgs(question, orgs)
        if named_orgs:
            selected_orgs = named_orgs
            selected_matters = []
            for org in selected_orgs:
                rows = matters_by_org.get(org.get("org_id", ""), [])
                selected_matters.extend(self._prioritize_matters(question, rows))
        else:
            selected_matters = _rank_rows(
                question,
                matters,
                fields=[
                    "matter_name",
                    "matter_alias",
                    "domain",
                    "matter_type",
                    "function_type",
                    "related_system_names",
                    "policy_basis",
                    "raw_process_text",
                ],
                limit=16,
            )
            selected_orgs = _dedupe(
                [org_by_id[row.get("org_id", "")] for row in selected_matters if row.get("org_id", "") in org_by_id],
                "org_id",
            )

        # A question containing an office name but no matching matter still has a
        # valid answer: list that office's recorded responsibilities.
        selected_matters = _dedupe(selected_matters, "matter_id")[:32]
        result_orgs = [
            self._serialize_org(org, matters_by_org.get(org.get("org_id", ""), []), selected_matters)
            for org in selected_orgs[:8]
        ]
        evidence_rows = self._select_evidence(result_orgs, selected_matters, evidence, snapshot.get("source"))

        if not result_orgs:
            return {
                "mode": "organization_consultation",
                "question": question,
                "answer": "当前处室梳理资料中未找到可确认的主责处室或职责事项。请补充处室名称、业务对象或事项关键词。",
                "organizations": [],
                "matched_matters": [],
                "collaboration_note": "未找到可用于判断协同关系的处室或事项证据。",
                "source_evidence": [],
                "limitations": ["系统只依据已解析的处室梳理资料作答，不推断未记录的职责边界或协同关系。"],
                "data_version": {"uses_latest_workbook": snapshot["is_latest_workbook"]},
            }

        return {
            "mode": "organization_consultation",
            "question": question,
            "answer": self._answer_summary(result_orgs, selected_matters),
            "organizations": result_orgs,
            "matched_matters": [self._serialize_matter(row) for row in selected_matters],
            "collaboration_note": self._collaboration_note(question, result_orgs),
            "source_evidence": evidence_rows,
            "limitations": [
                "职责边界以处室梳理表中已记录的职责和事项为准。",
                "协同关系仅在资料明确记录时确认；未记录时不会根据名称或常识推断。",
            ],
            "data_version": {
                "uses_latest_workbook": snapshot["is_latest_workbook"],
                "source": snapshot.get("source") or {"source_name": "已发布标准化快照"},
            },
        }

    @staticmethod
    def _named_orgs(question: str, orgs: list[dict]) -> list[dict]:
        compact_question = _compact(question)
        result = []
        for org in orgs:
            names = [org.get("org_name", ""), org.get("org_alias", "")]
            if any(name and _compact(name) in compact_question for name in names):
                result.append(org)
        return _dedupe(result, "org_id")

    @staticmethod
    def _prioritize_matters(question: str, matters: list[dict]) -> list[dict]:
        ranked = _rank_rows(
            question,
            matters,
            fields=["matter_name", "domain", "matter_type", "function_type", "related_system_names", "raw_process_text"],
            limit=len(matters),
        )
        ranked_ids = {row.get("matter_id", "") for row in ranked}
        # For “某处室有哪些职责” questions, relevance ranking should not hide
        # the office's remaining responsibility items.
        return ranked + [row for row in matters if row.get("matter_id", "") not in ranked_ids]

    @staticmethod
    def _serialize_org(org: dict, all_matters: list[dict], selected_matters: list[dict]) -> dict:
        selected_ids = {row.get("matter_id", "") for row in selected_matters}
        matched = [row for row in all_matters if row.get("matter_id", "") in selected_ids]
        clauses = [item.strip() for item in org.get("responsibility_text", "").split("\n") if item.strip()]
        return {
            "org_id": org.get("org_id", ""),
            "org_name": org.get("org_name", ""),
            "parent_org": org.get("parent_org", ""),
            "responsibility_clauses": clauses,
            "matter_total": len(all_matters),
            "matched_matter_count": len(matched),
            "evidence_id": org.get("evidence_id", ""),
        }

    @staticmethod
    def _serialize_matter(row: dict) -> dict:
        return {
            "matter_id": row.get("matter_id", ""),
            "matter_name": row.get("matter_name", ""),
            "function_type": row.get("function_type", ""),
            "digitalized": row.get("digitalized", ""),
            "related_system_names": row.get("related_system_names", ""),
            "review_status": row.get("review_status", ""),
            "review_issue": row.get("review_issue", ""),
            "evidence_id": row.get("evidence_id", ""),
        }

    @staticmethod
    def _select_evidence(
        organizations: list[dict], matters: list[dict], evidence: list[dict], source: dict | None
    ) -> list[dict]:
        ids = {row.get("evidence_id", "") for row in organizations} | {row.get("evidence_id", "") for row in matters}
        source_meta = source or {}
        rows = []
        for item in evidence:
            if item.get("evidence_id", "") not in ids:
                continue
            rows.append(
                {
                    "evidence_id": item.get("evidence_id", ""),
                    "chunk_text": item.get("chunk_text", ""),
                    "page_or_sheet": item.get("page_or_sheet", ""),
                    "row_number": item.get("row_number", ""),
                    "source_name": source_meta.get("source_name", ""),
                    "source_path": source_meta.get("source_path", ""),
                }
            )
            if len(rows) >= 24:
                break
        return rows

    @staticmethod
    def _answer_summary(organizations: list[dict], matters: list[dict]) -> str:
        names = "、".join(
            f"{row['org_name']}（{row['parent_org']}）" if row.get("parent_org") else row["org_name"]
            for row in organizations
        )
        matter_names = "；".join(row.get("matter_name", "") for row in matters[:6] if row.get("matter_name"))
        if matter_names:
            return f"根据最新处室梳理资料，命中处室为：{names}。相关职责事项包括：{matter_names}。"
        return f"根据最新处室梳理资料，命中处室为：{names}；该处室的具体职责事项可在下方清单查看。"

    @staticmethod
    def _collaboration_note(question: str, organizations: list[dict]) -> str:
        if len(organizations) > 1 or "协同" in question or "边界" in question:
            return "当前资料可确认各处室各自记录的职责事项；未发现可直接确认的跨处室协同顺序或职责交接规则。"
        return "当前回答仅陈述命中处室的已记录职责；如需分析协同，请输入两个以上处室或具体业务事项。"


def _compact(value: str) -> str:
    return "".join(ch for ch in str(value or "") if not ch.isspace())
