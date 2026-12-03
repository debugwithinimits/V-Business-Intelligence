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

// --- Pitch Studio (Presentation Universe Editor) ---
let pitchDeckId = "deck_" + Math.random().toString(36).slice(2, 8);
let pitchLogoPath = null;
let pitchSlides = [
  { title: "The Problem", layout_id: "problem_statement__split_left", bullets: ["Smallholder farmers lose 28% of produce post-harvest (Working Assumption)", "Lack of affordable micro-cold storage in Tier-2 mandis"], notes: "Open with the post-harvest spoilage pain point." },
  { title: "Market Opportunity", layout_id: "market_sizing__classic", bullets: ["TAM: Tier-2/3 horticulture cold-chain demand", "SOM: 150 mandis reachable in Years 1-2 (Working Assumption)"], notes: "Explain bottom-up mandi math." },
  { title: "Traction & Financials", layout_id: "financial_dashboard__chart_right", bullets: ["3 pilot mandis onboarded", "Gross Margin: 62% | LTV:CAC = 4.2x (Verified Engine)"], chart: { title: "Projected Revenue (INR Lakhs)", unit: "INR Lakhs", labels: ["Q1", "Q2", "Q3", "Q4"], values: [4, 11, 22, 38] }, notes: "Highlight unit economics and payback." },
];
let selectedSlideIdx = 0;

async function initPresentationUniverse() {
  try {
    const info = await api("/api/universe/stats");
    const st = info.stats;
    document.getElementById("universeCounts").textContent =
      `${st.themes} Themes • ${st.layouts} Layouts • ${st.infographics} Infographics • ${st.chart_styles} Charts • ${st.frameworks} Frameworks`;
    document.getElementById("universeCategory").innerHTML =
      `<option value="">All ${st.categories} Categories</option>` + info.categories.map((c) => `<option value="${c}">${c}</option>`).join("");
    const layouts = await api("/api/universe/catalog?kind=layouts&limit=100");
    document.getElementById("slideEditLayout").innerHTML =
      `<option value="">Auto-Match Layout</option>` + layouts.map((l) => `<option value="${l.id}">${l.name}</option>`).join("");
    await loadUniverseThemes();
    renderSlideList();
    refreshPptMcpStatus();
  } catch (e) {}
}

async function refreshPptMcpStatus() {
  try {
    const s = await api("/api/pitch/ppt-mcp/status");
    document.getElementById("pptAppStatus").textContent = s.powerpoint_installed ? "PowerPoint: Installed" : "PowerPoint: Not Installed";
    document.getElementById("pptMcpStatus").textContent = s.mcp_connected ? `MCP: Connected (${s.mcp_tools_count} tools)` : "MCP: Disconnected";
  } catch (e) {}
}

async function generatePitchWithMode() {
  const mode = document.getElementById("pitchGenMode").value;
  const prog = document.getElementById("pptGenProgress");
  const out = document.getElementById("pitchOutput");
  out.classList.remove("hidden");
  prog.textContent = mode === "powerpoint_mcp" ? "Sending to PowerPoint MCP..." : "Rendering via python-pptx...";
  out.innerHTML = prog.textContent;
  try {
    const res = await api("/api/pitch/generate-with-mode", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ deck_spec: _buildUniversePayload(), mode }),
    });
    prog.textContent = `Done (${res.engine})`;
    const pptxUrl = res.download_url || `/api/outputs/download?path=${encodeURIComponent(res.filepath)}`;
    let links = `<a href="${pptxUrl}">Download PPTX</a>`;
    if (res.pdf_download_url || res.pdf_filepath) {
      const pdfUrl = res.pdf_download_url || `/api/outputs/download?path=${encodeURIComponent(res.pdf_filepath)}`;
      links += ` | <a href="${pdfUrl}">Download PDF</a>`;
    }
    out.innerHTML = `<h3>Generated via ${res.engine} (${res.slide_count} slides)</h3><p class="muted mt-12">Location: <code>${res.filepath}</code></p><p class="mt-12">${links}</p>`;
    loadRecentFiles();
  } catch (e) {
    prog.textContent = "Blocked / Error";
    out.innerHTML = `<h3>PowerPoint MCP Unavailable</h3><p class="muted mt-12">${e.message}</p><p class="muted mt-12">Switch Generation Mode to <strong>Offline Fallback (python-pptx Engine)</strong> to generate offline without Microsoft PowerPoint.</p>`;
  }
}

