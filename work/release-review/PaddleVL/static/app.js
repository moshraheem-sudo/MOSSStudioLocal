"use strict";

const $ = id => document.getElementById(id);

const I18N = {
  zh: {
    htmlLang: "zh-CN",
    pageTitle: "PaddleOCR-VL-1.8 · 文档解析工作台",
    tasks: {
      parse: "文档解析",
      ocr: "纯 OCR",
      spotting: "行定位",
      formula: "公式",
      table: "表格",
      chart: "图表",
    },
    taskTitles: {
      parse: "PP-DocLayoutV4 版面分析 + 自动切图 + PaddleOCR-VL-1.8",
      ocr: "整图直接文本/公式识别",
      spotting: "文本行坐标定位与识别",
      formula: "公式识别",
      table: "表格识别",
      chart: "图表识别",
    },
    labels: {
      text: "正文",
      paragraph_title: "标题",
      doc_title: "文档标题",
      title: "标题",
      image: "插图",
      figure: "插图",
      display_formula: "公式",
      formula: "公式",
      inline_formula: "行内公式",
      table: "表格",
      chart: "图表",
      seal: "印章",
      header: "页眉",
      footer: "页脚",
      number: "页码",
      footnote: "脚注",
      figure_title: "图题",
      table_title: "表题",
    },
    sampleImg: "示例: SAT 图",
    samplePdf: "示例: SAT PDF",
    upload: "上传文件",
    rerun: "重新解析",
    noFile: "未选择文件",
    fit: "适宽",
    layoutBoxes: "版面框",
    dropTitle: "拖入试卷图片或 PDF，或直接粘贴截图",
    dropDesc: '支持 PNG / JPG / WebP / PDF，自动版面分析与插图裁剪，支持 <kbd>⌘V</kbd> / <kbd>Ctrl+V</kbd>',
    dropChoose: "选择本地文件",
    dropSample: "试用 SAT 试卷图",
    tabRendered: "渲染预览",
    tabRaw: "Markdown 源码",
    tabRegions: "版面区块",
    runAll: "解析全部页",
    copy: "复制",
    downloadMd: "下载 .md",
    downloadZip: "打包 .zip",
    emptyResult: '上传图片或点击上方 <strong>示例: SAT 图</strong>，右侧将展示含切图与公式渲染的完整解析结果。',
    emptyOutput: "（识别结果为空）",
    badgeReady: (m, b) => `PP-DocLayoutV4 + ${m}${b ? ` (${b})` : ""}`,
    badgeLoading: (m, b) => `${m}${b ? ` (${b})` : ""} · 初始化中…`,
    badgeVlmWait: (b) => `${b || "VLM"} 服务未就绪`,
    badgeOnDemand: (m, b) => `${m}${b ? ` (${b})` : ""} · 按需加载`,
    badgeDisconnected: "服务未连接",
    busyPage: (p, t) => `正在解析第 ${p} 页（${t}）…`,
    busyAll: (p, total, t) => `批量解析中：第 ${p} / ${total} 页（${t}）…`,
    busyUpload: (name) => `正在上传并准备 ${name}…`,
    busySample: "正在加载示例文件…",
    errPage: (p, msg) => `第 ${p} 页解析失败：${msg}`,
    errHttp: (code) => `请求失败 (HTTP ${code})`,
    statBlocks: (n) => `${n} 区块`,
    statCrops: (n) => `${n} 张切图`,
    toastAllDone: (n) => `已完成全部 ${n} 页解析`,
    toastCopied: "已复制到剪贴板",
    toastCopyFail: "复制失败，请手动选中复制",
    cropAlt: (n) => `裁切插图 #${n}`,
  },
  en: {
    htmlLang: "en",
    pageTitle: "PaddleOCR-VL-1.8 · Web Workbench",
    tasks: {
      parse: "Doc Parse",
      ocr: "Plain OCR",
      spotting: "Spotting",
      formula: "Formula",
      table: "Table",
      chart: "Chart",
    },
    taskTitles: {
      parse: "PP-DocLayoutV4 layout analysis + figure cropping + PaddleOCR-VL-1.8",
      ocr: "Direct full-page text & formula OCR",
      spotting: "Text-line localization & recognition",
      formula: "Formula recognition",
      table: "Table recognition",
      chart: "Chart recognition",
    },
    labels: {
      text: "Text",
      paragraph_title: "Heading",
      doc_title: "Doc Title",
      title: "Title",
      image: "Figure",
      figure: "Figure",
      display_formula: "Formula",
      formula: "Formula",
      inline_formula: "Inline Math",
      table: "Table",
      chart: "Chart",
      seal: "Seal",
      header: "Header",
      footer: "Footer",
      number: "Page No.",
      footnote: "Footnote",
      figure_title: "Caption",
      table_title: "Table Title",
    },
    sampleImg: "Sample: SAT Image",
    samplePdf: "Sample: SAT PDF",
    upload: "Upload",
    rerun: "Re-parse",
    noFile: "No file selected",
    fit: "Fit",
    layoutBoxes: "Layout boxes",
    dropTitle: "Drop an exam image or PDF, or paste a screenshot",
    dropDesc: 'Supports PNG / JPG / WebP / PDF with layout analysis & figure cropping · Paste with <kbd>⌘V</kbd> / <kbd>Ctrl+V</kbd>',
    dropChoose: "Choose file",
    dropSample: "Try SAT Image",
    tabRendered: "Preview",
    tabRaw: "Markdown",
    tabRegions: "Blocks",
    runAll: "Parse all pages",
    copy: "Copy",
    downloadMd: "Download .md",
    downloadZip: "Export .zip",
    emptyResult: 'Upload a file or click <strong>Sample: SAT Image</strong> above to view cropped figures, LaTeX formulas, and Markdown output.',
    emptyOutput: "(Empty result)",
    badgeReady: (m, b) => `PP-DocLayoutV4 + ${m}${b ? ` (${b})` : ""}`,
    badgeLoading: (m, b) => `${m}${b ? ` (${b})` : ""} · Loading…`,
    badgeVlmWait: (b) => `${b || "VLM"} server starting…`,
    badgeOnDemand: (m, b) => `${m}${b ? ` (${b})` : ""} · On-demand`,
    badgeDisconnected: "Disconnected",
    busyPage: (p, t) => `Parsing page ${p} (${t})…`,
    busyAll: (p, total, t) => `Parsing page ${p} of ${total} (${t})…`,
    busyUpload: (name) => `Uploading ${name}…`,
    busySample: "Loading sample…",
    errPage: (p, msg) => `Page ${p} failed: ${msg}`,
    errHttp: (code) => `Request failed (HTTP ${code})`,
    statBlocks: (n) => `${n} blocks`,
    statCrops: (n) => `${n} ${n === 1 ? "figure" : "figures"}`,
    toastAllDone: (n) => `Finished parsing all ${n} pages`,
    toastCopied: "Copied to clipboard",
    toastCopyFail: "Copy failed — please copy manually",
    cropAlt: (n) => `Cropped figure #${n}`,
  },
};

