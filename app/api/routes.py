from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, File, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse

from app.api.schemas import (
    ImportOpenApiResponse,
    JobStatus,
    MetricsSnapshot,
    RunTestRequest,
    ScenarioTemplate,
)
from app.services.job_store import store
from app.services.locust_runner import build_metrics_snapshot, start_job, stop_job
from app.services.openapi_parser import parse_openapi
from app.services.template_export import build_template
from app.auth import get_username_from_request

router = APIRouter(prefix="/api")


@router.post("/openapi/import", response_model=ImportOpenApiResponse)
async def import_openapi(file: UploadFile = File(...)) -> ImportOpenApiResponse:
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty OpenAPI file")
    try:
        endpoints, meta, warnings = parse_openapi(raw)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"Invalid OpenAPI: {exc}") from exc

    template = build_template(endpoints, meta)
    scenario_id = store.save_scenario(
        template,
        openapi_bytes=raw,
        source_name=file.filename or "openapi.json",
        source_type="openapi",
    )
    return ImportOpenApiResponse(
        scenario_id=scenario_id,
        title=meta.get("title"),
        version=meta.get("version"),
        endpoint_count=len(endpoints),
        endpoints=endpoints,
        warnings=warnings,
    )


@router.get("/scenarios")
async def list_scenarios() -> list[dict[str, Any]]:
    return store.list_scenarios()


@router.get("/scenarios/{scenario_id}/template")
async def get_template(scenario_id: str) -> ScenarioTemplate:
    record = store.get_scenario(scenario_id)
    if not record:
        raise HTTPException(status_code=404, detail="Scenario not found")
    return record.template


@router.get("/scenarios/{scenario_id}/template/export")
async def export_template(scenario_id: str) -> FileResponse:
    record = store.get_scenario(scenario_id)
    if not record:
        raise HTTPException(status_code=404, detail="Scenario not found")
    from app.config import TEMPLATES_DIR

    path = TEMPLATES_DIR / f"{scenario_id}.template.json"
    if not path.exists():
        path.write_text(
            json.dumps(record.template.model_dump(mode="json"), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
    return FileResponse(
        path,
        media_type="application/json",
        filename=f"{record.template.name or 'qc'}-template.json",
    )


@router.post("/templates/import")
async def import_template(file: UploadFile = File(...)) -> dict[str, Any]:
    raw = await file.read()
    try:
        data = json.loads(raw.decode("utf-8"))
        template = ScenarioTemplate.model_validate(data)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"Invalid template JSON: {exc}") from exc
    scenario_id = store.save_scenario(
        template,
        source_name=file.filename or "template.json",
        source_type="template",
    )
    return {
        "scenario_id": scenario_id,
        "name": template.name,
        "source_name": file.filename or "template.json",
        "endpoint_count": len(template.endpoints),
        "enabled_count": sum(1 for e in template.endpoints if e.enabled),
        "load": template.load.model_dump(),
    }


@router.put("/scenarios/{scenario_id}/template")
async def update_template(scenario_id: str, template: ScenarioTemplate) -> ScenarioTemplate:
    if not store.get_scenario(scenario_id):
        raise HTTPException(status_code=404, detail="Scenario not found")
    store.update_scenario_template(scenario_id, template)
    return template


@router.post("/tests/run", response_model=JobStatus)
async def run_test(payload: RunTestRequest) -> JobStatus:
    template: ScenarioTemplate | None = payload.template
    scenario_id = payload.scenario_id
    if scenario_id:
        record = store.get_scenario(scenario_id)
        if not record:
            raise HTTPException(status_code=404, detail="Scenario not found")
        template = payload.template or record.template
    if template is None:
        raise HTTPException(status_code=400, detail="Provide scenario_id or template")

    enabled = [e for e in template.endpoints if e.enabled]
    if not enabled:
        raise HTTPException(status_code=400, detail="Enable at least one endpoint")

    # Persist form edits before run
    if scenario_id and payload.template:
        store.update_scenario_template(scenario_id, template)

    job = store.create_job(template, scenario_id=scenario_id)
    import asyncio

    asyncio.create_task(start_job(job))
    return JobStatus(
        job_id=job.job_id,
        status="pending",
        message="Job queued",
        config=template.load,
    )


@router.get("/tests", response_model=list[JobStatus])
async def list_tests() -> list[JobStatus]:
    return store.list_jobs()


@router.get("/tests/{job_id}", response_model=JobStatus)
async def get_test(job_id: str) -> JobStatus:
    job = store.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return JobStatus(
        job_id=job.job_id,
        status=job.status,  # type: ignore[arg-type]
        message=job.message,
        started_at=job.started_at,
        finished_at=job.finished_at,
        config=job.template.load,
    )


@router.get("/tests/{job_id}/metrics", response_model=MetricsSnapshot)
async def get_metrics(job_id: str) -> MetricsSnapshot:
    job = store.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    snapshot = build_metrics_snapshot(job)
    with job.lock:
        job.metrics = snapshot
    return snapshot


@router.post("/tests/{job_id}/stop", response_model=JobStatus)
async def stop_test(job_id: str) -> JobStatus:
    job = store.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    stop_job(job)
    return JobStatus(
        job_id=job.job_id,
        status=job.status,  # type: ignore[arg-type]
        message=job.message,
        started_at=job.started_at,
        finished_at=job.finished_at,
        config=job.template.load,
    )


@router.get("/tests/{job_id}/report")
async def get_report(job_id: str) -> FileResponse:
    job = store.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    report = job.job_dir / "report.html"
    if not report.exists():
        raise HTTPException(status_code=404, detail="Report not ready yet")
    return FileResponse(report, media_type="text/html", filename=f"qc-report-{job_id}.html")


@router.websocket("/tests/{job_id}/ws")
async def metrics_ws(websocket: WebSocket, job_id: str) -> None:
    # Cookie is available on the handshake request
    user = get_username_from_request(websocket)
    if not user:
        await websocket.close(code=4401)
        return
    job = store.get_job(job_id)
    if not job:
        await websocket.close(code=4404)
        return
    await websocket.accept()
    job.subscribers.append(websocket)
    try:
        snapshot = build_metrics_snapshot(job)
        await websocket.send_json(snapshot.model_dump(mode="json"))
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        if websocket in job.subscribers:
            job.subscribers.remove(websocket)
