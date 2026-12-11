"use strict";
// Canvas view of the chart. Colours, legends and box text come from the Python
// server (one source of truth shared with the SVG export); this file only draws.

const $ = (id) => document.getElementById(id);
const S = {
  meta: null, nucs: [], byKey: new Map(), colors: {}, legend: null, stripes: {}, stripesAll: {}, stripesRef: {}, rows: [], deco: null, imgs: {},
  mode: "halflife", style: null, region: {}, sel: null,
  view: { scale: 8, ox: 40, oy: 600 },
};
const STYLE_KEY = "nuclide-chart-style-v1";
const LOD_LABEL = 22, LOD_DETAIL = 90;   // px per box at which text appears

// ------------------------------------------------------------------ setup --
async function api(path, opts) {
  const r = await fetch(path, opts);
  const ct = r.headers.get("Content-Type") || "";
  const body = ct.includes("json") ? await r.json() : await r.text();
  if (!r.ok) throw new Error(body.error || body || r.statusText);
  return body;
}

async function init() {
  S.meta = await api("/api/meta");
  const saved = JSON.parse(localStorage.getItem(STYLE_KEY) || "null");
  S.style = { ...S.meta.style, ...(saved || {}) };
  S.style.overlay_colors = { ...S.meta.style.overlay_colors, ...((saved || {}).overlay_colors || {}) };
  const keys = S.meta.types.map(t => t.key);
  if (!Array.isArray(S.style.overlay_types)) S.style.overlay_types = keys;
  S.style.overlay_types = keys.filter(k => S.style.overlay_types.includes(k));
  if (saved && saved.overlay === false && !Array.isArray(saved.overlay_types)) S.style.overlay_types = [];
  S.nucs = await api("/api/nuclides");
  for (const n of S.nucs) S.byKey.set(`${n.Z}_${n.N}`, n);
  buildModes(); buildStyle(); buildTypeColors(); buildProv();
  $("boxmm").value = S.style.box_mm; $("detail").value = S.style.detail;
  syncOverlayAll(); $("est").checked = S.style.include_estimated;
  $("legendOn").checked = S.style.show_legend; $("title").value = S.style.title || "";
  await loadMeasurements();
  await recolor();
  loadBrandImages(); $("brandOn").checked = S.style.show_branding; $("pubsFit").checked = S.style.pubs_fit; $("shellsOn").checked = S.style.show_shells; $("refOnly").checked = S.style.refereed_only;
  await setPubs(S.style.show_pubs);
  resize(); fit();
  wire();
}

function buildModes() {
  const nav = $("modes");
  for (const [k, m] of Object.entries(S.meta.modes)) {
    const b = document.createElement("button");
    b.textContent = m.label; b.dataset.mode = k; b.title = m.title;
    b.setAttribute("aria-pressed", k === S.mode);
    b.onclick = async () => {
      S.mode = k;
      for (const x of nav.children) x.setAttribute("aria-pressed", x.dataset.mode === k);
      await recolor();
    };
    nav.appendChild(b);
  }
}

const STYLE_CTL = [
  ["line_width", "Box line width", 0, 0.15, 0.005],
  ["label_font", "Label font", 0.08, 0.45, 0.01],
  ["detail_font", "Detail font", 0.04, 0.16, 0.005],
  ["axis_font", "Axis font", 0.1, 0.9, 0.01],
  ["overlay_fade", "Fade unmeasured", 0, 0.9, 0.05],
  ["overlay_outline", "Measured outline", 0, 0.2, 0.005],
  ["pubs_font", "Publications font (not fitted)", 0.1, 2, 0.01],
  ["shell_width", "Closed-shell lines", 0.01, 0.3, 0.01],
  ["logo_width", "Logo width (boxes)", 0, 80, 1],
  ["tagline_width", "Tagline width (boxes)", 0, 60, 1],
  ["max_decay_lines", "Decay lines", 0, 8, 1],
  ["mass_decimals", "Mass decimals", 0, 9, 1],
];