const state = {
  lang: localStorage.getItem("paddleocr_lang") === "zh" ? "zh" : "en",
  healthInfo: null,
  sessionId: null,
  filename: "",
  pageCount: 0,
  page: 1,
  task: "parse",
  view: "rendered",
  scale: 1,
  fitWidth: true,
  showOverlay: true,
  selectedRegion: -1,
  busy: false,
  results: new Map(),
};

const t = () => I18N[state.lang] || I18N.en;
let toastTimer = null;

function applyLanguage(lang) {
  state.lang = lang === "zh" ? "zh" : "en";
  localStorage.setItem("paddleocr_lang", state.lang);
  const dict = t();

  document.documentElement.lang = dict.htmlLang;
  document.title = dict.pageTitle;
  $("lang-select").value = state.lang;

  for (const btn of document.querySelectorAll(".task-group .seg")) {
    const task = btn.dataset.task;
    if (dict.tasks[task]) btn.textContent = dict.tasks[task];
    if (dict.taskTitles[task]) btn.title = dict.taskTitles[task];
  }

  $("btn-sample-img").textContent = dict.sampleImg;
  $("btn-sample-pdf").textContent = dict.samplePdf;
  $("btn-upload").textContent = dict.upload;
  $("btn-run").textContent = dict.rerun;
  if (!state.sessionId) $("file-title").textContent = dict.noFile;
  $("btn-fit").textContent = dict.fit;
  $("overlay-toggle-label").textContent = dict.layoutBoxes;
  $("drop-title").textContent = dict.dropTitle;
  $("drop-desc").innerHTML = dict.dropDesc;
  $("btn-drop-choose").textContent = dict.dropChoose;
  $("btn-drop-sample").textContent = dict.dropSample;

  for (const tab of document.querySelectorAll(".view-tabs .tab")) {
    const v = tab.dataset.view;
    if (v === "rendered") tab.textContent = dict.tabRendered;
    else if (v === "raw") tab.textContent = dict.tabRaw;
    else if (v === "regions") tab.textContent = dict.tabRegions;
  }

  $("btn-run-all").textContent = dict.runAll;
  $("btn-copy").textContent = dict.copy;
  $("btn-download").textContent = dict.downloadMd;
  $("btn-download-zip").textContent = dict.downloadZip;
  $("empty-result-text").innerHTML = dict.emptyResult;

  renderHealthBadge();
  renderResult();
}

