/* C.H.A.O.S. interface (Deliverable 4, Section 6). Talks only to the local server on 127.0.0.1. */
"use strict";

/* ------------------------------------------------------------------ session token */
const TOKEN = (() => {
  const m = location.hash.match(/t=([\w-]+)/);
  if (m) {
    sessionStorage.setItem("chaos_t", m[1]);
    history.replaceState(null, "", "/");
    return m[1];
  }
  return sessionStorage.getItem("chaos_t") || "";
})();

/* ------------------------------------------------------------------ icons (line icons, 24x24) */
const ICON_PATHS = {
  plus: '<path d="M5 12h14M12 5v14"/>',
  zap: '<path d="M4 14a1 1 0 0 1-.78-1.63l9.9-10.2a.5.5 0 0 1 .86.46l-1.92 6.02A1 1 0 0 0 13 10h7a1 1 0 0 1 .78 1.63l-9.9 10.2a.5.5 0 0 1-.86-.46l1.92-6.02A1 1 0 0 0 11 14z"/>',
  grid: '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/>',
  search: '<circle cx="11" cy="11" r="7.5"/><path d="m21 21-4.3-4.3"/>',
  chevUp: '<path d="m18 15-6-6-6 6"/>',
  chevDown: '<path d="m6 9 6 6 6-6"/>',
  chevLeft: '<path d="m15 18-6-6 6-6"/>',
  chevRight: '<path d="m9 18 6-6-6-6"/>',
  clock: '<circle cx="12" cy="12" r="9.5"/><path d="M12 7v5l3.5 2"/>',
  bell: '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/>',
  bars: '<path d="M18 20V10M12 20V4M6 20v-6"/>',
  book: '<path d="M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H20v20H6.5a2.5 2.5 0 0 1 0-5H20"/>',
  file: '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/>',
  fileText: '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4M10 9H8M16 13H8M16 17H8"/>',
  check: '<path d="M20 6 9 17l-5-5"/>',
  checkSquare: '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="m9 12 2 2 4-4"/>',
  overlay: '<rect x="3" y="3" width="18" height="18" rx="2"/><rect x="7.5" y="7.5" width="9" height="9" rx="1"/>',
  panel: '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M9 3v18"/>',
  settings: '<path d="M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z"/><circle cx="12" cy="12" r="3"/>',
  lock: '<rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>',
  mic: '<path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2M12 19v3"/>',
  monitor: '<rect x="2" y="3" width="20" height="14" rx="2"/><path d="M8 21h8M12 17v4"/>',
  wrench: '<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/>',
  keyboard: '<rect x="2" y="4" width="20" height="16" rx="2"/><path d="M6 8h.01M10 8h.01M14 8h.01M18 8h.01M8 12h.01M12 12h.01M16 12h.01M7 16h10"/>',
  cpu: '<rect x="4" y="4" width="16" height="16" rx="2"/><rect x="9" y="9" width="6" height="6" rx="1"/><path d="M15 2v2M15 20v2M2 15h2M2 9h2M20 15h2M20 9h2M9 2v2M9 20v2"/>',
  memory: '<rect x="2" y="7" width="20" height="10" rx="1.5"/><path d="M6 11v2M10 11v2M14 11v2M18 11v2"/>',
  battery: '<rect x="2" y="7" width="16" height="10" rx="2"/><path d="M22 11v2"/>',
  system: '<circle cx="6" cy="6" r="2.5"/><circle cx="18" cy="18" r="2.5"/><path d="M8.5 6H14a4 4 0 0 1 4 4v5.5M6 8.5V20"/>',
  activity: '<path d="M22 12h-4l-3 9L9 3l-3 9H2"/>',
  shield: '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/>',
  x: '<path d="M18 6 6 18M6 6l12 12"/>',
  arrowUp: '<path d="m5 12 7-7 7 7M12 19V5"/>',
  external: '<path d="M7 17 17 7M8 7h9v9"/>',
  code: '<path d="m16 18 6-6-6-6M8 6l-6 6 6 6"/>',
  alert: '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/><path d="M12 9v4M12 17h.01"/>',
  trash: '<path d="M3 6h18M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>',
  eye: '<path d="M2.06 12.35a1 1 0 0 1 0-.7 10.75 10.75 0 0 1 19.88 0 1 1 0 0 1 0 .7 10.75 10.75 0 0 1-19.88 0"/><circle cx="12" cy="12" r="3"/>',
  folder: '<path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z"/>',
  download: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M7 10l5 5 5-5M12 15V3"/>',
  refresh: '<path d="M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8M21 3v5h-5M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16M8 16H3v5"/>',
  play: '<path d="M6 3 20 12 6 21Z"/>',
  info: '<circle cx="12" cy="12" r="9.5"/><path d="M12 16v-4M12 8h.01"/>',
  brain: '<path d="M12 5a3 3 0 1 0-5.997.125 4 4 0 0 0-2.526 5.77 4 4 0 0 0 .556 6.588A4 4 0 1 0 12 18Z"/><path d="M12 5a3 3 0 1 1 5.997.125 4 4 0 0 1 2.526 5.77 4 4 0 0 1-.556 6.588A4 4 0 1 1 12 18Z"/>',
};
function icon(name, extra = "") {
  return `<svg class="i ${extra}" viewBox="0 0 24 24" aria-hidden="true">${ICON_PATHS[name] || ""}</svg>`;
}
function hydrateIcons(root = document) {
  root.querySelectorAll("[data-icon]").forEach((el) => { el.innerHTML = icon(el.dataset.icon); el.removeAttribute("data-icon"); });
}

/* ------------------------------------------------------------------ small helpers */
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
function el(html) {
  const t = document.createElement("template");
  t.innerHTML = html.trim();
  return t.content.firstElementChild;
}
function sleep(ms) { return new Promise((r) => setTimeout(r, ms)); }
function cap(s) { return String(s || "").charAt(0).toUpperCase() + String(s || "").slice(1); }
function fmtDay(iso) {
  if (!iso) return "";
  const d = new Date(iso.length <= 10 ? iso + "T00:00:00" : iso);
  return d.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}
function fmtStamp(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  return d.toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
}
function relFromNow(iso) {
  const ms = new Date(iso) - Date.now();
  const m = Math.round(ms / 60000);
  if (m <= 0) return "due";
  if (m < 60) return `in ${m} min`;
  const h = Math.round(m / 60);
  return h < 48 ? `in ${h} h` : `in ${Math.round(h / 24)} days`;
}
function highlight(text, q) {
  const safe = esc(text);
  if (!q) return safe;
  const re = new RegExp(q.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "ig");
  return safe.replace(re, (m) => `<mark>${m}</mark>`);
}
let toastTimer = null;
function toast(text) {
  const t = $("#toast");
  t.textContent = text;
  t.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.remove("show"), 3200);
}

