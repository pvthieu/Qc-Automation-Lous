"""
Locust runner — chạy trực tiếp: python run_locust.py

(Không đặt tên file là locust.py — sẽ đè package `locust`.)

- .env      : HOST, PORT, USERS, SPAWN_RATE, TOKEN, APIS_FILE, ...
- apis.json : danh sách API (method, path, headers, params, body, ...)
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

import gevent
from locust import HttpUser, between, task
from locust.env import Environment

ROOT = Path(__file__).resolve().parent
ENV_PATH = Path(os.environ.get("LOCUST_ENV_FILE", ROOT / ".env"))


# ---------------------------------------------------------------------------
# .env
# ---------------------------------------------------------------------------
def load_dotenv(path: Path) -> dict[str, str]:
    data: dict[str, str] = {}
    if not path.exists():
        return data
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            data[key.strip()] = value.strip().strip('"').strip("'")
    return data


_ENV = {**load_dotenv(ENV_PATH), **os.environ}


def env_str(key: str, default: str = "") -> str:
    return str(_ENV.get(key, default))


def env_int(key: str, default: int) -> int:
    try:
        return int(_ENV.get(key, default))
    except (TypeError, ValueError):
        return default


def env_float(key: str, default: float) -> float:
    try:
        return float(_ENV.get(key, default))
    except (TypeError, ValueError):
        return default


def env_bool(key: str, default: bool = False) -> bool:
    val = _ENV.get(key)
    if val is None:
        return default
    return str(val).strip().lower() in ("1", "true", "yes", "on")


HOST = env_str("HOST", "http://127.0.0.1:9000").rstrip("/")
BEARER_TOKEN = env_str("TOKEN", "")
USERS = env_int("USERS", 10)
SPAWN_RATE = env_float("SPAWN_RATE", 2.0)
RUN_TIME = env_int("RUN_TIME", 60)
PORT = env_int("PORT", 8089)
HEADLESS = env_bool("HEADLESS", False)
WAIT_TIME_MIN = env_float("WAIT_TIME_MIN", 0.5)
WAIT_TIME_MAX = env_float("WAIT_TIME_MAX", 1.5)
APIS_FILE = env_str("APIS_FILE", str(ROOT / "apis.json"))
DEFAULT_HEADERS = {
    "Accept": "application/json",
}
if BEARER_TOKEN:
    DEFAULT_HEADERS["Authorization"] = f"Bearer {BEARER_TOKEN}"


# ---------------------------------------------------------------------------
# apis.json
# ---------------------------------------------------------------------------
def load_apis(path: str | Path) -> list[dict[str, Any]]:
    path = Path(path)
    if not path.exists():
        print(f"❌ Không tìm thấy file API: {path}")
        sys.exit(1)

    with path.open(encoding="utf-8") as fh:
        raw = json.load(fh)

    if isinstance(raw, list):
        items = raw
    elif isinstance(raw, dict):
        items = raw.get("apis") or raw.get("endpoints") or []
    else:
        print("❌ File JSON phải là list hoặc object có key 'apis'.")
        sys.exit(1)

    apis: list[dict[str, Any]] = []
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        method = str(item.get("method", "GET")).upper()
        path_tpl = item.get("path") or item.get("url")
        if not path_tpl:
            print(f"⚠️  Bỏ qua API #{i}: thiếu path")
            continue
        if item.get("enabled", True) is False:
            continue

        apis.append(
            {
                "name": item.get("name") or f"{method} {path_tpl}",
                "method": method,
                "path": path_tpl,
                "weight": max(1, int(item.get("weight", 1))),
                "headers": dict(item.get("headers") or {}),
                "params": dict(item.get("params") or item.get("query") or item.get("query_params") or {}),
                "path_params": dict(item.get("path_params") or {}),
                "body": item.get("body"),
                "json": item.get("json"),
                "data": item.get("data"),
                "expected_status": item.get("expected_status", 200),
            }
        )
    return apis


def fill_path(path: str, path_params: dict[str, Any]) -> str:
    result = path
    for key, value in path_params.items():
        result = result.replace("{" + str(key) + "}", str(value))
    return result


def make_task(api: dict[str, Any]):
    method = api["method"].lower()
    name = api["name"]
    weight = api["weight"]
    expected = api["expected_status"]

    def _task(self):
        path = fill_path(api["path"], api["path_params"])
        url = urljoin(self.host.rstrip("/") + "/", path.lstrip("/"))
        headers = {**self.headers, **api["headers"]}
        kwargs: dict[str, Any] = {
            "name": name,
            "headers": headers,
            "params": api["params"] or None,
            "catch_response": True,
        }
        if api.get("json") is not None:
            kwargs["json"] = api["json"]
        elif api.get("body") is not None:
            # body là object → json; string → raw data
            if isinstance(api["body"], (dict, list)):
                kwargs["json"] = api["body"]
            else:
                kwargs["data"] = api["body"]
        elif api.get("data") is not None:
            kwargs["data"] = api["data"]

        client_method = getattr(self.client, method, None)
        if client_method is None:
            raise ValueError(f"Unsupported HTTP method: {api['method']}")

        with client_method(url, **kwargs) as response:
            if expected is not None and response.status_code != expected:
                response.failure(f"expected {expected}, got {response.status_code}")
            elif response.status_code >= 400:
                response.failure(f"HTTP {response.status_code}")
            else:
                response.success()

    safe = "".join(ch if ch.isalnum() else "_" for ch in f"{api['method']}_{api['path']}")
    _task.__name__ = f"t_{safe[:60]}"
    return task(weight)(_task)


def build_user_class(apis: list[dict[str, Any]]):
    def on_start(self):
        self.headers = dict(DEFAULT_HEADERS)

    attrs: dict[str, Any] = {
        "wait_time": between(WAIT_TIME_MIN, WAIT_TIME_MAX),
        "host": HOST,
        "on_start": on_start,
    }
    for api in apis:
        fn = make_task(api)
        attrs[fn.__name__] = fn
    return type("ApiJsonUser", (HttpUser,), attrs)


def main() -> None:
    if not HOST:
        print("❌ Thiếu HOST trong .env")
        sys.exit(1)

    apis = load_apis(APIS_FILE)
    if not apis:
        print(f"❌ Không có API enabled trong {APIS_FILE}")
        sys.exit(1)

    print("=" * 64)
    print(f"✅ Loaded {len(apis)} API từ {APIS_FILE}")
    for api in apis:
        filled = fill_path(api["path"], api["path_params"])
        print(f"   - [{api['weight']}] {api['method']} {filled}  ({api['name']})")
    print(f"🎯 HOST={HOST}")
    print(f"👤 USERS={USERS}  SPAWN_RATE={SPAWN_RATE}  RUN_TIME={RUN_TIME}s  HEADLESS={HEADLESS}")
    print("=" * 64)

    user_cls = build_user_class(apis)
    env = Environment(user_classes=[user_cls], host=HOST)
    env.create_local_runner()

    if HEADLESS:
        env.runner.start(USERS, spawn_rate=SPAWN_RATE)
        gevent.spawn_later(RUN_TIME, lambda: env.runner.quit())
        env.runner.greenlet.join()
        print("✅ Headless run finished.")
    else:
        web_ui = env.create_web_ui(host="0.0.0.0", port=PORT)
        # Auto-start users khi mở Web UI (có thể Stop/Start lại trên UI)
        env.runner.start(USERS, spawn_rate=SPAWN_RATE)
        print(f"🖥️  Locust Web UI: http://127.0.0.1:{PORT}")
        print("Nhấn Ctrl+C để dừng.\n")
        try:
            gevent.wait()
        except KeyboardInterrupt:
            print("\nĐang dừng...")
            web_ui.stop()
            env.runner.quit()


if __name__ == "__main__":
    main()