function showToast(message) {
  const el = $("toast");
  el.textContent = message;
  el.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), 2200);
}

function setError(message = "") {
  const el = $("error-banner");
  el.textContent = message;
  el.hidden = !message;
}

function setBusy(busy, message = "") {
  state.busy = busy;
  $("status-banner").hidden = !busy;
  if (busy && message) $("status-text").textContent = message;
  $("btn-run").disabled = busy || !state.sessionId;
  $("btn-run-all").disabled = busy || !state.sessionId;
  $("btn-upload").disabled = busy;
  $("btn-sample-img").disabled = busy;
  $("btn-sample-pdf").disabled = busy;
}

async function fetchJson(url, options) {
  const res = await fetch(url, options);
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    throw new Error(data?.detail || t().errHttp(res.status));
  }
  return data;
}

function renderHealthBadge() {
  const badge = $("model-badge");
  const info = state.healthInfo;
  const dict = t();
  if (!info) {
    badge.textContent = dict.badgeDisconnected;
    badge.classList.remove("ready");
    return;
  }
  const backendLabel = info.backend_label || info.backend || "VLM";
  const vlmReady = info.vlm_ready ?? info.mlx_ready;
  badge.title = `PP-DocLayoutV4 + ${info.model_label} (${backendLabel})`;
  if (info.model_loaded) {
    badge.textContent = dict.badgeReady(info.model_label, backendLabel);
    badge.classList.add("ready");
  } else if (info.loading) {
    badge.textContent = dict.badgeLoading(info.model_label, backendLabel);
    badge.classList.remove("ready");
  } else if (!vlmReady) {
    badge.textContent = dict.badgeVlmWait(backendLabel);
    badge.classList.remove("ready");
  } else {
    badge.textContent = dict.badgeOnDemand(info.model_label, backendLabel);
    badge.classList.remove("ready");
  }
}

async function checkHealth() {
  try {
    const info = await fetchJson("/api/health");
    state.healthInfo = info;
    renderHealthBadge();
    if (info.samples) {
      $("btn-sample-img").hidden = !info.samples.sat_image;
      $("btn-drop-sample").hidden = !info.samples.sat_image;
      $("btn-sample-pdf").hidden = !info.samples.sat_pdf;
    }
    const vlmReady = info.vlm_ready ?? info.mlx_ready;
    if (!info.model_loaded && (info.loading || !vlmReady)) {
      setTimeout(checkHealth, 1500);
    }
  } catch {
    state.healthInfo = null;
    renderHealthBadge();
  }
}

/* ---------- Zoom & Left Image Viewer ---------- */