/* ------------------------------------------------------------------ API */
class Locked extends Error {}
async function api(path, { method = "GET", body } = {}) {
  const res = await fetch(path, {
    method,
    headers: { "X-Chaos-Token": TOKEN, ...(body !== undefined ? { "Content-Type": "application/json" } : {}) },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (res.status === 423) { showLock(); throw new Locked("locked"); }
  if (res.status === 403) { toast("This window's session expired. Reopen C.H.A.O.S."); throw new Error("unauthorised"); }
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}
const get = (p) => api(p);
const post = (p, body = {}) => api(p, { method: "POST", body });
const put = (p, body = {}) => api(p, { method: "PUT", body });
const del = (p) => api(p, { method: "DELETE" });
function quiet(promise) { return promise.catch((e) => { if (!(e instanceof Locked)) console.warn(e); return null; }); }

/* ------------------------------------------------------------------ app state */
const S = {
  state: null,
  view: "chat",
  mode: "agent",
  booted: false,
  stats: null,
  busy: false,
  sessionDay: null,
  scanTarget: null,
  toolsOpen: true,
  settingsPane: "voice",
  lastScan: null,
  pull: null,
  scanCache: null,
};
const MODULE_NAMES = {
  search: "Search", brain: "Brain (memory)", timeline: "Timeline", reminders: "Reminders", calendar: "Calendar",
  compare: "Compare", analysis: "Local Analysis", library: "Library", notes: "Notes", tasks: "Tasks", habits: "Habits", overlay: "Overlay",
  sessions: "Recent sessions",
};
const PERSONA_EMOJI = { butler: "🤵", jarvis: "🤖", friday: "👩‍💼", professional: "🎓", wizard: "🧙", alfred: "🎩", casual: "😎", narrator: "📖", female: "👩", male: "👨" };

/* ------------------------------------------------------------------ websocket */
let ws = null;
function connect() {
  if (!TOKEN) return;
  ws = new WebSocket(`ws://${location.host}/ws?t=${encodeURIComponent(TOKEN)}`);
  ws.onmessage = (e) => { try { const m = JSON.parse(e.data); onEvent(m.type, m.data); } catch (err) { console.warn(err); } };
  ws.onclose = () => setTimeout(connect, 1500);
}

function onEvent(type, d) {
  switch (type) {
    case "boot": updateSplash(d); if (S.state) S.state.boot = d; break;
    case "stats": updateStats(d); break;
    case "reply": addReply(d); break;
    case "heard": if (!S.locked) { ensureChat(); addMessage("me", d.text, { time: d.time, meta: d.lang === "ur" ? "Heard in Urdu" : "Heard by voice" }); showTyping(true); } break;
    case "busy": S.busy = d; if (!d) { S.stream = ""; showTyping(false); } break;
    case "voice_state": updateVoiceHint(d); break;
    case "listening": if (S.state) S.state.listening = d; renderListening(); break;
    case "toggle": if (S.state) { S.state[d.name] = d.on; renderToggles(); } break;
    case "persona": if (S.state) { S.state.persona = d.key; S.state.persona_voice = d.voice; renderPersona(); } break;
    case "ollama": if (S.state) { S.state.ollama_ok = d.ok; S.state.models = d.models || []; if (d.model) S.state.model = d.model; renderEngine(); } break;
    case "banner": renderBanner(d); break;
    case "banner_clear": $(`.banner[data-kind="${d}"]`)?.remove(); break;
    case "toast": toast(d); break;
    case "locked": d ? showLock() : hideLock(); break;
    case "open": openFromChat(d); break;
    case "stream": addStream(d); break;
    case "confirm": showConfirm(d); break;
    case "confirm_closed": if (S.gate === d) { S.gate = null; closeModal(); } break;
    case "internet_request": showInternetRequest(d); break;
    case "internet_closed": if (S.gate === d) { S.gate = null; closeModal(); } break;
    case "internet": if (S.state) { S.state.internet = d; S.state.offline = !d; renderToggles(); renderLanding(); if ($("#settings-pane")) renderSettingsPane(); } break;
    case "redlines": if (S.state) { S.state.redlines = d; if ($("#settings-pane")) renderSettingsPane(); } break;
    case "history_cleared": newChat(); break;
    case "gesture": toast(`Gesture: ${d}`); break;
    case "alert": if (S.state) S.state.last_alert = d; VIEWS.analysis.update?.(); break;
    case "scan_stage": scanStage(d); break;
    case "scan_done": scanDone(d); break;
    case "pull": S.pull = d; renderPull(); break;
    case "refresh": refreshCurrent(); break;
    case "exit": toast("Shutting down. Goodbye."); break;
  }
}

/* ------------------------------------------------------------------ Screen 1: splash */
let splashShownAt = Date.now();
function updateSplash(b) {
  if (!b) return;
  $("#splash-fill").style.width = Math.max(5, Math.round(b.progress * 100)) + "%";
  $("#splash-status").textContent = b.stage;
}
async function finishSplash() {
  const wait = Math.max(0, 1500 - (Date.now() - splashShownAt));
  await sleep(wait);
  $("#splash").classList.add("fade");
  setTimeout(() => $("#splash").hidden = true, 500);
}

/* ------------------------------------------------------------------ Screen 2: lock */
function showLock() {
  S.locked = true;
  $("#lock").hidden = false;
  closeModal();
  setTimeout(() => $("#pin").focus(), 60);
}
async function hideLock() {
  if (!S.locked) return;
  S.locked = false;
  $("#lock").hidden = true;
  $("#lock-error").textContent = "";
  await loadState();
  renderAll();
}
let lockCountdown = null;
async function submitPin(e) {
  e.preventDefault();
  const pin = $("#pin").value.trim();
  $("#pin").value = "";
  if (!pin) return;
  const r = await quiet(post("/api/unlock", { pin }));
  if (!r) return;
  if (r.ok) { await hideLock(); return; }
  $("#lock-error").textContent = r.error;
  if (r.wait) startLockCountdown(r.wait);
}
function startLockCountdown(sec) {
  const btn = $(".lock-btn");
  btn.disabled = true;
  clearInterval(lockCountdown);
  let left = sec;
  lockCountdown = setInterval(() => {
    left -= 1;
    $("#lock-error").textContent = left > 0 ? `Too many attempts. Try again in ${left} s.` : "";
    if (left <= 0) { clearInterval(lockCountdown); btn.disabled = false; $("#pin").focus(); }
  }, 1000);
}
async function lockNow() {
  if (!S.state?.has_pin) {
    toast("Set a PIN first (Settings → System).");
    openSettings("system");
    return;
  }
  await quiet(post("/api/lock"));
  showLock();
}

/* ------------------------------------------------------------------ state + chrome */
async function loadState() {
  S.state = await get("/api/state");
  return S.state;
}
function applyAppearance() {
  const a = S.state?.appearance || {};
  document.documentElement.dataset.accent = a.accent || "violet";
  document.documentElement.dataset.text = a.text || "default";
  document.documentElement.dataset.motion = a.motion === false ? "off" : "on";
}
function initials(name) {
  const parts = String(name || "").trim().split(/\s+/).filter(Boolean);
  return ((parts[0]?.[0] || "M") + (parts[1]?.[0] || parts[0]?.[1] || "E")).toUpperCase();
}
function renderAll() {
  applyAppearance();
  $("#user-name").textContent = S.state.user;
  $("#avatar").textContent = initials(S.state.user);
  renderNav();
  renderEngine();
  renderListening();
  (S.state.banners || []).forEach(renderBanner);
  showView(S.view, { keepSession: true });
}

function renderBanner(b) {
  if (!b) return;
  $(`.banner[data-kind="${b.kind}"]`)?.remove();
  const node = el(`<div class="banner ${b.tone}" data-kind="${b.kind}">
      ${icon(b.tone === "info" ? "info" : "alert")}<span class="txt">${esc(b.text)}</span>
      ${(b.actions || []).map((a) => `<button class="act" data-banner-act="${a.action}">${esc(a.label)}</button>`).join("")}
      <button class="x icon-btn" title="Dismiss">${icon("x")}</button></div>`);
  node.querySelector(".x").onclick = () => node.remove();
  node.querySelectorAll("[data-banner-act]").forEach((btn) => btn.onclick = () => bannerAction(btn.dataset.bannerAct, node));
  $("#banners").append(node);
  if (b.tone === "info") setTimeout(() => node.remove(), 9000);
}
function bannerAction(a, node) {
  if (a === "type_mode") { setListening(false); node.remove(); showView("chat"); }
  else if (a === "start_ollama") { node.remove(); quiet(post("/api/ollama/start")); }
  else if (a === "get_ollama") quiet(post("/api/open", { target: "ollama_download" }));
  else if (a === "open_benchmark") openSettings("benchmark");
  else if (a === "pull_model") quiet(post("/api/ollama/pull", { name: "llama3.2" }));
}

function updateStats(d) {
  S.stats = d;
  $("#st-cpu").textContent = d.cpu;
  $("#st-ram").textContent = d.ram;
  if (d.battery) {
    $("#st-bat-wrap").hidden = false;
    $("#st-bat").textContent = `${d.battery.percent}%${d.battery.plugged ? " (AC Plugged)" : ""}`;
  } else {
    $("#st-bat-wrap").hidden = true;
  }
  if (S.state) {
    S.state.ollama_ok = d.ollama_ok;
    S.state.listening = d.listening;
    S.state.mic_ok = d.mic_ok;
    S.state.pomodoro = d.pomodoro;
  }
  renderCore();
  renderListening();
  updateVoiceHint(d.voice_state);
  if (S.view === "desktop") VIEWS.desktop.tick?.(d);
}
function renderCore() {
  const core = $("#st-core");
  if (!S.state) return;
  if (!S.state.ollama_enabled) { core.className = "core warn"; core.textContent = "AI Brain Off"; }
  else if (S.state.ollama_ok) { core.className = S.state.internet ? "core warn" : "core"; core.textContent = S.state.internet ? "Local Core (Internet on)" : "Local Core (Offline)"; }
  else { core.className = "core bad"; core.textContent = "AI Core Not Running"; }
}

/* ------------------------------------------------------------------ sidebar */
function navItem(view, label, ic, { dot, cls = "", act } = {}) {
  const lead = dot ? `<i class="dot" style="background:${dot}"></i>` : icon(ic);
  const attr = act ? `data-act="${act}"` : `data-view="${view}"`;
  return `<button class="nav ${cls}" ${attr}>${lead}<span>${label}</span></button>`;
}
function renderNav() {
  const m = S.state.modules || {};
  const on = (k) => m[k] !== false;
  const html = [
    navItem(null, "New Chat", "plus", { cls: "accent", act: "new-chat" }),
    navItem(null, "Command Hub", "zap", { cls: "hub", act: "hub" }),
    navItem("desktop", "Desktop View", "grid"),
    on("search") ? navItem("search", "Search", "search") : "",
    `<button class="nav ${S.toolsOpen ? "" : "closed"}" data-act="tools"><i class="dot" style="background:var(--accent)"></i><span>Tools</span>${icon("chevUp", "chev")}</button>`,
    `<div class="tools" ${S.toolsOpen ? "" : "hidden"}>
      ${toolRow("Voice Synthesis", "voice_mode")}
      ${toolRow("Ollama Brain", "ollama_enabled")}
      ${toolRow("True Sight", "watcher", "Proactive True Sight watcher: checks the screen for errors every 10 s")}
      ${toolRow("Gestures", "gestures", "Control the mouse with your hand. Uses the webcam; the picture stays on this PC")}
    </div>`,
    on("brain") ? navItem("brain", "Brain", null, { dot: "var(--green)" }) : "",
    on("timeline") ? navItem("timeline", "Timeline", "clock") : "",
    on("reminders") ? navItem("reminders", "Reminders", "bell") : "",
    on("calendar") ? navItem("calendar", "Calendar", null, { dot: "var(--blue)" }) : "",
    on("compare") ? navItem("compare", "Compare", "bars") : "",
    on("analysis") ? navItem("analysis", "Local Analysis", null, { dot: "var(--yellow)" }) : "",
    on("library") ? navItem("library", "Library", "book") : "",
    on("notes") ? navItem("notes", "Notes", "file") : "",
    on("tasks") ? navItem("tasks", "Tasks", "checkSquare") : "",
    on("habits") ? navItem("habits", "Habits", "activity") : "",
    on("overlay") ? navItem("overlay", "Overlay", "overlay") : "",
    on("sessions") ? `<div class="side-sep"></div><div class="side-label">Recent sessions</div><div id="sessions"></div>` : "",
  ].join("");
  $("#nav").innerHTML = html;
  renderToggles();
  markActiveNav();
  if (on("sessions")) loadSessions();
}
function toolRow(label, key, title = "") {
  return `<div class="tool" title="${esc(title)}"><span>${label}</span><button class="switch" data-toggle="${key}" role="switch" aria-label="${label}"></button></div>`;
}
function renderToggles() {
  if (!S.state) return;
  $$("[data-toggle]").forEach((b) => {
    const on = !!S.state[b.dataset.toggle];
    b.classList.toggle("on", on);
    b.setAttribute("aria-checked", on);
  });
  renderCore();
}
function markActiveNav() {
  $$("#nav .nav[data-view]").forEach((b) => b.classList.toggle("active", b.dataset.view === S.view && !(S.view === "chat")));
  $$("#sessions .session").forEach((b) => b.classList.toggle("active", S.view === "chat" && b.dataset.session === String(S.sessionId)));
}
async function loadSessions() {
  const box = $("#sessions");
  if (!box) return;
  const rows = await quiet(get("/api/sessions"));
  if (!rows) return;
  box.innerHTML = rows.length ? rows.slice(0, 8).map((r) =>
    `<button class="session" data-session="${r.id}" title="${esc(r.title)}"><b>${esc(r.title)}</b><span>${r.day}</span></button>`).join("")
    : `<div class="faint small" style="padding:2px 9px">No conversations yet.</div>`;
  markActiveNav();
}
async function toggle(name, on) {
  const r = await quiet(post("/api/toggle", { name, on }));
  if (r && S.state) { S.state[name] = r.on; renderToggles(); if (name === "internet" || name === "neural_voices") { renderLanding(); if ($("#settings-pane")) renderSettingsPane(); } }
  if (name === "watcher" && r) toast(r.on ? "True Sight watcher on: checks for errors every 10 s" : "True Sight watcher off");
}
async function setListening(on) {
  const r = await quiet(post("/api/listening", { on }));
  if (r && S.state) { S.state.listening = r.listening; renderListening(); }
  toast(on ? "Voice mode: listening" : "Type mode: microphone off");
}

/* ------------------------------------------------------------------ views */
const VIEWS = {};
const TITLES = {
  chat: "C.H.A.O.S. Chat", desktop: "Desktop View", search: "Search", brain: "Brain", timeline: "Timeline",
  reminders: "Reminders", calendar: "Calendar", compare: "Compare", analysis: "Local Analysis", library: "Library",
  notes: "Notes", tasks: "Tasks", habits: "Habits", overlay: "Overlay Modes",
};
function showView(name, opts = {}) {
  if (!VIEWS[name]) name = "chat";
  if (VIEWS[S.view]?.leave) VIEWS[S.view].leave();
  S.view = name;
  let node = $(`#view-${name}`);
  if (!node) {
    node = el(`<section class="view" id="view-${name}"></section>`);
    $("#views").append(node);
    VIEWS[name].init?.(node);
  }
  $$("#views > .view").forEach((v) => v.hidden = v !== node);
  $("#bar-title").textContent = name === "chat" && S.sessionId ? `C.H.A.O.S. Chat · ${fmtDay(S.sessionDay)}` : TITLES[name];
  markActiveNav();
  VIEWS[name].show?.(node, opts);
}
function refreshCurrent() {
  if (S.locked || !S.state) return;
  const v = VIEWS[S.view];
  if (v?.refresh) v.refresh($(`#view-${S.view}`));
  if (S.view === "chat") loadSessions();
}

/* ---------- Command Hub definition (Screen 5, also the landing palette of Screen 3) */
const HUB = [
  { sec: "Input Modes & Controls", em: "⌨️", cols: 3, items: [
    { em: "🎙️", t: "Voice Mode", s: "'voice mode' - Mic active", run: () => setListening(true), on: () => S.state?.listening },
    { em: "⌨️", t: "Type Mode", s: "'type mode' - Keyboard input", run: () => setListening(false), on: () => S.state && !S.state.listening },
    { em: "⚙️", t: "Settings Menu", s: "'menu' - Models & voice", run: () => openSettings() },
  ] },
  { sec: "Voice / Personality ('switch to ...')", em: "🎤", chips: true },
  { sec: "Smart Features", em: "🧠", cols: 4, items: [
    { em: "📋", t: "Summarize Clipboard", s: "'summarize clipboard'", run: () => sendText("summarize clipboard") },
    { em: "💻", t: "Explain Code", s: "'explain this code' (clipboard)", run: () => sendText("explain this code") },
    { em: "👁️", t: "Scan Screen", s: "'scan screen' (Windows OCR)", run: () => startScan("chat") },
    { em: "🧠", t: "Recall Memory", s: "'remember my X is Y'", run: () => prefill("remember my ") },
  ] },
  { sec: "Productivity", em: "⚡", cols: 4, items: [
    { em: "⏱️", t: "Start Pomodoro", s: "'start pomodoro' (25/5 min)", run: startPomodoro },
    { em: "🔑", t: "Generate Password", s: "'generate password' (local)", run: () => sendText("generate password") },
    { em: "🎥", t: "Record Screen", s: "'record my screen'", run: () => sendText("record my screen") },
    { em: "✅", t: "Task Queue", s: "'my tasks' (Offline list)", run: () => showView("tasks") },
  ] },
  { sec: "System Commands", em: "🖥️", cols: 4, items: [
    { em: "📊", t: "System Health", s: "'system health'", run: () => sendText("system health") },
    { em: "😄", t: "Tell a Joke", s: "'tell me a joke'", run: () => sendText("tell me a joke") },
    { em: "🗑️", t: "Empty Trash", s: "'empty recycle bin'", run: () => sendText("empty recycle bin") },
    { em: "🧹", t: "Clean Temp Files", s: "'clear temp files'", run: () => sendText("clear temp files") },
  ] },
];
const HUB_PERSONAS = ["butler", "jarvis", "friday", "professional", "wizard"];
function hubHTML() {
  return HUB.map((g, gi) => {
    const head = `<div class="hub-sec"><span>${g.em}</span>${esc(g.sec)}</div>`;
    if (g.chips) {
      const chips = HUB_PERSONAS.map((p) => `<button class="chip ${S.state?.persona === p ? "on" : ""}" data-persona="${p}">${PERSONA_EMOJI[p] || "🎙️"} ${cap(p)}</button>`).join("");
      return head + `<div class="chips">${chips}<button class="chip ${S.state?.wake_word ? "on" : ""}" data-hub-wake>⚡ 'Hey CHAOS' Wake Word</button></div>`;
    }
    return head + `<div class="hub-row c${g.cols}">` + g.items.map((it, ii) =>
      `<button class="hub-card ${it.on && it.on() ? "on" : ""}" data-hub="${gi}.${ii}"><span class="em">${it.em}</span><span><b>${esc(it.t)}</b><small>${esc(it.s)}</small></span></button>`).join("") + "</div>";
  }).join("");
}
function bindHub(root, after) {
  root.querySelectorAll("[data-hub]").forEach((b) => b.onclick = () => {
    const [gi, ii] = b.dataset.hub.split(".").map(Number);
    after?.();
    HUB[gi].items[ii].run();
  });
  root.querySelectorAll("[data-persona]").forEach((b) => b.onclick = () => { after?.(); setPersona(b.dataset.persona); });
  root.querySelector("[data-hub-wake]")?.addEventListener("click", () => { after?.(); toggle("wake_word", !S.state.wake_word).then(() => toast(S.state.wake_word ? "Wake word on: say 'Hey CHAOS'" : "Wake word off")); });
}
async function setPersona(key, sample = true) {
  const r = await quiet(post("/api/persona", { key, sample }));
  if (r?.ok) toast(`Voice persona: ${cap(key)} (Windows SAPI5, offline)`);
}
async function startPomodoro() {
  const r = await quiet(post("/api/pomodoro", { action: "start" }));
  if (r) toast(r.message);
}

/* ---------- chat (Screens 3 and 4) */
VIEWS.chat = {
  init(node) {
    node.innerHTML = `
      <div id="chat-scroll">
        <div class="landing" id="landing"></div>
        <div class="msgs" id="msgs"></div>
      </div>
      <div class="composer-wrap">
        <div class="composer">
          <textarea id="prompt" rows="1" placeholder="Message C.H.A.O.S. ..." aria-label="Message"></textarea>
          <div class="composer-tools">
            <button class="icon-btn" data-act="hub" title="Command Hub (Ctrl+K)">${icon("chevUp")}</button>
            <button class="icon-btn" data-view="search" title="Search history">${icon("search")}</button>
            <button class="icon-btn" id="mic-btn" title="Voice mode (Win+Shift+C)">${icon("mic")}</button>
            <button class="icon-btn" id="scan-btn" title="Scan screen with True Sight">${icon("eye")}</button>
            <button class="icon-btn" id="file-btn" title="Explain a file or picture (stays on this PC)">${icon("file")}</button><input type="file" id="file-in" hidden>
            <div class="seg" role="tablist">
              <button data-mode="agent" title="Agent: runs commands on this PC, then the local AI">Agent</button>
              <button data-mode="chat" title="Chat: talk to the local AI only">Chat</button>
            </div>
            <label class="model-pick" title="Local model (Ollama)"><span id="model-label">Select model</span>${icon("external")}<select id="model-select"></select></label>
            <button class="send" id="send-btn" title="Send (Enter)">${icon("arrowUp")}</button>
          </div>
        </div>
        <div class="voice-hint" id="voice-hint"></div>
      </div>`;
    const prompt = $("#prompt");
    prompt.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendPrompt(); }
    });
    prompt.addEventListener("input", () => { autoGrow(prompt); $("#send-btn").classList.toggle("ready", !!prompt.value.trim()); });
    $("#send-btn").onclick = sendPrompt;
    $("#mic-btn").onclick = () => setListening(!S.state.listening);
    $("#scan-btn").onclick = () => startScan("chat");
    $("#file-btn").onclick = () => $("#file-in").click();
    $("#file-in").onchange = (e) => { analyzeFile(e.target.files[0]); e.target.value = ""; };
    node.addEventListener("dragover", (e) => { if (e.dataTransfer?.types?.includes("Files")) { e.preventDefault(); node.classList.add("drop"); } });
    node.addEventListener("dragleave", (e) => { if (!node.contains(e.relatedTarget)) node.classList.remove("drop"); });
    node.addEventListener("drop", (e) => { e.preventDefault(); node.classList.remove("drop"); analyzeFile(e.dataTransfer.files[0]); });
    $$("[data-mode]", node).forEach((b) => b.onclick = () => { S.mode = b.dataset.mode; renderMode(); toast(S.mode === "chat" ? "Chat mode: local AI only" : "Agent mode: commands + local AI"); });
    $("#model-select").onchange = async (e) => {
      const r = await quiet(post("/api/model", { name: e.target.value }));
      if (r?.ok) toast(`AI model: ${e.target.value}`); else if (r) toast(r.error);
    };
    renderMode();
    renderLanding();
    renderEngine();
  },
  show(node, opts) {
    if (!opts.keepSession && opts.day === undefined) { /* keep whatever is on screen */ }
    renderLanding();
    setTimeout(() => $("#prompt")?.focus(), 30);
  },
};
function autoGrow(t) { t.style.height = "auto"; t.style.height = Math.min(160, t.scrollHeight) + "px"; }
function renderMode() { $$("[data-mode]").forEach((b) => b.classList.toggle("on", b.dataset.mode === S.mode)); }
function renderLanding() {
  const land = $("#landing");
  if (!land || !S.state) return;
  const hasMsgs = $("#msgs").children.length > 0;
  land.hidden = hasMsgs;
  if (hasMsgs) return;
  const st = S.state;
  const pv = st.persona_voice || {};
  land.innerHTML = `
    <div class="logo-big" aria-hidden="true"></div>
    <h1>C.H.A.O.S.</h1>
    <div class="tag">Command Handling AI Operations Software</div>
    <div class="desc">${st.internet ? "Local-First" : "100% Offline"} Desktop Assistant • Multilingual Whisper Base STT • ${esc(prettyModel(st.model))} Local Core</div>
    <div class="pills">
      <span class="engine-pill"><i class="d"></i>Whisper STT: <b>${esc(st.whisper)}</b></span>
      <span class="engine-pill"><i class="d ${st.ollama_ok ? "" : "bad"}"></i>AI Core: <b>${esc(st.model)} (${st.ollama_ok ? "Local" : "Not running"})</b></span>
      <span class="engine-pill"><i class="d ${st.neural_voices && st.internet ? "bad" : ""}"></i>Speech: <b>${st.neural_voices && st.internet ? "Microsoft neural (Online)" : "Windows SAPI5 (Offline)"}</b></span>
      <span class="engine-pill persona">🎤 Persona: <b>Windows SAPI5 - ${esc(cap(st.persona))} (Offline)</b></span>
    </div>
    <div class="hubgrid">${hubHTML()}</div>`;
  land.title = pv.voice ? `Persona speaks with ${pv.voice}` : "";
  bindHub(land);
}
function prettyModel(m) {
  const s = String(m || "").toLowerCase();
  if (s.startsWith("llama3.2:1b")) return "LLaMA 3.2 1B";
  if (s.startsWith("llama3.2")) return "LLaMA 3.2 3B";
  if (s.startsWith("llama3.1")) return "LLaMA 3.1 8B";
  if (s.startsWith("llama3")) return "LLaMA 3 8B";
  if (s.startsWith("mistral")) return "Mistral 7B";
  return m || "local model";
}
function renderEngine() {
  if (!S.state) return;
  const sel = $("#model-select");
  if (sel) {
    const models = S.state.models?.length ? S.state.models : [S.state.model];
    sel.innerHTML = models.map((m) => `<option ${m === S.state.model ? "selected" : ""}>${esc(m)}</option>`).join("");
    $("#model-label").textContent = S.state.ollama_ok ? S.state.model : "Select model";
  }
  renderCore();
  if (S.view === "chat") renderLanding();
}
function renderPersona() { if (S.view === "chat") renderLanding(); if ($("#settings-pane")) renderSettingsPane(); }
function renderListening() {
  const b = $("#mic-btn");
  if (!b || !S.state) return;
  b.classList.toggle("on", !!S.state.listening);
  b.title = S.state.listening ? "Voice mode is on: click for type mode" : "Voice mode (Win+Shift+C)";
}
function updateVoiceHint(state) {
  const h = $("#voice-hint");
  if (!h || !S.state) return;
  const mb = $("#mic-btn");
  mb?.classList.toggle("listening", S.state.listening && state === "listening");
  if (!S.state.listening) { h.textContent = "Type mode · Enter to send · Shift+Enter for a new line"; return; }
  if (S.state.mic_ok === false) { h.textContent = "No microphone found · type instead"; return; }
  h.textContent = { listening: "Listening... speak now (English or Urdu)", busy: "Working on it...", speaking: "Speaking...", idle: "Voice mode on" }[state] || "Voice mode on";
}
function ensureChat() { if (S.view !== "chat") showView("chat"); }
function prefill(text) {
  ensureChat();
  const p = $("#prompt");
  p.value = text;
  p.focus();
  p.setSelectionRange(text.length, text.length);
  $("#send-btn").classList.add("ready");
}
function sendPrompt() {
  const p = $("#prompt");
  const text = p.value.trim();
  if (!text) return;
  p.value = "";
  autoGrow(p);
  $("#send-btn").classList.remove("ready");
  sendText(text);
}
async function sendText(text) {
  ensureChat();
  addMessage("me", text, { time: nowHM() });
  showTyping(true);
  const r = await quiet(post("/api/send", { text, mode: S.mode }));
  if (r?.handled === "ui") showTyping(false);
  if (!r) showTyping(false);
}
function nowHM() { return new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }); }
function addMessage(who, text, { time, meta, old } = {}) {
  const msgs = $("#msgs");
  if (!msgs) return;
  const node = el(`<div class="msg ${who === "me" ? "me" : "ai"} ${old ? "old" : ""}"><div class="msg-in">
      <div class="who">${who === "me" ? "U" : "<i></i>"}</div>
      <div class="grow"><div class="msg-name">${who === "me" ? "You" : "C.H.A.O.S."}${time ? `<span class="t">${esc(time)}</span>` : ""}</div>
      <div class="msg-body">${esc(text)}</div>${meta ? `<div class="msg-meta">${esc(meta)}</div>` : ""}</div></div></div>`);
  const typing = $("#typing-row");
  if (typing) msgs.insertBefore(node, typing); else msgs.append(node);
  while (msgs.children.length > 300) msgs.firstElementChild.remove();
  renderLanding();
  scrollChat();
}
/* The AI's answer appears while it is being written; the finished reply replaces it. */
function addStream(piece) {
  if (S.locked) return;
  S.stream = (S.stream || "") + piece;
  if (!$("#typing-row")) showTyping(true);
  const box = $("#typing-text");
  if (!box) return;
  const text = S.stream.replace(/\[CMD:\w*\]?/g, "");
  if (!text.trim()) return;
  box.className = "msg-body";
  box.textContent = text;
  const sc = $("#chat-scroll");
  if (sc && sc.scrollHeight - sc.scrollTop - sc.clientHeight < 160) scrollChat();
}
function addReply(d) {
  if (S.locked) return;
  S.stream = "";
  if (S.view !== "chat") {
    // Replies while another page is open still go to the chat; show a short toast too
    toast(d.text.length > 90 ? d.text.slice(0, 88) + "..." : d.text);
  }
  showTyping(false);
  addMessage("ai", d.text, { time: d.time, meta: d.elapsed != null ? (d.elapsed < 0.1 ? "< 0.1 s" : `${d.elapsed.toFixed(1)} s`) : null });
  if (S.busy) showTyping(true);
}
function showTyping(on) {
  const msgs = $("#msgs");
  if (!msgs) return;
  $("#typing-row")?.remove();
  if (on) {
    msgs.append(el(`<div class="msg ai" id="typing-row"><div class="msg-in"><div class="who"><i></i></div><div class="grow"><div class="msg-name">C.H.A.O.S.</div><div class="typing" id="typing-text"><i></i><i></i><i></i></div></div></div></div>`));
    scrollChat();
  }
}
function scrollChat() { const s = $("#chat-scroll"); if (s) s.scrollTop = s.scrollHeight; }
function newChat() {
  S.sessionId = null;
  S.stream = "";
  quiet(post("/api/sessions/open", { id: null }));
  showView("chat");
  $("#msgs").innerHTML = "";
  $("#bar-title").textContent = TITLES.chat;
  renderLanding();
  markActiveNav();
  $("#prompt")?.focus();
}
async function openSession(id) {
  const r = await quiet(post("/api/sessions/open", { id: Number(id) }));
  if (!r?.ok) { toast("That conversation is no longer stored."); loadSessions(); return; }
  S.sessionId = Number(id);
  S.sessionDay = r.messages[0]?.timestamp;
  S.stream = "";
  showView("chat");
  $("#msgs").innerHTML = "";
  r.messages.forEach((m) => addMessage(m.role === "user" ? "me" : "ai", m.content, { time: m.timestamp.slice(11, 16), old: true }));
  $("#msgs").append(el(`<div class="divider">—— ${esc(fmtDay(S.sessionDay))} · ${r.messages.length} messages · new messages continue this conversation ——</div>`));
  markActiveNav();
  scrollChat();
}

