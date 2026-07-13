"""
Demo target API — nhiều thể loại endpoint để QC-app / Locust load test.
Chạy: uvicorn demo_api.main:app --host 127.0.0.1 --port 9000
"""

from __future__ import annotations

import asyncio
import hashlib
import random
import time
import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from fastapi import (
    Depends,
    FastAPI,
    Header,
    HTTPException,
    Path,
    Query,
    Request,
    status,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

app = FastAPI(
    title="Demo Shop API",
    version="1.1.0",
    description=(
        "Target FastAPI với nhiều thể loại API để QC load test: "
        "CRUD, auth, delay, status, search, batch, flaky, CPU-ish."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

security = HTTPBearer(auto_error=False)

# --- in-memory store ---
PRODUCTS: dict[str, dict[str, Any]] = {}
ORDERS: dict[str, dict[str, Any]] = {}
_REQUESTS = 0


def _seed() -> None:
    if PRODUCTS:
        return
    for i, name in enumerate(["widget", "gadget", "sprocket", "coil", "bearing"], start=1):
        pid = f"p-{i:03d}"
        PRODUCTS[pid] = {
            "id": pid,
            "name": name,
            "price": round(10 + i * 3.5, 2),
            "stock": 50 + i * 10,
            "category": "hardware" if i % 2 else "tools",
            "active": True,
            "tags": ["demo", name],
        }


_seed()


# --- models ---
class ProductCreate(BaseModel):
    name: str = Field(examples=["widget"])
    price: float = Field(gt=0, examples=[19.9])
    stock: int = Field(ge=0, default=10, examples=[25])
    category: str = Field(default="general", examples=["hardware"])
    tags: list[str] = Field(default_factory=list)


class ProductUpdate(BaseModel):
    name: str | None = None
    price: float | None = Field(default=None, gt=0)
    stock: int | None = Field(default=None, ge=0)
    category: str | None = None
    active: bool | None = None
    tags: list[str] | None = None


class OrderCreate(BaseModel):
    product_id: str = Field(examples=["p-001"])
    quantity: int = Field(ge=1, le=100, examples=[2])
    note: str | None = Field(default=None, examples=["rush"])


class OrderStatus(str, Enum):
    pending = "pending"
    paid = "paid"
    shipped = "shipped"
    cancelled = "cancelled"


class LoginRequest(BaseModel):
    username: str = Field(examples=["demo"])
    password: str = Field(examples=["demo123"])


class EchoBody(BaseModel):
    name: str = Field(examples=["widget"])
    qty: int = Field(default=1, examples=[2])
    meta: dict[str, Any] = Field(default_factory=dict)


class BatchItem(BaseModel):
    op: str = Field(examples=["ping"])
    payload: dict[str, Any] = Field(default_factory=dict)


class BatchRequest(BaseModel):
    items: list[BatchItem] = Field(min_length=1, max_length=50)


# --- helpers ---
def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _bump() -> int:
    global _REQUESTS
    _REQUESTS += 1
    return _REQUESTS


def require_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
) -> str:
    if credentials is None or not credentials.credentials:
        raise HTTPException(status_code=401, detail="Missing bearer token")
    token = credentials.credentials
    if not token.startswith("demo-"):
        raise HTTPException(status_code=401, detail="Invalid token")
    return token


# ========== Health / meta ==========
@app.get("/health", tags=["meta"], summary="Liveness probe")
async def health() -> dict[str, Any]:
    _bump()
    return {"status": "ok", "ts": _now()}


@app.get("/ready", tags=["meta"], summary="Readiness probe")
async def ready() -> dict[str, Any]:
    _bump()
    return {"ready": True, "products": len(PRODUCTS), "orders": len(ORDERS)}


@app.get("/metrics/internal", tags=["meta"], summary="Simple counters")
async def internal_metrics() -> dict[str, Any]:
    return {
        "requests_seen": _REQUESTS,
        "products": len(PRODUCTS),
        "orders": len(ORDERS),
    }


# ========== Echo / utility (giống httpbin-style) ==========
@app.get("/get", tags=["echo"], summary="Echo GET + query")
async def echo_get(
    request: Request,
    page: int = Query(1, ge=1, examples=[1]),
    q: str | None = Query(None, examples=["hello"]),
) -> dict[str, Any]:
    _bump()
    return {
        "args": {"page": page, "q": q},
        "headers": dict(request.headers),
        "url": str(request.url),
    }


@app.post("/post", tags=["echo"], summary="Echo POST JSON")
async def echo_post(body: EchoBody) -> dict[str, Any]:
    _bump()
    return {"ok": True, "received": body.model_dump(), "id": str(uuid.uuid4())}


@app.put("/put", tags=["echo"], summary="Echo PUT JSON")
async def echo_put(body: EchoBody) -> dict[str, Any]:
    _bump()
    return {"ok": True, "method": "PUT", "received": body.model_dump()}


@app.patch("/patch", tags=["echo"], summary="Echo PATCH JSON")
async def echo_patch(body: dict[str, Any]) -> dict[str, Any]:
    _bump()
    return {"ok": True, "method": "PATCH", "received": body}


@app.delete("/delete", tags=["echo"], summary="Echo DELETE")
async def echo_delete(id: str = Query("demo", examples=["demo"])) -> dict[str, Any]:
    _bump()
    return {"ok": True, "deleted": id}


@app.get("/status/{code}", tags=["echo"], summary="Return given HTTP status")
async def status_code(code: int = Path(..., ge=100, le=599, examples=[200])) -> Any:
    _bump()
    if code == 200:
        return {"code": code, "message": "ok"}
    raise HTTPException(status_code=code, detail=f"Forced status {code}")


@app.get("/delay/{seconds}", tags=["echo"], summary="Artificial latency")
async def delay(seconds: float = Path(..., ge=0, le=10, examples=[0.2])) -> dict[str, Any]:
    _bump()
    await asyncio.sleep(seconds)
    return {"delayed": seconds, "ts": _now()}


@app.get("/headers", tags=["echo"], summary="Echo request headers")
async def echo_headers(request: Request) -> dict[str, Any]:
    _bump()
    return {"headers": dict(request.headers)}


@app.get("/uuid", tags=["echo"], summary="Random UUID")
async def get_uuid() -> dict[str, str]:
    _bump()
    return {"uuid": str(uuid.uuid4())}


# ========== Auth ==========
@app.post("/auth/login", tags=["auth"], summary="Login → bearer token")
async def login(body: LoginRequest) -> dict[str, Any]:
    _bump()
    if body.username != "demo" or body.password != "demo123":
        raise HTTPException(status_code=401, detail="Bad credentials")
    token = "demo-" + hashlib.sha256(f"{body.username}:{time.time()}".encode()).hexdigest()[:24]
    return {"access_token": token, "token_type": "bearer", "expires_in": 3600}


@app.get("/auth/me", tags=["auth"], summary="Current user (requires Bearer)")
async def me(token: str = Depends(require_token)) -> dict[str, Any]:
    _bump()
    return {"user": "demo", "token_prefix": token[:12], "roles": ["tester"]}


@app.get("/secure/secret", tags=["auth"], summary="Protected resource")
async def secure_secret(token: str = Depends(require_token)) -> dict[str, Any]:
    _bump()
    return {"secret": "qc-load-ok", "token_ok": True}


# ========== Products CRUD ==========
@app.get("/products", tags=["products"], summary="List products (filter + pagination)")
async def list_products(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    category: str | None = None,
    q: str | None = Query(None, description="Search in name"),
    active: bool | None = None,
) -> dict[str, Any]:
    _bump()
    items = list(PRODUCTS.values())
    if category:
        items = [p for p in items if p["category"] == category]
    if q:
        ql = q.lower()
        items = [p for p in items if ql in p["name"].lower()]
    if active is not None:
        items = [p for p in items if p["active"] is active]
    total = len(items)
    start = (page - 1) * page_size
    slice_ = items[start : start + page_size]
    return {"total": total, "page": page, "page_size": page_size, "items": slice_}


@app.get("/products/{product_id}", tags=["products"], summary="Get product by id")
async def get_product(product_id: str = Path(..., examples=["p-001"])) -> dict[str, Any]:
    _bump()
    product = PRODUCTS.get(product_id)
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    return product


@app.post("/products", tags=["products"], summary="Create product", status_code=201)
async def create_product(body: ProductCreate) -> dict[str, Any]:
    _bump()
    pid = f"p-{uuid.uuid4().hex[:6]}"
    product = {
        "id": pid,
        "name": body.name,
        "price": body.price,
        "stock": body.stock,
        "category": body.category,
        "active": True,
        "tags": body.tags,
    }
    PRODUCTS[pid] = product
    return product


@app.put("/products/{product_id}", tags=["products"], summary="Replace product")
async def replace_product(product_id: str, body: ProductCreate) -> dict[str, Any]:
    _bump()
    if product_id not in PRODUCTS:
        raise HTTPException(status_code=404, detail="Product not found")
    product = {
        "id": product_id,
        "name": body.name,
        "price": body.price,
        "stock": body.stock,
        "category": body.category,
        "active": True,
        "tags": body.tags,
    }
    PRODUCTS[product_id] = product
    return product


@app.patch("/products/{product_id}", tags=["products"], summary="Partial update product")
async def patch_product(product_id: str, body: ProductUpdate) -> dict[str, Any]:
    _bump()
    product = PRODUCTS.get(product_id)
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    data = body.model_dump(exclude_unset=True)
    product.update(data)
    return product


@app.delete("/products/{product_id}", tags=["products"], summary="Delete product")
async def delete_product(product_id: str) -> dict[str, Any]:
    _bump()
    if product_id not in PRODUCTS:
        raise HTTPException(status_code=404, detail="Product not found")
    del PRODUCTS[product_id]
    return {"deleted": product_id}


# ========== Orders ==========
@app.get("/orders", tags=["orders"], summary="List orders")
async def list_orders(
    status_filter: OrderStatus | None = Query(None, alias="status"),
) -> dict[str, Any]:
    _bump()
    items = list(ORDERS.values())
    if status_filter:
        items = [o for o in items if o["status"] == status_filter.value]
    return {"total": len(items), "items": items}


@app.post("/orders", tags=["orders"], summary="Create order", status_code=201)
async def create_order(body: OrderCreate) -> dict[str, Any]:
    _bump()
    product = PRODUCTS.get(body.product_id)
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    if product["stock"] < body.quantity:
        raise HTTPException(status_code=409, detail="Insufficient stock")
    product["stock"] -= body.quantity
    oid = f"o-{uuid.uuid4().hex[:8]}"
    order = {
        "id": oid,
        "product_id": body.product_id,
        "quantity": body.quantity,
        "note": body.note,
        "status": OrderStatus.pending.value,
        "total": round(product["price"] * body.quantity, 2),
        "created_at": _now(),
    }
    ORDERS[oid] = order
    return order


@app.get("/orders/{order_id}", tags=["orders"], summary="Get order")
async def get_order(order_id: str = Path(..., examples=["o-demo"])) -> dict[str, Any]:
    _bump()
    order = ORDERS.get(order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    return order


@app.patch("/orders/{order_id}/status", tags=["orders"], summary="Update order status")
async def update_order_status(
    order_id: str,
    new_status: OrderStatus = Query(..., alias="status"),
) -> dict[str, Any]:
    _bump()
    order = ORDERS.get(order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    order["status"] = new_status.value
    order["updated_at"] = _now()
    return order


# ========== Search / report ==========
@app.get("/search", tags=["search"], summary="Cross search products")
async def search(
    q: str = Query(..., min_length=1, examples=["wid"]),
    limit: int = Query(10, ge=1, le=50),
) -> dict[str, Any]:
    _bump()
    ql = q.lower()
    hits = [p for p in PRODUCTS.values() if ql in p["name"].lower() or ql in p["category"].lower()]
    return {"q": q, "count": len(hits[:limit]), "items": hits[:limit]}


@app.get("/reports/summary", tags=["reports"], summary="Aggregate summary")
async def report_summary() -> dict[str, Any]:
    _bump()
    return {
        "products": len(PRODUCTS),
        "orders": len(ORDERS),
        "revenue": round(sum(o["total"] for o in ORDERS.values()), 2),
        "generated_at": _now(),
    }


# ========== Batch / flaky / stress ==========
@app.post("/batch", tags=["advanced"], summary="Batch ops (multi-item)")
async def batch(body: BatchRequest) -> dict[str, Any]:
    _bump()
    results = []
    for item in body.items:
        if item.op == "ping":
            results.append({"op": "ping", "ok": True})
        elif item.op == "echo":
            results.append({"op": "echo", "payload": item.payload})
        else:
            results.append({"op": item.op, "ok": False, "error": "unknown op"})
    return {"count": len(results), "results": results}


@app.get("/flaky", tags=["advanced"], summary="Random 200/500 (~30% fail)")
async def flaky(fail_rate: float = Query(0.3, ge=0, le=1)) -> dict[str, Any]:
    _bump()
    if random.random() < fail_rate:
        raise HTTPException(status_code=500, detail="Flaky failure")
    return {"ok": True, "fail_rate": fail_rate}


@app.get("/cpu/{n}", tags=["advanced"], summary="Light CPU burn (hash loop)")
async def cpu_burn(n: int = Path(..., ge=1, le=200_000, examples=[5000])) -> dict[str, Any]:
    _bump()
    started = time.perf_counter()
    acc = b"qc"
    for i in range(n):
        acc = hashlib.sha256(acc + str(i).encode()).digest()
    elapsed_ms = (time.perf_counter() - started) * 1000
    return {"n": n, "digest": acc.hex()[:16], "elapsed_ms": round(elapsed_ms, 2)}


@app.get("/headers-check", tags=["advanced"], summary="Require custom header X-Client-Id")
async def headers_check(x_client_id: str | None = Header(default=None)) -> dict[str, Any]:
    _bump()
    if not x_client_id:
        raise HTTPException(status_code=400, detail="Missing X-Client-Id")
    return {"client_id": x_client_id, "ok": True}


@app.get("/", tags=["meta"], summary="API index")
async def root() -> dict[str, Any]:
    return {
        "name": "Demo Shop API",
        "docs": "/docs",
        "openapi": "/openapi.json",
        "hint": "Import /openapi.json vào QC-app để load test",
    }
