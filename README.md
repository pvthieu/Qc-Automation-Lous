# QC-app

Công cụ **load / QC API** đóng gói bằng **FastAPI**:

- Import **OpenAPI** (hoặc template JSON đã điền)
- Sinh scenario Locust tự động
- Chạy load với số **user đồng thời**, spawn rate, thời gian
- Monitor realtime: RPS, latency p95, fail%, concurrent users, bảng theo endpoint
- Xuất HTML report của Locust

Kèm **Demo Shop API** (`demo_api/`) — FastAPI target nhiều loại endpoint để thử local, không phụ thuộc httpbin.

---

## Mục lục

1. [Yêu cầu môi trường](#1-yêu-cầu-môi-trường)
2. [Cài đặt](#2-cài-đặt)
3. [Chạy hệ thống (2 process)](#3-chạy-hệ-thống-2-process)
4. [Hướng dẫn dùng UI (chi tiết)](#4-hướng-dẫn-dùng-ui-chi-tiết)
5. [Users vs Token (tải cao)](#5-users-vs-token-tải-cao)
6. [Đọc metrics & biểu đồ](#6-đọc-metrics--biểu-đồ)
7. [Template JSON](#7-template-json)
8. [Demo Shop API](#8-demo-shop-api)
9. [REST / WebSocket API](#9-rest--websocket-api)
10. [Cấu trúc thư mục](#10-cấu-trúc-thư-mục)
11. [Troubleshooting](#11-troubleshooting)

---

## 1. Yêu cầu môi trường

- Windows / macOS / Linux
- **Python 3.11+** (đã kiểm tra với 3.13)
- Kết nối tới API cần test (local hoặc staging)

---

## 2. Cài đặt

Trong thư mục project:

```powershell
cd D:\Thieupv\project-private\Research&Develop\Qc-app

python -m venv .venv
.\.venv\Scripts\Activate.ps1

pip install -r requirements.txt
```

### File `.env` (username / password)

```powershell
copy .env.example .env
```

Chỉnh trong `.env`:

```env
QC_USERNAME=admin
QC_PASSWORD=changeme
QC_SECRET_KEY=change-this-to-a-long-random-string
```

| Biến | Ý nghĩa |
|------|---------|
| `QC_USERNAME` | User đăng nhập UI/API |
| `QC_PASSWORD` | Mật khẩu |
| `QC_SECRET_KEY` | Ký cookie session (đổi khi deploy) |

`.env` đã nằm trong `.gitignore` — không commit mật khẩu thật.

> Luôn activate `.venv` trước khi chạy lệnh Python / uvicorn.

Đặt `PYTHONPATH` về root project (Windows PowerShell):

```powershell
$env:PYTHONPATH = (Get-Location).Path
```

---

## 3. Chạy hệ thống (2 process)

Cần **2 terminal**.

### Terminal 1 — API đích (Demo Shop, port `9000`)

```powershell
.\.venv\Scripts\Activate.ps1
$env:PYTHONPATH = (Get-Location).Path
uvicorn demo_api.main:app --reload --host 127.0.0.1 --port 9000
```

| URL | Mô tả |
|-----|--------|
| http://127.0.0.1:9000/docs | Swagger UI |
| http://127.0.0.1:9000/openapi.json | OpenAPI export (dùng import vào QC-app) |
| http://127.0.0.1:9000/health | Health check |

### Terminal 2 — QC-app (port `8080`)

```powershell
.\.venv\Scripts\Activate.ps1
$env:PYTHONPATH = (Get-Location).Path
uvicorn app.main:app --reload --host 127.0.0.1 --port 8080
```

Mở UI: **http://127.0.0.1:8080** → trang **Login** (`QC_USERNAME` / `QC_PASSWORD` trong `.env`).

---

## 3b. Chạy bằng Docker Compose

Cần Docker Desktop / Docker Engine + Compose.

```powershell
# Tạo .env nếu chưa có
copy .env.example .env

docker compose up --build -d
```

| Service | URL |
|---------|-----|
| QC-app | http://localhost:8080 (login bằng `.env`) |
| Demo API | http://localhost:9000/docs |

Trong UI Tab 2, Host nên đặt: `http://demo-api:9000` nếu QC-app gọi demo từ **trong** Docker network; từ trình duyệt máy host dùng `http://127.0.0.1:9000` (Locust chạy trong container `qc-app` thì Host phải là `http://demo-api:9000`).

```powershell
docker compose logs -f qc-app
docker compose down
```

Data job/scenario gắn volume `qc-data`.

---

## 4. Hướng dẫn dùng UI (chi tiết)

UI có **2 tab** bên trái + panel **Live monitor** bên phải.

### Tab 1 — Import file

Dùng để **đưa spec vào hệ thống** và xem danh sách đã import.

1. Chọn một trong hai:
   - **OpenAPI**: file `.json` / `.yaml` (ví dụ `samples/demo.openapi.json`, hoặc tải từ `http://127.0.0.1:9000/openapi.json`)
   - **Template**: file QC đã điền sẵn (ví dụ `samples/demo.template.json`)
2. Bấm **Import OpenAPI** hoặc **Import template**
3. File xuất hiện trong danh sách **Đã import** (tên file, số endpoint, host, thời gian)
4. Click một dòng trong danh sách → tự chuyển sang **Tab 2** và chọn scenario đó

**Lưu ý quan trọng**

| Đúng | Sai |
|------|-----|
| OpenAPI → nút **Import OpenAPI** | Đưa `demo.template.json` vào Import OpenAPI |
| Template → nút **Import template** | Đưa `openapi.json` vào Import template |

Sau khi import OpenAPI, mặc định chỉ **bật GET** (an toàn hơn khi load).

Danh sách import được lưu tại `data/scenarios_index.json` — **restart QC-app vẫn còn** các scenario cũ.

### Tab 2 — Chọn & chạy

1. **File đã import**: chọn scenario từ dropdown (hoặc đã chọn từ Tab 1)
2. Kiểm tra / chỉnh:
   - **Host**: phải trỏ đúng API đích, ví dụ `http://127.0.0.1:9000`
   - **Users**: số virtual user Locust chạy **đồng thời** (= mức tải)
   - **Spawn rate**: số user thêm mỗi giây
   - **Run time**: ví dụ `30s`, `1m`, `5m`
   - **Auth**: `none` / `bearer` / API key
   - **Token đơn** hoặc **Token pool** (mỗi dòng một token)
3. **Endpoints**: tick endpoint cần test, chỉnh **weight** (tỉ lệ traffic)
   - **Enable GET** / **Disable all** để thao tác nhanh
4. Bấm **Start load**
5. Xem **Live monitor** bên phải (KPI + chart cập nhật realtime)
6. Có thể **Stop** giữa chừng; khi xong mở **HTML report**

**Export template**: lưu cấu hình hiện tại ra JSON để chỉnh tay / import lại sau.

### Live monitor

| Thành phần | Ý nghĩa |
|------------|---------|
| RPS | Requests / giây |
| p95 | Latency phân vị 95 (ms) |
| Fail | Tỉ lệ lỗi (%) |
| Users | Số Locust VU đang chạy |
| Requests | Tổng request |
| Elapsed | Thời gian đã chạy |
| Chart Throughput / Latency / Users | Series theo thời gian |
| Bảng endpoint | Chi tiết từng API |

Nguồn số liệu: file CSV Locust (`stats.csv`, `stats_history.csv`) — **không phải số giả**.

---

## 5. Users vs Token (tải cao)

Đây là điểm dễ nhầm:

| Khái niệm | Ý nghĩa |
|-----------|---------|
| **Users** | Số **Locust virtual user** chạy song song → tạo **tải** |
| **Token / token pool** | **Danh tính** gắn vào từng user (Bearer / API key) |

Ví dụ:

- `users = 100`, không cần auth → 100 client đồng thời (tải cao).
- `users = 50`, token pool 50 dòng → mỗi user một token riêng.
- `users = 100`, chỉ có 10 token → token **xoay vòng** (một số user share token).

Muốn “mỗi token = mỗi user” khi tải cao: chuẩn bị đủ số token ≥ số users trong **Token pool**.

---

## 6. Đọc metrics & biểu đồ

- Chart có **trục Y** và giá trị live trên title (ví dụ `26.8 rps`).
- Đường biểu đồ **nằm trong khung** (clip), giá trị cao không tràn ra ngoài.
- Số hiển thị chuẩn kiểu `en-US`: `26.8`, `1,432` (dấu chấm thập phân).

Màu gợi ý:

| Chỉ số | Màu |
|--------|-----|
| RPS | Teal |
| p95 | Amber |
| Fail | Rose |
| Users | Sky blue |

Sau khi job **completed / failed / stopped**, bấm **HTML report** để xem báo cáo Locust đầy đủ.

Artifact mỗi lần chạy nằm ở:

```text
data/jobs/{job_id}/
  locustfile.py
  stats_*.csv
  report.html
  locust.stderr.log
```

---

## 7. Template JSON

Template là “hợp đồng” cấu hình test. Export từ UI hoặc dùng `samples/demo.template.json`.

Các field chính:

```json
{
  "version": "1.0",
  "name": "Demo Shop API",
  "auth": {
    "type": "bearer",
    "token": null,
    "tokens": ["token-user-01", "token-user-02"],
    "header_name": "Authorization",
    "query_name": "api_key"
  },
  "load": {
    "host": "http://127.0.0.1:9000",
    "users": 10,
    "spawn_rate": 2.0,
    "run_time": "30s"
  },
  "global_headers": { "Accept": "application/json" },
  "endpoints": [
    {
      "path": "/products/{product_id}",
      "method": "GET",
      "enabled": true,
      "weight": 5,
      "expected_status": 200,
      "path_params": { "product_id": "p-001" },
      "query_params": {},
      "headers": {},
      "body": null
    }
  ]
}
```

| Field endpoint | Mô tả |
|----------------|--------|
| `enabled` | `true` mới đưa vào Locust |
| `weight` | Trọng số traffic tương đối |
| `path_params` / `query_params` | Thay `{id}` và query |
| `body` | JSON body cho POST/PUT/PATCH |
| `expected_status` | Khác mã này → ghi nhận failure |

---

## 8. Demo Shop API

App target để QC-app bắn vào khi demo.

### Đăng nhập thử auth

- Username: `demo`
- Password: `demo123`
- `POST /auth/login` → nhận `access_token` dạng `demo-...`
- Gắn Bearer vào pool / token đơn khi test `/auth/me`, `/secure/secret`

### Nhóm endpoint

| Nhóm | Ví dụ |
|------|--------|
| Meta | `/health`, `/ready`, `/metrics/internal` |
| Echo | `/get`, `/post`, `/put`, `/patch`, `/delete` |
| Status / delay | `/status/{code}`, `/delay/{seconds}` |
| Auth | `/auth/login`, `/auth/me`, `/secure/secret` |
| Products CRUD | `/products`, `/products/{id}` |
| Orders | `/orders`, đổi status |
| Search / report | `/search`, `/reports/summary` |
| Advanced | `/batch`, `/flaky`, `/cpu/{n}`, `/headers-check` |

### Làm mới sample OpenAPI / template sau khi sửa `demo_api`

```powershell
.\.venv\Scripts\Activate.ps1
$env:PYTHONPATH = (Get-Location).Path

python -c "import json; from demo_api.main import app; s=app.openapi(); s['servers']=[{'url':'http://127.0.0.1:9000'}]; open('samples/demo.openapi.json','w',encoding='utf-8').write(json.dumps(s,indent=2,ensure_ascii=False))"

python scripts/gen_demo_template.py
```

### Test API thật của bạn

1. Lấy OpenAPI từ backend: thường là `/openapi.json` hoặc `/docs`
2. Import vào QC-app (Tab 1)
3. Tab 2: sửa **Host** → staging, điền auth / path_params
4. Chỉ enable endpoint an toàn khi load (ưu tiên GET)
5. Start và theo dõi fail% / p95

---

## 9. REST / WebSocket API

Base: `http://127.0.0.1:8080`

| Method | Path | Mục đích |
|--------|------|----------|
| `POST` | `/api/auth/login` | Đăng nhập (set cookie) |
| `POST` | `/api/auth/logout` | Đăng xuất |
| `GET` | `/api/auth/me` | Trạng thái session |
| `POST` | `/api/openapi/import` | Upload OpenAPI (`multipart` field `file`) |
| `POST` | `/api/templates/import` | Upload template JSON |
| `GET` | `/api/scenarios` | Danh sách scenario đã import |
| `GET` | `/api/scenarios/{id}/template` | Lấy template |
| `GET` | `/api/scenarios/{id}/template/export` | Tải file template |
| `PUT` | `/api/scenarios/{id}/template` | Cập nhật template |
| `POST` | `/api/tests/run` | Chạy Locust (`scenario_id` + optional `template`) |
| `GET` | `/api/tests` | Lịch sử job |
| `GET` | `/api/tests/{id}` | Trạng thái job |
| `GET` | `/api/tests/{id}/metrics` | Snapshot metrics |
| `WS` | `/api/tests/{id}/ws` | Stream metrics realtime |
| `POST` | `/api/tests/{id}/stop` | Dừng job |
| `GET` | `/api/tests/{id}/report` | HTML report Locust |
| `GET` | `/health` | Health QC-app |

Ví dụ chạy test (sau khi đã import):

```powershell
# Body JSON: { "scenario_id": "<uuid>", "template": { ...optional override... } }
Invoke-RestMethod -Method POST -Uri http://127.0.0.1:8080/api/tests/run `
  -ContentType "application/json" `
  -Body '{"scenario_id":"YOUR_SCENARIO_ID"}'
```

---

## 10. Cấu trúc thư mục

```text
Qc-app/
├── app/                      # QC control plane (port 8080)
│   ├── main.py
│   ├── api/                  # routes + schemas
│   ├── services/             # openapi parser, template, locust runner, job store
│   └── static/               # UI (tabs + monitor)
├── demo_api/                 # Target FastAPI (port 9000)
├── samples/
│   ├── demo.openapi.json
│   └── demo.template.json
├── scripts/
│   ├── gen_demo_template.py
│   └── smoke_e2e.py
├── data/                     # runtime (gitignore một phần)
│   ├── scenarios_index.json
│   ├── specs/
│   ├── templates/
│   └── jobs/
├── .cursor/rules/            # rule cho Cursor agent
├── requirements.txt
└── README.md
```

---

## 11. Troubleshooting

| Triệu chứng | Cách xử lý |
|-------------|------------|
| `Bật ít nhất 1 endpoint` | Tab 2: tick ≥ 1 endpoint, hoặc **Enable GET** |
| Import xong 0 endpoint | Có thể đã import nhầm template vào OpenAPI (hoặc ngược lại) |
| Fail% cao / 503 | Kiểm tra Host; demo API đã chạy chưa; endpoint `/flaky` cố ý lỗi |
| Auth 401 | Điền Bearer / token pool; login `demo` / `demo123` với demo API |
| Chart trống | Đợi Locust ghi CSV vài giây; xem `data/jobs/.../locust.stderr.log` |
| `ModuleNotFoundError: app` | Set `$env:PYTHONPATH = (Get-Location).Path` |
| Locust exit code 1 | Thường là **có request fail** nhưng job vẫn chạy xong → QC-app coi là `completed` kèm fail stats |

### Checklist lần chạy đầu

- [ ] `demo_api` chạy ở `:9000`, `/health` trả `ok`
- [ ] QC-app chạy ở `:8080`
- [ ] Tab 1 import `samples/demo.openapi.json` hoặc `demo.template.json`
- [ ] Tab 2: Host = `http://127.0.0.1:9000`, có endpoint enabled
- [ ] Start → thấy Users tăng, RPS > 0 trên Live monitor

---

## Ghi chú cho agent / Cursor

Project có rule tại `.cursor/rules/` (`project.mdc`, `token-map.mdc`, …) để giảm token khi chỉnh code. Ưu tiên sửa đúng file theo bảng token-map thay vì đọc lại toàn repo.