/* ---------- files: read by the local server in memory, up to 10 MB, never kept */
async function analyzeFile(file) {
  if (!file) return;
  ensureChat();
  const p = $("#prompt");
  const question = p.value.trim();
  p.value = "";
  autoGrow(p);
  addMessage("me", `${question ? question + "\n" : ""}📎 ${file.name}`, { time: nowHM() });
  if (file.size > 10 * 1024 * 1024) { addMessage("ai", "That file is over 10 MB, so I didn't read it.", { time: nowHM() }); return; }
  showTyping(true);
  let r = null;
  try {
    const res = await fetch(`/api/analyze_file?name=${encodeURIComponent(file.name)}&question=${encodeURIComponent(question)}`,
      { method: "POST", headers: { "X-Chaos-Token": TOKEN, "Content-Type": "application/octet-stream" }, body: file });
    if (res.status === 423) { showLock(); return; }
    r = await res.json();
  } catch (e) { console.warn(e); }
  showTyping(false);
  addMessage("ai", r?.ok ? r.answer : r?.error || "I couldn't read that file.", { time: nowHM(),
    meta: r?.ok ? `Read on this PC, not stored · ${r.seconds} s${r.cut ? " · long file: only the first part was used" : ""}` : null });
  loadSessions();
}

/* ---------- True Sight scans (chat or Local Analysis) */
async function startScan(target, question = "") {
  if (target === "chat") {
    ensureChat();
    addMessage("me", question || "Scan my screen with True Sight.", { time: nowHM() });
    showTyping(true);
  }
  S.scanTarget = target;
  const hide = target === "chat" ? true : ($("#ts-hide")?.checked ?? true);
  if (target === "analysis") VIEWS.analysis.busy(true);
  const r = await quiet(post("/api/truesight/scan", { question, hide }));
  if (!r || !r.ok) {
    if (r) toast(r.error);
    if (target === "chat") showTyping(false);
    if (target === "analysis") VIEWS.analysis.busy(false);
  }
}
function scanStage(text) {
  if (S.scanTarget === "analysis") { const a = $("#ts-answer"); if (a) { a.textContent = text; a.classList.add("muted"); } }
}
function scanDone(d) {
  S.lastScan = d;
  if (S.scanTarget === "chat") {
    showTyping(false);
    const meta = d.total ? `True Sight · Windows.Media.Ocr ${d.ocr.toFixed(1)} s + ${d.model} ${d.llm.toFixed(1)} s = ${d.total.toFixed(1)} s (target 5 s) · screenshot deleted` : null;
    addMessage("ai", d.answer, { time: nowHM(), meta });
  }
  VIEWS.analysis.done?.(d);
  S.scanTarget = null;
}

