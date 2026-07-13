(() => {
  const state = {
    scenarioId: null,
    template: null,
    scenarios: [],
    jobId: null,
    ws: null,
    pollTimer: null,
    historyRps: [],
    historyP95: [],
    historyUsers: [],
  };

  const COLORS = { rps: "#2dd4bf", lat: "#f59e0b", users: "#38bdf8" };
  const $ = (id) => document.getElementById(id);

  async function api(url, options = {}) {
    const opts = { credentials: "same-origin", ...options };
    const headers = { ...(options.headers || {}) };
    if (opts.body && typeof opts.body === "string" && !headers["Content-Type"]) {
      headers["Content-Type"] = "application/json";
    }
    opts.headers = headers;
    const res = await fetch(url, opts);
    if (res.status === 401) {
      location.href = "/login";
      throw new Error("Unauthorized");
    }
    return res;
  }

  async function ensureAuth() {
    const res = await fetch("/api/auth/me", { credentials: "same-origin" });
    const data = await res.json();
    if (!data.authenticated) {
      location.href = "/login";
      return false;
    }
    $("userChip").textContent = data.username || "user";
    return true;
  }

  function setConnection(mode, label) {
    const el = $("connectionStatus");
    el.className = `top-status ${mode}`;
    el.innerHTML = `<span class="dot"></span><span>${label}</span>`;
  }

  function parseTokenPool(text) {
    return String(text || "")
      .split(/\r?\n/)
      .map((l) => l.trim())
      .filter(Boolean);
  }

  function fmtNum(n, digits = 1) {
    return Number(n || 0).toLocaleString("en-US", {
      maximumFractionDigits: digits,
      minimumFractionDigits: digits,
      useGrouping: true,
    });
  }

  function niceMax(raw) {
    if (!raw || raw <= 0) return 1;
    const exp = Math.floor(Math.log10(raw));
    const f = raw / 10 ** exp;
    let nice = 10;
    if (f <= 1) nice = 1;
    else if (f <= 2) nice = 2;
    else if (f <= 5) nice = 5;
    return nice * 10 ** exp;
  }

  function fmtAxis(n) {
    const v = Number(n || 0);
    if (v >= 1000) return fmtNum(v, 0);
    if (Math.abs(v - Math.round(v)) < 0.05) return fmtNum(v, 0);
    return fmtNum(v, 1);
  }

  /** Line stays inside plot box; live value only in title (no overflow labels). */
  function drawChart(canvas, values, color) {
    const ctx = canvas.getContext("2d");
    const dpr = window.devicePixelRatio || 1;
    const parent = canvas.parentElement;
    const cssW = (parent && parent.clientWidth) || canvas.clientWidth || 300;
    const cssH = (parent && parent.clientHeight) || Number(canvas.getAttribute("height")) || 160;
    canvas.width = cssW * dpr;
    canvas.height = cssH * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, cssW, cssH);

    const padL = 44;
    const padR = 10;
    const padT = 10;
    const padB = 20;
    const plotW = Math.max(10, cssW - padL - padR);
    const plotH = Math.max(10, cssH - padT - padB);

    if (!values.length) {
      ctx.fillStyle = "rgba(148,163,184,0.7)";
      ctx.font = "500 12px JetBrains Mono, ui-monospace, monospace";
      ctx.fillText("Waiting for Locust data...", padL, cssH / 2);
      return;
    }

    const yMax = niceMax(Math.max(...values, 0) * 1.1 || 1);
    const ticks = 4;

    ctx.font = "500 10px JetBrains Mono, ui-monospace, monospace";
    ctx.textAlign = "right";
    ctx.textBaseline = "middle";
    for (let i = 0; i <= ticks; i++) {
      const t = i / ticks;
      const y = padT + plotH * (1 - t);
      ctx.strokeStyle = "rgba(148,163,184,0.14)";
      ctx.beginPath();
      ctx.moveTo(padL, y);
      ctx.lineTo(cssW - padR, y);
      ctx.stroke();
      ctx.fillStyle = "rgba(148,163,184,0.95)";
      ctx.fillText(fmtAxis(yMax * t), padL - 6, y);
    }

    ctx.strokeStyle = "rgba(148,163,184,0.35)";
    ctx.beginPath();
    ctx.moveTo(padL, padT);
    ctx.lineTo(padL, padT + plotH);
    ctx.lineTo(cssW - padR, padT + plotH);
    ctx.stroke();

    // Clip series to plot rect so high values never jump outside
    ctx.save();
    ctx.beginPath();
    ctx.rect(padL, padT, plotW, plotH);
    ctx.clip();

    const pts = values.map((v, i) => ({
      x: padL + (i / Math.max(values.length - 1, 1)) * plotW,
      y: padT + plotH - (Math.min(v, yMax) / yMax) * plotH,
    }));

    const fill = ctx.createLinearGradient(0, padT, 0, padT + plotH);
    fill.addColorStop(0, `${color}45`);
    fill.addColorStop(1, `${color}05`);
    ctx.beginPath();
    pts.forEach((p, i) => (i === 0 ? ctx.moveTo(p.x, p.y) : ctx.lineTo(p.x, p.y)));
    ctx.lineTo(pts[pts.length - 1].x, padT + plotH);
    ctx.lineTo(pts[0].x, padT + plotH);
    ctx.closePath();
    ctx.fillStyle = fill;
    ctx.fill();

    ctx.beginPath();
    pts.forEach((p, i) => (i === 0 ? ctx.moveTo(p.x, p.y) : ctx.lineTo(p.x, p.y)));
    ctx.strokeStyle = color;
    ctx.lineWidth = 2.2;
    ctx.lineJoin = "round";
    ctx.stroke();

    const last = pts[pts.length - 1];
    ctx.beginPath();
    ctx.arc(last.x, last.y, 3.5, 0, Math.PI * 2);
    ctx.fillStyle = color;
    ctx.fill();
    ctx.restore();

    ctx.fillStyle = "rgba(148,163,184,0.7)";
    ctx.font = "500 9px JetBrains Mono, ui-monospace, monospace";
    ctx.textAlign = "left";
    ctx.textBaseline = "top";
    ctx.fillText("time ->", padL, padT + plotH + 4);
    ctx.textAlign = "right";
    ctx.fillText(`${values.length} pts`, cssW - padR, padT + plotH + 4);
  }

  function redrawCharts() {
    drawChart($("chartRps"), state.historyRps, COLORS.rps);
    drawChart($("chartLat"), state.historyP95, COLORS.lat);
    drawChart($("chartUsers"), state.historyUsers, COLORS.users);
  }

  function updateLoadMeter() {
    const users = Math.max(1, Number($("users").value) || 1);
    const tokens = parseTokenPool($("authTokens").value);
    const single = ($("authToken").value || "").trim();
    const poolSize = tokens.length || (single ? 1 : 0);
    const pct = Math.min(100, Math.round((Math.log10(users + 1) / Math.log10(501)) * 100));
    $("loadFill").style.width = `${Math.max(8, pct)}%`;
    let level = "Tải nhẹ";
    if (users >= 200) level = "Tải rất cao";
    else if (users >= 50) level = "Tải cao";
    else if (users >= 20) level = "Tải trung bình";
    $("loadHint").textContent = `${level} · ${users} Locust VU`;
    if (poolSize === 0) $("tokenHint").textContent = "0 token trong pool.";
    else if (users <= poolSize) $("tokenHint").textContent = `${poolSize} token · ${users} users → mỗi user 1 token.`;
    else $("tokenHint").textContent = `${poolSize} token · ${users} users → xoay vòng.`;
  }

  function renderEndpoints() {
    const list = $("endpointsList");
    if (!state.template || !state.template.endpoints.length) {
      list.innerHTML = `<div class="ep-row"><span class="empty" style="grid-column:1/-1">Chọn scenario để xem endpoints.</span></div>`;
      return;
    }
    list.innerHTML = state.template.endpoints
      .map((ep, i) => {
        const method = ep.method.toUpperCase();
        return `<div class="ep-row" data-i="${i}">
          <input type="checkbox" ${ep.enabled ? "checked" : ""} data-role="enabled" />
          <span class="method ${method}">${method}</span>
          <span class="ep-path" title="${ep.summary || ""}">${ep.path}</span>
          <input type="number" min="1" value="${ep.weight}" data-role="weight" />
        </div>`;
      })
      .join("");
    list.querySelectorAll(".ep-row").forEach((row) => {
      const i = Number(row.dataset.i);
      row.querySelector('[data-role="enabled"]').addEventListener("change", (e) => {
        state.template.endpoints[i].enabled = e.target.checked;
      });
      row.querySelector('[data-role="weight"]').addEventListener("change", (e) => {
        state.template.endpoints[i].weight = Math.max(1, Number(e.target.value) || 1);
      });
    });
  }

  function applyTemplateToForm(template) {
    state.template = template;
    $("host").value = template.load.host || "";
    $("users").value = template.load.users ?? 10;
    $("spawnRate").value = template.load.spawn_rate ?? 2;
    $("runTime").value = template.load.run_time || "1m";
    $("authType").value = template.auth?.type || "none";
    $("authToken").value = template.auth?.token || "";
    $("authTokens").value = (template.auth?.tokens || []).join("\n");
    renderEndpoints();
    $("btnExportTemplate").disabled = !state.scenarioId;
    $("btnStart").disabled = !state.scenarioId;
    updateLoadMeter();
  }

  function syncFormIntoTemplate() {
    if (!state.template) return null;
    state.template.load.host = $("host").value.trim();
    state.template.load.users = Number($("users").value) || 1;
    state.template.load.spawn_rate = Number($("spawnRate").value) || 1;
    state.template.load.run_time = $("runTime").value.trim() || "1m";
    state.template.auth = state.template.auth || { type: "none" };
    state.template.auth.type = $("authType").value;
    state.template.auth.token = $("authToken").value || null;
    state.template.auth.tokens = parseTokenPool($("authTokens").value);
    return state.template;
  }

  function formatWhen(iso) {
    try {
      return new Date(iso).toLocaleString("en-GB", { hour12: false });
    } catch (_) {
      return iso;
    }
  }

  function renderImportList() {
    const box = $("importList");
    const select = $("scenarioSelect");
    const rows = state.scenarios;
    if (!rows.length) {
      box.innerHTML = `<div class="empty-block">Chưa có file. Import OpenAPI để bắt đầu.</div>`;
      select.innerHTML = `<option value="">— Chọn scenario —</option>`;
      return;
    }
    box.innerHTML = rows
      .map((s) => {
        const badge = s.source_type === "template" ? "template" : "openapi";
        return `<div class="import-item" data-id="${s.scenario_id}">
          <div>
            <div class="iname">${s.source_name || s.name}</div>
            <div class="imeta">${s.name} · ${s.enabled_count}/${s.endpoint_count} ep · ${s.host || "—"} · ${formatWhen(s.created_at)}</div>
          </div>
          <span class="badge ${badge}">${badge}</span>
        </div>`;
      })
      .join("");

    box.querySelectorAll(".import-item").forEach((el) => {
      el.addEventListener("click", () => {
        switchTab("run");
        selectScenario(el.dataset.id);
      });
    });

    const prev = select.value;
    select.innerHTML =
      `<option value="">— Chọn scenario —</option>` +
      rows
        .map(
          (s) =>
            `<option value="${s.scenario_id}">${s.source_name || s.name} (${s.enabled_count}/${s.endpoint_count})</option>`
        )
        .join("");
    if (prev && rows.some((r) => r.scenario_id === prev)) select.value = prev;
    else if (state.scenarioId) select.value = state.scenarioId;
  }

  async function refreshScenarios() {
    const res = await api("/api/scenarios");
    state.scenarios = res.ok ? await res.json() : [];
    renderImportList();
  }

  async function selectScenario(id) {
    if (!id) {
      state.scenarioId = null;
      state.template = null;
      $("scenarioMeta").textContent = "Chưa chọn file.";
      $("btnStart").disabled = true;
      $("btnExportTemplate").disabled = true;
      renderEndpoints();
      return;
    }
    $("scenarioSelect").value = id;
    const res = await api(`/api/scenarios/${id}/template`);
    if (!res.ok) return alert("Không tải được scenario.");
    const template = await res.json();
    state.scenarioId = id;
    applyTemplateToForm(template);
    const meta = state.scenarios.find((s) => s.scenario_id === id);
    $("scenarioMeta").textContent = meta
      ? `Đang dùng: ${meta.source_name} · ${meta.name} · ${meta.enabled_count}/${meta.endpoint_count} enabled · ${meta.host}`
      : `Scenario ${id.slice(0, 8)}…`;
  }

  function switchTab(name) {
    document.querySelectorAll(".tab").forEach((t) => {
      const on = t.dataset.tab === name;
      t.classList.toggle("active", on);
      t.setAttribute("aria-selected", on ? "true" : "false");
    });
    document.querySelectorAll(".tab-panel").forEach((p) => {
      p.classList.toggle("hidden", p.dataset.panel !== name);
    });
  }

  function updateDashboard(m) {
    $("kpiRps").textContent = fmtNum(m.rps, 1);
    $("kpiP95").innerHTML = `${fmtNum(m.p95_ms, 0)}<span class="unit">ms</span>`;
    $("kpiFail").textContent = `${fmtNum((m.fail_ratio || 0) * 100, 2)}%`;
    $("kpiUsers").textContent = fmtNum(m.current_users || 0, 0);
    $("kpiReq").textContent = fmtNum(m.total_requests || 0, 0);
    $("kpiElapsed").textContent = `${fmtNum(m.elapsed_sec, 0)}s`;

    if (Array.isArray(m.history) && m.history.length) {
      state.historyRps = m.history.map((h) => h.rps || 0).slice(-90);
      state.historyP95 = m.history.map((h) => h.p95 || 0).slice(-90);
      state.historyUsers = m.history.map((h) => h.users || 0).slice(-90);
    } else {
      state.historyRps.push(m.rps || 0);
      state.historyP95.push(m.p95_ms || 0);
      state.historyUsers.push(m.current_users || 0);
      if (state.historyRps.length > 90) state.historyRps.shift();
      if (state.historyP95.length > 90) state.historyP95.shift();
      if (state.historyUsers.length > 90) state.historyUsers.shift();
    }

    $("liveRps").textContent = `${fmtNum(state.historyRps.at(-1) ?? m.rps ?? 0, 1)} rps`;
    $("liveLat").textContent = `${fmtNum(state.historyP95.at(-1) ?? m.p95_ms ?? 0, 0)} ms`;
    $("liveUsers").textContent = `${fmtNum(state.historyUsers.at(-1) ?? m.current_users ?? 0, 0)} VU`;
    redrawCharts();

    const tbody = $("endpointMetrics");
    if (!m.endpoints || !m.endpoints.length) {
      tbody.innerHTML = `<tr><td colspan="7" class="empty">Đang thu thập từ Locust…</td></tr>`;
    } else {
      tbody.innerHTML = m.endpoints
        .map((ep) => {
          const fail = (ep.fail_ratio || 0) * 100;
          return `<tr>
            <td>${ep.method} ${ep.path}</td>
            <td>${fmtNum(ep.requests, 0)}</td>
            <td>${fmtNum(ep.failures, 0)}</td>
            <td>${fmtNum(ep.rps, 1)}</td>
            <td>${fmtNum(ep.median_ms, 0)} ms</td>
            <td>${fmtNum(ep.p95_ms, 0)} ms</td>
            <td class="${fail >= 5 ? "fail-high" : ""}">${fmtNum(fail, 2)}%</td>
          </tr>`;
        })
        .join("");
    }

    if (m.status === "running") setConnection("live", "Live · Locust");
    else if (m.status === "failed") setConnection("fail", "Failed");
    else if (m.status === "completed") setConnection("", "Completed");
    else if (m.status === "stopped") setConnection("", "Stopped");

    if (["completed", "failed", "stopped"].includes(m.status)) {
      $("btnStop").disabled = true;
      $("btnStart").disabled = false;
      $("btnReport").style.display = "inline-flex";
      $("btnReport").href = `/api/tests/${state.jobId}/report`;
      stopStreams();
    }
  }

  function stopStreams() {
    if (state.ws) {
      try { state.ws.close(); } catch (_) {}
      state.ws = null;
    }
    if (state.pollTimer) {
      clearInterval(state.pollTimer);
      state.pollTimer = null;
    }
  }

  function connectRealtime(jobId) {
    stopStreams();
    state.historyRps = [];
    state.historyP95 = [];
    state.historyUsers = [];
    const proto = location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${location.host}/api/tests/${jobId}/ws`);
    state.ws = ws;
    ws.onopen = () => setConnection("live", "Connected");
    ws.onmessage = (ev) => {
      try { updateDashboard(JSON.parse(ev.data)); } catch (_) {}
    };
    ws.onclose = () => {
      if (!state.pollTimer && state.jobId === jobId) {
        setConnection("", "Polling Locust CSV");
        state.pollTimer = setInterval(async () => {
          try {
            const res = await api(`/api/tests/${jobId}/metrics`);
            if (res.ok) updateDashboard(await res.json());
          } catch (_) {}
        }, 1500);
      }
    };
    const ping = setInterval(() => {
      if (ws.readyState === WebSocket.OPEN) ws.send("ping");
      else clearInterval(ping);
    }, 5000);
  }

  // Tabs
  document.querySelectorAll(".tab").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });

  $("scenarioSelect").addEventListener("change", (e) => selectScenario(e.target.value));
  $("btnRefreshList").addEventListener("click", refreshScenarios);
  $("users").addEventListener("input", updateLoadMeter);
  $("authTokens").addEventListener("input", updateLoadMeter);
  $("authToken").addEventListener("input", updateLoadMeter);

  $("btnImportOpenapi").addEventListener("click", async () => {
    const file = $("openapiFile").files?.[0];
    if (!file) return alert("Chọn file OpenAPI trước.");
    const fd = new FormData();
    fd.append("file", file);
    const res = await api("/api/openapi/import", { method: "POST", body: fd });
    const data = await res.json();
    if (!res.ok) return alert(data.detail || "Import failed");
    $("importFlash").textContent =
      `Đã import OpenAPI: ${file.name} · ${data.endpoint_count} endpoints · id ${data.scenario_id.slice(0, 8)}…`;
    await refreshScenarios();
    state.scenarioId = data.scenario_id;
  });

  $("btnExportTemplate").addEventListener("click", () => {
    if (!state.scenarioId) return;
    syncFormIntoTemplate();
    const blob = new Blob([JSON.stringify(state.template, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `${state.template.name || "qc"}-template.json`;
    a.click();
    URL.revokeObjectURL(a.href);
  });

  $("btnEnableGet").addEventListener("click", () => {
    if (!state.template) return;
    state.template.endpoints.forEach((ep) => {
      ep.enabled = ep.method.toUpperCase() === "GET";
    });
    renderEndpoints();
  });

  $("btnDisableAll").addEventListener("click", () => {
    if (!state.template) return;
    state.template.endpoints.forEach((ep) => { ep.enabled = false; });
    renderEndpoints();
  });

  $("btnStart").addEventListener("click", async () => {
    const template = syncFormIntoTemplate();
    if (!template || !state.scenarioId) return alert("Chọn file đã import ở tab 2.");
    if (!template.endpoints.some((e) => e.enabled)) return alert("Bật ít nhất 1 endpoint.");
    $("btnStart").disabled = true;
    $("btnStop").disabled = false;
    $("btnReport").style.display = "none";
    setConnection("live", "Starting Locust…");
    const res = await api("/api/tests/run", {
      method: "POST",
      body: JSON.stringify({ scenario_id: state.scenarioId, template }),
    });
    const data = await res.json();
    if (!res.ok) {
      $("btnStart").disabled = false;
      $("btnStop").disabled = true;
      return alert(typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail));
    }
    state.jobId = data.job_id;
    $("jobPill").textContent = `job ${data.job_id.slice(0, 8)}… · ${template.load.users} VU`;
    connectRealtime(data.job_id);
  });

  $("btnStop").addEventListener("click", async () => {
    if (!state.jobId) return;
    await api(`/api/tests/${state.jobId}/stop`, { method: "POST" });
    $("btnStop").disabled = true;
  });

  $("btnLogout").addEventListener("click", async () => {
    await api("/api/auth/logout", { method: "POST" });
    location.href = "/login";
  });

  window.addEventListener("resize", redrawCharts);

  (async () => {
    if (!(await ensureAuth())) return;
    updateLoadMeter();
    redrawCharts();
    refreshScenarios();
  })();
})();