function buildStyle() {
  const box = $("styleCtl"); box.innerHTML = "";
  for (const [k, label, lo, hi, step] of STYLE_CTL) {
    const d = document.createElement("div"); d.className = "ctl";
    d.innerHTML = `<label for="st_${k}">${label}</label><input type="range" id="st_${k}" min="${lo}" max="${hi}" step="${step}"><span></span>`;
    const inp = d.querySelector("input"), out = d.querySelector("span");
    inp.value = S.style[k]; out.textContent = S.style[k];
    inp.oninput = async () => {
      S.style[k] = +inp.value; out.textContent = inp.value; saveStyle();
      if (["pubs_font", "logo_width", "tagline_width"].includes(k)) await loadDeco();
      draw();
    };
    box.appendChild(d);
  }
  for (const [k, label] of [["line_color", "Line colour"], ["overlay_outline_color", "Outline colour"], ["shell_color", "Closed-shell colour"]]) {
    const d = document.createElement("div"); d.className = "ctl";
    d.innerHTML = `<label>${label}</label><input type="color"><span></span>`;
    const inp = d.querySelector("input"); inp.value = S.style[k];
    inp.oninput = () => { S.style[k] = inp.value; saveStyle(); draw(); };
    box.appendChild(d);
  }
}

function buildTypeColors() {
  const box = $("typeColors"); box.innerHTML = "";
  for (const t of S.meta.types) {
    const d = document.createElement("div"); d.className = "row";
    d.innerHTML = `<input type="checkbox" data-type="${t.key}" title="Show ${t.label}"><input type="color" value="${S.style.overlay_colors[t.key]}"><span>${t.label}</span>`;
    const cb = d.querySelector("input[type=checkbox]");
    cb.checked = S.style.overlay_types.includes(t.key);
    cb.onchange = () => {
      const on = new Set(S.style.overlay_types); cb.checked ? on.add(t.key) : on.delete(t.key);
      setOverlayTypes(S.meta.types.map(x => x.key).filter(k => on.has(k)));
    };
    d.querySelector("input[type=color]").oninput = (e) => { S.style.overlay_colors[t.key] = e.target.value; saveStyle(); draw(); };
    box.appendChild(d);
  }
}

// "Overlay all" is checked when every type is on, empty when none, and
// indeterminate in between; S.style.overlay is true when any type is on.
function syncOverlayAll() {
  const n = S.style.overlay_types.length, all = S.meta.types.length, cb = $("overlay");
  cb.checked = n === all; cb.indeterminate = n > 0 && n < all;
  S.style.overlay = n > 0;
  for (const el of document.querySelectorAll("#typeColors input[type=checkbox]"))
    el.checked = S.style.overlay_types.includes(el.dataset.type);
}
async function setOverlayTypes(keys) {
  S.style.overlay_types = keys; syncOverlayAll(); saveStyle(); draw();
  if (S.style.show_pubs) { await loadDeco(); draw(); }
}
function pickStripes() { S.stripes = S.style.refereed_only ? S.stripesRef : S.stripesAll; }
function enabledTypes() { return new Set(S.style.overlay ? S.style.overlay_types : []); }