/* ---------- Desktop View: live NFR metrics */
VIEWS.desktop = {
  init(node) {
    node.innerHTML = `<div class="page" style="max-width:860px">
      <div class="page-head"><div><h1>Desktop View</h1><p>Live measurements on this PC against the Deliverable 3 targets.</p></div>
      <button class="btn sm" id="dv-refresh">${icon("refresh")} Refresh</button></div>
      <div class="kpis" id="dv-kpis"></div>
      <div class="dash-grid">
        <div class="card dash-card"><h4>Response times, last 20 commands</h4><svg class="chart" id="dv-chart"></svg></div>
        <div class="card dash-card"><h4>PC health</h4><div class="health" id="dv-health"></div></div>
      </div>
      <div class="dash-grid">
        <div class="card dash-card"><h4>Activity log</h4><div class="log selectable" id="dv-log"></div></div>
        <div class="card dash-card"><h4>Focus &amp; reminders</h4><div id="dv-focus"></div></div>
      </div></div>`;
    $("#dv-refresh").onclick = () => this.refresh();
  },
  show() { this.refresh(); clearInterval(this.timer); this.timer = setInterval(() => this.refresh(), 5000); },
  leave() { clearInterval(this.timer); },
  async refresh() {
    const [m, log] = await Promise.all([quiet(get("/api/metrics")), quiet(get("/api/timeline?limit=60"))]);
    if (!m) return;
    const k = [
      { k: "C.H.A.O.S. process RAM", v: `${m.chaos_mb} MB`, frac: m.chaos_mb / m.ram_limit, ok: m.chaos_mb <= m.ram_limit, t: `limit ${m.ram_limit} MB (NFR-04) · Ollama runs separately` },
      { k: "Command response, last 20 avg", v: m.avg_response != null ? `${m.avg_response} s` : "no data yet", frac: (m.avg_response || 0) / 2, ok: m.avg_response == null || m.avg_response <= 2, t: "target 2 s (NFR-01)" },
      { k: "True Sight, last scan", v: m.true_sight != null ? `${m.true_sight} s` : "no scan yet", frac: (m.true_sight || 0) / 5, ok: m.true_sight == null || m.true_sight <= 5, t: "target 5 s (NFR-02)" },
    ];
    $("#dv-kpis").innerHTML = k.map((x) => `<div class="card kpi"><div class="k">${x.k}</div><div class="v">${x.v}</div>
      <div class="progress"><i style="width:${Math.min(100, x.frac * 100)}%;background:${x.ok ? "var(--accent)" : "var(--red)"}"></i></div>
      <div class="t ${x.ok ? "" : "bad"}">${x.t} · ${x.ok ? "within" : "over"}</div></div>`).join("");
    drawChart($("#dv-chart"), m.response_times);
    const b = m.battery ? `${m.battery.percent}%${m.battery.plugged ? ", charging" : ""}` : "n/a";
    $("#dv-health").innerHTML = `<div><span>CPU</span>${m.cpu}%</div><div><span>RAM</span>${m.ram_percent}% of ${m.ram_total_gb} GB</div>
      <div><span>Disk</span>${m.disk_percent}% used</div><div><span>Battery</span>${b}</div>
      <div><span>Database</span>${m.db_kb} KB</div><div><span>Stored</span>${m.counts.messages} msgs · ${m.counts.notes} notes · ${m.counts.tasks} tasks · ${m.counts.facts} facts</div>`;
    if (log) $("#dv-log").textContent = log.slice(0, 60).map((l) => `${l.time}  ${l.text}`).join("\n");
    const nr = m.next_reminder;
    $("#dv-focus").innerHTML = `<div class="muted small">Pomodoro</div><div style="margin:2px 0 10px;font-weight:600">${esc(m.pomodoro.text)}</div>
      <div class="row" style="margin-bottom:14px"><button class="btn sm primary" id="dv-pomo-start">Start focus</button><button class="btn sm" id="dv-pomo-pause" ${m.pomodoro.active ? "" : "disabled"}>${m.pomodoro.paused ? "Resume" : "Pause"}</button><button class="btn sm" id="dv-pomo-stop">Stop</button></div>
      <div class="muted small">Next reminder</div><div style="margin-top:2px;font-weight:600">${nr ? `${esc(nr.message)} <span class="faint">· ${fmtStamp(nr.time)}</span>` : "None set"}</div>`;
    $("#dv-pomo-start").onclick = async () => { await startPomodoro(); this.refresh(); };
    $("#dv-pomo-pause").onclick = async () => { const r = await quiet(post("/api/pomodoro", { action: m.pomodoro.paused ? "resume" : "pause" })); if (r) toast(r.message); this.refresh(); };
    $("#dv-pomo-stop").onclick = async () => { const r = await quiet(post("/api/pomodoro", { action: "stop" })); if (r) toast(r.message); this.refresh(); };
  },
};
function drawChart(svg, data) {
  const w = svg.clientWidth || 420, h = svg.clientHeight || 170;
  const left = 30, bottom = 18, top = 8;
  const max = Math.max(2.5, ...(data.length ? data.map((v) => v * 1.15) : [2.5]));
  const y = (v) => top + (h - top - bottom) * (1 - v / max);
  let s = "";
  for (let v = 0; v <= Math.floor(max); v++) s += `<line x1="${left}" x2="${w}" y1="${y(v)}" y2="${y(v)}" stroke="#262626"/><text x="${left - 6}" y="${y(v) + 4}" fill="#6b6b6b" font-size="10" text-anchor="end">${v}s</text>`;
  const bw = (w - left - 6) / 20;
  data.forEach((v, i) => { const x = left + 4 + i * bw; s += `<rect x="${x}" y="${y(v)}" width="${Math.max(2, bw - 4)}" height="${y(0) - y(v)}" rx="2" fill="${v <= 2 ? "var(--accent)" : "var(--red)"}"><title>${v} s</title></rect>`; });
  s += `<line x1="${left}" x2="${w}" y1="${y(2)}" y2="${y(2)}" stroke="var(--red)" stroke-dasharray="5 4"/><text x="${w - 2}" y="${y(2) - 5}" fill="#8a8a8a" font-size="10" text-anchor="end">2 s target</text>`;
  if (!data.length) s += `<text x="${(left + w) / 2}" y="${h / 2}" fill="#6b6b6b" font-size="12" text-anchor="middle">No commands timed yet. Give CHAOS a command.</text>`;
  svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
  svg.innerHTML = s;
}

/* ---------- Search */
VIEWS.search = {
  init(node) {
    node.innerHTML = `<div class="page"><div class="page-head"><div><h1>Search</h1><p>Searches conversations, notes, tasks and remembered facts stored on this PC.</p></div></div>
      <input class="field" id="search-q" placeholder="Search everything C.H.A.O.S. remembers..." autocomplete="off"><div id="search-res"></div></div>`;
    let t = null;
    $("#search-q").addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => this.run(), 220); });
  },
  show() { setTimeout(() => $("#search-q").focus(), 30); },
  async run() {
    const q = $("#search-q").value.trim();
    const box = $("#search-res");
    if (q.length < 2) { box.innerHTML = ""; return; }
    const r = await quiet(get(`/api/search?q=${encodeURIComponent(q)}`));
    if (!r) return;
    const total = r.conversations.length + r.notes.length + r.tasks.length + r.facts.length;
    if (!total) { box.innerHTML = `<div class="empty">Nothing matches “${esc(q)}”.</div>`; return; }
    const grp = (title, rows) => rows.length ? `<div class="res-group"><h4>${title} · ${rows.length}</h4>${rows.join("")}</div>` : "";
    box.innerHTML =
      grp("Conversations", r.conversations.map((c) => `<button class="item" style="width:100%;text-align:left" data-session="${c.session}"><div class="ic">${icon(c.role === "user" ? "mic" : "zap")}</div><div class="body"><div class="content">${highlight(c.content.slice(0, 260), q)}</div><div class="s">${c.role === "user" ? "You" : "C.H.A.O.S."} · ${fmtStamp(c.timestamp)}</div></div></button>`)) +
      grp("Notes", r.notes.map((n) => `<div class="item"><div class="ic">${icon("file")}</div><div class="body"><div class="content">${highlight(n.content, q)}</div><div class="s">${fmtStamp(n.timestamp)}</div></div></div>`)) +
      grp("Tasks", r.tasks.map((t) => `<div class="item"><div class="ic">${icon("checkSquare")}</div><div class="body"><div class="content">${highlight(t.task, q)}</div><div class="s">${t.done ? "Done" : "Open"} · ${t.priority}</div></div></div>`)) +
      grp("Facts", r.facts.map((f) => `<div class="item"><div class="ic">${icon("brain")}</div><div class="body"><b>${highlight(f.key, q)}</b><div class="content">${highlight(f.value, q)}</div></div></div>`));
    $$("[data-session]", box).forEach((b) => b.onclick = () => openSession(b.dataset.session));
  },
};

/* ---------- Brain (memory) */
VIEWS.brain = {
  init(node) {
    node.innerHTML = `<div class="page"><div class="page-head"><div><h1>Brain</h1><p>Facts C.H.A.O.S. remembers about you, and the conversation context it carries between sessions.</p></div></div>
      <form class="task-add" id="fact-form"><input class="field" id="fact-key" placeholder="Fact, e.g. favourite editor" style="max-width:240px"><input class="field" id="fact-val" placeholder="Value, e.g. VS Code"><button class="btn primary" type="submit">Remember</button></form>
      <div id="facts"></div>
      <div class="card" style="padding:14px;margin-top:18px">
        <div class="row"><div class="grow"><b>Conversation history</b><div class="muted small" id="ctx-info"></div></div>
        <button class="btn sm" id="hist-export">${icon("download")} Export</button><button class="btn sm danger" id="hist-clear">${icon("trash")} Clear history</button></div>
      </div></div>`;
    $("#fact-form").onsubmit = async (e) => {
      e.preventDefault();
      const key = $("#fact-key").value.trim(), value = $("#fact-val").value.trim();
      if (!key || !value) return;
      await quiet(post("/api/memory", { key, value }));
      $("#fact-key").value = ""; $("#fact-val").value = "";
      toast(`Remembered your ${key}`);
      this.refresh();
    };
    $("#hist-export").onclick = exportHistory;
    $("#hist-clear").onclick = clearHistory;
  },
  show() { this.refresh(); },
  async refresh() {
    const [facts, m] = await Promise.all([quiet(get("/api/memory")), quiet(get("/api/metrics"))]);
    if (!facts) return;
    $("#facts").innerHTML = facts.length ? facts.map((f) => `<div class="item"><div class="ic">${icon("brain")}</div><div class="body"><b>${esc(f.key)}</b><div class="content">${esc(f.value)}</div>${f.updated ? `<div class="s">${fmtStamp(f.updated)}</div>` : ""}</div><button class="x" data-forget="${esc(f.key)}" title="Forget">${icon("x")}</button></div>`).join("")
      : `<div class="empty">Nothing remembered yet. Say “remember my X is Y”.</div>`;
    $$("[data-forget]").forEach((b) => b.onclick = async () => { await quiet(del(`/api/memory/${encodeURIComponent(b.dataset.forget)}`)); toast(`Forgot ${b.dataset.forget}`); this.refresh(); });
    if (m) $("#ctx-info").textContent = `${m.counts.messages} messages stored in chaos_vault.db · ${S.state.context_turns || 0} AI exchanges carried into this session`;
  },
};
function exportHistory() { exportDialog("md"); }
function exportDialog(fmt) {
  formDialog("Export conversation history", `
    <label class="set-label">Format</label>
    <select class="field" name="format"><option value="md">Markdown (.md), readable by anyone</option><option value="json">JSON (.json), readable by anyone</option><option value="chaos" ${fmt === "chaos" ? "selected" : ""}>Encrypted (.chaos), needs your passphrase</option></select>
    <div id="ex-pass" hidden><label class="set-label">Passphrase (at least 8 characters)</label><input class="field" name="p1" type="password" autocomplete="new-password">
    <label class="set-label">Passphrase again</label><input class="field" name="p2" type="password" autocomplete="new-password">
    <div class="muted small" style="margin-top:8px">AES-128 with HMAC-SHA256 (Fernet). If you forget the passphrase, nobody can open the file.</div></div>
    <div class="muted small" style="margin-top:8px">Saved in your workspace folder.</div>`, "Export", async (f) => {
    const enc = f.format.value === "chaos";
    if (enc && f.p1.value.length < 8) return "Use at least 8 characters.";
    if (enc && f.p1.value !== f.p2.value) return "The two passphrases don't match.";
    const r = await quiet(post("/api/history/export", { format: enc ? "md" : f.format.value, passphrase: enc ? f.p1.value : null }));
    if (!r?.ok) return r?.error || "The export failed.";
    toast(`Exported to workspace/${r.file}`);
    if (S.view === "library") VIEWS.library.refresh();
    return null;
  });
  const sel = $("#modal-root select[name=format]"), show = () => { $("#ex-pass").hidden = sel.value !== "chaos"; };
  sel.onchange = show;
  show();
}
function openEncrypted(name) {
  formDialog("Open encrypted export", `<div class="muted small">${esc(name)}</div><label class="set-label">Passphrase</label><input class="field" name="pass" type="password" autocomplete="off">`, "Open", async (f) => {
    const r = await quiet(post("/api/history/decrypt", { name, passphrase: f.pass.value }));
    if (!r?.ok) return r?.error || "Couldn't open it.";
    setTimeout(() => {
      const m = el(`<div class="modal"><div class="modal-head"><h2>${esc(name)}</h2><div class="spacer"></div><button class="icon-btn" data-close title="Close (Esc)">${icon("x")}</button></div><div class="modal-body"><pre class="selectable decrypted">${esc(r.text)}</pre></div></div>`);
      openModal(m);
      m.querySelector("[data-close]").onclick = closeModal;
    }, 30);
    return null;
  });
}
async function clearHistory() {
  if (!await confirmDialog("Clear all conversation history?", "Messages and the AI's conversation context are erased from chaos_vault.db, and from copies left by older versions. Notes, facts and tasks are kept. Exports in your workspace are not touched. This can't be undone.", "Clear history", true)) return;
  await quiet(post("/api/history/clear"));
  toast("Conversation history cleared");
  S.state.context_turns = 0;
  newChat();
  loadSessions();
}

/* ---------- Timeline */
VIEWS.timeline = {
  init(node) {
    node.innerHTML = `<div class="page"><div class="page-head"><div><h1>Timeline</h1><p>What C.H.A.O.S. did this session, newest first: commands, security events, settings changes.</p></div>
      <button class="btn sm" id="tl-refresh">${icon("refresh")} Refresh</button></div>
      <input class="field" id="tl-filter" placeholder="Filter events..." style="margin-bottom:14px"><div class="tl" id="tl"></div></div>`;
    $("#tl-refresh").onclick = () => this.refresh();
    $("#tl-filter").addEventListener("input", () => this.render());
  },
  show() { this.refresh(); clearInterval(this.timer); this.timer = setInterval(() => this.refresh(), 6000); },
  leave() { clearInterval(this.timer); },
  async refresh() { this.rows = await quiet(get("/api/timeline?limit=400")) || []; this.render(); },
  render() {
    const q = ($("#tl-filter")?.value || "").toLowerCase();
    const rows = (this.rows || []).filter((r) => !q || r.text.toLowerCase().includes(q));
    const kind = (t) => /security|pin/i.test(t) ? "security" : /privacy|red-line/i.test(t) ? "privacy" : /boot|chaos\]|online|ready/i.test(t) ? "boot" : /ollama|true sight|llm|ai|model/i.test(t) ? "ai" : "";
    $("#tl").innerHTML = rows.length ? rows.map((r) => `<div class="tl-item k-${kind(r.text)}"><div class="tm">${r.time}</div><div class="tx selectable">${esc(r.text)}</div></div>`).join("")
      : `<div class="empty">No events${q ? " match" : " yet"}.</div>`;
  },
};

