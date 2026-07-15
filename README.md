# QC-app / Locust load test

Load test API bằng **Locust**, cấu hình tách rõ:

| File | Nội dung |
|------|----------|
| `.env` | `HOST`, `PORT`, `USERS`, `SPAWN_RATE`, `TOKEN`, … |
| `apis.json` | Từng API: method, path, headers, params, body, weight |
| `run_locust.py` | Runner — load `.env` + `apis.json` rồi chạy Locust |

Có thêm **Demo Shop API** (`demo_api/`) để thử local, và **QC-app UI** (optional) import OpenAPI.

---

## Mục lục

1. [Yêu cầu & cài đặt](#1-yêu-cầu--cài-đặt)
2. [Cấu hình `.env`](#2-cấu-hình-env)
3. [Định nghĩa API (`apis.json`)](#3-định-nghĩa-api-apisjson)
4. [Chạy Locust (local)](#4-chạy-locust-local)
5. [Docker Compose](#5-docker-compose)
6. [Demo API](#6-demo-api)
7. [QC-app UI (optional)](#7-qc-app-ui-optional)
8. [Cấu trúc thư mục](#8-cấu-trúc-thư-mục)
9. [Troubleshooting](#9-troubleshooting)

---

## 1. Yêu cầu & cài đặt

- Python **3.11+**
- Docker (nếu dùng Compose)

```powershell
cd D:\Thieupv\project-private\Research&Develop\Qc-app

python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

copy .env.example .env
```

> Không đặt tên file runner là `locust.py` — sẽ đè package Locust. Dùng `run_locust.py`.

---

## 2. Cấu hình `.env`

```env
HOST=http://127.0.0.1:9000
TOKEN=
USERS=10
SPAWN_RATE=2
RUN_TIME=60
PORT=8089
HEADLESS=false
WAIT_TIME_MIN=0.5
WAIT_TIME_MAX=1.5
APIS_FILE=apis.json
```

| Biến | Ý nghĩa |
|------|---------|
| `HOST` | Base URL API đích |
| `TOKEN` | Bearer token (optional) → header `Authorization` |
| `USERS` | Số virtual user Locust |
| `SPAWN_RATE` | User spawn mỗi giây |
| `RUN_TIME` | Thời gian chạy (giây) khi `HEADLESS=true` |
| `PORT` | Port Locust Web UI |
| `HEADLESS` | `true` = không mở Web UI, chạy rồi thoát |
| `APIS_FILE` | Đường dẫn file JSON danh sách API |

`.env` đã gitignore — không commit secret.

**Trong Docker:** set `HOST=http://demo-api:9000` (compose đã mặc định vậy cho service `locust`).

---

## 3. Định nghĩa API (`apis.json`)

```json
{
  "apis": [
    {
      "name": "Get product",
      "method": "GET",
      "path": "/products/{product_id}",
      "enabled": true,
      "weight": 3,
      "headers": {},
      "params": {},
      "path_params": { "product_id": "p-001" },
      "body": null,
      "expected_status": 200
    },
    {
      "name": "Echo POST",
      "method": "POST",
      "path": "/post",
      "enabled": true,
      "weight": 2,
      "headers": { "Content-Type": "application/json" },
      "params": {},
      "path_params": {},
      "body": { "name": "widget", "qty": 2 },
      "expected_status": 200
    }
  ]
}
```

| Field | Mô tả |
|-------|--------|
| `enabled` | `false` → bỏ qua |
| `weight` | Trọng số traffic Locust |
| `params` | Query string |
| `path_params` | Thay `{id}` trong path |
| `headers` | Header riêng (merge với default + Bearer từ `.env`) |
| `body` | JSON body (object) hoặc raw string |
| `expected_status` | Sai mã → failure |

Mẫu sẵn: `apis.json` (trỏ demo API).

---

## 4. Chạy Locust (local)

**Terminal 1 — API đích (demo):**

```powershell
.\.venv\Scripts\Activate.ps1
$env:PYTHONPATH = (Get-Location).Path
uvicorn demo_api.main:app --reload --host 127.0.0.1 --port 9000
```

**Terminal 2 — Locust:**

```powershell
.\.venv\Scripts\Activate.ps1
python run_locust.py
```

- Web UI: http://127.0.0.1:8089  
- Runner tự start theo `USERS` / `SPAWN_RATE` trong `.env`

**Headless:**

```env
HEADLESS=true
RUN_TIME=60
```

```powershell
python run_locust.py
```

---

## 5. Docker Compose

```powershell
copy .env.example .env
# Trong Docker, HOST nên là http://demo-api:9000 (compose set sẵn cho service locust)

docker compose up --build -d
```

| Service | Port | Mô tả |
|---------|------|--------|
| `demo-api` | 9000 | Target FastAPI |
| `locust` | 8089 | Locust Web UI + runner |
| `qc-app` | 8080 | QC UI (optional, profile `ui`) |

```powershell
# Chỉ demo + locust (mặc định)
docker compose up --build -d

# Thêm QC-app UI
docker compose --profile ui up --build -d

docker compose logs -f locust
docker compose down
```

`apis.json` được mount read-only vào container `locust` — sửa file trên host rồi restart service là đủ.

---

## 6. Demo API

```powershell
uvicorn demo_api.main:app --host 127.0.0.1 --port 9000
```

- Docs: http://127.0.0.1:9000/docs  
- Health: http://127.0.0.1:9000/health  
- Login demo: `demo` / `demo123` → Bearer cho endpoint auth  

---

## 7. QC-app UI (optional)

FastAPI UI: import OpenAPI, chọn scenario, monitor realtime.

```powershell
.\.venv\Scripts\Activate.ps1
$env:PYTHONPATH = (Get-Location).Path
uvicorn app.main:app --reload --host 127.0.0.1 --port 8080
```

Login: `QC_USERNAME` / `QC_PASSWORD` trong `.env` → http://127.0.0.1:8080

| Tab | Việc |
|-----|------|
| 1. Import | Upload OpenAPI → danh sách đã import |
| 2. Chọn & chạy | Chọn scenario, users, Start → Live monitor |

Docker:

```powershell
docker compose --profile ui up -d
```

---

## 8. Cấu trúc thư mục

```text
Qc-app/
├── run_locust.py          # Locust runner (chạy trực tiếp)
├── apis.json              # Danh sách API load test
├── .env / .env.example    # HOST, USERS, PORT, ...
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
├── demo_api/              # Target API mẫu (port 9000)
├── app/                   # QC-app UI (optional, port 8080)
├── samples/               # OpenAPI / template mẫu cho QC UI
└── README.md
```

---

## 9. Troubleshooting

| Vấn đề | Cách xử lý |
|--------|------------|
| `ImportError: cannot import name 'HttpUser' from 'locust'` | Đừng đặt tên file `locust.py` — dùng `run_locust.py` |
| Connection refused | Bật `demo_api` hoặc sửa `HOST` trong `.env` |
| Docker locust không gọi được API | `HOST=http://demo-api:9000` (không dùng `127.0.0.1`) |
| Không có API chạy | Kiểm tra `enabled: true` trong `apis.json` |
| 401 trên endpoint auth | Điền `TOKEN=` trong `.env` hoặc header trong `apis.json` |

### Checklist lần đầu

- [ ] `pip install -r requirements.txt`
- [ ] Copy `.env.example` → `.env`, chỉnh `HOST`
- [ ] Sửa / giữ `apis.json`
- [ ] Chạy demo API `:9000` (hoặc `docker compose up`)
- [ ] `python run_locust.py` → mở http://127.0.0.1:8089
