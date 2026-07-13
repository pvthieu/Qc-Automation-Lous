from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import router
from app.config import DATA_DIR

STATIC_DIR = Path(__file__).resolve().parent / "static"

app = FastAPI(
    title="QC-app",
    description="OpenAPI → Locust load QC with realtime metrics",
    version="0.1.0",
)

app.include_router(router)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health")
async def health() -> dict[str, str]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return {"status": "ok"}