/* ---------- Reminders (Screen 8) */
VIEWS.reminders = {
  init(node) {
    node.innerHTML = `<div class="page"><div class="page-head"><div><h1>Reminders</h1><p>Track tasks and deadlines.</p></div>
      <button class="btn primary" id="rem-add">+ Add Reminder</button></div><div id="rem-list"></div></div>`;
    $("#rem-add").onclick = addReminderDialog;
  },
  show() { this.refresh(); },
  async refresh() {
    const rows = await quiet(get("/api/reminders"));
    if (!rows) return;
    const box = $("#rem-list");
    if (!rows.length) { box.innerHTML = `<div class="empty">No reminders. Click + Add Reminder to create one.</div>`; return; }
    box.innerHTML = rows.map((r) => `<div class="item ${r.due ? "due" : ""}"><div class="ic">${icon("bell")}</div><div class="body"><b>${esc(r.message)}</b><div class="s">${fmtStamp(r.time)} · ${r.due ? "done / past" : relFromNow(r.time)}</div></div><button class="x" data-del="${r.id}" title="Delete">${icon("x")}</button></div>`).join("");
    $$("[data-del]", box).forEach((b) => b.onclick = async () => { await quiet(del(`/api/reminders/${b.dataset.del}`)); this.refresh(); });
  },
};
function addReminderDialog() {
  formDialog("Add Reminder", `
    <label class="set-label">Remind me to</label><input class="field" name="message" placeholder="e.g. submit Deliverable 4" required maxlength="200">
    <label class="set-label">When</label>
    <select class="field" name="minutes"><option value="5">In 5 minutes</option><option value="15" selected>In 15 minutes</option><option value="30">In 30 minutes</option><option value="60">In 1 hour</option><option value="120">In 2 hours</option><option value="240">In 4 hours</option><option value="1440">Tomorrow (24 hours)</option><option value="at">At a date and time...</option></select>
    <input class="field" type="datetime-local" name="at" style="margin-top:8px" hidden aria-label="Date and time">
    <div class="muted small" style="margin-top:8px">C.H.A.O.S. says the reminder aloud, offline.</div>`, "Add Reminder",
  async (f) => {
    const message = f.message.value.trim();
    if (!message) return "Write what to be reminded about.";
    const r = await quiet(post("/api/reminders", f.minutes.value === "at" ? { message, at: f.at.value } : { message, minutes: Number(f.minutes.value) }));
    if (!r?.ok) return r?.error || "Choose a time.";
    toast("Reminder set");
    refreshCurrent();
    return null;
  });
  const when = $("#modal-root select[name=minutes]");
  when.onchange = () => { $("#modal-root input[name=at]").hidden = when.value !== "at"; };
}

/* ---------- Calendar */
VIEWS.calendar = {
  month: null,
  sel: null,
  init(node) {
    const now = new Date();
    this.month = new Date(now.getFullYear(), now.getMonth(), 1);
    this.sel = isoDay(now);
    node.innerHTML = `<div class="page"><div class="page-head"><div><h1>Calendar</h1><p>Reminders, tasks and notes by date.</p></div></div>
      <div class="cal-head"><button class="icon-btn" id="cal-prev" title="Previous month">${icon("chevLeft")}</button><b id="cal-title"></b><button class="icon-btn" id="cal-next" title="Next month">${icon("chevRight")}</button>
      <button class="btn sm" id="cal-today" style="margin-left:6px">Today</button>
      <span class="small muted" style="margin-left:auto"><i class="dot" style="display:inline-block;width:7px;height:7px;border-radius:50%;background:var(--accent)"></i> reminder &nbsp; <i style="display:inline-block;width:7px;height:7px;border-radius:50%;background:var(--blue)"></i> task &nbsp; <i style="display:inline-block;width:7px;height:7px;border-radius:50%;background:var(--yellow)"></i> note</span></div>
      <div class="cal" id="cal"></div><div id="cal-day" style="margin-top:16px"></div></div>`;
    $("#cal-prev").onclick = () => { this.month.setMonth(this.month.getMonth() - 1); this.render(); };
    $("#cal-next").onclick = () => { this.month.setMonth(this.month.getMonth() + 1); this.render(); };
    $("#cal-today").onclick = () => { const n = new Date(); this.month = new Date(n.getFullYear(), n.getMonth(), 1); this.sel = isoDay(n); this.render(); };
  },
  show() { this.refresh(); },
  async refresh() {
    const [rem, tasks, notes] = await Promise.all([quiet(get("/api/reminders")), quiet(get("/api/tasks")), quiet(get("/api/notes"))]);
    this.data = { rem: rem || [], tasks: tasks || [], notes: notes || [] };
    this.render();
  },
  render() {
    if (!this.data) return;
    const byDay = {};
    const add = (d, kind, item) => { if (!d) return; (byDay[d] ||= { rem: [], tasks: [], notes: [] })[kind].push(item); };
    this.data.rem.forEach((r) => add(r.time.slice(0, 10), "rem", r));
    this.data.tasks.forEach((t) => add((t.created || "").slice(0, 10), "tasks", t));
    this.data.notes.forEach((n) => add(n.timestamp.slice(0, 10), "notes", n));
    const m = this.month;
    $("#cal-title").textContent = m.toLocaleDateString(undefined, { month: "long", year: "numeric" });
    const start = new Date(m);
    start.setDate(1 - ((m.getDay() + 6) % 7));
    const today = isoDay(new Date());
    let html = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((d) => `<div class="dn">${d}</div>`).join("");
    for (let i = 0; i < 42; i++) {
      const d = new Date(start); d.setDate(start.getDate() + i);
      const key = isoDay(d), b = byDay[key];
      const dots = b ? `${b.rem.length ? '<i style="background:var(--accent)"></i>' : ""}${b.tasks.length ? '<i style="background:var(--blue)"></i>' : ""}${b.notes.length ? '<i style="background:var(--yellow)"></i>' : ""}` : "";
      html += `<button class="day ${d.getMonth() !== m.getMonth() ? "out" : ""} ${key === today ? "today" : ""} ${key === this.sel ? "sel" : ""}" data-d="${key}">${d.getDate()}<span class="dots">${dots}</span></button>`;
    }
    $("#cal").innerHTML = html;
    $$("#cal .day").forEach((b) => b.onclick = () => { this.sel = b.dataset.d; this.render(); });
    const b = byDay[this.sel] || { rem: [], tasks: [], notes: [] };
    const rows = [
      ...b.rem.map((r) => `<div class="item"><div class="ic">${icon("bell")}</div><div class="body"><b>${esc(r.message)}</b><div class="s">Reminder · ${fmtStamp(r.time)}</div></div></div>`),
      ...b.tasks.map((t) => `<div class="item"><div class="ic" style="color:var(--blue)">${icon("checkSquare")}</div><div class="body"><b>${esc(t.task)}</b><div class="s">Task added · ${t.done ? "done" : "open"} · ${t.priority}</div></div></div>`),
      ...b.notes.map((n) => `<div class="item"><div class="ic" style="color:var(--yellow)">${icon("file")}</div><div class="body"><div class="content">${esc(n.content)}</div><div class="s">Note · ${fmtStamp(n.timestamp)}</div></div></div>`),
    ];
    $("#cal-day").innerHTML = `<div class="hub-sec">${esc(fmtDay(this.sel))}</div>` + (rows.join("") || `<div class="muted small">Nothing on this day.</div>`);
  },
};
function isoDay(d) { return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; }

/* ---------- Compare (local text diff, runs in this window) */
VIEWS.compare = {
  init(node) {
    node.innerHTML = `<div class="page" style="max-width:900px"><div class="page-head"><div><h1>Compare</h1><p>Line-by-line diff of two texts. Runs inside this window; nothing is sent anywhere.</p></div>
      <div class="row"><button class="btn sm" id="cmp-swap">Swap</button><button class="btn sm" id="cmp-clear">Clear</button><button class="btn sm primary" id="cmp-run">Compare</button></div></div>
      <div class="cmp"><textarea class="field mono" id="cmp-a" rows="10" placeholder="Original text or code"></textarea><textarea class="field mono" id="cmp-b" rows="10" placeholder="Changed text or code"></textarea></div>
      <div id="cmp-out"></div></div>`;
    $("#cmp-run").onclick = () => this.run();
    $("#cmp-swap").onclick = () => { const a = $("#cmp-a").value; $("#cmp-a").value = $("#cmp-b").value; $("#cmp-b").value = a; this.run(); };
    $("#cmp-clear").onclick = () => { $("#cmp-a").value = ""; $("#cmp-b").value = ""; $("#cmp-out").innerHTML = ""; };
  },
  run() {
    const a = $("#cmp-a").value.split("\n").slice(0, 1500), b = $("#cmp-b").value.split("\n").slice(0, 1500);
    const ops = diffLines(a, b);
    const added = ops.filter((o) => o[0] === "+").length, removed = ops.filter((o) => o[0] === "-").length;
    $("#cmp-out").innerHTML = `<div class="muted small" style="margin-top:12px">${added} line${added === 1 ? "" : "s"} added · ${removed} removed · ${ops.length - added - removed} unchanged</div>
      <div class="diff selectable">${ops.map(([k, t]) => `<div class="${k === "+" ? "add" : k === "-" ? "del" : "same"}">${k === "=" ? " " : k} ${esc(t) || " "}</div>`).join("")}</div>`;
  },
};
function diffLines(a, b) {
  const n = a.length, m = b.length;
  const L = Array.from({ length: n + 1 }, () => new Uint16Array(m + 1));
  for (let i = n - 1; i >= 0; i--) for (let j = m - 1; j >= 0; j--) L[i][j] = a[i] === b[j] ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]);
  const out = [];
  let i = 0, j = 0;
  while (i < n && j < m) {
    if (a[i] === b[j]) { out.push(["=", a[i]]); i++; j++; }
    else if (L[i + 1][j] >= L[i][j + 1]) out.push(["-", a[i++]]);
    else out.push(["+", b[j++]]);
  }
  while (i < n) out.push(["-", a[i++]]);
  while (j < m) out.push(["+", b[j++]]);
  return out;
}

/* ---------- Local Analysis: True Sight (UC-07, UC-08) */
VIEWS.analysis = {
  init(node) {
    node.innerHTML = `<div class="page"><div class="page-head"><div><h1>Local Analysis</h1><p>True Sight reads your screen with Windows.Media.Ocr and explains it with the local model. Nothing leaves this PC.</p></div></div>
      <div class="task-add"><input class="field" id="ts-q" placeholder="Ask about the screen (optional), e.g. what does this error mean?"><button class="btn primary" id="ts-scan">${icon("eye")} Scan Screen</button></div>
      <label class="check-row small muted"><input type="checkbox" id="ts-hide" checked> Hide this window while reading, so True Sight reads the app behind it</label>
      <div class="progress" id="ts-prog" style="margin-top:8px"><i></i></div>
      <div class="card ts-answer"><div class="muted small" style="margin-bottom:4px">Answer</div><div class="a selectable" id="ts-answer">Press Scan Screen (or say “read my screen”). The screenshot is deleted straight after OCR.</div><div class="msg-meta" id="ts-timing"></div></div>
      <div class="card" style="padding:12px 14px;margin-top:10px"><div class="row"><b class="grow">Recognised text (OCR)</b><button class="btn sm ghost" id="ts-toggle">Show</button></div><div class="ocr-text" id="ts-ocr" hidden>Nothing read yet.</div></div>
      <div class="ts-side">
        <div class="card" style="padding:12px 14px"><div class="row"><b class="grow">Proactive watcher</b><button class="switch big" data-toggle="watcher" aria-label="Proactive watcher"></button></div><div class="muted small" style="margin-top:6px">Checks the screen every 10 s for compiler tracebacks. Spoken alerts at most every 30 s.</div></div>
        <div class="card" style="padding:12px 14px"><b>Last alert</b><div class="muted small" id="ts-alert" style="margin-top:6px">None this session.</div></div>
      </div></div>`;
    $("#ts-scan").onclick = () => startScan("analysis", $("#ts-q").value.trim());
    $("#ts-q").addEventListener("keydown", (e) => { if (e.key === "Enter") $("#ts-scan").click(); });
    $("#ts-toggle").onclick = () => { const o = $("#ts-ocr"); o.hidden = !o.hidden; $("#ts-toggle").textContent = o.hidden ? "Show" : "Hide"; };
    $$("[data-toggle]", node).forEach((b) => b.onclick = () => toggle(b.dataset.toggle, !S.state[b.dataset.toggle]));
    renderToggles();
  },
  show() { this.update(); renderToggles(); },
  update() {
    const a = S.state?.last_alert;
    const box = $("#ts-alert");
    if (box && a) { box.textContent = `${a.time}  ${a.text}`; box.classList.remove("muted"); }
  },
  busy(on) { $("#ts-scan").disabled = on; $("#ts-prog").classList.toggle("indet", on); },
  done(d) {
    if (!$("#ts-answer")) return;
    this.busy(false);
    $("#ts-answer").textContent = d.answer;
    $("#ts-answer").classList.remove("muted");
    $("#ts-timing").textContent = d.total ? `${d.total.toFixed(1)} s total: Windows.Media.Ocr ${d.ocr.toFixed(1)} s + ${d.model} ${d.llm.toFixed(1)} s (target 5 s) · screenshot deleted` : "";
    if (d.text != null) $("#ts-ocr").textContent = d.text || "(no text found)";
  },
};

