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
    document.getElementById("topOllama").textContent = s.ollama_healthy ? "Ollama: Running" : "Ollama: Not running";
    document.getElementById("topRam").textContent = `RAM: ${s.system.ram_percent}%`;
    document.getElementById("topVault").textContent = `Vault: ${s.knowledge.total_documents} docs`;

    const presOllama = document.getElementById("presOllamaStatus");
    const presQwen = document.getElementById("presQwenStatus");
    const presOffline = document.getElementById("presOfflineStatus");
    if (presOllama) presOllama.textContent = s.ollama_healthy ? "Ollama: Running" : "Ollama: Not running";
    if (presQwen) presQwen.textContent = s.qwen3_8b_available ? "Qwen3:8B: Available" : "Qwen3:8B: Missing";
    if (presOffline) presOffline.textContent = s.offline_mode ? "Offline mode: Enabled" : "Offline mode: Disabled";

    if (s.powerpoint) {
      const appEl = document.getElementById("pptAppStatus");
      const mcpEl = document.getElementById("pptMcpStatus");
      const permEl = document.getElementById("presPermissionNotice");
      if (appEl) appEl.textContent = s.powerpoint.powerpoint_installed ? "PowerPoint: Available" : "PowerPoint: Missing";
      if (mcpEl) mcpEl.textContent = s.powerpoint.mcp_connected ? "PowerPoint MCP: Connected" : "PowerPoint MCP: Disconnected";
      if (permEl) {
        if (s.powerpoint.full_disk_access === false && s.powerpoint.permission_error) {
          permEl.classList.remove("hidden");
          permEl.textContent = s.powerpoint.permission_error;
        } else {
          permEl.classList.add("hidden");
        }
      }
    }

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

// --- AI Presentation Creator (Replaces Old Pitch Desk) ---
const _PRES_STAGES = [
  { pct: 12, text: "Understanding request, audience & presentation depth..." },
  { pct: 25, text: "Querying local Knowledge Vault for grounded facts..." },
  { pct: 38, text: "Designing visual identity, palette & slide layouts..." },
  { pct: 55, text: "Generating slide-by-slide content via local Ollama..." },
  { pct: 74, text: "Validating narrative, charts, tables & text bounds..." },
  { pct: 88, text: "Creating editable presentation inside Microsoft PowerPoint..." },
];

async function refreshPptMcpStatus() {
  try {
    const s = await api("/api/pitch/ppt-mcp/status");
    const appEl = document.getElementById("pptAppStatus");
    const mcpEl = document.getElementById("pptMcpStatus");
    const permEl = document.getElementById("presPermissionNotice");
    if (appEl) appEl.textContent = s.powerpoint_installed ? "PowerPoint: Available" : "PowerPoint: Missing";
    if (mcpEl) mcpEl.textContent = s.mcp_connected ? "PowerPoint MCP: Connected" : "PowerPoint MCP: Disconnected";
    if (permEl) {
      if (s.full_disk_access === false && s.permission_error) {
        permEl.classList.remove("hidden");
        permEl.textContent = s.permission_error;
      } else {
        permEl.classList.add("hidden");
      }
    }
  } catch (e) {}
}

function usePresentationExample(text) {
  const box = document.getElementById("presPrompt");
  if (box) {
    box.value = text;
    box.focus();
  }
}

let _activePresentationSpecPath = null;
let _activePresentationDesign = null;

