from __future__ import annotations

import json
import re
import time
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Cookie, Depends, File, Header, HTTPException, Query, Response, UploadFile
from fastapi.responses import JSONResponse, PlainTextResponse, StreamingResponse
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from backend.app.agents.service_orchestrator import ServiceDiscoveryOrchestrator
from backend.app.core.config import DATA_DIR, get_settings
from backend.app.core.database import SessionLocal, get_db
from backend.app.dependencies import get_repository
from backend.app.models.db_models import AgentEvent, AgentRun, ImportJob, MappingReview, ServiceCardRecord
from backend.app.schemas.service import (
    AnalyzeQuestionRequest,
    AnalyzeQuestionResponse,
    AuthenticatedUser,
    ConsultationRequest,
    GraphPathRequestV1,
    LoginRequest,
    LoginResponse,
    MappingReviewRequest,
    RunResult,
)
from backend.app.services.auth_service import authenticate, create_access_token, verify_access_token
from backend.app.services.organization_consultation import OrganizationConsultationService
from backend.app.services.process_consultation import ProcessConsultationService
from backend.app.services.repository import KnowledgeRepository
from backend.app.services.swimlane_service import SwimlaneService


router = APIRouter(prefix="/api/v1", tags=["MVP v1"])
SUPPORTED_UPLOAD_SUFFIXES = {".xlsx", ".xls", ".docx", ".doc", ".pdf", ".drawio", ".zip"}


def require_roles(*allowed_roles: str):
    """Minimal MVP RBAC boundary; production deployments should map this to SSO claims."""

    def dependency(x_user_role: str = Header(default="viewer", alias="X-User-Role")) -> str:
        role = x_user_role.strip().lower()
        if role not in allowed_roles:
            raise HTTPException(status_code=403, detail=f"当前角色无权执行该操作；需要角色：{', '.join(allowed_roles)}")
        return role

    return dependency


def require_auth(
    authorization: str = Header(default="", alias="Authorization"),
    access_token: str = Query(default=""),
    cookie_token: str = Cookie(default="", alias="dgagent_access_token"),
) -> AuthenticatedUser:
    token = access_token.strip() or cookie_token.strip()
    if not token and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    username = verify_access_token(get_settings(), token) if token else None
    if not username:
        raise HTTPException(status_code=401, detail="请先登录后再访问智能体工作台")
    return AuthenticatedUser(username=username)


@router.post("/auth/login", response_model=LoginResponse)
def login(payload: LoginRequest, response: Response) -> LoginResponse:
    settings = get_settings()
    if not authenticate(settings, payload.username, payload.password):
        raise HTTPException(status_code=401, detail="账号或密码不正确")
    token, ttl_seconds = create_access_token(settings, payload.username)
    response.set_cookie(
        key="dgagent_access_token",
        value=token,
        max_age=ttl_seconds,
        httponly=True,
        samesite="lax",
    )
    return LoginResponse(access_token=token, expires_in=ttl_seconds, username=payload.username)


@router.post("/auth/logout")
def logout(response: Response) -> dict:
    response.delete_cookie(key="dgagent_access_token")
    return {"status": "ok"}


@router.get("/auth/me", response_model=AuthenticatedUser)
def current_user(user: AuthenticatedUser = Depends(require_auth)) -> AuthenticatedUser:
    return user


@router.post("/questions/analyze", response_model=AnalyzeQuestionResponse)
def analyze_question(
    payload: AnalyzeQuestionRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    _user: AuthenticatedUser = Depends(require_auth),
) -> AnalyzeQuestionResponse:
    run_id = f"run_{uuid.uuid4().hex}"
    run = AgentRun(id=run_id, question=payload.question, target_user=payload.target_user, status="running")
    db.add(run)
    db.commit()
    background_tasks.add_task(_run_agent_job, run_id, payload.question, payload.target_user)

    return AnalyzeQuestionResponse(
        run_id=run_id,
        status="running",
        stream_url=f"/api/v1/runs/{run_id}/events",
        result_url=f"/api/v1/runs/{run_id}",
    )