/* ---------- Library */
VIEWS.library = {
  init(node) {
    node.innerHTML = `<div class="page"><div class="page-head"><div><h1>Library</h1><p>Exported transcripts, saved files and captures in your C.H.A.O.S. workspace folder.</p></div>
      <div class="row"><button class="btn sm" id="lib-export">${icon("download")} Export conversation</button><button class="btn sm" id="lib-open">${icon("folder")} Open folder</button></div></div>
      <div class="mono-box small muted selectable" id="lib-path" style="margin-bottom:12px"></div><div id="lib-list"></div></div>`;
    $("#lib-export").onclick = exportHistory;
    $("#lib-open").onclick = () => quiet(post("/api/open", { target: "workspace" }));
  },
  show() { this.refresh(); },
  async refresh() {
    const files = await quiet(get("/api/library"));
    if (!files) return;
    $("#lib-path").textContent = S.state.workspace;
    const ic = (n) => /\.(md|txt|json|py|js)$/i.test(n) ? "fileText" : /\.(png|jpg|jpeg|gif|mp4|avi)$/i.test(n) ? "eye" : "file";
    $("#lib-list").innerHTML = files.length ? files.map((f) => `<button class="item" style="width:100%;text-align:left" data-open="${esc(f.name)}" title="Open"><div class="ic">${icon(ic(f.name))}</div><div class="body"><b>${esc(f.name)}</b><div class="s">${f.kb} KB · ${fmtStamp(f.modified)}</div></div></button>`).join("")
      : `<div class="empty">The workspace is empty. Export a conversation, or ask C.H.A.O.S. to create a file.</div>`;
    $$("[data-open]").forEach((b) => b.onclick = async () => { if (b.dataset.open.endsWith(".chaos")) { openEncrypted(b.dataset.open); return; } const r = await quiet(post("/api/open", { target: "file", name: b.dataset.open })); if (r && !r.ok) toast(r.error); });
  },
};

/* ---------- Notes */
VIEWS.notes = {
  init(node) {
    node.innerHTML = `<div class="page"><div class="page-head"><div><h1>Notes</h1><p>Study and work notes, saved instantly to the local database.</p></div></div>
      <form id="note-form"><textarea class="field" id="note-in" rows="3" placeholder="Write a note... (Ctrl+Enter to save)"></textarea>
      <div class="row" style="justify-content:flex-end;margin:8px 0 14px"><span class="muted small grow">Or say “take a note ...”</span><button class="btn primary" type="submit">Save note</button></div></form>
      <div id="note-list"></div></div>`;
    const save = async (e) => {
      e?.preventDefault();
      const content = $("#note-in").value.trim();
      if (!content) return;
      await quiet(post("/api/notes", { content }));
      $("#note-in").value = "";
      toast("Note saved");
      this.refresh();
    };
    $("#note-form").onsubmit = save;
    $("#note-in").addEventListener("keydown", (e) => { if (e.key === "Enter" && e.ctrlKey) save(e); });
  },
  show() { this.refresh(); },
  async refresh() {
    const rows = await quiet(get("/api/notes"));
    if (!rows) return;
    $("#note-list").innerHTML = rows.length ? rows.map((n) => `<div class="item"><div class="ic" style="color:var(--yellow)">${icon("file")}</div><div class="body"><div class="content">${esc(n.content)}</div><div class="s">${fmtStamp(n.timestamp)}</div></div><button class="x" data-edit="${n.id}" title="Edit note">${icon("fileText")}</button><button class="x" data-del="${n.id}" title="Delete note">${icon("x")}</button></div>`).join("")
      : `<div class="empty">No notes yet.</div>`;
    $$("[data-edit]", $("#note-list")).forEach((b) => b.onclick = () => editNote(rows.find((n) => String(n.id) === b.dataset.edit)));
    $$("[data-del]", $("#note-list")).forEach((b) => b.onclick = async () => { await quiet(del(`/api/notes/${b.dataset.del}`)); this.refresh(); });
  },
};

/* ---------- Tasks (Screen 7) */
VIEWS.tasks = {
  init(node) {
    node.innerHTML = `<div class="page"><div class="page-head"><div><h1>Tasks</h1><p>Track your work with priorities and completion status.</p></div></div>
      <form class="task-add" id="task-form"><input class="field" id="task-in" placeholder="Add a new task..." maxlength="300">
      <div class="prio-pick"><i class="pd" id="prio-dot"></i><select class="field" id="task-prio"><option value="high">High</option><option value="medium" selected>Medium</option><option value="low">Low</option></select></div>
      <button class="btn primary" type="submit">Add</button></form><div id="task-list"></div>
      <div class="list-foot"><span>Say “add task ...” or “complete task 2”</span><button class="btn sm ghost" id="task-clear">Clear completed</button></div></div>`;
    const dot = () => $("#prio-dot").style.background = { high: "#ef4444", medium: "#eab308", low: "#3b82f6" }[$("#task-prio").value];
    $("#task-prio").onchange = dot;
    dot();
    $("#task-form").onsubmit = async (e) => {
      e.preventDefault();
      const task = $("#task-in").value.trim();
      if (!task) return;
      await quiet(post("/api/tasks", { task, priority: $("#task-prio").value }));
      $("#task-in").value = "";
      this.refresh();
    };
    $("#task-clear").onclick = async () => { await quiet(post("/api/tasks/clear_done")); this.refresh(); };
  },
  show() { this.refresh(); setTimeout(() => $("#task-in").focus(), 30); },
  async refresh() {
    const rows = await quiet(get("/api/tasks"));
    if (!rows) return;
    const order = { high: 0, medium: 1, low: 2 };
    rows.sort((a, b) => (a.done - b.done) || (order[a.priority] - order[b.priority]) || (a.i - b.i));
    $("#task-list").innerHTML = rows.length ? rows.map((t) => `<div class="task ${t.done ? "done" : ""}"><input type="checkbox" ${t.done ? "checked" : ""} data-tg="${t.id}" aria-label="Done"><button class="txt" data-edit="${t.id}" title="Edit task">${esc(t.task)}</button><span class="badge ${t.priority}">${t.priority.toUpperCase()}</span><button class="x icon-btn" data-del="${t.id}" title="Delete">${icon("x")}</button></div>`).join("")
      : `<div class="empty">No tasks yet. Add one above.</div>`;
    $$("[data-tg]").forEach((c) => c.onchange = async () => { await quiet(put(`/api/tasks/${c.dataset.tg}`, { done: c.checked })); this.refresh(); });
    $$("[data-edit]", $("#task-list")).forEach((b) => b.onclick = () => editTask(rows.find((t) => String(t.id) === b.dataset.edit)));
    $$("[data-del]", $("#task-list")).forEach((b) => b.onclick = async () => { await quiet(del(`/api/tasks/${b.dataset.del}`)); this.refresh(); });
  },
};

function editTask(t) {
  formDialog("Edit task", `<label class="set-label">Task</label><input class="field" name="task" maxlength="300" value="${esc(t.task)}">
    <label class="set-label">Priority</label><select class="field" name="priority">${["high", "medium", "low"].map((p) => `<option value="${p}" ${p === t.priority ? "selected" : ""}>${cap(p)}</option>`).join("")}</select>`, "Save", async (f) => {
    if (!f.task.value.trim()) return "Write the task.";
    await quiet(put(`/api/tasks/${t.id}`, { task: f.task.value, priority: f.priority.value }));
    refreshCurrent();
    return null;
  });
}
function editNote(n) {
  formDialog("Edit note", `<textarea class="field" name="content" rows="8" maxlength="5000">${esc(n.content)}</textarea>`, "Save", async (f) => {
    if (!f.content.value.trim()) return "Write something, or delete the note instead.";
    await quiet(put(`/api/notes/${n.id}`, { content: f.content.value }));
    refreshCurrent();
    return null;
  });
}

/* ---------- Habits */
VIEWS.habits = {
  init(node) {
    node.innerHTML = `<div class="page"><div class="page-head"><div><h1>Habits</h1><p>One tick per day builds a streak. Saved on this PC.</p></div></div>
      <form class="task-add" id="habit-form"><input class="field" id="habit-in" placeholder="Add a habit, e.g. read 20 pages" maxlength="60"><button class="btn primary" type="submit">Add and tick today</button></form><div id="habit-list"></div>
      <div class="list-foot"><span>Say “track habit reading”</span></div></div>`;
    $("#habit-form").onsubmit = async (e) => {
      e.preventDefault();
      const name = $("#habit-in").value.trim();
      if (!name) return;
      const r = await quiet(post("/api/habits", { name }));
      if (r) toast(r.message);
      $("#habit-in").value = "";
      this.refresh();
    };
  },
  show() { this.refresh(); },
  async refresh() {
    const rows = await quiet(get("/api/habits"));
    if (!rows) return;
    $("#habit-list").innerHTML = rows.length ? rows.map((h) => {
      const days = [...Array(14)].map((_, n) => { const d = new Date(); d.setDate(d.getDate() - 13 + n); const k = isoDay(d); return `<i class="${h.dates.includes(k) ? "on" : ""}" title="${k}"></i>`; }).join("");
      return `<div class="item"><input type="checkbox" ${h.today ? "checked disabled" : ""} data-tick="${esc(h.name)}" aria-label="Done today"><div class="body"><b>${esc(cap(h.name))}</b><div class="s">${h.current} day streak · best ${h.best}</div></div><div class="habit-days">${days}</div><button class="x" data-del="${h.id}" title="Delete habit">${icon("x")}</button></div>`;
    }).join("") : `<div class="empty">No habits yet. Add one above.</div>`;
    $$("[data-tick]", $("#habit-list")).forEach((c) => c.onchange = async () => { const r = await quiet(post("/api/habits", { name: c.dataset.tick })); if (r) toast(r.message); this.refresh(); });
    $$("[data-del]", $("#habit-list")).forEach((b) => b.onclick = async () => {
      if (await confirmDialog("Delete this habit?", "Its whole streak history is deleted. This can't be undone.", "Delete", true)) await quiet(del(`/api/habits/${b.dataset.del}`));
      this.refresh();
    });
  },
};

/* ---------- Overlay Modes (Screen 6) */
VIEWS.overlay = {
  init(node) {
    node.innerHTML = `<div class="page"><div class="page-head"><div><h1>Overlay Modes</h1><p>C.H.A.O.S. overlay assistants that monitor your workflow in real-time.</p></div></div>
      <div class="ov-grid">
        <div class="card ov-card"><h3>${icon("file")} Doc Overlay</h3><p>CHAOS monitors your document editing in real-time and suggests grammar fixes, formatting improvements, and content enhancements as you type.</p>
          <div class="ov-toggle" title="Planned for a later sprint; not part of this build"><span>Enable Doc Overlay</span><button class="switch big" disabled aria-label="Doc overlay (planned)"></button></div>
          <div class="term ov-term">[ CHAOS_EDITOR V0.1 ]<br>Live document analysis • Grammar • Style • Formatting<br><span style="color:#5a5a5a">planned · not in this build</span></div></div>
        <div class="card ov-card"><h3>${icon("code")} IDE Overlay</h3><p>CHAOS watches your code editor and terminal for compiler tracebacks and explains the fix out loud, using True Sight on this PC.</p>
          <div class="ov-toggle"><span>Enable IDE Overlay</span><button class="switch big" data-toggle="watcher" aria-label="IDE overlay"></button></div>
          <div class="term ov-term" id="ov-ide">[ SKETCH_IDE ]<br>Traceback detection • Spoken fix • Checks every 10 s</div></div>
      </div></div>`;
    $$("[data-toggle]", node).forEach((b) => b.onclick = () => toggle(b.dataset.toggle, !S.state[b.dataset.toggle]));
    renderToggles();
  },
  show() { renderToggles(); },
};

/* ------------------------------------------------------------------ modals */
function closeModal() { $("#modal-root").innerHTML = ""; }
function openModal(node) {
  closeModal();
  const bg = el(`<div class="overlay-bg"></div>`);
  bg.append(node);
  bg.addEventListener("mousedown", (e) => { if (e.target === bg) closeModal(); });
  $("#modal-root").append(bg);
  return bg;
}
function openHub() {
  if (S.locked || !S.state) return;
  const m = el(`<div class="modal" role="dialog" aria-label="Command Hub">
    <div class="modal-head"><div class="hub-logo">${icon("zap")}</div><div><h2>C.H.A.O.S. Command Hub</h2><p>Choose any feature or command to execute immediately in chat</p></div>
    <div class="spacer"></div><button class="bar-btn" data-hub-desktop>🖥️ Desktop View</button><button class="icon-btn" data-close title="Close (Esc)">${icon("x")}</button></div>
    <div class="modal-body hubgrid" style="margin-top:0">${hubHTML()}</div></div>`);
  openModal(m);
  bindHub(m, closeModal);
  m.querySelector("[data-close]").onclick = closeModal;
  m.querySelector("[data-hub-desktop]").onclick = () => { closeModal(); showView("desktop"); };
}
function confirmDialog(title, text, ok = "OK", danger = false) {
  return new Promise((resolve) => {
    const m = el(`<div class="modal dialog" role="alertdialog"><div class="modal-head"><h2>${esc(title)}</h2></div>
      <div class="modal-body"><div class="muted">${esc(text)}</div><div class="actions"><button class="btn" data-no>Cancel</button><button class="btn ${danger ? "danger" : "primary"}" data-yes>${esc(ok)}</button></div></div></div>`);
    openModal(m);
    m.querySelector("[data-no]").onclick = () => { closeModal(); resolve(false); };
    m.querySelector("[data-yes]").onclick = () => { closeModal(); resolve(true); };
    m.querySelector("[data-yes]").focus();
  });
}
function formDialog(title, inner, okLabel, onSubmit, danger = false) {
  const m = el(`<div class="modal dialog" role="dialog"><div class="modal-head"><h2>${esc(title)}</h2><div class="spacer"></div><button class="icon-btn" data-close>${icon("x")}</button></div>
    <form class="modal-body" autocomplete="off">${inner}<div class="lock-error" data-err style="text-align:left;margin:10px 0 0"></div>
    <div class="actions"><button class="btn" type="button" data-close>Cancel</button><button class="btn ${danger ? "danger" : "primary"}" type="submit">${esc(okLabel)}</button></div></form></div>`);
  openModal(m);
  $$("[data-close]", m).forEach((b) => b.onclick = closeModal);
  const form = m.querySelector("form");
  form.onsubmit = async (e) => {
    e.preventDefault();
    const err = await onSubmit(form.elements);
    if (err) m.querySelector("[data-err]").textContent = err; else closeModal();
  };
  setTimeout(() => form.querySelector("input,select,textarea")?.focus(), 30);
}

