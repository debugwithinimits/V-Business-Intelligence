function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

let currentConvId = null;
let necCasesCache = [];
let activeNecWorkflowId = null;
let activeNecStageNum = 1;
let timerSeconds = 1800;
let timerInterval = null;

// --- Navigation ---
document.querySelectorAll(".nav-item").forEach((btn) => {
  btn.addEventListener("click", () => switchTab(btn.dataset.tab));
});

function switchTab(tabId) {
  document.querySelectorAll(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.tab === tabId));
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === `tab-${tabId}`));
  const activeBtn = document.querySelector(`.nav-item[data-tab="${tabId}"]`);
  document.getElementById("pageTitle").textContent = activeBtn ? activeBtn.textContent : "Workspace";
}

async function api(url, options = {}) {
  const resp = await fetch(url, options);
  const data = await resp.json();
  if (!resp.ok) throw new Error(data.detail || "Request failed");
  return data;
}

// --- Status & Initialization ---
async function refreshStatus() {
  try {
    const s = await api("/api/status");
    document.getElementById("offlineBadge").textContent = s.offline_mode ? "OFFLINE MODE ACTIVE" : "ONLINE MODE";
    document.getElementById("sidebarRam").textContent = `RAM: ${s.system.ram_used_gb} / ${s.system.ram_total_gb} GB (${s.system.ram_percent}%)`;
    document.getElementById("sidebarModel").textContent = `Model: ${s.active_model}`;
    document.getElementById("topOllama").textContent = s.ollama_healthy ? "Ollama: Ready" : "Ollama: Offline";
    document.getElementById("topRam").textContent = `RAM: ${s.system.ram_percent}%`;
    document.getElementById("topVault").textContent = `Vault: ${s.knowledge.total_documents} docs`;

    document.getElementById("dashModel").textContent = s.active_model;
    document.getElementById("dashRam").textContent = `${s.system.ram_used_gb} / ${s.system.ram_total_gb} GB`;
    document.getElementById("dashDocs").textContent = `${s.knowledge.total_documents} docs (${s.knowledge.total_chunks} chunks)`;
    document.getElementById("dashFiles").textContent = s.generated_files_count;

    const sel = document.getElementById("settingsModelSelect");
    const installed = s.installed_models.length ? s.installed_models : [s.active_model];
    sel.innerHTML = installed.map((m) => `<option value="${m}" ${m === s.active_model ? "selected" : ""}>${m}</option>`).join("");

    loadRecentFiles();
  } catch (e) {
    console.error("Status error:", e);
  }
}

async function loadRecentFiles() {
  try {
    const files = await api("/api/outputs");
    const el = document.getElementById("recentFilesList");
    if (!files.length) { el.innerHTML = '<div class="muted">No files generated yet.</div>'; return; }
    el.innerHTML = files.slice(0, 8).map((f) => `
      <div class="file-item">
        <span><strong>[${f.file_type.toUpperCase()}]</strong> ${f.title}</span>
        <a href="/api/outputs/download?path=${encodeURIComponent(f.filepath)}">Download</a>
      </div>`).join("");
  } catch (e) {}
}

async function loadStartupModules() {
  const mods = await api("/api/startup/modules");
  const sel = document.getElementById("startupModule");
  sel.innerHTML = Object.keys(mods).map((k) => `<option value="${k}">${k.replace(/_/g, " ").toUpperCase()}</option>`).join("");
}

async function loadNecCases() {
  necCasesCache = await api("/api/nec/cases");
  const sel = document.getElementById("necCaseSelect");
  sel.innerHTML = `<option value="">-- Custom Challenge --</option>` +
    necCasesCache.map((c) => `<option value="${c.id}">[${c.recommended_minutes}m | ${c.category}] ${c.title}</option>`).join("");
}

function onNecCaseSelected() {
  const id = document.getElementById("necCaseSelect").value;
  const c = necCasesCache.find((x) => x.id === id);
  if (c) {
    document.getElementById("necTitleInput").value = c.title;
    document.getElementById("necPrompt").value = c.prompt;
    setNecTimer(c.recommended_minutes);
  }
}