function _renderPresentationSuccess(res) {
  const out = document.getElementById("pitchOutput");
  _activePresentationSpecPath = res.spec_path || _activePresentationSpecPath;
  _activePresentationDesign = res.design || _activePresentationDesign;
  const pptxUrl = res.download_url || `/api/outputs/download?path=${encodeURIComponent(res.filepath)}`;
  const pdfUrl = res.pdf_download_url || (res.pdf_filepath ? `/api/outputs/download?path=${encodeURIComponent(res.pdf_filepath)}` : null);
  const reportUrl = res.report_download_url || (res.report_path ? `/api/outputs/download?path=${encodeURIComponent(res.report_path)}` : null);
  const design = res.design || {};
  const brief = res.brief || {};
  const qc = res.quality_control || {};
  const versions = res.versions || { current_index: 0, versions: [] };
  const curVerNum = versions.versions && versions.versions[versions.current_index] ? versions.versions[versions.current_index].version : (res.version || 1);
  const canUndo = versions.current_index > 0;
  const canRedo = versions.versions && versions.current_index >= 0 && versions.current_index < versions.versions.length - 1;

  const slidesHtml = (res.slides || []).map((s) => `
    <div class="file-item" style="align-items:flex-start;">
      <div>
        <strong>${s.slide_index}. ${s.title}</strong>
        <small class="muted"> (${s.visual_type || "content"}${s.chart ? " + chart" : ""}${s.table ? " + table" : ""})</small>
        <div class="muted" style="font-size:12px; margin-top:4px;">${(s.bullets || []).slice(0, 2).join(" • ")}</div>
      </div>
    </div>
  `).join("");

  out.classList.remove("hidden");
  out.innerHTML = `
    <div class="row-actions" style="margin-top:0;">
      <div>
        <h3>${res.title || "Presentation Ready"} <span class="chip" style="font-size:11px; vertical-align:middle;">v${String(curVerNum).padStart(3, "0")}</span></h3>
        <p class="muted">${(brief && brief.category_label) || "Presentation"} • Audience: ${(brief && brief.audience) || "General"} • ${res.slide_count} Slides • Palette: <code>${design.bg_hex || ""} / ${design.primary_hex || ""}</code> • Font: <code>${design.title_font || ""}</code></p>
      </div>
      <div style="display:flex; gap:8px; flex-wrap:wrap;">
        <button class="btn-ghost btn-sm" ${canUndo ? "" : "disabled"} onclick="applyConversationalEdit('undo')">Undo</button>
        <button class="btn-ghost btn-sm" ${canRedo ? "" : "disabled"} onclick="applyConversationalEdit('redo')">Redo</button>
        <button class="btn-primary btn-sm" onclick="openPresentationInPowerPoint('${String(res.filepath).replace(/'/g, "\\'")}')">Open in PowerPoint</button>
        <a class="btn-ghost btn-sm" style="text-decoration:none; display:inline-flex; align-items:center;" href="${pptxUrl}">Download PPTX</a>
        ${pdfUrl ? `<a class="btn-ghost btn-sm" style="text-decoration:none; display:inline-flex; align-items:center;" href="${pdfUrl}">Download PDF</a>` : ""}
        ${reportUrl ? `<a class="btn-ghost btn-sm" style="text-decoration:none; display:inline-flex; align-items:center;" href="${reportUrl}">Report</a>` : ""}
      </div>
    </div>

    <!-- Conversational PowerPoint Editor -->
    <div class="mt-12" style="padding:14px; border-radius:8px; background:var(--surface-2); border:1px solid var(--border);">
      <label for="presEditInput">Conversational PowerPoint Editor (edit live in PowerPoint)</label>
      <div style="display:flex; gap:8px; margin-top:6px;">
        <input id="presEditInput" type="text" placeholder="e.g., Make the entire presentation dark navy with gold accents, or redesign slide 4 as a timeline..." style="flex:1;" />
        <button id="presEditBtn" class="btn-primary btn-sm" onclick="applyConversationalEdit()">Apply Edit</button>
      </div>
      <details class="mt-12">
        <summary class="muted" style="cursor:pointer; font-size:12px;">Optional Compact Design Controls (Palette, Typography, Visual Style &amp; Preset)</summary>
        <div class="form-grid mt-12">
          <div>
            <label>Palette</label>
            <select id="compactPaletteSel">
              <option value="">Choose palette...</option>
              <option value="corporate">Corporate Navy</option>
              <option value="luxury black gold">Luxury Black &amp; Gold</option>
              <option value="minimal">Apple Minimal Light</option>
              <option value="dark">Obsidian Emerald</option>
              <option value="futuristic">Cyber Indigo</option>
              <option value="editorial">Swiss Editorial</option>
              <option value="academic">Oxford Slate</option>
            </select>
          </div>
          <div>
            <label>Typography</label>
            <select id="compactFontSel">
              <option value="">Choose typography...</option>
              <option value="modern minimal">Modern Minimal (Helvetica Neue)</option>
              <option value="executive editorial">Executive Editorial (Georgia)</option>
              <option value="luxury serif">Luxury Serif (Baskerville)</option>
              <option value="futuristic tech">Futuristic Tech (Avenir Next / Menlo)</option>
              <option value="academic classic">Academic Classic (Palatino / Calibri)</option>
            </select>
          </div>
          <div>
            <label>Visual Style</label>
            <select id="compactStyleSel">
              <option value="">Choose style...</option>
              <option value="apple_minimal">Apple-Inspired Minimalism</option>
              <option value="mckinsey_consulting">McKinsey Consulting</option>
              <option value="luxury_gold">Luxury Black &amp; Gold</option>
              <option value="futuristic_tech">Futuristic Technology</option>
              <option value="swiss_minimal">Swiss Minimalism</option>
              <option value="editorial_magazine">Editorial Magazine</option>
              <option value="academic_scientific">Academic &amp; Scientific</option>
            </select>
          </div>
        </div>
        <div style="display:flex; gap:8px; margin-top:10px;">
          <button class="btn-ghost btn-sm" onclick="applyCompactDesignOptions()">Apply Selected Design</button>
          <button class="btn-ghost btn-sm" onclick="saveCurrentDesignPreset()">Save Current Style as Preset</button>
        </div>
      </details>
    </div>

    <div class="mt-12" style="display:flex; gap:12px; flex-wrap:wrap; align-items:center;">
      <span class="chip">Style: ${design.style_name || design.theme_name || "Custom"}</span>
      <span class="chip">Charts: ${qc.charts_count || 0} | Tables: ${qc.tables_count || 0}</span>
      <span class="chip">Saved Folder: ${res.run_dir || res.filepath}</span>
    </div>
    <h4 class="mt-12">Slide Deck Outline</h4>
    <div class="file-list mt-12">${slidesHtml}</div>
  `;
}