// ------------------------- publications legend, logo and tagline --
// Positions come from the server (pubs.decorations), in chart units.
async function loadDeco() {
  const q = regionQuery(), st = S.style;
  q.set("style", JSON.stringify({ overlay: st.overlay, overlay_types: st.overlay_types, show_pubs: st.show_pubs,
    pubs_font: st.pubs_font, pubs_fit: st.pubs_fit, refereed_only: st.refereed_only, show_shells: st.show_shells, show_branding: st.show_branding, logo_width: st.logo_width, tagline_width: st.tagline_width }));
  S.deco = await api("/api/layout?" + q);
  const P = S.deco.pubs;
  $("pubsInfo").textContent = !P ? "" :
    `Text height ${P.font.toFixed(2)} of a box${st.pubs_fit && !P.spilled ? " (fitted)" : ""}` +
    (P.spilled ? "; it does not fit the empty space, so some columns go right of the chart." : ".");
}
async function setPubs(on) {
  S.style.show_pubs = !!on; $("pubsBtn").setAttribute("aria-pressed", S.style.show_pubs); saveStyle();
  await loadDeco(); draw();
}
function loadBrandImages() {
  for (const k of Object.keys(S.meta.branding || {})) {
    const img = new Image(); img.onload = () => draw(); img.src = `/brand/${k}.png`; S.imgs[k] = img;
  }
}
function drawShells() {
  const { scale: s, ox, oy } = S.view, st = S.style;
  const L = (S.deco && S.deco.shells) || [];
  if (!L.length) return;
  ctx.save(); ctx.strokeStyle = st.shell_color; ctx.lineWidth = Math.max(1, st.shell_width * s); ctx.lineCap = "square";
  ctx.beginPath();
  for (const l of L) { ctx.moveTo(ox + l.x0 * s, oy - l.u0 * s); ctx.lineTo(ox + l.x1 * s, oy - l.u1 * s); }
  ctx.stroke(); ctx.restore();
}
function drawBrand() {
  const { scale: s, ox, oy } = S.view;
  for (const b of (S.deco && S.deco.brand) || []) {
    const img = S.imgs[b.name];
    if (img && img.complete && img.naturalWidth) ctx.drawImage(img, ox + b.x * s, oy - b.u * s, b.w * s, b.h * s);
  }
}
function drawPubs() {
  const P = S.deco && S.deco.pubs, { scale: s, ox, oy } = S.view, st = S.style;
  if (!P || !P.items.length) return;
  const f = P.font * s;
  if (f < 0.6) return;                       // too small to draw; zoom in
  ctx.save(); ctx.textAlign = "left"; ctx.textBaseline = "alphabetic"; ctx.fillStyle = "#000";
  const W = cv.width / DPR, H = cv.height / DPR;
  for (const it of P.items) {
    let x = ox + it.x * s; const y = oy - it.u * s;
    if (y < -f || y - f > H || x > W) continue;
    if (it.swatch) {
      ctx.fillStyle = st.overlay_colors[it.swatch]; ctx.fillRect(x, y - 0.8 * f, 0.8 * f, 0.8 * f);
      ctx.lineWidth = Math.max(0.3, 0.06 * f); ctx.strokeStyle = st.overlay_outline_color;
      ctx.strokeRect(x, y - 0.8 * f, 0.8 * f, 0.8 * f); ctx.fillStyle = "#000"; x += 1.2 * f;
    }
    // mass numbers are separate runs drawn smaller and raised (pubs.SUP_SCALE, SUP_RISE)
    const b = it.bold ? "bold " : "";
    for (const [t, sup] of it.runs) {
      ctx.font = `${b}${sup ? 0.62 * f : f}px ${st.font_family}`;
      ctx.fillText(t, x, sup ? y - 0.32 * f : y);
      x += ctx.measureText(t).width;
    }
  }
  ctx.restore();
}

function buildProv() {
  const p = S.meta.provenance, g = p.app_git || {};
  const ds = ["ame2026-mass", "ame2026-rct2", "nubase2026"].map(k => `${k}: ${p[k].version}, sha256 ${p[k].sha256.slice(0, 12)}…`);
  $("prov").innerHTML = `<b>Data</b><br>${ds.join("<br>")}<br>S(2n) derived from AME2026 masses (rct1 not on disk).<br>` +
    `App ${(g.commit || "?").slice(0, 8)}${g.dirty ? " (uncommitted changes)" : ""}`;
  $("measFile").textContent = "File: " + S.meta.measurements_file;
}

function saveStyle() { localStorage.setItem(STYLE_KEY, JSON.stringify(S.style)); sizeInfo(); }

// ------------------------------------------------------------- data calls --
function regionQuery() {
  const q = new URLSearchParams({ mode: S.mode, est: $("est").checked ? "1" : "0" });
  for (const k of ["zmin", "zmax", "nmin", "nmax", "vmin", "vmax"]) if ($(k).value !== "") q.set(k, $(k).value);
  return q;
}
function regionObj() {
  const r = {};
  for (const k of ["zmin", "zmax", "nmin", "nmax"]) if ($(k).value !== "") r[k] = +$(k).value;
  return r;
}
function inRegion(n, r) {
  return (r.zmin ?? -1) <= n.Z && n.Z <= (r.zmax ?? 1e6) && (r.nmin ?? -1) <= n.N && n.N <= (r.nmax ?? 1e6);
}

