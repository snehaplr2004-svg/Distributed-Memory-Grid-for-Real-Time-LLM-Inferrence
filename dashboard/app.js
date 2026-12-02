const $ = (id) => document.getElementById(id);
const fmt = (v) => v == null ? "—" : `${v} ms`;

async function refreshStatus() {
  try {
    const [healthRes, workersRes] = await Promise.all([fetch("/health"), fetch("/workers")]);
    if (!healthRes.ok || !workersRes.ok) throw new Error("Master API unavailable");
    const health = await healthRes.json();
    const { workers } = await workersRes.json();
    const online = workers.filter(w => w.status === "online").length;
    $("worker-count").innerHTML = `${workers.length} <small>configured</small>`;
    $("online-count").textContent = online;
    $("worker-online").textContent = `${online} of ${workers.length} nodes online`;
    $("online-bar").style.width = workers.length ? `${online / workers.length * 100}%` : "0%";
    $("backend-label").textContent = workers.find(w => w.status === "online")?.backend || "Unavailable";
    $("sidebar-status").textContent = health.status === "ok" ? "Coordinator operational" : "Attention required";
    $("node-total").textContent = `${workers.length} NODES`;
    $("last-updated").textContent = `Updated ${new Date().toLocaleTimeString()}`;
    $("worker-table").innerHTML = workers.length ? workers.map((w, i) => `
      <tr>
        <td><div class="node-name"><span class="node-chip">▦</span><div><b>Worker ${String(i+1).padStart(2,"0")}</b><div class="node-url">${escapeHtml(w.url)}</div></div></div></td>
        <td><span class="status-pill ${w.status === "online" ? "status-online" : "status-offline"}">${w.status.toUpperCase()}</span></td>
        <td>${escapeHtml(w.backend || "—")}</td><td>${fmt(w.latency_ms)}</td>
      </tr>`).join("") : `<tr><td colspan="4" class="empty">No workers configured. Set MASTER_WORKERS and restart the master.</td></tr>`;
  } catch (err) {
    $("sidebar-status").textContent = "Master unavailable";
    $("worker-table").innerHTML = `<tr><td colspan="4" class="empty">${escapeHtml(err.message)}</td></tr>`;
  }
}
function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
}
$("refresh-btn").addEventListener("click", refreshStatus);
$("nodes-refresh").addEventListener("click", refreshStatus);
$("temperature").addEventListener("input", e => $("temp-value").textContent = Number(e.target.value).toFixed(1));
$("run-btn").addEventListener("click", async () => {
  const prompt = $("prompt").value.trim();
  if (!prompt) { $("prompt").focus(); return; }
  const button = $("run-btn");
  button.disabled = true;
  $("response-state").textContent = "RUNNING";
  $("response-state").className = "response-state busy";
  $("output").textContent = "Dispatching request to the master coordinator…";
  $("response-meta").innerHTML = "<span>WORKER <b>Routing…</b></span><span>ELAPSED <b>—</b></span>";
  try {
    const response = await fetch("/generate", {
      method: "POST",
      headers: {"Content-Type":"application/json"},
      body: JSON.stringify({
        prompt,
        max_new_tokens: Math.min(512, Math.max(1, Number($("tokens").value) || 80)),
        temperature: Number($("temperature").value)
      })
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || "Inference request failed");
    $("output").textContent = data.output;
    $("response-state").textContent = "COMPLETED";
    $("response-state").className = "response-state";
    $("response-meta").innerHTML = `<span>WORKER <b>${escapeHtml(data.worker)}</b></span><span>ELAPSED <b>${data.elapsed_ms} ms</b></span><span>BACKEND <b>${escapeHtml(data.backend)}</b></span>`;
  } catch (err) {
    $("output").textContent = `Request failed: ${err.message}`;
    $("response-state").textContent = "ERROR";
    $("response-state").className = "response-state";
  } finally {
    button.disabled = false;
    button.innerHTML = "<span>▶</span> Run inference";
    refreshStatus();
  }
});
refreshStatus();
setInterval(refreshStatus, 10000);