function resizeSheet() {
  const img = $("source-image");
  const viewport = $("source-viewport");
  const sheet = $("source-sheet");
  if (!img.naturalWidth || $("sheet-wrap").hidden) return;
  if (state.fitWidth && viewport.clientWidth > 40) {
    state.scale = Math.max(0.1, (viewport.clientWidth - 36) / img.naturalWidth);
  }
  sheet.style.width = `${Math.max(1, Math.round(img.naturalWidth * state.scale))}px`;
  $("zoom-value").textContent = `${Math.round(state.scale * 100)}%`;
  $("btn-zoom-out").disabled = state.scale <= 0.15;
  $("btn-zoom-in").disabled = state.scale >= 3.5;
  $("btn-fit").classList.toggle("active", state.fitWidth);
  $("btn-fit").setAttribute("aria-pressed", String(state.fitWidth));
}

function zoomBy(factor) {
  state.fitWidth = false;
  state.scale = Math.min(3.5, Math.max(0.15, state.scale * factor));
  resizeSheet();
}

function renderOverlay() {
  const svg = $("source-overlay");
  const toggleWrap = $("overlay-toggle-wrap");
  const current = state.results.get(`${state.page}:${state.task}`);
  const regions = current?.regions || [];
  const img = $("source-image");
  const dict = t();

  svg.replaceChildren();
  toggleWrap.hidden = regions.length === 0;
  svg.hidden = !state.showOverlay || regions.length === 0 || !img.naturalWidth;
  if (svg.hidden) return;

  const w = current.image_width || img.naturalWidth;
  const h = current.image_height || img.naturalHeight;
  svg.setAttribute("viewBox", `0 0 ${w} ${h}`);

  const tagSize = Math.max(18, Math.round(Math.min(w, h) * 0.02));
  const svgNS = "http://www.w3.org/2000/svg";

  regions.forEach((region, idx) => {
    if (!Array.isArray(region.points) || region.points.length < 3) return;
    const kind = region.label || "text";
    const poly = document.createElementNS(svgNS, "polygon");
    poly.setAttribute("points", region.points.map(([x, y]) => `${x},${y}`).join(" "));
    poly.dataset.idx = String(idx);
    poly.dataset.kind = kind;
    if (idx === state.selectedRegion) poly.classList.add("active");

    const title = document.createElementNS(svgNS, "title");
    const kindLabel = dict.labels[kind] || kind;
    title.textContent = `#${idx + 1} · ${kindLabel}${region.text ? ` · ${region.text.slice(0, 60)}` : ""}`;
    poly.appendChild(title);
    poly.addEventListener("click", () => selectRegion(idx, true));
    svg.appendChild(poly);

    const [x0, y0] = region.points[0];
    const badgeW = idx + 1 >= 10 ? tagSize * 1.45 : tagSize * 1.15;
    const badgeH = tagSize * 1.05;
    const rect = document.createElementNS(svgNS, "rect");
    rect.setAttribute("x", String(Math.max(0, x0)));
    rect.setAttribute("y", String(Math.max(0, y0 - badgeH)));
    rect.setAttribute("width", String(badgeW));
    rect.setAttribute("height", String(badgeH));
    rect.setAttribute("rx", String(Math.round(tagSize * 0.18)));
    rect.setAttribute("class", `box-tag-bg${idx === state.selectedRegion ? " active" : ""}`);
    rect.dataset.idx = String(idx);
    rect.dataset.kind = kind;
    svg.appendChild(rect);

    const txt = document.createElementNS(svgNS, "text");
    txt.setAttribute("x", String(Math.max(0, x0) + badgeW / 2));
    txt.setAttribute("y", String(Math.max(0, y0 - badgeH) + badgeH / 2));
    txt.setAttribute("font-size", String(Math.round(tagSize * 0.68)));
    txt.setAttribute("class", "box-tag-text");
    txt.textContent = String(idx + 1);
    svg.appendChild(txt);
  });
}