async function loadNecWorkflows() {
  try {
    const wfs = await api("/api/nec/workflows");
    const sel = document.getElementById("necSavedWorkflows");
    sel.innerHTML = `<option value="">Continue Challenge...</option>` +
      wfs.map((w) => `<option value="${w.id}">[Stage ${w.current_stage}] ${w.title}</option>`).join("");
  } catch (e) {}
}

async function startNewNecWorkflow() {
  const title = document.getElementById("necTitleInput").value.trim() || "NEC Competition Challenge";
  const prompt_text = document.getElementById("necPrompt").value.trim();
  if (!prompt_text) { alert("Enter a challenge prompt or select one of the 20 practice cases first."); return; }
  const wf = await api("/api/nec/workflows", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title, mode: document.getElementById("necMode").value, prompt_text }),
  });
  activeNecWorkflowId = wf.id;
  loadNecWorkflows();
  runNecWorkflowStage(1);
}

async function continueNecWorkflow() {
  const id = document.getElementById("necSavedWorkflows").value;
  if (!id) return;
  const wf = await api(`/api/nec/workflows/${id}`);
  activeNecWorkflowId = wf.id;
  document.getElementById("necTitleInput").value = wf.title;
  document.getElementById("necPrompt").value = wf.prompt_text;
  showNecStageEditor(wf, wf.current_stage);
}

function showNecStageEditor(wf, stageNum) {
  activeNecStageNum = stageNum;
  const editorCard = document.getElementById("necStageEditor");
  editorCard.classList.remove("hidden");
  document.getElementById("necStageTitle").textContent = `Stage ${stageNum} Review & Edit (${wf.title})`;
  const approved = (wf.approved_stages || []).includes(stageNum);
  document.getElementById("necWorkflowStatus").textContent = approved ? "Approved" : "Draft — Review & Approve";
  const payload = stageNum === 4 ? { slides: wf.slides } : (wf.stages[String(stageNum)] || {});
  document.getElementById("necStageJsonEditor").value = JSON.stringify(payload, null, 2);
}

async function runNecWorkflowStage(stageNum) {
  if (!activeNecWorkflowId) {
    await startNewNecWorkflow();
    if (stageNum === 1) return;
  }
  const editorCard = document.getElementById("necStageEditor");
  editorCard.classList.remove("hidden");
  document.getElementById("necStageTitle").textContent = `Running Stage ${stageNum} locally...`;
  try {
    const wf = await api(`/api/nec/workflows/${activeNecWorkflowId}/stage/${stageNum}/run`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({}),
    });
    showNecStageEditor(wf, stageNum);
    loadNecWorkflows();
  } catch (e) {
    document.getElementById("necStageTitle").textContent = `Stage ${stageNum} Error: ${e.message}`;
  }
}

async function approveNecStage() {
  if (!activeNecWorkflowId) return;
  const raw = JSON.parse(document.getElementById("necStageJsonEditor").value);
  const wf = await api(`/api/nec/workflows/${activeNecWorkflowId}/stage/${activeNecStageNum}/approve`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ edited_data: raw, approve: true }),
  });
  if (activeNecStageNum === 4 && raw.slides) wf.slides = raw.slides;
  showNecStageEditor(wf, activeNecStageNum);
  loadNecWorkflows();
}

async function exportNecWorkflowAll() {
  if (!activeNecWorkflowId) { alert("Start or select a challenge workflow first."); return; }
  const out = document.getElementById("necOutput");
  out.classList.remove("hidden");
  out.innerHTML = "Exporting final 11-slide PPTX, verified XLSX, and PDF...";
  let slidesOverride = null;
  if (activeNecStageNum === 4) {
    try {
      const parsed = JSON.parse(document.getElementById("necStageJsonEditor").value);
      if (parsed.slides) slidesOverride = parsed.slides;
    } catch (e) {}
  }
  try {
    const res = await api(`/api/nec/workflows/${activeNecWorkflowId}/export`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ slides_override: slidesOverride }),
    });
    out.innerHTML = `<h3>Final NEC Deliverables Exported</h3>
      <p class="mt-12">
        <a href="/api/outputs/download?path=${encodeURIComponent(res.pptx.filepath)}">[PPTX (${res.pptx.slide_count} slides)]</a> &nbsp;
        <a href="/api/outputs/download?path=${encodeURIComponent(res.xlsx_path)}">[XLSX Financial Model]</a> &nbsp;
        <a href="/api/outputs/download?path=${encodeURIComponent(res.pdf.filepath)}">[PDF Deck]</a>
      </p>`;
    loadRecentFiles();
  } catch (e) { out.innerHTML = `Export Error: ${e.message}`; }
}