@router.post("/consultations/organization")
def consult_organization(
    payload: ConsultationRequest,
    repo: KnowledgeRepository = Depends(get_repository),
    _user: AuthenticatedUser = Depends(require_auth),
) -> dict:
    """Answer office-responsibility questions from the latest verified workbook."""

    return OrganizationConsultationService(repo).answer(payload.question)


@router.post("/consultations/process")
def consult_process(
    payload: ConsultationRequest,
    repo: KnowledgeRepository = Depends(get_repository),
    _user: AuthenticatedUser = Depends(require_auth),
) -> dict:
    """Answer workflow questions from recorded nodes, materials, and rules."""

    return ProcessConsultationService(repo).answer(payload.question)


@router.get("/swimlanes")
def search_swimlanes(
    query: str = Query(default="", max_length=500),
    limit: int = Query(default=80, ge=1, le=100),
    repo: KnowledgeRepository = Depends(get_repository),
    _user: AuthenticatedUser = Depends(require_auth),
) -> dict:
    return SwimlaneService(repo).search(query=query, limit=limit)


@router.get("/swimlanes/{diagram_id}")
def get_swimlane(
    diagram_id: str,
    repo: KnowledgeRepository = Depends(get_repository),
    _user: AuthenticatedUser = Depends(require_auth),
) -> dict:
    result = SwimlaneService(repo).detail(diagram_id)
    if not result:
        raise HTTPException(status_code=404, detail="泳道图不存在")
    return result


@router.get("/runs/{run_id}", response_model=RunResult)
def get_run(
    run_id: str,
    db: Session = Depends(get_db),
    _user: AuthenticatedUser = Depends(require_auth),
) -> RunResult:
    run = db.get(AgentRun, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="运行记录不存在")
    return RunResult(
        run_id=run.id,
        status=run.status,
        question=run.question,
        target_user=run.target_user,
        scenario_type=run.scenario_type,
        result=run.result or {},
        error_message=run.error_message,
    )


@router.get("/runs/{run_id}/events")
def get_run_events(
    run_id: str,
    db: Session = Depends(get_db),
    _user: AuthenticatedUser = Depends(require_auth),
) -> StreamingResponse:
    run = db.get(AgentRun, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="运行记录不存在")
    def stream() -> Any:
        last_sequence = 0
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline:
            session = SessionLocal()
            try:
                rows = session.scalars(
                    select(AgentEvent)
                    .where(AgentEvent.run_id == run_id, AgentEvent.sequence > last_sequence)
                    .order_by(AgentEvent.sequence)
                ).all()
                current = session.get(AgentRun, run_id)
                for row in rows:
                    payload = {
                        "sequence": row.sequence,
                        "step": row.step,
                        "status": row.status,
                        "message": row.message,
                        "payload": row.payload,
                    }
                    last_sequence = row.sequence
                    yield f"id: {row.sequence}\nevent: agent_step\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
                if current and current.status in {"completed", "failed"}:
                    yield f"event: done\ndata: {json.dumps({'run_id': run_id, 'status': current.status}, ensure_ascii=False)}\n\n"
                    return
            finally:
                session.close()
            time.sleep(0.1)
        yield f"event: error\ndata: {json.dumps({'run_id': run_id, 'status': 'timeout'}, ensure_ascii=False)}\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/resources/{resource_id}")
def get_resource(
    resource_id: str,
    repo: KnowledgeRepository = Depends(get_repository),
    _user: AuthenticatedUser = Depends(require_auth),
) -> dict:
    resource = repo.get_resource(resource_id)
    if not resource:
        raise HTTPException(status_code=404, detail="资源不存在于图谱白名单")
    evidence_ids = [resource.get("evidence_id", "")] + [field.get("evidence_id", "") for field in resource.get("fields", [])]
    resource["evidence"] = repo.get_evidence_many(evidence_ids, limit=30)
    return resource