function selectRegion(idx, scrollList = false) {
  state.selectedRegion = state.selectedRegion === idx ? -1 : idx;
  for (const poly of $("source-overlay").querySelectorAll("polygon")) {
    poly.classList.toggle("active", Number(poly.dataset.idx) === state.selectedRegion);
  }
  for (const rect of $("source-overlay").querySelectorAll(".box-tag-bg")) {
    rect.classList.toggle("active", Number(rect.dataset.idx) === state.selectedRegion);
  }
  for (const row of $("regions-output").querySelectorAll(".region-item")) {
    const active = Number(row.dataset.idx) === state.selectedRegion;
    row.classList.toggle("active", active);
    if (active && scrollList) {
      if (state.view !== "regions") setView("regions");
      row.scrollIntoView({ block: "nearest", behavior: "smooth" });
    }
  }
}

/* ---------- Right Pane Rendering ---------- */

function preprocessMath(markdown) {
  const placeholders = [];
  const protect = (match) => {
    const token = `@@MATH_TOKEN_${placeholders.length}@@`;
    placeholders.push(match);
    return token;
  };
  let safe = String(markdown || "");
  safe = safe.replace(/\$\$[\s\S]+?\$\$/g, protect);
  safe = safe.replace(/\\\[[\s\S]+?\\\]/g, protect);
  safe = safe.replace(/\\\([\s\S]+?\\\)/g, protect);
  safe = safe.replace(/(?<!\\)\$(?!\$)(?:\\.|[^$\\\n])+?(?<!\\)\$/g, protect);
  return { safe, placeholders };
}

function renderKaTeX(element) {
  if (!window.renderMathInElement) return;
  renderMathInElement(element, {
    delimiters: [
      { left: "$$", right: "$$", display: true },
      { left: "\\[", right: "\\]", display: true },
      { left: "$", right: "$", display: false },
      { left: "\\(", right: "\\)", display: false },
    ],
    throwOnError: false,
    strict: false,
  });
}

function renderMarkdownInto(container, markdown) {
  container.replaceChildren();
  if (!markdown || !markdown.trim()) {
    const p = document.createElement("p");
    p.style.color = "var(--muted)";
    p.textContent = t().emptyOutput;
    container.appendChild(p);
    return;
  }

  if (!window.marked || !window.DOMPurify) {
    const pre = document.createElement("pre");
    pre.textContent = markdown;
    container.appendChild(pre);
    return;
  }

  const { safe, placeholders } = preprocessMath(markdown);
  let html = marked.parse(safe, { gfm: true, breaks: true });
  placeholders.forEach((raw, i) => {
    const escaped = raw
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");
    html = html.replace(`@@MATH_TOKEN_${i}@@`, () => escaped);
  });

  const clean = DOMPurify.sanitize(html, {
    FORBID_TAGS: ["script", "iframe", "object", "embed", "form", "input"],
    FORBID_ATTR: ["onerror", "onload", "onclick"],
  });
  container.innerHTML = clean;

  for (const img of container.querySelectorAll("img")) {
    const src = img.getAttribute("src") || "";
    if (!src.startsWith("/api/sessions/")) {
      img.remove();
      continue;
    }
    img.loading = "lazy";
  }

  renderKaTeX(container);
}

function setView(view) {
  state.view = view;
  for (const tab of document.querySelectorAll(".view-tabs .tab")) {
    const active = tab.dataset.view === view;
    tab.classList.toggle("active", active);
    tab.setAttribute("aria-selected", String(active));
  }
  renderResult();
}