async function loadVaultDocs() {
  const docs = await api("/api/knowledge/documents");
  const el = document.getElementById("vaultDocsTable");
  if (!docs.length) { el.innerHTML = '<div class="muted">No documents indexed.</div>'; return; }
  el.innerHTML = `<table><thead><tr><th>Filename</th><th>Category</th><th>Pages</th><th>Chunks</th><th>OCR</th></tr></thead><tbody>` +
    docs.map((d) => `<tr><td>${d.filename}</td><td>${d.category}</td><td>${d.page_count}</td><td>${d.chunk_count}</td><td>${d.ocr_used ? "Yes" : "No"}</td></tr>`).join("") +
    `</tbody></table>`;
}

// --- Ask V ---
async function sendAskV() {
  const input = document.getElementById("askInput");
  const msg = input.value.trim();
  if (!msg) return;
  input.value = "";
  const box = document.getElementById("chatMessages");
  box.innerHTML += `<div class="msg user">${msg}</div>`;
  const thinking = document.createElement("div");
  thinking.className = "msg assistant";
  thinking.textContent = "Thinking locally...";
  box.appendChild(thinking);
  box.scrollTop = box.scrollHeight;

  try {
    const res = await api("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: msg, conversation_id: currentConvId, use_rag: document.getElementById("askUseRag").checked }),
    });
    currentConvId = res.conversation_id;
    const cites = res.citations.length ? `\n\nSources: ${res.citations.map((c) => `${c.filename} (p.${c.page_number})`).join(", ")}` : "";
    thinking.textContent = `${res.reply}${cites}\n\n[${res.model} • ${res.tokens_per_sec} tok/s]`;
  } catch (e) {
    thinking.textContent = `Error: ${e.message}`;
  }
  box.scrollTop = box.scrollHeight;
}

function clearChat() {
  currentConvId = null;
  document.getElementById("chatMessages").innerHTML = '<div class="msg assistant">New conversation started. Ask any business question.</div>';
}

// --- Deep Research ---
async function runResearch() {
  const q = document.getElementById("researchQuestion").value.trim();
  if (!q) return;
  const out = document.getElementById("researchOutput");
  out.classList.remove("hidden");
  out.innerHTML = "Running multi-step local research...";
  try {
    const res = await api("/api/research", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: q, export_docx: document.getElementById("researchDocx").checked }),
    });
    out.innerHTML = `<h3>Research Report (${res.tokens_per_sec} tok/s)</h3>
      <p class="muted">Sub-questions: ${res.sub_questions.join(" | ")}</p>
      <pre class="md-out mt-12">${res.report_markdown}</pre>`;
    loadRecentFiles();
  } catch (e) { out.innerHTML = `Error: ${e.message}`; }
}

// --- Startup Lab ---
async function runStartupModule() {
  const out = document.getElementById("startupOutput");
  out.classList.remove("hidden");
  out.innerHTML = "Generating startup analysis...";
  try {
    const res = await api("/api/startup/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        startup_name: document.getElementById("startupName").value,
        target_market: document.getElementById("startupMarket").value,
        module_type: document.getElementById("startupModule").value,
        idea_description: document.getElementById("startupIdea").value,
      }),
    });
    out.innerHTML = `<h3>${res.startup_name} — ${res.module_type.toUpperCase()}</h3><pre class="md-out mt-12">${res.result_markdown}</pre>`;
  } catch (e) { out.innerHTML = `Error: ${e.message}`; }
}