async function recolor() {
  const res = await api("/api/colors?" + regionQuery());
  S.colors = res.colors; S.legend = res.legend; S.region = regionObj();
  drawLegend(); sizeInfo(); draw();
}

async function loadMeasurements() {
  const res = await api("/api/measurements");
  S.rows = res.rows; S.stripesAll = res.stripes; S.stripesRef = res.stripes_refereed; pickStripes();
  $("measPath").textContent = res.path;
}

function drawLegend() {
  const L = S.legend; $("legendTitle").textContent = L.title;
  $("legend").innerHTML = L.items.map(it =>
    `<div class="row"><span class="sw" style="background:${it.color}"></span>${it.label}</div>`).join("");
}

// ---------------------------------------------------------------- drawing --
const cv = $("cv"), ctx = cv.getContext("2d");
let DPR = window.devicePixelRatio || 1;

function resize() {
  DPR = window.devicePixelRatio || 1;
  const r = cv.getBoundingClientRect();
  cv.width = Math.round(r.width * DPR); cv.height = Math.round(r.height * DPR);
  draw();
}

function blend(hex, f) {
  if (f <= 0) return hex;
  const c = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16));
  return "#" + c.map(v => Math.round(v + (255 - v) * f).toString(16).padStart(2, "0")).join("");
}
function fontColor(hex) {   // NNDC Colors.js getFontColor
  const v = parseInt(hex.slice(1), 16), r = (v >> 16) & 255, g = (v >> 8) & 255, b = v & 255;
  return 0.2126 * r + 0.7152 * g + 0.0722 * b < 40 ? "#fff" : "#000";
}

function boxLines(n) {
  const st = S.style, lines = [];
  if (n.jpi) lines.push(n.jpi);
  if (n.hl) lines.push(n.hl);
  if (n.abund) lines.push(n.abund);
  let d = n.decays;
  if (d.length > st.max_decay_lines) d = st.max_decay_lines > 0 ? [...d.slice(0, st.max_decay_lines - 1), "…"] : [];
  lines.push(...d);
  if (n.mass_uu != null) lines.push((n.mass_uu / 1e6).toFixed(st.mass_decimals) + (n.mass_est ? "#" : "") + " u");
  return lines;
}