function renderResult() {
  const dict = t();
  const key = `${state.page}:${state.task}`;
  const current = state.results.get(key);

  const emptyEl = $("empty-result");
  const renderedEl = $("rendered-output");
  const rawEl = $("raw-output");
  const regionsEl = $("regions-output");
  const statsEl = $("stats-pill");
  const tabRegions = $("tab-regions");
  const zipBtn = $("btn-download-zip");

  if (!current) {
    emptyEl.hidden = state.busy;
    renderedEl.hidden = true;
    rawEl.hidden = true;
    regionsEl.hidden = true;
    statsEl.hidden = true;
    tabRegions.hidden = true;
    zipBtn.hidden = true;
    $("btn-copy").disabled = true;
    $("btn-download").disabled = true;
    renderOverlay();
    return;
  }

  emptyEl.hidden = true;
  $("btn-copy").disabled = false;
  $("btn-download").disabled = false;

  const regions = current.regions || [];
  const croppedCount = (current.cropped_images || []).length;
  tabRegions.hidden = regions.length === 0;
  zipBtn.hidden = state.task !== "parse";

  if (state.view === "regions" && regions.length === 0) {
    state.view = "rendered";
    for (const tab of document.querySelectorAll(".view-tabs .tab")) {
      const active = tab.dataset.view === "rendered";
      tab.classList.toggle("active", active);
      tab.setAttribute("aria-selected", String(active));
    }
  }

  const parts = [];
  if (typeof current.elapsed_seconds === "number") {
    parts.push(`${current.elapsed_seconds.toFixed(2)}s`);
  }
  if (typeof current.generation_tps === "number" && current.generation_tps > 0) {
    parts.push(`${current.generation_tps.toFixed(1)} tok/s`);
  }
  if (regions.length > 0) {
    parts.push(dict.statBlocks(regions.length));
  }
  if (croppedCount > 0) {
    parts.push(dict.statCrops(croppedCount));
  }
  statsEl.textContent = parts.join(" · ");
  statsEl.hidden = parts.length === 0;

  renderedEl.hidden = state.view !== "rendered";
  rawEl.hidden = state.view !== "raw";
  regionsEl.hidden = state.view !== "regions";

  if (state.view === "rendered") {
    renderMarkdownInto(renderedEl, current.markdown || current.text);
  } else if (state.view === "raw") {
    $("raw-code").textContent = current.text || "";
  } else if (state.view === "regions") {
    regionsEl.replaceChildren();
    regions.forEach((region, idx) => {
      const row = document.createElement("div");
      row.className = "region-item";
      row.dataset.idx = String(idx);
      if (idx === state.selectedRegion) row.classList.add("active");

      const badge = document.createElement("span");
      badge.className = "region-idx";
      badge.textContent = String(idx + 1);

      const body = document.createElement("div");
      body.className = "region-body";

      const head = document.createElement("div");
      head.className = "region-head";
      const labelEl = document.createElement("span");
      const kind = region.label || "text";
      labelEl.className = "region-label";
      labelEl.dataset.kind = kind;
      labelEl.textContent = dict.labels[kind] || kind;
      head.appendChild(labelEl);
      body.appendChild(head);

      if (region.image_url) {
        const thumb = document.createElement("img");
        thumb.className = "region-thumb";
        thumb.src = region.image_url;
        thumb.alt = dict.cropAlt(idx + 1);
        body.appendChild(thumb);
      }
      if (region.text) {
        const txt = document.createElement("div");
        txt.className = "region-text";
        txt.textContent = region.text;
        renderKaTeX(txt);
        body.appendChild(txt);
      }

      row.append(badge, body);
      row.addEventListener("click", () => selectRegion(idx, false));
      regionsEl.appendChild(row);
    });
  }

  renderOverlay();
}

/* ---------- Session & OCR Execution ---------- */

function loadPage(page, autoRun = true) {
  if (!state.sessionId || page < 1 || page > state.pageCount) return;
  state.page = page;
  state.selectedRegion = -1;
  $("page-input").value = String(page);
  $("btn-prev-page").disabled = page <= 1;
  $("btn-next-page").disabled = page >= state.pageCount;

  const img = $("source-image");
  img.src = `/api/sessions/${encodeURIComponent(state.sessionId)}/pages/${page}.png`;

  const cached = state.results.get(`${page}:${state.task}`);
  if (cached) {
    setError("");
    renderResult();
  } else if (autoRun) {
    runOcrForPage(page, state.task, false);
  } else {
    renderResult();
  }
}