// --- Pitch Studio ---
async function generatePitch() {
  const out = document.getElementById("pitchOutput");
  out.classList.remove("hidden");
  out.innerHTML = "Building PPTX & validating exports...";
  try {
    const slides = JSON.parse(document.getElementById("pitchSlidesJson").value);
    const res = await api("/api/pitch/pptx", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title: document.getElementById("pitchTitle").value,
        subtitle: document.getElementById("pitchSubtitle").value,
        deck_type: document.getElementById("pitchType").value,
        slides,
        export_pdf: document.getElementById("pitchExportPdf").checked,
      }),
    });
    let links = `<a href="/api/outputs/download?path=${encodeURIComponent(res.filepath)}">Download PPTX (${res.slide_count} slides)</a>`;
    if (res.pdf_filepath) links += ` | <a href="/api/outputs/download?path=${encodeURIComponent(res.pdf_filepath)}">Download PDF</a>`;
    out.innerHTML = `<h3>Export Ready (Validated: ${res.validated})</h3><p class="mt-12">${links}</p>
      <p class="muted mt-12">Overflow Warnings: ${res.overflow_warnings.length}</p>`;
    loadRecentFiles();
  } catch (e) { out.innerHTML = `Error: ${e.message}`; }
}

// --- Financial Studio ---
async function runFinanceModel() {
  const out = document.getElementById("financeOutput");
  out.classList.remove("hidden");
  out.innerHTML = "Computing financial model...";
  try {
    const res = await api("/api/finance/model", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        business_name: document.getElementById("finName").value,
        months: Number(document.getElementById("finMonths").value),
        initial_cash: Number(document.getElementById("finCash").value),
        starting_customers: Number(document.getElementById("finStartCust").value),
        monthly_new_customers: Number(document.getElementById("finNewCust").value),
        monthly_churn_rate: Number(document.getElementById("finChurn").value),
        price_per_unit: Number(document.getElementById("finPrice").value),
        variable_cost_per_unit: Number(document.getElementById("finVarCost").value),
        fixed_monthly_opex: Number(document.getElementById("finOpex").value),
        monthly_marketing_spend: Number(document.getElementById("finMktg").value),
        export_xlsx: true,
      }),
    });
    const s = res.model.summary;
    const dl = res.xlsx_path ? `<a href="/api/outputs/download?path=${encodeURIComponent(res.xlsx_path)}" class="btn-primary" style="text-decoration:none;">Download Editable Excel (.xlsx)</a>` : "";
    out.innerHTML = `<div class="row-actions"><h3>Summary & Verified KPIs (Verified: ${res.verification.verified})</h3>${dl}</div>
      <div class="grid-4 mt-12">
        <div class="card"><div class="stat-label">Total Revenue</div><div class="stat-val">${s.total_revenue.toLocaleString()}</div></div>
        <div class="card"><div class="stat-label">Net Profit</div><div class="stat-val">${s.total_net_profit.toLocaleString()}</div></div>
        <div class="card"><div class="stat-label">LTV : CAC</div><div class="stat-val">${s.ltv_cac_ratio}x</div></div>
        <div class="card"><div class="stat-label">Break-Even Units/Mo</div><div class="stat-val">${s.breakeven_units_monthly}</div></div>
      </div>`;
    loadRecentFiles();
  } catch (e) { out.innerHTML = `Error: ${e.message}`; }
}

// --- NEC Battle Mode ---
function setNecTimer(mins) {
  clearInterval(timerInterval); timerInterval = null;
  document.getElementById("necTimerBtn").textContent = "Start";
  timerSeconds = mins * 60;
  renderTimer();
}
function renderTimer() {
  const m = String(Math.floor(timerSeconds / 60)).padStart(2, "0");
  const s = String(timerSeconds % 60).padStart(2, "0");
  document.getElementById("necTimerDisplay").textContent = `${m}:${s}`;
}
function toggleNecTimer() {
  const btn = document.getElementById("necTimerBtn");
  if (timerInterval) { clearInterval(timerInterval); timerInterval = null; btn.textContent = "Start"; return; }
  btn.textContent = "Pause";
  timerInterval = setInterval(() => {
    if (timerSeconds > 0) { timerSeconds--; renderTimer(); }
    else { clearInterval(timerInterval); timerInterval = null; btn.textContent = "Done"; }
  }, 1000);
}