async function applyConversationalEdit(forcedInstruction = null) {
  if (!_activePresentationSpecPath) return;
  const inputEl = document.getElementById("presEditInput");
  const instruction = forcedInstruction || (inputEl ? inputEl.value.trim() : "");
  if (!instruction) return;

  const progChip = document.getElementById("pptGenProgress");
  const editBtn = document.getElementById("presEditBtn");
  if (editBtn) editBtn.disabled = true;
  if (progChip) progChip.textContent = "Editing in PowerPoint...";

  try {
    const res = await api("/api/presentations/edit", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ spec_path: _activePresentationSpecPath, instruction }),
    });
    if (progChip) progChip.textContent = `Updated (${res.action})`;
    _renderPresentationSuccess(res);
    loadRecentFiles();
  } catch (e) {
    if (progChip) progChip.textContent = "Edit Failed";
    alert(`PowerPoint edit failed: ${e.message}`);
  } finally {
    if (editBtn) editBtn.disabled = false;
  }
}

async function applyCompactDesignOptions() {
  if (!_activePresentationSpecPath) return;
  const palette_desc = document.getElementById("compactPaletteSel")?.value || null;
  const typography_desc = document.getElementById("compactFontSel")?.value || null;
  const style_desc = document.getElementById("compactStyleSel")?.value || null;
  if (!palette_desc && !typography_desc && !style_desc) return;
  const progChip = document.getElementById("pptGenProgress");
  if (progChip) progChip.textContent = "Applying design in PowerPoint...";
  try {
    const res = await api("/api/presentations/edit", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ spec_path: _activePresentationSpecPath, palette_desc, typography_desc, style_desc }),
    });
    if (progChip) progChip.textContent = "Design Applied";
    _renderPresentationSuccess(res);
  } catch (e) {
    if (progChip) progChip.textContent = "Design Failed";
    alert(`Design update failed: ${e.message}`);
  }
}

async function saveCurrentDesignPreset() {
  if (!_activePresentationDesign) return;
  const name = prompt("Name this design preset:");
  if (!name) return;
  try {
    await api("/api/presentations/presets", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, design: _activePresentationDesign }),
    });
    alert(`Saved design preset "${name}" locally.`);
  } catch (e) {
    alert(`Failed to save preset: ${e.message}`);
  }
}

let _selectedTemplateId = null;

function switchPresSubView(view) {
  const createEl = document.getElementById("presCreateView");
  const tplEl = document.getElementById("presTemplatesView");
  const navCreate = document.getElementById("presNavCreate");
  const navTpl = document.getElementById("presNavTemplates");
  if (!createEl || !tplEl) return;
  const isTpl = view === "templates";
  createEl.classList.toggle("hidden", isTpl);
  tplEl.classList.toggle("hidden", !isTpl);
  if (navCreate) { navCreate.classList.toggle("btn-primary", !isTpl); navCreate.classList.toggle("btn-ghost", isTpl); }
  if (navTpl) { navTpl.classList.toggle("btn-primary", isTpl); navTpl.classList.toggle("btn-ghost", !isTpl); }
  if (isTpl) loadTemplateLibrary();
}