async function loadUniverseThemes() {
  const cat = document.getElementById("universeCategory").value;
  const q = document.getElementById("universeSearch").value;
  const params = new URLSearchParams({ kind: "themes", limit: "60" });
  if (cat) params.set("category", cat);
  if (q) params.set("q", q);
  const themes = await api(`/api/universe/catalog?${params.toString()}`);
  const sel = document.getElementById("universeThemeSelect");
  sel.innerHTML = themes.map((t) => `<option value="${t.id}">[${t.category.split(" ")[0]}] ${t.name} (${t.visual_system})</option>`).join("");
}

function renderSlideList() {
  const el = document.getElementById("pitchSlideList");
  el.innerHTML = pitchSlides.map((s, i) => `
    <div class="file-item" style="cursor:pointer; padding:8px; border-radius:6px; background:${i === selectedSlideIdx ? "var(--surface-2)" : "transparent"};" onclick="selectPitchSlide(${i})">
      <span><strong>${i + 1}.</strong> ${s.title} <small class="muted">(${s.layout_id || "auto"})</small></span>
    </div>`).join("");
  if (pitchSlides[selectedSlideIdx]) {
    const cur = pitchSlides[selectedSlideIdx];
    document.getElementById("slideEditTitle").value = cur.title || "";
    document.getElementById("slideEditLayout").value = cur.layout_id || "";
    document.getElementById("slideEditBullets").value = (cur.bullets || []).join("\n");
    document.getElementById("slideEditNotes").value = cur.notes || "";
  }
}

function selectPitchSlide(i) { selectedSlideIdx = i; renderSlideList(); }
function syncSelectedSlide() {
  const cur = pitchSlides[selectedSlideIdx];
  if (!cur) return;
  cur.title = document.getElementById("slideEditTitle").value;
  cur.layout_id = document.getElementById("slideEditLayout").value || undefined;
  cur.bullets = document.getElementById("slideEditBullets").value.split("\n").filter((x) => x.trim());
  cur.notes = document.getElementById("slideEditNotes").value;
}
function addPitchSlide() { pitchSlides.push({ title: "New Slide", bullets: ["Key point 1", "Key point 2"], notes: "" }); selectedSlideIdx = pitchSlides.length - 1; renderSlideList(); }
function movePitchSlide(dir) {
  const ni = selectedSlideIdx + dir;
  if (ni < 0 || ni >= pitchSlides.length) return;
  [pitchSlides[selectedSlideIdx], pitchSlides[ni]] = [pitchSlides[ni], pitchSlides[selectedSlideIdx]];
  selectedSlideIdx = ni; renderSlideList();
}
function duplicatePitchSlide() {
  const copy = JSON.parse(JSON.stringify(pitchSlides[selectedSlideIdx]));
  copy.title += " (Copy)";
  pitchSlides.splice(selectedSlideIdx + 1, 0, copy);
  selectedSlideIdx++; renderSlideList();
}
function deletePitchSlide() {
  if (pitchSlides.length <= 1) return;
  pitchSlides.splice(selectedSlideIdx, 1);
  selectedSlideIdx = Math.max(0, selectedSlideIdx - 1); renderSlideList();
}
function onThemeChanged() { /* Theme can be swapped without losing slide content */ }

function _buildUniversePayload() {
  const font = document.getElementById("pitchFontOverride").value;
  const overrides = font ? { title_font: font, body_font: font } : undefined;
  return {
    deck_id: pitchDeckId,
    title: document.getElementById("pitchTitle").value,
    subtitle: document.getElementById("pitchSubtitle").value,
    theme_id: document.getElementById("universeThemeSelect").value || "obsidian_emerald",
    theme_overrides: overrides,
    logo_path: pitchLogoPath,
    slides: pitchSlides,
  };
}

async function generateStoryDeck() {
  const out = document.getElementById("pitchOutput"); out.classList.remove("hidden");
  out.innerHTML = "Building 10-beat AI Storyline grounded in Knowledge Vault & Financial Studio...";
  const res = await api("/api/universe/story", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title: document.getElementById("pitchTitle").value, concept: document.getElementById("pitchSubtitle").value, use_llm: true }),
  });
  pitchSlides = res.slides;
  document.getElementById("universeThemeSelect").value = res.theme_id;
  selectedSlideIdx = 0; renderSlideList();
  out.innerHTML = `<h3>10-Beat Storyline Loaded (${res.slides.length} slides)</h3><p class="muted">Citations: ${(res.citations || []).join(", ") || "Working assumptions"}</p>`;
}