function draw() {
  if (!S.style) return;
  const { scale: s, ox, oy } = S.view, st = S.style;
  ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
  const W = cv.width / DPR, H = cv.height / DPR;
  ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, W, H);
  const on = enabledTypes();
  const overlayOn = on.size > 0 && Object.keys(S.stripes).length > 0;
  const showLines = s >= 4, label = s >= LOD_LABEL, detail = s >= LOD_DETAIL;
  const font = st.font_family;
  const vis = [];
  for (const n of S.nucs) {
    if (!inRegion(n, S.region)) continue;
    const x = ox + n.N * s, y = oy - (n.Z + 1) * s;
    if (x > W || y > H || x + s < 0 || y + s < 0) continue;
    vis.push([n, x, y]);
  }
  ctx.lineWidth = Math.max(0.5, st.line_width * s); ctx.strokeStyle = st.line_color;
  for (const [n, x, y] of vis) {
    const key = `${n.Z}_${n.N}`, base = S.colors[key] || "#e0e0e0";
    const types = overlayOn ? (S.stripes[key] || []).filter(t => on.has(t)) : null;
    let textBg = base;
    if (types && types.length) {
      const h = s / types.length;
      types.forEach((t, i) => { ctx.fillStyle = st.overlay_colors[t]; ctx.fillRect(x, y + i * h, s, h); });
      textBg = st.overlay_colors[types[0]];
    } else {
      textBg = overlayOn ? blend(base, st.overlay_fade) : base;
      ctx.fillStyle = textBg; ctx.fillRect(x, y, s, s);
    }
    if (showLines) ctx.strokeRect(x, y, s, s);
    if (types && types.length && st.overlay_outline > 0) {
      const ow = Math.max(1, st.overlay_outline * s);
      ctx.save(); ctx.lineWidth = ow; ctx.strokeStyle = st.overlay_outline_color;
      ctx.strokeRect(x + ow / 2, y + ow / 2, s - ow, s - ow); ctx.restore();
    }
    if (label) {
      ctx.fillStyle = fontColor(textBg); ctx.textAlign = "center"; ctx.textBaseline = "alphabetic";
      const lf = st.label_font * s, cx = x + s / 2, ly = y + 0.06 * s + lf * 0.85;
      ctx.font = `bold ${lf}px ${font}`;
      const wA = ctx.measureText("").width;
      ctx.font = `bold ${lf * 0.62}px ${font}`; const wa = ctx.measureText(String(n.A)).width;
      ctx.font = `bold ${lf}px ${font}`; const ws = ctx.measureText(n.sym).width;
      const x0 = cx - (wa + ws) / 2 + wA;
      ctx.textAlign = "left";
      ctx.font = `bold ${lf * 0.62}px ${font}`; ctx.fillText(String(n.A), x0, ly - lf * 0.32);
      ctx.font = `bold ${lf}px ${font}`; ctx.fillText(n.sym, x0 + wa, ly);
      if (detail) {
        ctx.textAlign = "center";
        const df = st.detail_font * s; ctx.font = `${df}px ${font}`;
        let yy = ly + df * 1.35;
        for (const line of boxLines(n)) {
          if (yy > y + s - 0.04 * s) break;
          ctx.fillText(line, cx, yy); yy += df * 1.18;
        }
      }
    }
  }
  const selv = vis.find(v => v[0] === S.sel);
  if (selv) {
    ctx.save(); ctx.lineWidth = Math.max(2, 0.05 * s); ctx.strokeStyle = "#ff00ff";
    ctx.strokeRect(selv[1], selv[2], s, s); ctx.restore();
  }
  if (s >= 6) drawAxes(vis, s);
  drawShells(); drawPubs(); drawBrand();
}

function drawAxes(vis, s) {
  const st = S.style, f = Math.min(st.axis_font * s, 40);
  ctx.fillStyle = "#000"; ctx.font = `${f}px ${st.font_family}`; ctx.textBaseline = "middle";
  const rowFirst = new Map(), colLow = new Map();
  for (const n of S.nucs) {
    if (!inRegion(n, S.region)) continue;
    if (!rowFirst.has(n.Z) || n.N < rowFirst.get(n.Z).N) rowFirst.set(n.Z, n);
    if (!colLow.has(n.N) || n.Z < colLow.get(n.N)) colLow.set(n.N, n.Z);
  }
  ctx.textAlign = "right";
  for (const [Z, n] of rowFirst) ctx.fillText(n.Z === 0 ? "n" : n.sym, S.view.ox + n.N * s - 0.15 * s, S.view.oy - (Z + 0.5) * s);
  ctx.textAlign = "center"; ctx.font = `${0.75 * f}px ${st.font_family}`; ctx.textBaseline = "top";
  const every = s < 14 ? 10 : 2;
  for (const [N, Z] of colLow) if (N % every === 0) ctx.fillText(String(N), S.view.ox + (N + 0.5) * s, S.view.oy - Z * s + 0.15 * s);
}

function fit() {
  const sel = S.nucs.filter(n => inRegion(n, S.region));
  if (!sel.length) return;
  const r = cv.getBoundingClientRect();
  const n0 = Math.min(...sel.map(n => n.N)), n1 = Math.max(...sel.map(n => n.N));
  const z0 = Math.min(...sel.map(n => n.Z)), z1 = Math.max(...sel.map(n => n.Z));
  const s = Math.min((r.width - 60) / (n1 - n0 + 3), (r.height - 40) / (z1 - z0 + 3));
  S.view.scale = s; S.view.ox = 40 + (2 - n0) * s; S.view.oy = r.height - 30 + (z0 - 1) * s;   // bottom of row z0 one box above the N labels
  draw();
}