async function loadTemplateLibrary() {
  const catSel = document.getElementById("tplCategorySel");
  const q = document.getElementById("tplSearchInput")?.value || "";
  const sort_by = document.getElementById("tplSortSel")?.value || "name";
  const offline_only = Boolean(document.getElementById("tplOfflineOnly")?.checked);
  const category = catSel?.value || "All Templates";
  const params = new URLSearchParams({ category, q, sort_by, offline_only: String(offline_only) });
  try {
    const res = await api(`/api/presentations/templates?${params.toString()}`);
    if (catSel && catSel.options.length === 0) {
      catSel.innerHTML = (res.categories || []).map((c) => `<option value="${c}">${c}</option>`).join("");
    }
    const grid = document.getElementById("tplGalleryGrid");
    if (!grid) return;
    if (!res.templates.length) {
      grid.innerHTML = `<p class="muted">No templates matched this filter.</p>`;
      return;
    }
    grid.innerHTML = res.templates.map((t) => `
      <div class="card" style="padding:12px; display:flex; flex-direction:column; gap:8px; border:1px solid ${_selectedTemplateId === t.id ? "var(--accent, #10b981)" : "var(--border)"};">
        <img src="${t.thumbnail_url}" alt="${t.name}" style="width:100%; height:140px; object-fit:cover; border-radius:6px; background:#111;" />
        <div>
          <strong style="font-size:14px;">${t.name}</strong>
          <div class="muted" style="font-size:12px;">${t.category} • ${t.design_style}</div>
          <div class="muted" style="font-size:11px; margin-top:2px;">${t.source} • ${t.layouts_count} layouts • ${t.offline_available ? "Offline Ready" : "Online"}</div>
        </div>
        <button type="button" class="btn-sm btn-primary" onclick="selectPresentationTemplate('${t.id}', '${String(t.name).replace(/'/g, "\\'")}')">Select Template</button>
      </div>
    `).join("");
  } catch (e) {
    console.error("Template library error:", e);
  }
}

function selectPresentationTemplate(id, name) {
  _selectedTemplateId = id;
  const lbl = document.getElementById("selectedTemplateLabel");
  const clr = document.getElementById("clearTemplateBtn");
  if (lbl) lbl.textContent = `Template: ${name}`;
  if (clr) clr.classList.remove("hidden");
  switchPresSubView("create");
}

function clearSelectedTemplate() {
  _selectedTemplateId = null;
  const lbl = document.getElementById("selectedTemplateLabel");
  const clr = document.getElementById("clearTemplateBtn");
  if (lbl) lbl.textContent = "Design: Auto AI Selection";
  if (clr) clr.classList.add("hidden");
}

async function uploadUserTemplate() {
  const input = document.getElementById("tplUploadFile");
  const f = input?.files?.[0];
  if (!f) { alert("Choose a .pptx or .potx file first."); return; }
  const fd = new FormData();
  fd.append("file", f);
  try {
    const res = await api("/api/presentations/templates/upload", { method: "POST", body: fd });
    alert(`Imported template "${res.name}" (${res.layouts_count || 0} layouts).`);
    loadTemplateLibrary();
  } catch (e) {
    alert(`Upload failed: ${e.message}`);
  }
}

async function generateAIPresentation() {
  const promptEl = document.getElementById("presPrompt");
  const prompt = (promptEl ? promptEl.value : "").trim();
  if (!prompt) {
    alert("Please describe the presentation you want to create.");
    return;
  }

  const btn = document.getElementById("presGenerateBtn");
  const progChip = document.getElementById("pptGenProgress");
  const progBox = document.getElementById("presProgressBox");
  const progStep = document.getElementById("presProgressStep");
  const progBar = document.getElementById("presProgressBar");
  const out = document.getElementById("pitchOutput");

  btn.disabled = true;
  out.classList.add("hidden");
  progBox.classList.remove("hidden");
  progChip.textContent = "Generating...";

  let stageIdx = 0;
  progStep.textContent = _PRES_STAGES[0].text;
  progBar.style.width = `${_PRES_STAGES[0].pct}%`;
  const ticker = setInterval(() => {
    if (stageIdx < _PRES_STAGES.length - 1) {
      stageIdx += 1;
      progStep.textContent = _PRES_STAGES[stageIdx].text;
      progBar.style.width = `${_PRES_STAGES[stageIdx].pct}%`;
    }
  }, 4500);

  try {
    const resp = await fetch("/api/presentations/create", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt, render_engine: "powerpoint_mcp", use_vault: true, template_id: _selectedTemplateId }),
    });
    const data = await resp.json();
    clearInterval(ticker);

    if (!resp.ok) {
      progChip.textContent = "PowerPoint Blocked";
      progBox.classList.add("hidden");
      out.classList.remove("hidden");
      const safeSpec = String(data.spec_path || "").replace(/'/g, "\\'");
      out.innerHTML = `
        <h3>Microsoft PowerPoint Save Failed</h3>
        <p class="muted mt-12">${data.detail || "PowerPoint MCP execution failed."}</p>
        ${data.spec_path ? `
          <p class="muted mt-12">Your AI-generated outline, content, and report were preserved at <code>${data.spec_path}</code>.</p>
          <div style="display:flex; gap:10px; flex-wrap:wrap; margin-top:12px;">
            <button class="btn-primary btn-sm" onclick="retrySavedPresentation('${safeSpec}', 'powerpoint_mcp')">Retry in Microsoft PowerPoint</button>
            <button class="btn-ghost btn-sm" onclick="retrySavedPresentation('${safeSpec}', 'python_pptx')">Export via Offline python-pptx Fallback</button>
            ${data.report_download_url ? `<a class="btn-ghost btn-sm" style="text-decoration:none; display:inline-flex; align-items:center;" href="${data.report_download_url}">Download Outline &amp; Report</a>` : ""}
          </div>
        ` : ""}
      `;
      return;
    }

    progBar.style.width = "100%";
    progStep.textContent = "Complete! Presentation saved and verified.";
    progChip.textContent = "Done";
    _renderPresentationSuccess(data);
    loadRecentFiles();
  } catch (e) {
    clearInterval(ticker);
    progChip.textContent = "Error";
    progBox.classList.add("hidden");
    out.classList.remove("hidden");
    out.innerHTML = `<h3>Generation Error</h3><p class="muted mt-12">${e.message}</p>`;
  } finally {
    btn.disabled = false;
  }
}