async function solveNecCase() {
  const out = document.getElementById("necOutput");
  out.classList.remove("hidden");
  out.innerHTML = "Generating full NEC strategy + PPTX + XLSX + PDF...";
  try {
    const res = await api("/api/nec/solve", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        mode: document.getElementById("necMode").value,
        case_id: document.getElementById("necCaseSelect").value || null,
        prompt_text: document.getElementById("necPrompt").value,
        duration_minutes: Math.max(15, Math.round(timerSeconds / 60)),
        generate_exports: document.getElementById("necExportAll").checked,
      }),
    });
    const links = res.output_files.map((f) => `<a href="/api/outputs/download?path=${encodeURIComponent(f.filepath)}">[${f.type.toUpperCase()}]</a>`).join(" &nbsp; ");
    out.innerHTML = `<h3>${res.case_title}</h3><p class="mt-12">Exports: ${links}</p>
      <pre class="md-out mt-12">${JSON.stringify(res.solution, null, 2)}</pre>`;
    loadRecentFiles();
  } catch (e) { out.innerHTML = `Error: ${e.message}`; }
}

// --- Knowledge Vault ---
async function uploadVaultDoc() {
  const fileInput = document.getElementById("vaultFile");
  if (!fileInput.files.length) return;
  const fd = new FormData();
  fd.append("file", fileInput.files[0]);
  fd.append("category", document.getElementById("vaultCategory").value || "uploaded");
  const st = document.getElementById("vaultUploadStatus");
  st.textContent = "Extracting & indexing...";
  try {
    const res = await api("/api/knowledge/upload", { method: "POST", body: fd });
    st.textContent = `Status: ${res.status}`;
    loadVaultDocs(); refreshStatus();
  } catch (e) { st.textContent = `Error: ${e.message}`; }
}

async function reindexVault() {
  const res = await api("/api/knowledge/reindex", { method: "POST" });
  document.getElementById("vaultUploadStatus").textContent = `Indexed: ${res.indexed}, Duplicates: ${res.duplicates}`;
  loadVaultDocs(); refreshStatus();
}

async function searchVault() {
  const q = document.getElementById("vaultSearchQuery").value.trim();
  if (!q) return;
  const hits = await api("/api/knowledge/search", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query: q, top_k: 5 }),
  });
  document.getElementById("vaultSearchResults").innerHTML = hits.map((h) =>
    `<div class="card mt-12"><strong>${h.filename} (p.${h.page_number})</strong> — Score: ${h.score}<p class="muted mt-12">${h.text.slice(0, 220)}...</p></div>`
  ).join("") || '<div class="muted">No matches.</div>';
}

// --- Training Lab ---
async function prepareStarterDataset() {
  const res = await api("/api/training/prepare-starter", { method: "POST" });
  document.getElementById("trainingStatus").textContent = `Prepared ${res.total_cleaned} examples (${res.train_count} train / ${res.valid_count} valid).`;
}

async function runTraining() {
  const st = document.getElementById("trainingStatus");
  st.textContent = "Unloading Ollama & running MLX LoRA training...";
  try {
    const res = await api("/api/training/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ dataset_name: "starter_business", iters: 20, lora_layers: 4 }),
    });
    st.textContent = `Training ${res.status}: ${res.adapter_dir}`;
    loadAdapters();
  } catch (e) { st.textContent = `Error: ${e.message}`; }
}

async function loadAdapters() {
  const res = await api("/api/training/adapters");
  document.getElementById("adaptersList").innerHTML = res.adapters.map((a) => `<div class="file-item"><span>${a.name}</span><span class="muted">${a.files.length} files</span></div>`).join("") || '<div class="muted">No adapters trained yet.</div>';
}

// --- Settings ---
async function saveActiveModel() {
  const m = document.getElementById("settingsModelSelect").value;
  await api("/api/settings", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ key: "active_model", value: m }) });
  refreshStatus();
}