/* ---------- safety windows: 30-second confirmation and internet permission */
function gateDialog({ id, icon: ic, title, text, seconds, buttons }) {
  const m = el(`<div class="modal dialog" role="alertdialog" aria-label="${esc(title)}"><div class="modal-head"><h2>${ic} ${esc(title)}</h2></div>
    <div class="modal-body"><div class="muted">${esc(text)}</div><div class="progress gate-time"><i style="width:100%"></i></div>
    <div class="actions">${buttons.map((b, n) => `<button class="btn ${b.cls || ""}" data-gate="${n}">${esc(b.label)}</button>`).join("")}</div></div></div>`);
  const bg = openModal(m);
  S.gate = id;
  const answer = (n) => { if (S.gate !== id) return; S.gate = null; clearInterval(timer); closeModal(); buttons[n].run(); };
  const t0 = Date.now(), bar = m.querySelector(".gate-time i");
  const timer = setInterval(() => {
    if (!document.contains(m)) { clearInterval(timer); if (S.gate === id) { S.gate = null; buttons[0].run(); } return; } // Esc or a click outside means no
    const left = 1 - (Date.now() - t0) / (seconds * 1000);
    bar.style.width = `${Math.max(0, left * 100)}%`;
    if (left <= 0) { S.gate = null; clearInterval(timer); closeModal(); }
  }, 200);
  $$("[data-gate]", bg).forEach((b) => b.onclick = () => answer(Number(b.dataset.gate)));
  m.querySelector("[data-gate='0']").focus();
}
function showConfirm(d) {
  const send = (yes) => quiet(post("/api/confirm_task", { id: d.id, yes }));
  gateDialog({ id: d.id, icon: "⚠️", title: d.title, text: `${d.detail} It is cancelled in ${d.seconds} seconds if you don't answer.`, seconds: d.seconds,
    buttons: [{ label: "Cancel", run: () => send(false) }, { label: "Yes, do it", cls: "danger", run: () => send(true) }] });
}
function showInternetRequest(d) {
  const send = (choice) => quiet(post("/api/internet_permission", { id: d.id, choice }));
  gateDialog({ id: d.id, icon: "🌐", title: "Go online?", text: `This needs the internet: ${d.feature}. Your request would leave this PC. C.H.A.O.S. stays offline if you don't answer.`, seconds: d.seconds,
    buttons: [{ label: "Stay offline", run: () => send("offline") }, { label: "Allow once", cls: "primary", run: () => send("once") }, { label: "Switch internet on", run: () => send("enable") }] });
}
function openFromChat(what) {
  if (S.locked) return;
  if (what === "pin") pinDialog(false);
  else if (what === "permissions") openSettings("permissions");
  else if (what === "search") openSettings("search");
  else if (what === "export_encrypted") exportDialog("chaos");
  else openSettings();
}

/* ---------- Settings (Screens 9, 10, 11) */
const SETTINGS_NAV = [
  ["models", "Add Models", "monitor"], ["voice", "Voice", "mic"], ["search", "Search", "search"], ["modules", "Modules", "wrench"],
  ["appearance", "Appearance", "sun"], ["shortcuts", "Shortcuts", "keyboard"], null,
  ["system", "System", "system"], ["benchmark", "Benchmark", "activity"], ["permissions", "Permissions", "shield"], ["overlay", "Overlay", "overlay"], ["gestures", "Gestures", "activity"],
];
function openSettings(pane) {
  if (S.locked || !S.state) return;
  if (pane) S.settingsPane = pane;
  const nav = SETTINGS_NAV.map((n) => n ? `<button class="nav" data-pane="${n[0]}">${icon(n[2])}<span>${n[1]}</span></button>` : `<div class="side-sep"></div><div class="side-label">Admin</div>`).join("");
  const m = el(`<div class="modal settings" role="dialog" aria-label="Settings">
    <div class="modal-head"><h2>${icon("settings")} Settings</h2><div class="spacer"></div><button class="icon-btn" data-close title="Close (Esc)">${icon("x")}</button></div>
    <div class="settings-sub">Toggle on/off visibility of tools and modules across the interface.</div>
    <div class="settings-main"><nav class="settings-nav">${nav}</nav><div class="settings-pane" id="settings-pane"></div></div></div>`);
  openModal(m);
  m.querySelector("[data-close]").onclick = closeModal;
  $$("[data-pane]", m).forEach((b) => b.onclick = () => { S.settingsPane = b.dataset.pane; renderSettingsPane(); });
  renderSettingsPane();
  if (!S.state.setup_seen) { S.state.setup_seen = true; quiet(post("/api/settings", { key: "setup_seen", value: true })); }
}
function setRow(label, sub, control) {
  return `<div class="set-row"><div class="lbl"><b>${label}</b>${sub ? `<span>${sub}</span>` : ""}</div>${control}</div>`;
}
function sw(key, extra = "") { return `<button class="switch big" data-toggle="${key}" ${extra} role="switch" aria-label="${key}"></button>`; }
async function saveSetting(key, value) { return quiet(post("/api/settings", { key, value })); }

