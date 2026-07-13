from pathlib import Path
import time

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
raw = Path("samples/demo.openapi.json").read_bytes()
r = client.post(
    "/api/openapi/import",
    files={"file": ("demo.openapi.json", raw, "application/json")},
)
print("import", r.status_code, r.json()["endpoint_count"], r.json()["scenario_id"][:8])
sid = r.json()["scenario_id"]
t = client.get(f"/api/scenarios/{sid}/template")
print("template", t.status_code, t.json()["load"]["host"])
ex = client.get(f"/api/scenarios/{sid}/template/export")
print("export", ex.status_code, ex.headers.get("content-type"), len(ex.content))

tpl = t.json()
for ep in tpl["endpoints"]:
    ep["enabled"] = ep["path"] == "/get"
tpl["load"]["users"] = 2
tpl["load"]["spawn_rate"] = 1
tpl["load"]["run_time"] = "10s"
run = client.post("/api/tests/run", json={"scenario_id": sid, "template": tpl})
print("run", run.status_code, run.json())
job_id = run.json()["job_id"]

for i in range(25):
    time.sleep(1)
    m = client.get(f"/api/tests/{job_id}/metrics").json()
    print(i, m["status"], "rps", m["rps"], "req", m["total_requests"], "p95", m["p95_ms"])
    if m["status"] in ("completed", "failed", "stopped"):
        print("final", client.get(f"/api/tests/{job_id}").json())
        break