function hit(ev) {
  const r = cv.getBoundingClientRect();
  const N = Math.floor((ev.clientX - r.left - S.view.ox) / S.view.scale);
  const Z = Math.floor((S.view.oy - (ev.clientY - r.top)) / S.view.scale);
  const n = S.byKey.get(`${Z}_${N}`);
  return n && inRegion(n, S.region) ? n : null;
}

// ---------------------------------------------------------- interactions --
function fmtVal(v, u, est, unit = "keV", dp = 2) {
  if (v == null) return "—";
  return `${v.toFixed(dp)}${est ? "#" : ""} ± ${u == null ? "?" : u.toFixed(dp)} ${unit}`;
}

function showInfo(n) {
  if (!n) { $("info").innerHTML = "<em>Click a box.</em>"; return; }
  const key = `${n.Z}_${n.N}`, studies = (S.rows || []).filter(r => {
    const m = r.nuclide.match(/^(\d+)\s*([A-Za-z]+)$/); return m && +m[1] === n.A && (n.Z === 0 ? m[2] === "n" : m[2].toLowerCase() === n.sym.toLowerCase());
  });
  const rows = [
    ["Z, N, A", `${n.Z}, ${n.N}, ${n.A}`],
    ["J<sup>π</sup>", n.jpi || "—"],
    ["T<sub>1/2</sub>", n.hl || "unknown"],
    ["Abundance", n.abund || "—"],
    ["Decays", n.decays.length ? n.decays.join("<br>") : "—"],
    ["Atomic mass", n.mass_uu == null ? "—" : `${(n.mass_uu / 1e6).toFixed(9)}${n.mass_est ? "#" : ""} u ± ${n.mass_unc_uu} µu`],
    ["Mass excess", fmtVal(n.me, n.me_unc, n.me_est, "keV", 3)],
    ["BE/A", fmtVal(n.bea, n.bea_unc, n.bea_est, "keV", 3)],
    ["S(n)", fmtVal(n.sn, n.sn_unc, n.sn_est)],
    ["S(p)", fmtVal(n.sp, n.sp_unc, n.sp_est)],
    ["S(2n)*", fmtVal(n.s2n, n.s2n_unc, n.s2n_est)],
    ["TRIUMF", studies.length ? studies.map(r => `${r.type}${r.facility ? " (" + r.facility + ")" : ""}`).join("<br>") : "—"],
  ];
  $("info").innerHTML = `<b style="font-size:15px"><sup>${n.A}</sup>${n.sym}</b>
    <table>${rows.map(([a, b]) => `<tr><td>${a}</td><td>${b}</td></tr>`).join("")}</table>
    <div class="small">* derived from AME2026 mass excesses; uncertainty without AME covariances. '#' = systematics.</div>
    <button id="addThis" class="small">Add a TRIUMF study for ${n.A}${n.sym}…</button>`;
  $("addThis").onclick = () => openMeas(`${n.A}${n.sym}`);
}