async function retrySavedPresentation(specPath, renderEngine) {
  const progChip = document.getElementById("pptGenProgress");
  const out = document.getElementById("pitchOutput");
  progChip.textContent = renderEngine === "powerpoint_mcp" ? "Retrying PowerPoint..." : "Exporting Fallback...";
  try {
    const res = await api("/api/presentations/retry", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ spec_path: specPath, render_engine: renderEngine }),
    });
    progChip.textContent = "Done";
    _renderPresentationSuccess(res);
    loadRecentFiles();
  } catch (e) {
    progChip.textContent = "Retry Failed";
    out.innerHTML = `<h3>Retry Failed (${renderEngine})</h3><p class="muted mt-12">${e.message}</p>`;
  }
}

async function openPresentationInPowerPoint(filepath) {
  try {
    await api("/api/presentations/open", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ filepath }),
    });
  } catch (e) {
    alert(`Could not open in PowerPoint: ${e.message}`);
  }
}

async function exportPitchBundle() {
  const out = document.getElementById("pitchOutput"); out.classList.remove("hidden");
  out.innerHTML = "Exporting full bundle (PPTX + PDF + Handout PDF + Previews + DOCX + XLSX)...";
  const res = await api("/api/universe/export-bundle", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(_buildUniversePayload()),
  });
  out.innerHTML = `<h3>Full Presentation Bundle Ready (Quality: ${res.pptx.quality.quality_score}/100)</h3>
    <p class="mt-12">
      <a href="/api/outputs/download?path=${encodeURIComponent(res.pptx.filepath)}">[PPTX]</a> &nbsp;
      <a href="/api/outputs/download?path=${encodeURIComponent(res.pdf.filepath)}">[PDF Slides]</a> &nbsp;
      <a href="/api/outputs/download?path=${encodeURIComponent(res.handout_pdf)}">[PDF Handout + Notes]</a> &nbsp;
      <a href="/api/outputs/download?path=${encodeURIComponent(res.docx.filepath)}">[DOCX Report]</a> &nbsp;
      <a href="/api/outputs/download?path=${encodeURIComponent(res.xlsx)}">[XLSX Financials]</a>
    </p>`;
  loadRecentFiles();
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

// --- NEC Command Center ---
let necCcOverview = null;
let necRotationStep = 0;

function switchNecCcTab(tabName, btn) {
  document.querySelectorAll(".nec-cc-pane").forEach((el) => el.classList.add("hidden"));
  const target = document.getElementById(`necCc-${tabName}`);
  if (target) target.classList.remove("hidden");
  document.querySelectorAll("#necCcSubtabs button").forEach((b) => {
    b.classList.remove("btn-primary");
    b.classList.add("btn-secondary");
  });
  if (btn) {
    btn.classList.remove("btn-secondary");
    btn.classList.add("btn-primary");
  }
}