async function runModelBenchmark() {
  const m = document.getElementById("settingsModelSelect").value;
  const el = document.getElementById("benchmarkResult");
  el.textContent = `Benchmarking ${m} at 8K context...`;
  try {
    const res = await api("/api/models/benchmark", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ model: m, num_ctx: 8192 }) });
    el.innerHTML = `<pre class="md-out">${JSON.stringify(res, null, 2)}</pre>`;
  } catch (e) { el.textContent = `Error: ${e.message}`; }
}

async function unloadAllModels() {
  await api("/api/models/unload", { method: "POST" });
  refreshStatus();
}

// --- Multi-LLM Council ---
let councilProvidersCache = [];

async function loadCouncilProviders() {
  try {
    councilProvidersCache = await api("/api/council/providers");
    const grid = document.getElementById("councilProvidersGrid");
    if (!grid) return;
    grid.innerHTML = councilProvidersCache.map((p) => {
      const checked = p.id === "ollama" && p.configured ? "checked" : "";
      const badge = p.configured ? "Ready" : "Browser / Key Needed";
      return `<label style="display:flex; align-items:center; gap:8px; background:var(--bg); border:1px solid var(--border); padding:8px 10px; border-radius:8px;">
        <input type="checkbox" class="council-member-chk" value="${p.id}" data-model="${p.default_model}" ${checked} />
        <span><strong>${p.label}</strong><br><small class="muted">${p.default_model} (${badge})</small></span>
      </label>`;
    }).join("");
  } catch (e) {}
}

async function saveCouncilKey() {
  const provider = document.getElementById("councilKeyProvider").value;
  const api_key = document.getElementById("councilKeyValue").value;
  const res = await api("/api/council/keys", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ provider, api_key }),
  });
  document.getElementById("councilKeyStatus").textContent = `${res.provider}: ${res.configured ? "Saved" : "Cleared"}`;
  document.getElementById("councilKeyValue").value = "";
  loadCouncilProviders();
}

async function runCouncilDebate() {
  const topic = document.getElementById("councilTopic").value.trim();
  if (!topic) { alert("Enter a council topic first."); return; }
  const members = Array.from(document.querySelectorAll(".council-member-chk:checked")).map((el) => ({
    provider: el.value,
    model: el.dataset.model,
  }));
  if (!members.length) { alert("Select at least one council member."); return; }
  const out = document.getElementById("councilOutput");
  out.classList.remove("hidden");
  out.innerHTML = "Serving the same prompt to selected Council members &amp; synthesizing...";
  try {
    const res = await api("/api/council/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        topic,
        members,
        use_rag: document.getElementById("councilUseRag").checked,
        allow_external: document.getElementById("councilAllowExternal").checked,
      }),
    });
    const cards = res.members.map((m) =>
      `<div class="card mt-12"><strong>${escapeHtml(m.provider)} (${escapeHtml(m.model)})</strong> — ${m.ok ? `${escapeHtml(m.elapsed_sec)}s` : "Failed"}<pre class="md-out mt-12">${escapeHtml(m.ok ? m.response : m.error)}</pre></div>`
    ).join("");
    out.innerHTML = `<h3>Judge Synthesis</h3><pre class="md-out mt-12">${escapeHtml(res.synthesis)}</pre><h3 class="mt-20">Individual Member Responses</h3>${cards}`;
  } catch (e) { out.innerHTML = `Error: ${e.message}`; }
}

async function synthesizeBrowserCouncil() {
  const topic = document.getElementById("councilTopic").value.trim() || "Browser LLM Council Synthesis";
  const raw = document.getElementById("browserCouncilPaste").value.trim();
  if (!raw) return;
  const parts = raw.split(/\n---\n/).map((chunk, i) => ({ name: `Browser LLM ${i + 1}`, text: chunk.trim() }));
  const out = document.getElementById("councilOutput");
  out.classList.remove("hidden");
  out.innerHTML = "Synthesizing browser council responses locally...";
  try {
    const res = await api("/api/council/synthesize", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ topic, responses: parts }),
    });
    out.innerHTML = `<h3>Browser Council Synthesis (${escapeHtml(res.models_count)} models • ${escapeHtml(res.judge_model)})</h3><pre class="md-out mt-12">${escapeHtml(res.synthesis)}</pre>`;
  } catch (e) { out.innerHTML = `Error: ${e.message}`; }
}