async function runOcrForPage(page, task, force = false) {
  if (!state.sessionId) return;
  const key = `${page}:${task}`;
  if (!force && state.results.has(key)) {
    renderResult();
    return;
  }
  setError("");
  const label = t().tasks[task] || task;
  setBusy(true, t().busyPage(page, label));
  try {
    const data = await fetchJson(`/api/sessions/${encodeURIComponent(state.sessionId)}/ocr`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ page, task, force }),
    });
    state.results.set(key, data);
    checkHealth();
    renderResult();
  } catch (err) {
    setError(err.message);
  } finally {
    setBusy(false);
    renderResult();
  }
}

async function runOcrAllPages() {
  if (!state.sessionId || state.pageCount <= 1 || state.busy) return;
  setError("");
  const label = t().tasks[state.task] || state.task;
  for (let p = 1; p <= state.pageCount; p++) {
    const key = `${p}:${state.task}`;
    if (state.results.has(key)) continue;
    setBusy(true, t().busyAll(p, state.pageCount, label));
    try {
      const data = await fetchJson(`/api/sessions/${encodeURIComponent(state.sessionId)}/ocr`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ page: p, task: state.task, force: false }),
      });
      state.results.set(key, data);
      if (p === state.page) renderResult();
    } catch (err) {
      setError(t().errPage(p, err.message));
      break;
    }
  }
  setBusy(false);
  checkHealth();
  renderResult();
  showToast(t().toastAllDone(state.pageCount));
}

function applySession(session) {
  state.sessionId = session.id;
  state.filename = session.filename;
  state.pageCount = session.page_count;
  state.page = 1;
  state.fitWidth = true;
  state.selectedRegion = -1;
  state.results.clear();

  $("file-title").textContent = session.filename;
  $("dropzone").hidden = true;
  $("sheet-wrap").hidden = false;
  $("zoom-controls").hidden = false;
  $("page-controls").hidden = session.page_count <= 1;
  $("btn-run-all").hidden = session.page_count <= 1;
  $("page-total").textContent = String(session.page_count);
  $("page-input").max = String(session.page_count);
  $("btn-run").disabled = false;

  loadPage(1, true);
}

async function uploadFile(file) {
  if (!file || state.busy) return;
  setError("");
  setBusy(true, t().busyUpload(file.name));
  try {
    const form = new FormData();
    form.append("file", file);
    const session = await fetchJson("/api/sessions", { method: "POST", body: form });
    setBusy(false);
    applySession(session);
  } catch (err) {
    setBusy(false);
    setError(err.message);
  }
}

async function loadSample(kind) {
  if (state.busy) return;
  setError("");
  setBusy(true, t().busySample);
  try {
    const session = await fetchJson(`/api/samples/${kind}`, { method: "POST" });
    setBusy(false);
    applySession(session);
  } catch (err) {
    setBusy(false);
    setError(err.message);
  }
}

function collectExportText() {
  if (state.pageCount <= 1) {
    return state.results.get(`${state.page}:${state.task}`)?.text || "";
  }
  const chunks = [];
  for (let p = 1; p <= state.pageCount; p++) {
    const res = state.results.get(`${p}:${state.task}`);
    if (res) {
      chunks.push(`<!-- Page ${p} -->\n${res.text}`);
    }
  }
  return chunks.join("\n\n---\n\n");
}

/* ---------- Event Wiring ---------- */

