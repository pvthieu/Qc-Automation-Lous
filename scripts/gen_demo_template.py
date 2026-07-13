from __future__ import annotations

import json
from pathlib import Path

from app.services.openapi_parser import parse_openapi
from app.services.template_export import build_template

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "samples" / "demo.openapi.json"
OUT = ROOT / "samples" / "demo.template.json"

# Safe-ish defaults for first load run against local demo_api
PREFERRED_ENABLED = {
    ("GET", "/health"),
    ("GET", "/ready"),
    ("GET", "/get"),
    ("GET", "/products"),
    ("GET", "/products/{product_id}"),
    ("GET", "/search"),
    ("GET", "/reports/summary"),
    ("GET", "/uuid"),
    ("POST", "/post"),
    ("POST", "/auth/login"),
}


def main() -> None:
    endpoints, meta, _ = parse_openapi(SPEC.read_bytes())
    template = build_template(endpoints, meta, name="Demo Shop API local")
    template.load.host = "http://127.0.0.1:9000"
    template.load.users = 10
    template.load.spawn_rate = 2
    template.load.run_time = "30s"
    template.auth.type = "none"

    for ep in template.endpoints:
        key = (ep.method.upper(), ep.path)
        ep.enabled = key in PREFERRED_ENABLED
        if ep.path == "/products/{product_id}":
            ep.path_params = {"product_id": "p-001"}
        if ep.path == "/status/{code}":
            ep.path_params = {"code": 200}
            ep.enabled = False
        if ep.path == "/delay/{seconds}":
            ep.path_params = {"seconds": 0.1}
            ep.enabled = False
        if ep.path == "/cpu/{n}":
            ep.path_params = {"n": 2000}
            ep.enabled = False
        if ep.path == "/flaky":
            ep.enabled = False
        if ep.path == "/auth/me" or ep.path == "/secure/secret":
            ep.enabled = False  # enable after login + bearer in template
        if ep.method == "POST" and ep.path == "/post":
            ep.body = {"name": "widget", "qty": 2, "meta": {}}
        if ep.method == "POST" and ep.path == "/auth/login":
            ep.body = {"username": "demo", "password": "demo123"}
        if ep.path == "/get":
            ep.query_params = {"page": 1, "q": "demo"}
        if ep.path == "/products":
            ep.query_params = {"page": 1, "page_size": 10}
        if ep.path == "/search":
            ep.query_params = {"q": "wid", "limit": 10}
        # weights: prefer list/health
        if ep.path in ("/products", "/health", "/get"):
            ep.weight = 5
        elif ep.path == "/flaky":
            ep.weight = 1

    OUT.write_text(
        json.dumps(template.model_dump(mode="json"), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    enabled = sum(1 for e in template.endpoints if e.enabled)
    print(f"Wrote {OUT} ({enabled}/{len(template.endpoints)} enabled)")


if __name__ == "__main__":
    main()
