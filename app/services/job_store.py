from __future__ import annotations

import json
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from app.api.schemas import JobStatus, MetricsSnapshot, ScenarioTemplate
from app.config import DATA_DIR, JOBS_DIR, SPECS_DIR, TEMPLATES_DIR

INDEX_PATH = DATA_DIR / "scenarios_index.json"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class ScenarioRecord:
    scenario_id: str
    template: ScenarioTemplate
    created_at: str
    source_name: str = "untitled"
    source_type: Literal["openapi", "template"] = "openapi"
    openapi_path: Path | None = None


@dataclass
class JobRecord:
    job_id: str
    status: str
    template: ScenarioTemplate
    created_at: str
    started_at: str | None = None
    finished_at: str | None = None
    message: str | None = None
    process: Any | None = None
    metrics: MetricsSnapshot | None = None
    subscribers: list[Any] = field(default_factory=list)
    lock: threading.Lock = field(default_factory=threading.Lock)
    scenario_id: str | None = None

    @property
    def job_dir(self) -> Path:
        path = JOBS_DIR / self.job_id
        path.mkdir(parents=True, exist_ok=True)
        return path


class JobStore:
    def __init__(self) -> None:
        self._scenarios: dict[str, ScenarioRecord] = {}
        self._jobs: dict[str, JobRecord] = {}
        self._lock = threading.Lock()
        self._load_index()

    def _load_index(self) -> None:
        if not INDEX_PATH.exists():
            return
        try:
            data = json.loads(INDEX_PATH.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            return
        for item in data.get("scenarios") or []:
            sid = item.get("scenario_id")
            if not sid:
                continue
            tpl_path = TEMPLATES_DIR / f"{sid}.template.json"
            if not tpl_path.exists():
                continue
            try:
                template = ScenarioTemplate.model_validate(
                    json.loads(tpl_path.read_text(encoding="utf-8"))
                )
            except Exception:  # noqa: BLE001
                continue
            openapi_path = SPECS_DIR / f"{sid}.openapi.json"
            self._scenarios[sid] = ScenarioRecord(
                scenario_id=sid,
                template=template,
                created_at=item.get("created_at") or _utc_now(),
                source_name=item.get("source_name") or template.name or sid,
                source_type=item.get("source_type") or "openapi",
                openapi_path=openapi_path if openapi_path.exists() else None,
            )

    def _persist_index(self) -> None:
        items = []
        for rec in self._scenarios.values():
            items.append(
                {
                    "scenario_id": rec.scenario_id,
                    "name": rec.template.name,
                    "source_name": rec.source_name,
                    "source_type": rec.source_type,
                    "created_at": rec.created_at,
                    "endpoint_count": len(rec.template.endpoints),
                    "enabled_count": sum(1 for e in rec.template.endpoints if e.enabled),
                    "host": rec.template.load.host,
                }
            )
        items.sort(key=lambda x: x["created_at"], reverse=True)
        INDEX_PATH.write_text(
            json.dumps({"scenarios": items}, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def save_scenario(
        self,
        template: ScenarioTemplate,
        openapi_bytes: bytes | None = None,
        *,
        source_name: str = "untitled",
        source_type: Literal["openapi", "template"] = "openapi",
    ) -> str:
        scenario_id = str(uuid.uuid4())
        openapi_path = None
        if openapi_bytes is not None:
            openapi_path = SPECS_DIR / f"{scenario_id}.openapi.json"
            openapi_path.write_bytes(openapi_bytes)
        template_path = TEMPLATES_DIR / f"{scenario_id}.template.json"
        template_path.write_text(
            json.dumps(template.model_dump(mode="json"), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        record = ScenarioRecord(
            scenario_id=scenario_id,
            template=template,
            created_at=_utc_now(),
            source_name=source_name,
            source_type=source_type,
            openapi_path=openapi_path,
        )
        with self._lock:
            self._scenarios[scenario_id] = record
            self._persist_index()
        return scenario_id

    def get_scenario(self, scenario_id: str) -> ScenarioRecord | None:
        return self._scenarios.get(scenario_id)

    def list_scenarios(self) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for rec in self._scenarios.values():
            rows.append(
                {
                    "scenario_id": rec.scenario_id,
                    "name": rec.template.name,
                    "source_name": rec.source_name,
                    "source_type": rec.source_type,
                    "created_at": rec.created_at,
                    "endpoint_count": len(rec.template.endpoints),
                    "enabled_count": sum(1 for e in rec.template.endpoints if e.enabled),
                    "host": rec.template.load.host,
                    "users": rec.template.load.users,
                }
            )
        rows.sort(key=lambda x: x["created_at"], reverse=True)
        return rows

    def update_scenario_template(self, scenario_id: str, template: ScenarioTemplate) -> None:
        record = self._scenarios.get(scenario_id)
        if not record:
            raise KeyError(scenario_id)
        record.template = template
        template_path = TEMPLATES_DIR / f"{scenario_id}.template.json"
        template_path.write_text(
            json.dumps(template.model_dump(mode="json"), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        with self._lock:
            self._persist_index()

    def create_job(self, template: ScenarioTemplate, scenario_id: str | None = None) -> JobRecord:
        job_id = str(uuid.uuid4())
        job = JobRecord(
            job_id=job_id,
            status="pending",
            template=template,
            created_at=_utc_now(),
            metrics=MetricsSnapshot(job_id=job_id, status="pending"),
            scenario_id=scenario_id,
        )
        _ = job.job_dir
        with self._lock:
            self._jobs[job_id] = job
        return job

    def get_job(self, job_id: str) -> JobRecord | None:
        return self._jobs.get(job_id)

    def list_jobs(self) -> list[JobStatus]:
        result: list[JobStatus] = []
        for job in self._jobs.values():
            result.append(
                JobStatus(
                    job_id=job.job_id,
                    status=job.status,  # type: ignore[arg-type]
                    message=job.message,
                    started_at=job.started_at,
                    finished_at=job.finished_at,
                    config=job.template.load,
                )
            )
        return sorted(result, key=lambda j: j.started_at or j.job_id, reverse=True)

    def set_status(self, job_id: str, status: str, message: str | None = None) -> None:
        job = self._jobs[job_id]
        with job.lock:
            job.status = status
            if message is not None:
                job.message = message
            if status == "running" and not job.started_at:
                job.started_at = _utc_now()
            if status in {"completed", "failed", "stopped"}:
                job.finished_at = _utc_now()
            if job.metrics:
                job.metrics.status = status


store = JobStore()