function renderSettingsPane() {
  const pane = $("#settings-pane");
  if (!pane) return;
  $$(".settings-nav [data-pane]").forEach((b) => b.classList.toggle("active", b.dataset.pane === S.settingsPane));
  const st = S.state;
  const P = PANES[S.settingsPane] || PANES.voice;
  pane.innerHTML = P.html(st);
  $$("[data-toggle]", pane).forEach((b) => b.onclick = () => toggle(b.dataset.toggle, !S.state[b.dataset.toggle]));
  renderToggles();
  P.bind?.(pane, st);
  hydrateIcons(pane);
}
const PANES = {
  models: {
    html: (st) => `<h3>Local AI Models</h3><p>Models run in Ollama on this PC (localhost:11434). Downloads happen only when you press a button.</p>
      <div class="panel" style="margin-bottom:12px"><div class="row"><div class="grow"><b>Ollama runtime</b><div class="small ${st.ollama_ok ? "" : "muted"}" style="color:${st.ollama_ok ? "var(--green-ink)" : ""}">${st.ollama_ok ? "Running on localhost:11434" : "Not running"}</div></div>
        ${st.ollama_ok ? "" : `<button class="btn sm primary" id="m-start">Start Ollama</button>`}</div></div>
      <label class="set-label">Active model</label>
      ${(st.models.length ? st.models : [st.model]).map((m) => `<label class="check-row"><input type="radio" name="model" value="${esc(m)}" ${m === st.model ? "checked" : ""}> <span class="mono">${esc(m)}</span></label>`).join("")}
      <label class="set-label" style="margin-top:16px">Download a model</label>
      <div class="row" style="flex-wrap:wrap"><button class="btn sm" data-pull="llama3.2">${icon("download")} Llama 3.2 3B · 2.0 GB (default)</button><button class="btn sm" data-pull="llama3.2:1b">${icon("download")} Llama 3.2 1B · 1.3 GB (low RAM)</button></div>
      <div id="pull-box" style="margin-top:10px"></div>
      ${setRow("Ollama Brain", "Answer open questions with the local model", sw("ollama_enabled"))}`,
    bind(pane) {
      $("#m-start", pane)?.addEventListener("click", () => quiet(post("/api/ollama/start")));
      $$("input[name=model]", pane).forEach((r) => r.onchange = async () => { const x = await quiet(post("/api/model", { name: r.value })); if (x?.ok) toast(`AI model: ${r.value}`); });
      $$("[data-pull]", pane).forEach((b) => b.onclick = async () => { const r = await quiet(post("/api/ollama/pull", { name: b.dataset.pull })); if (r && !r.ok) toast(r.error); });
      renderPull();
    },
  },
  voice: {
    html: (st) => {
      const pv = st.persona_voice || {};
      return `<h3>Voice Personality</h3><p>Choose a voice personality for C.H.A.O.S. speech synthesis.</p>
        <label class="set-label">Active Voice</label>
        <select class="field" id="v-persona">${st.personas.map((p) => `<option value="${p}" ${p === st.persona ? "selected" : ""}>${p}</option>`).join("")}</select>
        <label class="set-label">Current Voice ID</label>
        <div class="mono-box">Windows SAPI5 - ${esc(cap(st.persona))} (Offline)</div>
        <div class="muted small" style="margin-top:6px">Speaks with ${esc(pv.voice || "the default Windows voice")}${pv.rate ? `, rate ${pv.rate > 0 ? "+" : ""}${pv.rate}` : ""}.</div>
        <div class="row" style="margin:14px 0 6px"><button class="btn primary" id="v-apply">Apply Voice</button><button class="btn" id="v-sample">${icon("play")} Play sample</button></div>
        ${setRow("Speak replies aloud", "Voice output through Windows SAPI5", sw("voice_mode"))}
        ${setRow("Neural voices (online)", st.internet ? "Microsoft Edge-TTS sounds more natural, but the text of every reply is sent to Microsoft." : "Needs internet access (Settings, Search). Until then the offline Windows voice is used.", sw("neural_voices"))}
        ${setRow("Voice input", "Listen to the microphone (Faster-Whisper base)", `<button class="switch big ${st.listening ? "on" : ""}" id="v-listen" aria-label="Voice input"></button>`)}
        ${setRow("'Hey CHAOS' wake word", "Wake from standby by voice", sw("wake_word"))}
        ${setRow("Urdu mode", "Reply in Roman Urdu", sw("urdu_mode"))}`;
    },
    bind(pane) {
      $("#v-apply", pane).onclick = () => setPersona($("#v-persona", pane).value);
      $("#v-sample", pane).onclick = () => setPersona(S.state.persona, true);
      $("#v-listen", pane).onclick = async () => { await setListening(!S.state.listening); renderSettingsPane(); };
    },
  },
  search: {
    html: (st) => `<h3>Search &amp; Web Access</h3><p>C.H.A.O.S. works offline. While internet access is off, it asks you before every request that needs the web.</p>
      ${setRow("Internet access", st.internet ? "On. Web searches, weather, news and Wikipedia may go online without asking." : "Off. Nothing you say or type leaves this PC unless you allow it.", sw("internet"))}
      ${setRow("Local search", "Conversations, notes, tasks and remembered facts in chaos_vault.db", `<button class="btn sm" id="s-open">Open Search</button>`)}`,
    bind(pane) { $("#s-open", pane).onclick = () => { closeModal(); showView("search"); }; },
  },
  modules: {
    html: (st) => `<h3>Modules</h3><p>Show or hide tools in the sidebar. Hidden modules keep their data.</p>
      ${Object.entries(MODULE_NAMES).map(([k, n]) => setRow(n, "", `<button class="switch big ${st.modules[k] !== false ? "on" : ""}" data-mod="${k}" aria-label="${n}"></button>`)).join("")}`,
    bind(pane) {
      $$("[data-mod]", pane).forEach((b) => b.onclick = async () => {
        S.state.modules[b.dataset.mod] = !(S.state.modules[b.dataset.mod] !== false);
        b.classList.toggle("on", S.state.modules[b.dataset.mod]);
        await saveSetting("ui_modules", S.state.modules);
        renderNav();
      });
    },
  },
  appearance: {
    html: (st) => {
      const a = st.appearance;
      const sw_ = [["violet", "#8b5cf6"], ["crimson", "#e11d48"], ["blue", "#3b82f6"], ["emerald", "#10b981"]];
      return `<h3>Appearance</h3><p>Dark theme, as designed in Deliverable 4. Text is ${a.text === "large" ? "large" : "default size"}.</p>
        ${setRow("Accent colour", "", `<div class="swatches">${sw_.map(([k, c]) => `<button class="swatch ${a.accent === k ? "on" : ""}" style="background:${c}" data-acc="${k}" title="${cap(k)}"></button>`).join("")}</div>`)}
        ${setRow("Text size", "", `<select class="field" id="a-text" style="width:130px"><option value="default">Default</option><option value="large" ${a.text === "large" ? "selected" : ""}>Large</option></select>`)}
        ${setRow("Animations", "Turn off to reduce motion", `<button class="switch big ${a.motion !== false ? "on" : ""}" id="a-motion" aria-label="Animations"></button>`)}`;
    },
    bind(pane) {
      const save = async () => { applyAppearance(); await saveSetting("ui_appearance", S.state.appearance); renderSettingsPane(); };
      $$("[data-acc]", pane).forEach((b) => b.onclick = () => { S.state.appearance.accent = b.dataset.acc; save(); });
      $("#a-text", pane).onchange = (e) => { S.state.appearance.text = e.target.value; save(); };
      $("#a-motion", pane).onclick = () => { S.state.appearance.motion = S.state.appearance.motion === false; save(); };
    },
  },
  shortcuts: {
    html: () => `<h3>Shortcuts</h3><p>Keyboard and voice shortcuts.</p>
      ${[["Win + Shift + C", "Bring C.H.A.O.S. forward and toggle voice mode (works anywhere)"], ["Ctrl + K", "Command Hub"], ["Ctrl + N", "New chat"], ["Ctrl + ,", "Settings"], ["Ctrl + L", "Lock"], ["Ctrl + B", "Show or hide the sidebar"], ["Enter / Shift + Enter", "Send / new line"], ["Esc", "Close a dialog"]]
        .map(([k, d]) => setRow(d, "", `<span>${k.split(" / ").map((x) => x.split(" + ").map((y) => `<kbd>${esc(y)}</kbd>`).join(" + ")).join(" / ")}</span>`)).join("")}
      <label class="set-label" style="margin-top:14px">Voice</label><div class="muted small">“CHAOS activate” wakes it · “go to sleep” for standby · “voice mode” / “type mode” · “read my screen” for True Sight</div>`,
  },
  system: {
    html: (st) => `<h3>System</h3><p>Device Owner settings. Changes save instantly to chaos_vault.db.</p>
      <label class="set-label">Display name</label><input class="field" id="sys-name" value="${esc(st.user)}" maxlength="40">
      ${setRow("Local PIN", st.has_pin ? "On · PBKDF2-HMAC-SHA256, 600,000 iterations" : "Off · anyone at this PC can open C.H.A.O.S.",
        `<div class="row"><button class="btn sm" id="pin-set">${st.has_pin ? "Change PIN" : "Set a PIN"}</button>${st.has_pin ? `<button class="btn sm danger" id="pin-rm">Remove</button>` : ""}</div>`)}
      ${setRow("Auto-lock", "Lock after this long without activity", `<select class="field" id="sys-auto" style="width:140px">${[[5, "5 minutes"], [15, "15 minutes"], [30, "30 minutes"], [60, "1 hour"], [0, "Never"]].map(([v, l]) => `<option value="${v}" ${st.autolock === v ? "selected" : ""}>${l}</option>`).join("")}</select>`)}
      ${setRow("Internet access", "Off by default (NFR-03)", sw("internet"))}
      ${setRow("Stored data", `<span class="mono">${esc(st.db_path)}</span> · ${st.db_kb} KB`, `<button class="btn sm" id="sys-folder">${icon("folder")} Open</button>`)}
      ${setRow("Conversation history", "Export (Markdown, JSON or encrypted), or erase it", `<div class="row"><button class="btn sm" id="sys-export">Export</button><button class="btn sm danger" id="sys-clear">Clear</button></div>`)}`,
    bind(pane) {
      $("#sys-name", pane).onchange = async (e) => { await saveSetting("display_name", e.target.value); S.state.user = e.target.value.trim() || S.state.user; $("#user-name").textContent = S.state.user; $("#avatar").textContent = initials(S.state.user); };
      $("#sys-auto", pane).onchange = async (e) => { await saveSetting("auto_lock_minutes", Number(e.target.value)); S.state.autolock = Number(e.target.value); toast("Auto-lock updated"); };
      $("#sys-folder", pane).onclick = () => quiet(post("/api/open", { target: "data" }));
      $("#sys-export", pane).onclick = exportHistory;
      $("#sys-clear", pane).onclick = clearHistory;
      $("#pin-set", pane).onclick = () => pinDialog(false);
      $("#pin-rm", pane)?.addEventListener("click", () => pinDialog(true));
    },
  },
  benchmark: {
    html: () => `<h3>System Scan Diagnostics</h3><p>Run a hardware benchmark to verify C.H.A.O.S. can run local models optimally.</p>
      <button class="btn primary" id="scan-run">⚡ Run System Scan</button>
      <div class="scan-grid"><div id="scan-checks"></div><div class="panel req" id="scan-req"><h4>${icon("info")} Local Model Runtime Requirements</h4><div class="muted small">Run the scan to read this PC's hardware.</div></div></div>
      <div id="pull-box"></div>`,
    bind(pane) {
      $("#scan-run", pane).onclick = runSystemScan;
      if (S.scanCache) showScan(S.scanCache); else runSystemScan();
      renderPull();
    },
  },
  permissions: {
    html: (st) => `<h3>Knowledge Indexing &amp; Privacy Boundaries</h3><p>Control which directories CHAOS can access and which sensitive files are excluded.</p>
      <div class="two-col"><div class="panel"><h4>Workspace Directory</h4><div class="mono-box small selectable" style="word-break:break-all">${esc(st.workspace)}</div>
        <div class="muted small" style="margin-top:10px">* File commands work only inside this folder. Only text-based formats (.txt, .md, .py, .js, .json) are indexed.</div>
        <button class="btn sm" id="perm-open" style="margin-top:10px">${icon("folder")} Open folder</button></div>
      <div class="panel"><h4>⚠ Critical Exclusions</h4><div class="redline-note">PRIVACY RED-LINES ENABLED — These patterns are globally ignored.</div>
        ${Object.entries(st.redlines).map(([k, v]) => `<label class="check-row"><input type="checkbox" data-red="${esc(k)}" ${v ? "checked" : ""}> 🔒 ${esc(k)}</label>`).join("")}</div></div>`,
    bind(pane) {
      $("#perm-open", pane).onclick = () => quiet(post("/api/open", { target: "workspace" }));
      $$("[data-red]", pane).forEach((c) => c.onchange = async () => {
        if (!c.checked && !await confirmDialog(`Allow ${c.dataset.red}?`, "C.H.A.O.S. will no longer skip these files inside the workspace. Keep red-lines on unless you are sure.", "Allow", true)) { c.checked = true; openSettings("permissions"); return; }
        S.state.redlines[c.dataset.red] = c.checked;
        await saveSetting("privacy_redlines", S.state.redlines);
        toast(`${c.dataset.red} ${c.checked ? "excluded" : "allowed"}`);
        if (!$("#settings-pane")) openSettings("permissions");
      });
    },
  },
  gestures: {
    html: (st) => `<h3>Hand Gestures</h3><p>Optional. Move the mouse with your hand in front of the webcam. The picture is read in memory on this PC, never saved or sent.</p>
      ${setRow("Gesture control", st.gestures_available ? "Turns the camera on. Locking C.H.A.O.S. turns it off." : "Not installed on this PC. See the README for the optional setup.", sw("gestures", st.gestures_available ? "" : "disabled"))}
      <label class="set-label" style="margin-top:14px">Built-in gestures</label><div id="g-built"></div>
      <label class="set-label" style="margin-top:14px">Your own gestures</label><div id="g-own"></div>`,
    async bind(pane) {
      const g = await quiet(get("/api/gestures"));
      if (!g || !$("#g-built", pane)) return;
      $("#g-built", pane).innerHTML = Object.entries(g.builtin).map(([k, v]) => setRow(esc(k), "", `<span class="muted small">${esc(v)}</span>`)).join("");
      $("#g-own", pane).innerHTML = Object.keys(g.poses).map((k) => setRow(esc(k), "", `<select class="field" data-pose="${esc(k)}" style="width:210px" aria-label="${esc(k)}"><option value="">Nothing</option>${g.actions.map((a) => `<option ${g.custom[k] === a ? "selected" : ""}>${esc(a)}</option>`).join("")}</select>`)).join("");
      $$("[data-pose]", pane).forEach((x) => x.onchange = async () => { const r = await quiet(post("/api/gestures", { pose: x.dataset.pose, action: x.value })); if (r?.ok) toast(`${x.dataset.pose}: ${x.value || "nothing"}`); });
    },
  },
  overlay: {
    html: () => `<h3>Overlay</h3><p>Proactive True Sight assistance over editors and terminals.</p>
      ${setRow("IDE Overlay (True Sight watcher)", "Checks the screen every 10 s for tracebacks; spoken alerts at most every 30 s", sw("watcher"))}
      ${setRow("Doc Overlay", "Planned for a later sprint; not part of this build", `<button class="switch big" disabled aria-label="Doc overlay (planned)"></button>`)}
      ${setRow("Hide window during scans", "So True Sight reads the app behind C.H.A.O.S.", `<span class="badge ok">ON</span>`)}`,
  },
};
function pinDialog(remove) {
  const has = S.state.has_pin;
  const inner = `${has ? `<label class="set-label">Current PIN</label><input class="field" name="current" type="password" inputmode="numeric" maxlength="6">` : ""}
    ${remove ? "" : `<label class="set-label">New PIN (4 to 6 digits)</label><input class="field" name="new" type="password" inputmode="numeric" maxlength="6">
    <label class="set-label">New PIN again</label><input class="field" name="again" type="password" inputmode="numeric" maxlength="6">`}
    <div class="muted small" style="margin-top:8px">Stored only as a salted PBKDF2-HMAC-SHA256 hash (600,000 iterations).</div>`;
  formDialog(remove ? "Remove PIN" : has ? "Change PIN" : "Set a PIN", inner, remove ? "Remove PIN" : "Save PIN", async (f) => {
    const body = { current: f.current?.value || "", new: f.new?.value || "", again: f.again?.value || "", remove };
    const r = await quiet(post("/api/pin", body));
    if (!r) return "Couldn't save the PIN.";
    if (!r.ok) return r.error;
    S.state.has_pin = !remove;
    toast(remove ? "PIN removed" : "PIN saved. C.H.A.O.S. asks for it at start and after auto-lock.");
    setTimeout(() => openSettings("system"), 50);
    return null;
  }, remove);
}
async function runSystemScan() {
  const btn = $("#scan-run");
  if (btn) { btn.disabled = true; btn.textContent = "Scanning..."; }
  $("#scan-checks") && ($("#scan-checks").innerHTML = `<div class="progress indet"><i></i></div><div class="muted small" style="margin-top:8px">Checking GPU, CPU, memory, storage, Ollama, Whisper, microphone, voices and OCR...</div>`);
  const r = await quiet(get("/api/system_scan"));
  if (btn) { btn.disabled = false; btn.textContent = "⚡ Run System Scan"; }
  if (r) { S.scanCache = r; showScan(r); }
}
function showScan(r) {
  const box = $("#scan-checks");
  if (!box) return;
  box.innerHTML = r.checks.map((c) => {
    const cls = c.ok ? "" : c.warn ? "warn" : "bad";
    const act = c.action ? `<button class="btn sm primary" data-scan-act="${c.action}" style="margin-top:6px">${{ start_ollama: "Start Ollama", get_ollama: "Get Ollama", pull_model: "Download llama3.2" }[c.action]}</button>` : "";
    return `<div class="scan-item"><div class="ic ${cls}">${icon(c.ok ? "check" : "alert")}</div><div class="grow"><b>${esc(c.name)}</b><small>${esc(c.detail)}</small>${act}</div><span class="badge ${c.ok ? "ok" : c.warn ? "warn" : "bad"}">${esc(c.status)}</span></div>`;
  }).join("");
  $$("[data-scan-act]", box).forEach((b) => b.onclick = () => bannerAction(b.dataset.scanAct, document.createElement("i")));
  $("#scan-req").innerHTML = `<h4>${icon("info")} Local Model Runtime Requirements</h4>` +
    Object.entries(r.runtime).map(([k, v]) => `<div><span>${esc(k)}</span><b>${esc(v)}</b></div>`).join("") +
    `<div class="muted small" style="border:0;display:block;margin-top:8px">Recommended: 16 GB RAM and a GPU with 4 GB+ VRAM for Llama 3.2 3B under 5 s.</div>`;
}
function renderPull() {
  const box = $("#pull-box");
  if (!box || !S.pull) return;
  const p = S.pull;
  box.innerHTML = `<div class="panel" style="margin-top:12px"><div class="small" style="margin-bottom:6px">${esc(p.text)}</div><div class="progress ${p.frac == null && !p.done ? "indet" : ""}"><i style="width:${Math.round((p.frac || 0) * 100)}%"></i></div></div>`;
  if (p.done && p.ok) { S.scanCache = null; }
}

/* ------------------------------------------------------------------ global events */
document.addEventListener("click", (e) => {
  const t = e.target.closest("[data-act],[data-view],[data-toggle],.session");
  if (!t || t.closest(".settings-pane") || t.closest("#view-analysis") || t.closest("#view-overlay")) return;
  if (t.classList.contains("session")) { openSession(t.dataset.session); return; }
  if (t.dataset.toggle && t.closest("#nav")) { toggle(t.dataset.toggle, !S.state[t.dataset.toggle]); return; }
  if (t.dataset.view) { showView(t.dataset.view); return; }
  switch (t.dataset.act) {
    case "new-chat": newChat(); break;
    case "hub": openHub(); break;
    case "settings": openSettings(); break;
    case "lock": lockNow(); break;
    case "toggle-side": toggleSide(); break;
    case "tools": S.toolsOpen = !S.toolsOpen; renderNav(); break;
  }
});
function toggleSide() {
  document.body.classList.toggle("side-collapsed");
  try { localStorage.setItem("chaos_side", document.body.classList.contains("side-collapsed") ? "0" : "1"); } catch (e) { /* storage blocked */ }
}
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") { closeModal(); $("#view-chat")?.classList.remove("drop"); return; }
  if (S.locked || !S.state) return;
  if (!e.ctrlKey || e.altKey) return;
  const k = e.key.toLowerCase();
  if (k === "k") { e.preventDefault(); openHub(); }
  else if (k === "n") { e.preventDefault(); newChat(); }
  else if (k === "," || e.code === "Comma") { e.preventDefault(); openSettings(); }
  else if (k === "l") { e.preventDefault(); lockNow(); }
  else if (k === "b") { e.preventDefault(); toggleSide(); }
});
let lastPing = 0;
["mousemove", "keydown", "mousedown", "wheel"].forEach((ev) => document.addEventListener(ev, () => {
  if (S.locked || Date.now() - lastPing < 15000) return;
  lastPing = Date.now();
  quiet(post("/api/activity"));
}, { passive: true }));

/* ------------------------------------------------------------------ start */
async function start() {
  hydrateIcons();
  try { if (localStorage.getItem("chaos_side") === "0") document.body.classList.add("side-collapsed"); } catch (e) { /* storage blocked */ }
  $("#lock-form").addEventListener("submit", submitPin);
  if (!TOKEN) {
    $("#splash-status").textContent = "Open C.H.A.O.S. from its desktop app (CHAOS.exe).";
    return;
  }
  connect();
  let state;
  try { state = await loadState(); } catch (e) {
    if (e instanceof Locked) state = S.state;
    else { $("#splash-status").textContent = "Couldn't reach the C.H.A.O.S. engine. Close this window and start CHAOS again."; return; }
  }
  updateSplash(state?.boot);
  // Wait for the boot check (Screen 1), at most 12 s; the engine keeps loading in the background
  const t0 = Date.now();
  while (!(S.state?.boot?.done) && Date.now() - t0 < 12000) {
    await sleep(250);
  }
  await finishSplash();
  if (S.state.locked) {
    showLock();
    if (S.state.lock_wait) startLockCountdown(S.state.lock_wait);
    return;
  }
  await loadState();
  renderAll();
  if (!S.state.setup_seen) openSettings("benchmark");
}
start();
