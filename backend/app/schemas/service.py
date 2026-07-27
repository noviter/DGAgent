from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


class AnalyzeQuestionRequest(BaseModel):
    question: str = Field(min_length=2, max_length=2000)
    target_user: str = Field(default="业务人员", max_length=120)
    mode: Literal["service_discovery"] = "service_discovery"


class ConsultationRequest(BaseModel):
    question: str = Field(min_length=2, max_length=2000)


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=200)


class LoginResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    username: str


class AuthenticatedUser(BaseModel):
    username: str


class AnalyzeQuestionResponse(BaseModel):
    run_id: str
    status: str
    stream_url: str
    result_url: str


class QuestionInterpretation(BaseModel):
    business_action: str
    target_objects: list[str]
    desired_result: str
    project_scope: list[str]
    time_scope: str | None = None
    administrative_scope: str | None = None
    target_user: str
    boundary_classification: Literal["metadata_discovery", "insufficient_evidence", "out_of_scope"]


class RelationEvidence(BaseModel):
    confidence_level: Literal["A", "B", "C"]
    basis: str
    evidence_ids: list[str]
    human_confirmation_status: Literal["confirmed", "pending", "rejected", "not_required"] = "pending"

    @model_validator(mode="after")
    def evidence_is_required(self) -> "RelationEvidence":
        if not self.evidence_ids:
            raise ValueError("关系必须关联证据 ID")
        return self


class SourceField(BaseModel):
    field_id: str
    table_name: str
    field_name: str
    field_comment: str = ""
    concept: str = ""
    concept_label: str = ""
    evidence_id: str


class ServiceInput(BaseModel):
    name: str
    business_concept: str
    required: bool = True
    candidate_fields: list[SourceField]


class ServiceOutput(BaseModel):
    name: str
    business_concept: str
    source_resources: list[str]
    source_fields: list[SourceField]


class JoinAnchor(BaseModel):
    mapping_id: str
    concept: str
    concept_label: str
    fields: list[SourceField]
    confidence_level: Literal["A", "B", "C"]
    reason: str
    evidence_ids: list[str]
    human_confirmation_status: Literal["confirmed", "pending", "rejected", "not_required"] = "pending"
    cross_system_allowed: bool = True


class DataServiceCard(BaseModel):
    id: str
    service_name: str
    service_type: Literal["metadata_discovery"] = "metadata_discovery"
    target_users: list[str]
    business_goal: str
    business_objects: list[str]
    matched_matters: list[dict[str, Any]]
    inputs: list[ServiceInput]
    outputs: list[ServiceOutput]
    source_systems: list[dict[str, Any]]
    source_resources: list[dict[str, Any]]
    source_tables_and_fields: list[dict[str, Any]]
    join_anchors: list[JoinAnchor]
    relationship_confidence_levels: list[str]
    workflow_evidence: list[dict[str, Any]]
    update_frequency: list[str]
    sharing_constraints: list[str]
    open_constraints: list[str]
    security_constraints: list[str]
    business_confirmations: list[str]
    limitations: list[str]
    evidence_ids: list[str]

    @model_validator(mode="after")
    def service_card_guardrails(self) -> "DataServiceCard":
        if not self.inputs or not self.outputs or not self.source_resources:
            raise ValueError("服务卡必须至少包含一个输入、一个输出和一个来源资源")
        if not self.evidence_ids:
            raise ValueError("服务卡必须有关联证据")
        return self


class GraphPathRequestV1(BaseModel):
    from_type: str = "BusinessMatter"
    from_id: str = ""
    to_type: str = "DataField"
    to_id: str = ""
    run_id: str | None = None
    max_depth: int = Field(default=8, ge=1, le=12)
    confidence_levels: list[Literal["A", "B", "C"]] = Field(default_factory=lambda: ["A", "B"])


class MappingReviewRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    target_concept: str = Field(default="", max_length=120)
    comment: str = Field(default="", max_length=2000)
    reviewer: str = Field(default="业务审核人员", max_length=120)


class ImportRequest(BaseModel):
    reprocess_workspace: bool = True


class RunResult(BaseModel):
    run_id: str
    status: str
    question: str
    target_user: str
    scenario_type: str
    result: dict[str, Any]
    error_message: str = ""