function wire() {
  window.addEventListener("resize", resize);
  let drag = null;
  cv.addEventListener("mousedown", (e) => { drag = { x: e.clientX, y: e.clientY, ox: S.view.ox, oy: S.view.oy, moved: false }; cv.classList.add("drag"); });
  window.addEventListener("mouseup", (e) => {
    if (drag && !drag.moved) { S.sel = hit(e); showInfo(S.sel); draw(); }
    drag = null; cv.classList.remove("drag");
  });
  window.addEventListener("mousemove", (e) => {
    if (drag) {
      const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
      if (Math.abs(dx) + Math.abs(dy) > 3) drag.moved = true;
      S.view.ox = drag.ox + dx; S.view.oy = drag.oy + dy; draw(); $("tip").hidden = true; return;
    }
    if (e.target !== cv) return;
    const n = hit(e), tip = $("tip");
    if (!n || S.view.scale >= LOD_DETAIL) { tip.hidden = true; return; }
    const r = cv.getBoundingClientRect();
    tip.textContent = `${n.A}${n.sym}  ${n.jpi}\n${n.hl || "T½ unknown"}\n${n.decays.slice(0, 3).join("\n")}`;
    tip.style.left = (e.clientX - r.left + 14) + "px"; tip.style.top = (e.clientY - r.top + 14) + "px"; tip.hidden = false;
  });
  cv.addEventListener("mouseleave", () => { $("tip").hidden = true; });
  cv.addEventListener("wheel", (e) => {
    e.preventDefault();
    const r = cv.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top;
    const k = Math.exp(-e.deltaY * 0.0015), s0 = S.view.scale, s1 = Math.min(400, Math.max(2, s0 * k));
    S.view.ox = mx - (mx - S.view.ox) * s1 / s0; S.view.oy = my - (my - S.view.oy) * s1 / s0; S.view.scale = s1;
    draw();
  }, { passive: false });
  $("fit").onclick = fit;
  $("overlay").onchange = () => setOverlayTypes($("overlay").checked ? S.meta.types.map(t => t.key) : []);
  $("pubsBtn").onclick = () => setPubs(!S.style.show_pubs);
  $("refOnly").onchange = async () => {
    S.style.refereed_only = $("refOnly").checked; saveStyle(); pickStripes(); await loadDeco(); draw();
  };
  $("shellsOn").onchange = async () => { S.style.show_shells = $("shellsOn").checked; saveStyle(); await loadDeco(); draw(); };
  $("pubsFit").onchange = async () => { S.style.pubs_fit = $("pubsFit").checked; saveStyle(); await loadDeco(); draw(); };
  $("brandOn").onchange = async () => { S.style.show_branding = $("brandOn").checked; saveStyle(); await loadDeco(); draw(); };
  for (const k of ["zmin", "zmax", "nmin", "nmax", "vmin", "vmax"]) $(k).onchange = async () => {
    await recolor(); if (k[0] !== "v") { await loadDeco(); fit(); }
  };
  $("est").onchange = () => { S.style.include_estimated = $("est").checked; saveStyle(); recolor(); };
  $("resetStyle").onclick = () => { localStorage.removeItem(STYLE_KEY); location.reload(); };
  for (const k of ["boxmm", "detail", "legendOn", "title"]) $(k).oninput = () => {
    S.style.box_mm = +$("boxmm").value; S.style.detail = +$("detail").value;
    S.style.show_legend = $("legendOn").checked; S.style.title = $("title").value; saveStyle();
  };
  $("dpi").oninput = sizeInfo;
  $("svgBtn").onclick = () => exportFile("svg");
  $("pngBtn").onclick = () => exportFile("png");
  $("editMeas").onclick = () => openMeas();
  $("addRow").onclick = () => addMeasRow({});
  $("saveMeas").onclick = saveMeas;
}

// ----------------------------------------------------------------- export --
function exportExtent() {
  const sel = S.nucs.filter(n => inRegion(n, S.region));
  const n0 = Math.min(...sel.map(n => n.N)), n1 = Math.max(...sel.map(n => n.N));
  const z0 = Math.min(...sel.map(n => n.Z)), z1 = Math.max(...sel.map(n => n.Z));
  return { nb: n1 - n0 + 1, zb: z1 - z0 + 1 };
}
function sizeInfo() {
  if (!S.nucs.length) return;
  const { nb, zb } = exportExtent(), mm = +$("boxmm").value || 10, dpi = +$("dpi").value || 150;
  const w = (nb + 2.5) * mm, h = (zb + 2.5) * mm;
  $("sizeInfo").textContent = `Chart about ${(w / 10).toFixed(0)} × ${(h / 10).toFixed(0)} cm plus legend; PNG about ${Math.round(w / 25.4 * dpi)} × ${Math.round(h / 25.4 * dpi)} px.`;
}

function download(blob, name) {
  const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = name;
  document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}