// --- Tools, Skills & Repos Hub ---
async function loadHubOverview() {
  try {
    const data = await api("/api/hub/overview");
    document.getElementById("hubToolsList").innerHTML = data.tools.map((t) =>
      `<div class="file-item"><span><strong>${t.name}</strong> — <span class="muted">${t.description}</span></span><span class="chip">${t.installed ? "Installed" : "Missing"}</span></div>`
    ).join("");
    document.getElementById("hubReposList").innerHTML = data.repos.map((r) =>
      `<div class="file-item"><span><strong>${r.name}</strong> (${r.location})</span><span class="chip">${r.indexed ? "Indexed" : "Registered"}</span></div>`
    ).join("") || '<div class="muted">No external repos registered yet.</div>';
    document.getElementById("hubSkillsCount").textContent = data.skills.length;
    document.getElementById("hubSkillsList").innerHTML = data.skills.slice(0, 40).map((s) =>
      `<div class="file-item"><span><strong>${s.name}</strong></span><span class="muted">${s.description || s.path}</span></div>`
    ).join("");
  } catch (e) {}
}

async function registerHubRepo() {
  const name = document.getElementById("repoNameInput").value.trim();
  const location = document.getElementById("repoLocInput").value.trim();
  if (!location) return;
  await api("/api/hub/repos", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, location, index_into_vault: document.getElementById("repoIndexCheck").checked }),
  });
  loadHubOverview();
  refreshStatus();
}

async function runHubRtk() {
  const subcommand = document.getElementById("rtkCmdInput").value.trim();
  const out = document.getElementById("rtkOutput");
  try {
    const res = await api("/api/hub/rtk", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ subcommand }),
    });
    out.textContent = res.output || "(no output)";
  } catch (e) { out.textContent = `Error: ${e.message}`; }
}

// --- AirLLM Heavy Local Runner ---
async function loadAirllmStatus() {
  try {
    const s = await api("/api/airllm/status");
    const chip = document.getElementById("airllmStatusChip");
    if (chip) chip.textContent = s.available ? "AirLLM 4.0.1 (MLX): Ready" : "AirLLM: Unavailable";
    const list = document.getElementById("airllmLocalModels");
    if (list) {
      list.innerHTML = s.local_models.length
        ? s.local_models.map((m) => `<div class="file-item"><span><strong>${m.name}</strong> (${m.size_gb} GB)</span><button class="btn-sm btn-ghost" onclick="document.getElementById('airllmModelPath').value='${m.path}'">Select</button></div>`).join("")
        : '<div class="muted">No AirLLM models downloaded yet. Recommended: ' + s.recommended_repos.join(", ") + "</div>";
    }
  } catch (e) {}
}

async function downloadAirllmModel() {
  const repo_id = document.getElementById("airllmRepoInput").value.trim();
  if (!repo_id) return;
  const out = document.getElementById("airllmOutput");
  out.textContent = `Downloading ${repo_id} into models/airllm/ (this may take several minutes)...`;
  try {
    const res = await api("/api/airllm/download", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ repo_id }),
    });
    out.textContent = `Downloaded to: ${res.local_path}`;
    document.getElementById("airllmModelPath").value = res.local_path;
    loadAirllmStatus();
  } catch (e) { out.textContent = `Error: ${e.message}`; }
}

async function runAirllmPrompt() {
  const model = document.getElementById("airllmModelPath").value.trim();
  const prompt = document.getElementById("airllmPrompt").value.trim();
  if (!model || !prompt) return;
  const out = document.getElementById("airllmOutput");
  out.textContent = "Unloading Ollama & streaming layers from SSD via AirLLM MLX...";
  try {
    const res = await api("/api/airllm/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ model, prompt, max_new_tokens: 64 }),
    });
    out.textContent = `[${res.backend} • ${res.wall_time_sec}s]\n\n${res.response}`;
  } catch (e) { out.textContent = `Error: ${e.message}`; }
}

// Boot
refreshStatus();
loadStartupModules();
loadNecCases();
loadNecWorkflows();
loadVaultDocs();
loadAdapters();
loadCouncilProviders();
loadHubOverview();
loadAirllmStatus();