@router.post("/graph/paths")
def graph_paths(
    payload: GraphPathRequestV1,
    db: Session = Depends(get_db),
    _user: AuthenticatedUser = Depends(require_auth),
) -> dict:
    if not payload.run_id:
        raise HTTPException(status_code=422, detail="MVP 图谱路径查询需要 run_id，以保证路径与一次事实校验结果一致")
    run = db.get(AgentRun, payload.run_id)
    if not run:
        raise HTTPException(status_code=404, detail="运行记录不存在")
    graph = (run.result or {}).get("evidence_chain", {"nodes": [], "edges": []})
    levels = set(payload.confidence_levels)
    edges = [edge for edge in graph.get("edges", []) if edge.get("confidence_level") in levels]
    node_ids = {edge.get("source") for edge in edges} | {edge.get("target") for edge in edges}
    nodes = [node for node in graph.get("nodes", []) if node.get("id") in node_ids]
    if payload.from_id:
        connected = _connected_subgraph(payload.from_id, nodes, edges, payload.max_depth, payload.to_id)
        return connected
    return {"nodes": nodes, "edges": edges, "confidence_levels": sorted(levels)}


@router.post("/mappings/{mapping_id}/review")
def review_mapping(
    mapping_id: str,
    payload: MappingReviewRequest,
    db: Session = Depends(get_db),
    repo: KnowledgeRepository = Depends(get_repository),
    _user: AuthenticatedUser = Depends(require_auth),
    _role: str = Depends(require_roles("reviewer", "admin")),
) -> dict:
    if not (mapping_id in repo.mapping_by_id or mapping_id.startswith("ANC")):
        raise HTTPException(status_code=404, detail="候选映射不存在")
    record = MappingReview(
        mapping_id=mapping_id,
        decision=payload.decision,
        target_concept=payload.target_concept,
        comment=payload.comment,
        reviewer=payload.reviewer,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    if mapping_id in repo.mapping_by_id:
        repo.mapping_by_id[mapping_id]["human_status"] = "confirmed" if payload.decision == "approved" else "rejected"
        if payload.target_concept:
            repo.mapping_by_id[mapping_id]["concept"] = payload.target_concept
    return {
        "review_id": record.id,
        "mapping_id": mapping_id,
        "decision": payload.decision,
        "human_confirmation_status": "confirmed" if payload.decision == "approved" else "rejected",
        "reviewer": payload.reviewer,
    }


@router.post("/imports")
async def create_import(
    background_tasks: BackgroundTasks,
    file: UploadFile | None = File(default=None),
    execute: bool = Query(default=False),
    db: Session = Depends(get_db),
    repo: KnowledgeRepository = Depends(get_repository),
    _user: AuthenticatedUser = Depends(require_auth),
    _role: str = Depends(require_roles("admin")),
) -> dict:
    job_id = f"import_{uuid.uuid4().hex}"
    file_name = file.filename if file and file.filename else "当前工作区材料"
    suffix = Path(file_name).suffix.lower()
    if file and suffix not in SUPPORTED_UPLOAD_SUFFIXES:
        raise HTTPException(status_code=415, detail="不支持的文件类型；当前可导入 Excel、Word、PDF、Draw.io 和 ZIP")
    upload_summary: dict[str, Any] = {}
    if file:
        settings = get_settings()
        imports_dir = DATA_DIR / "imports" / job_id
        imports_dir.mkdir(parents=True, exist_ok=True)
        safe_name = re.sub(r"[^\w.\-\u4e00-\u9fff]", "_", Path(file_name).name)
        stored_path = imports_dir / safe_name
        total = 0
        try:
            with stored_path.open("wb") as output:
                while chunk := await file.read(1024 * 1024):
                    total += len(chunk)
                    if total > settings.max_upload_bytes:
                        raise HTTPException(status_code=413, detail=f"上传文件超过 {settings.max_upload_bytes} 字节限制")
                    output.write(chunk)
            upload_summary = {"uploaded_file": safe_name, "uploaded_bytes": total}
            if suffix == ".zip":
                upload_summary["extracted_files"] = _safe_extract_zip(stored_path, imports_dir / "extracted", settings.max_upload_bytes)
        except Exception:
            stored_path.unlink(missing_ok=True)
            raise
    job = ImportJob(id=job_id, file_name=file_name, status="pending")
    db.add(job)
    db.commit()
    if execute:
        job.status = "running"
        db.commit()
        background_tasks.add_task(_run_import_job, job_id)
    else:
        job.status = "completed"
        job.summary = {
            **repo.processing_summary,
            **upload_summary,
            "note": "返回当前工作区已完成的真实解析快照；上传文件已暂存，使用 execute=true 可触发后台重建",
        }
        job.completed_at = datetime.now(timezone.utc)
        db.commit()
    return {"job_id": job_id, "status": job.status, "status_url": f"/api/v1/imports/{job_id}"}


@router.get("/imports/{job_id}")
def get_import(
    job_id: str,
    db: Session = Depends(get_db),
    _user: AuthenticatedUser = Depends(require_auth),
) -> dict:
    job = db.get(ImportJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="导入任务不存在")
    return {
        "job_id": job.id,
        "file_name": job.file_name,
        "status": job.status,
        "summary": job.summary,
        "error_message": job.error_message,
        "created_at": job.created_at,
        "completed_at": job.completed_at,
    }


@router.get("/service-cards/{card_id}")
def get_service_card(
    card_id: str,
    db: Session = Depends(get_db),
    _user: AuthenticatedUser = Depends(require_auth),
) -> dict:
    card = db.get(ServiceCardRecord, card_id)
    if not card:
        raise HTTPException(status_code=404, detail="数据服务卡不存在")
    return card.data


@router.get("/service-cards/{card_id}/export")
def export_service_card(
    card_id: str,
    format: str = Query(default="markdown", pattern="^(markdown|json)$"),
    db: Session = Depends(get_db),
    _user: AuthenticatedUser = Depends(require_auth),
) -> Any:
    card = db.get(ServiceCardRecord, card_id)
    if not card:
        raise HTTPException(status_code=404, detail="数据服务卡不存在")
    if format == "json":
        return JSONResponse(card.data, headers={"Content-Disposition": f'attachment; filename="{card_id}.json"'})
    markdown = _card_markdown(card.data)
    return PlainTextResponse(markdown, media_type="text/markdown; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{card_id}.md"'})


@router.get("/health")
def v1_health(db: Session = Depends(get_db), repo: KnowledgeRepository = Depends(get_repository)) -> dict:
    db.execute(text("SELECT 1"))
    rdf = repo.graph_dir / "highway-knowledge.ttl"
    return {
        "status": "ok",
        "database": "ok",
        "knowledge_graph": "ok" if rdf.exists() else "missing",
        "systems": len(repo.systems),
        "resources": len(repo.resource_by_id),
        "fields": len(repo.data_resources),
        "fixture_records": repo.processing_summary.get("fixture_records", 0),
    }


def _connected_subgraph(start: str, nodes: list[dict], edges: list[dict], max_depth: int, target: str = "") -> dict:
    adjacency: dict[str, list[dict]] = {}
    for edge in edges:
        adjacency.setdefault(edge["source"], []).append(edge)
        adjacency.setdefault(edge["target"], []).append(edge)
    visited = {start}
    selected_edges: list[dict] = []
    frontier = {start}
    for _ in range(max_depth):
        next_frontier: set[str] = set()
        for current in frontier:
            for edge in adjacency.get(current, []):
                selected_edges.append(edge)
                other = edge["target"] if edge["source"] == current else edge["source"]
                if other not in visited:
                    visited.add(other)
                    next_frontier.add(other)
        if target and target in visited:
            break
        frontier = next_frontier
        if not frontier:
            break
    return {
        "nodes": [node for node in nodes if node["id"] in visited],
        "edges": list({edge["id"]: edge for edge in selected_edges}.values()),
    }


def _card_markdown(card: dict) -> str:
    lines = [f"# {card['service_name']}", "", f"- 服务类型：{card['service_type']}", f"- 业务目标：{card['business_goal']}"]
    lines.extend(["", "## 输入参数", ""])
    lines.extend(f"- {item['name']}（{item['business_concept']}）" for item in card.get("inputs", []))
    lines.extend(["", "## 输出属性", ""])
    lines.extend(f"- {item['name']}（{item['business_concept']}）" for item in card.get("outputs", []))
    lines.extend(["", "## 来源表", ""])
    lines.extend(f"- `{item['table_name']}`：{item['resource_name']}" for item in card.get("source_tables_and_fields", []))
    lines.extend(["", "## 关联锚点", ""])
    lines.extend(f"- {item['concept_label']}：{item['confidence_level']} 级；{item['reason']}" for item in card.get("join_anchors", []))
    for heading, key in [
        ("共享约束", "sharing_constraints"),
        ("开放约束", "open_constraints"),
        ("安全约束", "security_constraints"),
        ("需业务确认", "business_confirmations"),
        ("当前能力限制", "limitations"),
    ]:
        lines.extend(["", f"## {heading}", ""])
        lines.extend(f"- {value}" for value in card.get(key, []))
    lines.extend(["", "## 证据 ID", "", *[f"- `{value}`" for value in card.get("evidence_ids", [])]])
    return "\n".join(lines) + "\n"


def _run_agent_job(run_id: str, question: str, target_user: str) -> None:
    db = SessionLocal()
    sequence = 0

    def event(step: str, message: str, event_payload: dict[str, Any]) -> None:
        nonlocal sequence
        sequence += 1
        db.add(
            AgentEvent(
                run_id=run_id,
                sequence=sequence,
                step=step,
                status="completed",
                message=message,
                payload=event_payload,
            )
        )
        db.commit()

    try:
        run = db.get(AgentRun, run_id)
        if run is None:
            raise RuntimeError("运行记录不存在")
        result = ServiceDiscoveryOrchestrator(get_repository()).analyze(question, target_user, event)
        run.status = "completed"
        run.scenario_type = result.get("scenario", {}).get("type", "")
        run.result = result
        run.completed_at = datetime.now(timezone.utc)
        card = result.get("service_card")
        if card:
            db.merge(ServiceCardRecord(id=card["id"], run_id=run_id, data=card))
        db.commit()
    except Exception as exc:
        db.rollback()
        failed_run = db.get(AgentRun, run_id)
        if failed_run is not None:
            failed_run.status = "failed"
            failed_run.error_message = str(exc)
            failed_run.completed_at = datetime.now(timezone.utc)
            db.commit()
    finally:
        db.close()


def _run_import_job(job_id: str) -> None:
    from data_pipeline.process_all import main as process_all

    db = SessionLocal()
    try:
        process_all()
        job = db.get(ImportJob, job_id)
        summary_path = DATA_DIR / "processed" / "data_processing_summary.json"
        job.status = "completed"
        job.summary = json.loads(summary_path.read_text(encoding="utf-8"))
        job.completed_at = datetime.now(timezone.utc)
        get_repository().reload()
        db.commit()
    except Exception as exc:
        job = db.get(ImportJob, job_id)
        if job:
            job.status = "failed"
            job.error_message = str(exc)
            job.completed_at = datetime.now(timezone.utc)
            db.commit()
    finally:
        db.close()


def _safe_extract_zip(archive: Path, destination: Path, max_uncompressed_bytes: int) -> list[str]:
    """Extract supported source documents while blocking traversal and zip bombs."""
    extracted: list[str] = []
    total = 0
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as bundle:
        for info in bundle.infolist():
            if info.is_dir():
                continue
            relative = Path(info.filename.replace("\\", "/"))
            if relative.is_absolute() or ".." in relative.parts:
                raise HTTPException(status_code=400, detail=f"ZIP 包含不安全路径：{info.filename}")
            if relative.suffix.lower() not in SUPPORTED_UPLOAD_SUFFIXES - {".zip"}:
                continue
            total += info.file_size
            if total > max_uncompressed_bytes:
                raise HTTPException(status_code=413, detail="ZIP 解压后文件总量超过限制")
            target = destination.joinpath(*relative.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with bundle.open(info) as source, target.open("wb") as output:
                while chunk := source.read(1024 * 1024):
                    output.write(chunk)
            extracted.append(str(relative).replace("\\", "/"))
    if not extracted:
        raise HTTPException(status_code=400, detail="ZIP 中没有可导入的 Excel、Word、PDF 或 Draw.io 文件")
    return extracted