async function exportFile(kind) {
  const msg = $("exportMsg"); msg.textContent = "Rendering…";
  try {
    const st = { ...S.style };
    const body = { mode: S.mode, region: regionObj(), style: st,
      vmin: $("vmin").value === "" ? null : +$("vmin").value, vmax: $("vmax").value === "" ? null : +$("vmax").value };
    const svgText = await api("/api/export.svg", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    const name = `nuclide-chart-${S.mode}`;
    if (kind === "svg") {
      download(new Blob([svgText], { type: "image/svg+xml" }), name + ".svg");
      msg.textContent = `SVG saved (${(svgText.length / 1e6).toFixed(1)} MB, vector; data provenance in <metadata>).`;
      return;
    }
    const m = svgText.match(/width="([\d.]+)mm" height="([\d.]+)mm"/);
    const dpi = +$("dpi").value || 150, W = Math.round(+m[1] / 25.4 * dpi), H = Math.round(+m[2] / 25.4 * dpi);
    if (W > 16384 || H > 16384 || W * H > 2.6e8)
      throw new Error(`PNG would be ${W} × ${H} px, beyond the browser canvas limit. Lower the dpi or box size, or use the SVG.`);
    const img = new Image();
    const url = URL.createObjectURL(new Blob([svgText], { type: "image/svg+xml" }));
    await new Promise((ok, bad) => { img.onload = ok; img.onerror = () => bad(new Error("SVG could not be rasterised")); img.src = url; });
    const c = document.createElement("canvas"); c.width = W; c.height = H;
    const g = c.getContext("2d"); g.fillStyle = "#fff"; g.fillRect(0, 0, W, H); g.drawImage(img, 0, 0, W, H);
    URL.revokeObjectURL(url);
    const blob = await new Promise(ok => c.toBlob(ok, "image/png"));
    download(blob, `${name}-${dpi}dpi.png`);
    msg.textContent = `PNG saved (${W} × ${H} px at ${dpi} dpi).`;
  } catch (e) { msg.textContent = "Export failed: " + e.message; }
}

// ----------------------------------------------------------- measurements --
function addMeasRow(r) {
  const tr = document.createElement("tr");
  const opts = S.meta.types.map(t => `<option value="${t.key}"${t.key === r.type ? " selected" : ""}>${t.label}</option>`).join("");
  tr.innerHTML = `<td><input name="nuclide" placeholder="26Al"></td><td><select name="type">${opts}</select></td>
    <td><input name="facility"></td><td><input name="year"></td><td><input name="reference" placeholder="DOI / expt."></td>
    <td><input name="notes"></td><td><button type="button" title="Delete row">✕</button></td>`;
  for (const k of ["nuclide", "facility", "year", "reference", "notes"]) tr.querySelector(`[name=${k}]`).value = r[k] || "";
  tr.querySelector("button").onclick = () => tr.remove();
  $("measTable").tBodies[0].appendChild(tr);
  return tr;
}

function openMeas(prefill) {
  const tb = $("measTable").tBodies[0]; tb.innerHTML = ""; $("measErr").textContent = "";
  for (const r of S.rows) addMeasRow(r);
  if (prefill) { const tr = addMeasRow({ nuclide: prefill }); setTimeout(() => tr.querySelector("[name=type]").focus(), 0); }
  $("measDlg").showModal();
}

async function saveMeas() {
  const rows = [...$("measTable").tBodies[0].rows].map(tr => {
    const o = {}; for (const el of tr.querySelectorAll("[name]")) o[el.name] = el.value.trim(); return o;
  }).filter(r => r.nuclide);
  try {
    const res = await api("/api/measurements", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ rows }) });
    S.rows = res.rows; S.stripesAll = res.stripes; S.stripesRef = res.stripes_refereed; pickStripes();
    if (S.style.show_pubs) await loadDeco();
    $("measDlg").close(); draw(); showInfo(S.sel);
  } catch (e) { $("measErr").textContent = e.message.replaceAll("; ", "\n"); }
}

init().catch(e => { document.body.insertAdjacentHTML("afterbegin", `<div class="err">Failed to start: ${e.message}</div>`); });