async function runPitchCoach() {
  const out = document.getElementById("pitchOutput"); out.classList.remove("hidden");
  out.innerHTML = "Generating Presentation Coach (script, timings, judge Q&A, weaknesses)...";
  const res = await api("/api/universe/coach", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ deck_spec: _buildUniversePayload(), duration_minutes: 10, use_llm: true }),
  });
  const qaHtml = res.judge_qa.map((q) => `<div class="file-item"><div><strong>Q: ${q.question}</strong><br><span class="muted">A: ${q.strong_answer}</span></div></div>`).join("");
  out.innerHTML = `<h3>Presentation Coach (${res.total_slides} slides • ${res.target_duration_minutes} min)</h3>
    <h4 class="mt-12">Likely Judge Questions & Answers</h4>${qaHtml}
    <h4 class="mt-12">Weaknesses Judges May Probe</h4><p class="muted">${res.potential_weaknesses.join(" | ")}</p>
    <h4 class="mt-12">Full Script</h4><pre class="md-out mt-12">${res.full_script}</pre>`;
}

async function recommendPitchTheme() {
  const res = await api("/api/universe/match", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ purpose: document.getElementById("pitchTitle").value, context: document.getElementById("pitchSubtitle").value }),
  });
  document.getElementById("universeThemeSelect").value = res.recommended_theme.id;
  const out = document.getElementById("pitchOutput");
  out.classList.remove("hidden");
  out.innerHTML = `<h3>Recommended Theme: ${res.recommended_theme.name}</h3><p class="muted">${res.recommended_theme.visual_system} (${res.recommended_theme.category})</p>`;
}

async function uploadPitchLogo() {
  const f = document.getElementById("pitchLogoFile").files[0];
  if (!f) return;
  const fd = new FormData(); fd.append("file", f);
  const res = await api("/api/universe/logo", { method: "POST", body: fd });
  pitchLogoPath = res.logo_path;
  document.getElementById("pitchLogoStatus").textContent = "Logo attached!";
}

async function regenerateSelectedSlide() {
  const cur = pitchSlides[selectedSlideIdx];
  const res = await api("/api/universe/regenerate-slide", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ deck_title: document.getElementById("pitchTitle").value, slide_title: cur.title, current_bullets: cur.bullets }),
  });
  cur.title = res.title || cur.title; cur.bullets = res.bullets || cur.bullets; cur.notes = res.notes || cur.notes;
  renderSlideList();
}

async function savePitchVersion() {
  const res = await api(`/api/universe/versions/${pitchDeckId}`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ deck_spec: _buildUniversePayload(), note: "Editor snapshot" }),
  });
  const out = document.getElementById("pitchOutput"); out.classList.remove("hidden");
  out.innerHTML = `Saved Version #${res.version} for deck <code>${res.deck_id}</code>.`;
}

async function auditPitchDeck() {
  const q = await api("/api/universe/audit", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(_buildUniversePayload()),
  });
  const out = document.getElementById("pitchOutput"); out.classList.remove("hidden");
  out.innerHTML = `<h3>Quality Score: ${q.quality_score}/100 (Passed: ${q.passed})</h3>` +
    (q.issues.length ? q.issues.map((i) => `<div class="file-item"><span>[Slide ${i.slide} • ${i.severity}] ${i.message}</span><small class="muted">${i.actionable_fix}</small></div>`).join("") : '<p class="muted mt-12">Zero quality issues detected.</p>');
}

async function renderThemedPptx() {
  const out = document.getElementById("pitchOutput"); out.classList.remove("hidden");
  out.innerHTML = "Rendering native editable PPTX & running quality audit...";
  const res = await api("/api/universe/render", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(_buildUniversePayload()),
  });
  out.innerHTML = `<h3>PPTX Ready (${res.theme_name} • ${res.slide_count} slides • Quality: ${res.quality.quality_score}/100)</h3>
    <p class="mt-12"><a href="/api/outputs/download?path=${encodeURIComponent(res.filepath)}">Download Editable PPTX</a></p>`;
  loadRecentFiles();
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

// Boot
refreshStatus();
loadStartupModules();
initPresentationUniverse();
loadNecCases();
loadNecWorkflows();
loadVaultDocs();
loadAdapters();