function init() {
  applyLanguage(state.lang);
  checkHealth();

  $("lang-select").addEventListener("change", (e) => {
    applyLanguage(e.target.value);
  });

  for (const btn of document.querySelectorAll(".task-group .seg")) {
    btn.addEventListener("click", () => {
      if (state.busy) return;
      state.task = btn.dataset.task;
      state.selectedRegion = -1;
      for (const other of document.querySelectorAll(".task-group .seg")) {
        other.classList.toggle("active", other === btn);
      }
      if (state.sessionId) {
        runOcrForPage(state.page, state.task, false);
      }
    });
  }

  for (const tab of document.querySelectorAll(".view-tabs .tab")) {
    tab.addEventListener("click", () => setView(tab.dataset.view));
  }

  const openPicker = () => $("file-input").click();
  $("btn-upload").addEventListener("click", openPicker);
  $("btn-drop-choose").addEventListener("click", openPicker);
  $("file-input").addEventListener("change", (e) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (file) uploadFile(file);
  });

  $("btn-sample-img").addEventListener("click", () => loadSample("sat-image"));
  $("btn-drop-sample").addEventListener("click", () => loadSample("sat-image"));
  $("btn-sample-pdf").addEventListener("click", () => loadSample("sat-pdf"));

  $("btn-run").addEventListener("click", () => runOcrForPage(state.page, state.task, true));
  $("btn-run-all").addEventListener("click", runOcrAllPages);

  $("btn-prev-page").addEventListener("click", () => loadPage(state.page - 1, true));
  $("btn-next-page").addEventListener("click", () => loadPage(state.page + 1, true));
  $("page-input").addEventListener("change", () => {
    const num = Math.max(1, Math.min(state.pageCount, Number.parseInt($("page-input").value, 10) || 1));
    loadPage(num, true);
  });

  $("btn-zoom-out").addEventListener("click", () => zoomBy(1 / 1.2));
  $("btn-zoom-in").addEventListener("click", () => zoomBy(1.2));
  $("btn-fit").addEventListener("click", () => {
    state.fitWidth = true;
    resizeSheet();
  });
  $("overlay-toggle").addEventListener("change", (e) => {
    state.showOverlay = e.target.checked;
    renderOverlay();
  });

  $("source-image").addEventListener("load", () => {
    const img = $("source-image");
    const dims = $("image-dims");
    dims.textContent = `${img.naturalWidth} × ${img.naturalHeight}`;
    dims.hidden = false;
    resizeSheet();
    renderOverlay();
  });
  new ResizeObserver(() => {
    if (state.fitWidth) resizeSheet();
  }).observe($("source-viewport"));

  const viewport = $("source-viewport");
  let dragDepth = 0;
  viewport.addEventListener("dragenter", (e) => {
    e.preventDefault();
    dragDepth++;
    viewport.classList.add("is-dragging");
  });
  viewport.addEventListener("dragover", (e) => e.preventDefault());
  viewport.addEventListener("dragleave", (e) => {
    e.preventDefault();
    dragDepth = Math.max(0, dragDepth - 1);
    if (dragDepth === 0) viewport.classList.remove("is-dragging");
  });
  viewport.addEventListener("drop", (e) => {
    e.preventDefault();
    dragDepth = 0;
    viewport.classList.remove("is-dragging");
    const file = e.dataTransfer?.files?.[0];
    if (file) uploadFile(file);
  });

  window.addEventListener("paste", (e) => {
    const items = e.clipboardData?.items;
    if (!items) return;
    for (const item of items) {
      if (item.type.startsWith("image/")) {
        const blob = item.getAsFile();
        if (blob) {
          const ext = item.type.split("/")[1]?.replace("jpeg", "jpg") || "png";
          const file = new File([blob], `clipboard-${Date.now()}.${ext}`, { type: item.type });
          uploadFile(file);
          return;
        }
      }
    }
  });

  $("btn-copy").addEventListener("click", async () => {
    const text = collectExportText();
    if (!text) return;
    try {
      await navigator.clipboard.writeText(text);
      showToast(t().toastCopied);
    } catch {
      showToast(t().toastCopyFail);
    }
  });

  $("btn-download").addEventListener("click", () => {
    const text = collectExportText();
    if (!text) return;
    const base = (state.filename || "ocr-result").replace(/\.[^.]+$/, "");
    const blob = new Blob([text], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${base}-${state.task}.md`;
    a.click();
    URL.revokeObjectURL(url);
  });

  $("btn-download-zip").addEventListener("click", () => {
    if (!state.sessionId) return;
    window.location.href = `/api/sessions/${encodeURIComponent(state.sessionId)}/export-zip?task=${encodeURIComponent(state.task)}`;
  });
}

document.addEventListener("DOMContentLoaded", init);