async function loadNecCommandCenter() {
  try {
    necCcOverview = await api("/api/nec/command-center/overview");
    const arenaSel = document.getElementById("necCcArenaFormat");
    const modesSel = document.getElementById("necCcRestrictionMode");
    const finalsSel = document.getElementById("necFinalsMode");
    const pRoleSel = document.getElementById("necMemberPrimaryRole");
    const bRoleSel = document.getElementById("necMemberBackupRole");
    if (!arenaSel) return;

    const formats = necCcOverview.arena_formats || {};
    arenaSel.innerHTML = Object.entries(formats)
      .map(([k, v]) => `<option value="${k}">${v.name} (${v.recommended_minutes}m)</option>`)
      .join("");
    onNecArenaFormatChange();

    const modes = necCcOverview.restriction_modes || {};
    const modeOpts = Object.entries(modes)
      .map(([k, v]) => `<option value="${k}">${v.label}</option>`)
      .join("");
    modesSel.innerHTML = modeOpts;
    finalsSel.innerHTML = modeOpts;
    onNecRestrictionModeChange("necCcRestrictionMode", "necCcRestrictionBanner");
    onNecRestrictionModeChange("necFinalsMode", "necFinalsRestrictionBanner");

    const roles = necCcOverview.roles_catalog || [];
    const roleOpts = roles.map((r) => `<option value="${r}">${r}</option>`).join("");
    pRoleSel.innerHTML = roleOpts;
    bRoleSel.innerHTML = roleOpts;

    necRotationStep = Number(necCcOverview.rotation_step || 0);
    const roleInfo = necCcOverview.role_assignments || null;
    const teamRows = (roleInfo && roleInfo.assignments && roleInfo.assignments.length)
      ? roleInfo.assignments
      : (necCcOverview.members || []);
    renderNecTeamTable(teamRows, roleInfo);
    renderNecDashboardAndVault(necCcOverview.dashboard || {}, necCcOverview.vault_entries || []);
  } catch (e) {
    console.warn("NEC Command Center load failed:", e);
  }
}

function onNecRestrictionModeChange(selectId, bannerId) {
  if (!necCcOverview) return;
  const sel = document.getElementById(selectId);
  const banner = document.getElementById(bannerId);
  if (!sel || !banner) return;
  const mode = (necCcOverview.restriction_modes || {})[sel.value];
  if (!mode) { banner.textContent = ""; return; }
  const enforced = (mode.enforced_controls || []).join(" ");
  const procedural = (mode.procedural_controls || []).join(" ");
  const tools = (mode.permitted_tools || []).join(", ");
  banner.innerHTML = `<strong>Enforcement (${mode.enforcement_type || "standard"}):</strong> ${enforced} ${procedural ? `<em>Procedural note:</em> ${procedural}` : ""} <strong>Permitted tools:</strong> ${tools}`;
}

function onNecArenaFormatChange() {
  if (!necCcOverview) return;
  const key = document.getElementById("necCcArenaFormat").value;
  const fmt = (necCcOverview.arena_formats || {})[key];
  if (!fmt) return;
  document.getElementById("necCcArenaDisclaimer").textContent = fmt.disclaimer || "";
  document.getElementById("necCcScenarioPrompt").value = fmt.prompt || "";
}

async function injectNecSurpriseTwist() {
  const promptEl = document.getElementById("necCcScenarioPrompt");
  const res = await api("/api/nec/command-center/twist", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ case_prompt: promptEl.value, use_llm: false }),
  });
  promptEl.value = res.updated_prompt || promptEl.value;
}

async function runNecJudgeEvaluation() {
  const out = document.getElementById("necCcJudgeOut");
  const sub = document.getElementById("necCcSubmission").value.trim();
  if (!sub) { out.innerHTML = `<p class="muted">Enter your submission first.</p>`; return; }
  out.innerHTML = `<p class="muted">Evaluating submission with Judge Simulator...</p>`;
  const fmtKey = document.getElementById("necCcArenaFormat").value;
  const fmt = (necCcOverview?.arena_formats || {})[fmtKey] || { name: "NEC Challenge" };
  const memberIdsRaw = document.getElementById("necCcMemberIds").value.trim();
  const memberIds = memberIdsRaw ? memberIdsRaw.split(",").map((s) => s.trim()).filter(Boolean) : [];
  try {
    const res = await api("/api/nec/command-center/judge-evaluate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        module: fmtKey,
        scenario_title: fmt.name || fmtKey,
        scenario_prompt: document.getElementById("necCcScenarioPrompt").value,
        submission_text: sub,
        member_ids: memberIds,
        restriction_mode: document.getElementById("necCcRestrictionMode").value,
        use_llm: document.getElementById("necCcUseLlm").checked,
      }),
    });
    const scores = res.scores || {};
    const scoreBadges = Object.entries(scores)
      .map(([k, v]) => `<span class="badge">${k}: ${v}/10</span>`)
      .join(" ");
    const qs = (res.follow_up_questions || []).map((q) => `<li>${q}</li>`).join("");
    const unsup = (res.unsupported_assumptions || []).map((u) => `<li>${u}</li>`).join("");
    const deltaText = res.improvement_delta == null ? "First attempt" : `${res.improvement_delta >= 0 ? "+" : ""}${res.improvement_delta}`;
    out.innerHTML = `
      <div class="card">
        <div class="card-header">
          <h4>Judge Score: ${res.overall_score}/100 (Delta: ${deltaText})</h4>
          <span class="badge">${document.getElementById("necCcRestrictionMode").value}</span>
        </div>
        <div class="button-row mb-8">${scoreBadges}</div>
        <p><strong>Verdict:</strong> ${res.verdict || ""}</p>
        <h5>Judge Follow-Up Questions</h5><ul>${qs}</ul>
        ${unsup ? `<h5>Unsupported Assumptions Flagged</h5><ul>${unsup}</ul>` : ""}
      </div>`;
    loadNecCommandCenter();
  } catch (e) {
    out.innerHTML = `<p class="muted">Error: ${e.message}</p>`;
  }
}

