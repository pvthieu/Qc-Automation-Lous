from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware

from app.api.routes import router
from app.auth import get_username_from_request, is_public_path, router as auth_router
from app.config import DATA_DIR

STATIC_DIR = Path(__file__).resolve().parent / "static"

app = FastAPI(
    title="QC-app",
    description="OpenAPI → Locust load QC with realtime metrics",
    version="0.2.0",
)


class AuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if request.method == "OPTIONS" or is_public_path(path):
            return await call_next(request)

        user = get_username_from_request(request)
        if user:
            request.state.user = user
            return await call_next(request)

        # Browser navigation → login page; API/WS → 401 JSON
        accept = request.headers.get("accept", "")
        is_api = path.startswith("/api/") or path.startswith("/ws")
        wants_html = "text/html" in accept and not is_api
        if wants_html or path == "/":
            return RedirectResponse(url="/login", status_code=302)
        return JSONResponse({"detail": "Not authenticated"}, status_code=401)


app.add_middleware(AuthMiddleware)
app.include_router(auth_router)
app.include_router(router)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/login", response_model=None)
async def login_page(request: Request):
    if get_username_from_request(request):
        return RedirectResponse(url="/", status_code=302)
    return FileResponse(STATIC_DIR / "login.html")


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health")
async def health() -> dict[str, str]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return {"status": "ok"}