async function runEcellOpsPlan() {
  const out = document.getElementById("necCcEcellOut");
  out.innerHTML = `<p class="muted">Generating E-Cell Operations &amp; Crisis Plan...</p>`;
  try {
    const res = await api("/api/nec/command-center/ecell-ops", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        event_name: document.getElementById("ecellEventName").value,
        expected_footfall: Number(document.getElementById("ecellFootfall").value || 2500),
        ticket_price_inr: Number(document.getElementById("ecellTicketPrice").value || 299),
        sponsorship_target_inr: Number(document.getElementById("ecellSponsorTarget").value || 350000),
        fixed_ops_cost_inr: Number(document.getElementById("ecellFixedCost").value || 220000),
        team_size: Number(document.getElementById("ecellTeamSize").value || 18),
        crisis_scenario: document.getElementById("ecellCrisis").value.trim() || null,
      }),
    });
    const b = res.budget_summary || {};
    out.innerHTML = `
      <div class="card">
        <h4>${res.event_name} — Financial &amp; Ops Summary</h4>
        <p>Total Revenue: INR ${b.total_revenue_inr} | Total Cost: INR ${b.total_cost_inr} | <strong>Net Surplus: INR ${b.net_surplus_inr}</strong> | Break-even Tickets: ${b.break_even_tickets}</p>
        <pre class="md-out">${JSON.stringify({ sponsorship_tiers: res.sponsorship_tiers, departments: res.departments, crisis_contingency: res.crisis_contingency, semester_ecosystem_plan: res.semester_ecosystem_plan }, null, 2)}</pre>
      </div>`;
  } catch (e) {
    out.innerHTML = `<p class="muted">Error: ${e.message}</p>`;
  }
}

function renderNecTeamTable(members, rotationInfo) {
  const countEl = document.getElementById("necCcTeamCount");
  if (countEl) countEl.textContent = `${members.length} members`;
  const out = document.getElementById("necCcTeamOut");
  if (!out) return;
  if (!members.length) {
    out.innerHTML = `<p class="muted">No team members yet. Click "Seed 18-Member Roster" to create a full 18-member NEC squad with primary/backup roles.</p>`;
    return;
  }
  const rows = members.map((m) => `
    <tr>
      <td>${m.name}</td>
      <td>${m.assigned_role || m.primary_role}</td>
      <td>${m.backup_cover || m.backup_role}</td>
      <td>${(m.is_backup || m.is_backup_member) ? "Backup" : "Active"}</td>
    </tr>`).join("");
  const rotBanner = rotationInfo
    ? `<p class="subtitle">Rotation Step ${rotationInfo.rotation_step}: ${rotationInfo.team_size} members assigned with primary + backup cover.</p>`
    : "";
  out.innerHTML = `
    ${rotBanner}
    <div style="max-height:300px;overflow:auto;">
      <table style="width:100%;border-collapse:collapse;font-size:13px;">
        <thead><tr><th align="left">Name</th><th align="left">Primary Role</th><th align="left">Backup Role</th><th align="left">Status</th></tr></thead>
        <tbody>${rows}</tbody>
      </table>
    </div>`;
}

async function seedNecTeam(count) {
  const res = await api("/api/nec/command-center/team/seed", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ count }),
  });
  renderNecTeamTable(res.members || [], null);
}

let necRotateInFlight = false;
async function rotateNecTeam() {
  if (necRotateInFlight) return;
  necRotateInFlight = true;
  const btn = document.getElementById("necRotateRolesBtn");
  if (btn) btn.disabled = true;
  try {
    const res = await api("/api/nec/command-center/team/rotate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ increment: true }),
    });
    necRotationStep = Number(res.rotation_step || 0);
    renderNecTeamTable(res.assignments || [], res);
  } finally {
    necRotateInFlight = false;
    if (btn) btn.disabled = false;
  }
}

async function addNecTeamMember() {
  const name = document.getElementById("necMemberName").value.trim();
  if (!name) return;
  await api("/api/nec/command-center/team/member", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      name,
      primary_role: document.getElementById("necMemberPrimaryRole").value,
      backup_role: document.getElementById("necMemberBackupRole").value,
      is_backup: document.getElementById("necMemberIsBackup").checked,
      skills: { structuring: 7, finance: 7, pitching: 7, operations: 7 },
    }),
  });
  document.getElementById("necMemberName").value = "";
  loadNecCommandCenter();
}

async function runNecFinalsSim() {
  const out = document.getElementById("necCcFinalsOut");
  out.innerHTML = `<p class="muted">Running Multi-Round Finals Simulation...</p>`;
  const rounds = [
    { round_title: "Round 1: Case Battle", prompt: "20-minute timed case battle", submission_text: document.getElementById("necFinalsR1").value || "TAM/SAM/SOM sizing, 35% gross margin, 90-day pilot rollout." },
    { round_title: "Round 2: Corporate Duel", prompt: "Corporate duel & margin defense", submission_text: document.getElementById("necFinalsR2").value || "BATNA floor at INR 2.5L, tiered exclusivity, risk-mitigated SLA." },
    { round_title: "Round 3: Crisis Challenge", prompt: "Mid-event crisis response", submission_text: document.getElementById("necFinalsR3").value || "Reallocate 3 backup leads, shift to backup generator, notify attendees." },
  ];
  const memberIds = (necCcOverview?.members || []).slice(0, 6).map((m) => m.id);
  try {
    const res = await api("/api/nec/command-center/finals", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title: document.getElementById("necFinalsTitle").value,
        restriction_mode: document.getElementById("necFinalsMode").value,
        member_ids: memberIds,
        round_submissions: rounds,
        use_llm: document.getElementById("necCcUseLlm")?.checked ?? true,
      }),
    });
    const rep = res.final_report || {};
    out.innerHTML = `
      <div class="card">
        <h4>${res.title} — Overall Finals Score: ${rep.overall_team_score || 0}/100 (${res.restriction_mode})</h4>
        <p><strong>Recommendation:</strong> ${rep.recommendation || ""}</p>
        <pre class="md-out">${JSON.stringify({ final_report: rep, rounds: res.rounds }, null, 2)}</pre>
      </div>`;
    loadNecCommandCenter();
  } catch (e) {
    out.innerHTML = `<p class="muted">Error: ${e.message}</p>`;
  }
}

function renderNecDashboardAndVault(dash, vaultEntries) {
  const out = document.getElementById("necCcDashboardOut");
  if (!out) return;
  const entriesHtml = (vaultEntries || [])
    .slice(0, 8)
    .map((v) => `<li><strong>[${v.provenance}]</strong> ${v.title} <em>(${v.source_label})</em></li>`)
    .join("");
  out.innerHTML = `
    <div class="card">
      <h4>Performance Dashboard</h4>
      <p>Total Attempts: <strong>${dash.attempts_count || 0}</strong> | Team Avg: <strong>${dash.team_avg_score || 0}/100</strong> | Weakest: <strong>${dash.weakest_dimension || "-"}</strong></p>
      <p><strong>Recommended Next Task:</strong> ${dash.next_recommended_task || "-"}</p>
      <h5>NEC Knowledge Vault (${(vaultEntries || []).length} entries)</h5>
      <ul>${entriesHtml || "<li class='muted'>No provenance-tagged NEC entries yet.</li>"}</ul>
    </div>`;
}

async function ingestNecVaultEntry() {
  const title = document.getElementById("necVaultTitle").value.trim();
  const content = document.getElementById("necVaultContent").value.trim();
  if (!title || !content) return;
  await api("/api/nec/command-center/vault", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      title,
      content,
      provenance: document.getElementById("necVaultProvenance").value,
      source_label: document.getElementById("necVaultSource").value.trim() || "Manual Entry",
    }),
  });
  document.getElementById("necVaultTitle").value = "";
  document.getElementById("necVaultContent").value = "";
  loadNecCommandCenter();
}

// Boot
refreshStatus();
loadStartupModules();
refreshPptMcpStatus();
loadNecCases();
loadNecWorkflows();
loadNecCommandCenter();
loadVaultDocs();
loadAdapters();
