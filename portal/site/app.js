/* Portal - đọc REST /api/* và WebSocket /ws của backend (cùng origin qua nginx proxy). */
"use strict";

const API_BASE = ""; // same origin
const WS_URL = `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`;

const state = {
  slots: new Map(),
  sessions: [],
  filter: "",
  ws: null,
  reconnectDelay: 1000,
  refreshTimer: null,
  forecastTimer: null,
  forecast: null,
};

// Trạng thái nút điều khiển barrier cổng vào.
const GATE_ACK_TIMEOUT_MS = 8000;
const gateControl = { pending: null, timer: null };
// Trạng thái gửi lệnh nhập biển thủ công (chờ ack của đúng cổng).
const manualControl = { gate: null, expected: null, timer: null };

const el = {
  slotGrid: document.getElementById("slotGrid"),
  slotsEmpty: document.getElementById("slotsEmpty"),
  sessionRows: document.getElementById("sessionRows"),
  sessionsEmpty: document.getElementById("sessionsEmpty"),
  plateSearch: document.getElementById("plateSearch"),
  connDot: document.getElementById("connDot"),
  connText: document.getElementById("connText"),
  statFree: document.getElementById("statFree"),
  statTotal: document.getElementById("statTotal"),
  statInside: document.getElementById("statInside"),
  statSessions: document.getElementById("statSessions"),
  statPeak: document.getElementById("statPeak"),
  statPeakHint: document.getElementById("statPeakHint"),
  forecastChart: document.getElementById("forecastChart"),
  forecastEmpty: document.getElementById("forecastEmpty"),
  forecastSource: document.getElementById("forecastSource"),
  forecastNote: document.getElementById("forecastNote"),
  gateOpen: document.getElementById("gateOpen"),
  gateClose: document.getElementById("gateClose"),
  gateStatus: document.getElementById("gateStatus"),
  manualSeries: document.getElementById("manualSeries"),
  manualNumber: document.getElementById("manualNumber"),
  manualClear: document.getElementById("manualClear"),
  manualSuggestions: document.getElementById("manualSuggestions"),
  manualIn: document.getElementById("manualIn"),
  manualOut: document.getElementById("manualOut"),
  manualStatus: document.getElementById("manualStatus"),
  lastUpdate: document.getElementById("lastUpdate"),
};

// ---- tiện ích ----
function fmtTime(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleString("vi-VN", { hour12: false });
}

function fmtDistance(value) {
  return typeof value === "number" && Number.isFinite(value) ? `${value.toFixed(1)} cm` : "—";
}

async function apiGet(path) {
  const res = await fetch(API_BASE + path, { headers: { Accept: "application/json" } });
  if (!res.ok) throw new Error(`${path}: HTTP ${res.status}`);
  return res.json();
}

// ---- render ô đỗ ----
function renderSlots() {
  const slots = [...state.slots.values()].sort((a, b) => a.id - b.id);
  el.slotGrid.replaceChildren();
  el.slotsEmpty.hidden = slots.length > 0;

  for (const slot of slots) {
    const card = document.createElement("div");
    card.className = `slot ${slot.occupied ? "occupied" : "free"}`;

    const top = document.createElement("div");
    top.className = "slot-top";
    const name = document.createElement("span");
    name.className = "slot-name";
    name.textContent = `Ô ${slot.id}`;
    const badge = document.createElement("span");
    badge.className = "badge";
    badge.textContent = slot.occupied ? "Có xe" : "Trống";
    top.append(name, badge);

    const distance = document.createElement("span");
    distance.className = "slot-distance";
    distance.textContent = `Khoảng cách: ${fmtDistance(slot.distance_cm)}`;

    card.append(top, distance);
    el.slotGrid.append(card);
  }

  const free = slots.filter((s) => !s.occupied).length;
  el.statFree.textContent = String(free);
  el.statTotal.textContent = String(slots.length || 4);
}

// ---- render phiên ----
function renderSessions() {
  const filter = state.filter.trim().toLowerCase();
  const rows = filter
    ? state.sessions.filter((s) => (s.plate || "").toLowerCase().includes(filter))
    : state.sessions;

  el.sessionRows.replaceChildren();
  el.sessionsEmpty.hidden = rows.length > 0;
  el.sessionsEmpty.textContent = state.sessions.length === 0
    ? "Chưa có phiên nào."
    : "Không tìm thấy biển số phù hợp.";

  for (const s of rows) {
    const tr = document.createElement("tr");

    const cells = [
      String(s.id ?? ""),
      s.plate ?? "—",
      fmtTime(s.entry_time),
      fmtTime(s.exit_time),
    ];
    for (const text of cells) {
      const td = document.createElement("td");
      td.textContent = text;
      tr.append(td);
    }

    const statusTd = document.createElement("td");
    const status = document.createElement("span");
    status.className = `status ${s.status === "inside" ? "inside" : "exited"}`;
    status.textContent = s.status === "inside" ? "Đang gửi" : "Đã ra";
    statusTd.append(status);
    tr.append(statusTd);

    const confTd = document.createElement("td");
    confTd.textContent =
      typeof s.confidence === "number" ? `${Math.round(s.confidence * 100)}%` : "—";
    tr.append(confTd);

    el.sessionRows.append(tr);
  }

  const inside = state.sessions.filter((s) => s.status === "inside").length;
  el.statInside.textContent = String(inside);
  el.statSessions.textContent = String(state.sessions.length);
}

function markUpdated() {
  el.lastUpdate.textContent = `Cập nhật: ${new Date().toLocaleTimeString("vi-VN", { hour12: false })}`;
}

// ---- tải dữ liệu ----
async function loadSlots() {
  try {
    const slots = await apiGet("/api/slots");
    state.slots.clear();
    for (const slot of slots) state.slots.set(slot.id, slot);
    renderSlots();
  } catch (err) {
    console.error("Không tải được /api/slots", err);
  }
}

async function loadSessions() {
  try {
    state.sessions = await apiGet("/api/sessions?limit=50");
    renderSessions();
    markUpdated();
  } catch (err) {
    console.error("Không tải được /api/sessions", err);
  }
}

function scheduleSessionRefresh() {
  if (state.refreshTimer) return;
  state.refreshTimer = setTimeout(() => {
    state.refreshTimer = null;
    loadSessions();
  }, 600);
}

// ---- thống kê hôm nay + dự báo ----
async function loadStats() {
  try {
    const stats = await apiGet("/api/stats");
    el.statPeak.textContent = stats.peak_hour === null ? "—" : `${stats.peak_hour}h`;
    el.statPeakHint.textContent =
      stats.peak_hour === null ? "chưa có phiên vào hôm nay" : `${stats.peak_hour_entries} lượt vào hôm nay`;
  } catch (err) {
    console.error("Không tải được /api/stats", err);
    el.statPeak.textContent = "–";
    el.statPeakHint.textContent = "không tải được";
  }
}

function renderForecast() {
  const data = state.forecast;
  el.forecastChart.replaceChildren();
  if (!data || !Array.isArray(data.items) || data.items.length === 0) {
    el.forecastEmpty.hidden = false;
    el.forecastEmpty.textContent = "Chưa có dự báo.";
    el.forecastSource.textContent = "–";
    el.forecastNote.textContent = "Không có dữ liệu dự báo.";
    return;
  }

  el.forecastEmpty.hidden = true;
  el.forecastSource.textContent = data.data_source === "database" ? "Dữ liệu thật (CSDL)" : "Dữ liệu mô phỏng";
  for (const item of data.items) {
    const col = document.createElement("div");
    col.className = "forecast-col";

    const value = document.createElement("span");
    value.className = "forecast-value";
    value.textContent = `${item.predicted_occupied.toFixed(1)}/${data.slots_total}`;

    const barWrap = document.createElement("div");
    barWrap.className = "forecast-bar-wrap";
    const bar = document.createElement("div");
    bar.className = "forecast-bar";
    bar.style.height = `${Math.max(2, Math.min(100, item.occupancy_pct))}%`;
    bar.title = `${item.hour}h: ${item.predicted_occupied} ô có xe, ${item.predicted_free} ô trống`;
    barWrap.append(bar);

    const hour = document.createElement("span");
    hour.className = "forecast-hour";
    hour.textContent = `${item.hour}h`;

    col.append(value, barWrap, hour);
    el.forecastChart.append(col);
  }

  const generated = new Date(data.generated_at);
  const stamp = Number.isNaN(generated.getTime())
    ? ""
    : ` · tạo lúc ${generated.toLocaleTimeString("vi-VN", { hour12: false })}`;
  el.forecastNote.textContent =
    data.data_source === "database"
      ? `Dự báo từ dữ liệu phiên thật trong CSDL${stamp}.`
      : `Dữ liệu mô phỏng (chưa đủ phiên thật để huấn luyện)${stamp}.`;
}

async function loadForecast() {
  try {
    state.forecast = await apiGet("/api/forecast?hours=6");
  } catch (err) {
    console.error("Không tải được /api/forecast", err);
    state.forecast = null;
  }
  renderForecast();
}

function scheduleForecastRefresh() {
  if (state.forecastTimer) return;
  state.forecastTimer = setTimeout(() => {
    state.forecastTimer = null;
    loadStats();
    loadForecast();
  }, 3000);
}

// ---- điều khiển barrier cổng vào ----
function setGateStatus(text, kind) {
  el.gateStatus.textContent = text;
  el.gateStatus.className = `gate-status ${kind}`;
}

function setGateBusy(busy) {
  el.gateOpen.disabled = busy;
  el.gateClose.disabled = busy;
}

function resetGateState() {
  if (gateControl.timer) {
    clearTimeout(gateControl.timer);
    gateControl.timer = null;
  }
  gateControl.pending = null;
  setGateBusy(false);
}

async function sendBarrier(action) {
  if (gateControl.pending) return;
  const label = action === "open" ? "mở" : "đóng";
  gateControl.pending = action;
  setGateBusy(true);
  setGateStatus(`Đang gửi lệnh ${label} barrier…`, "pending");

  let res;
  let body = null;
  try {
    res = await fetch(`${API_BASE}/api/gate/in/barrier`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ action }),
    });
    body = await res.json().catch(() => null); // body không phải JSON
  } catch (err) {
    console.error("Không gọi được /api/gate/in/barrier", err);
    if (gateControl.pending === action) {
      resetGateState();
      setGateStatus("Không gọi được backend.", "error");
    }
    return;
  }

  if (gateControl.pending !== action) return; // ack đã về trước khi HTTP trả lời

  if (!res.ok) {
    resetGateState();
    const detail = body && typeof body.detail === "string" ? body.detail : `HTTP ${res.status}`;
    setGateStatus(`Không gửi được lệnh: ${detail}`, "error");
    return;
  }

  setGateStatus(`Đã gửi lệnh ${label} — chờ barrier phản hồi…`, "pending");
  gateControl.timer = setTimeout(() => {
    if (gateControl.pending !== action) return;
    resetGateState();
    setGateStatus(
      `Không nhận được phản hồi từ barrier sau ${GATE_ACK_TIMEOUT_MS / 1000} giây (kiểm tra ESP32 và kết nối MQTT).`,
      "error"
    );
  }, GATE_ACK_TIMEOUT_MS);
}

function onGateAck(gate, type) {
  if (type !== "barrier_opened" && type !== "barrier_closed") return;
  const stateText = type === "barrier_opened" ? "đã mở" : "đã đóng";
  const time = new Date().toLocaleTimeString("vi-VN", { hour12: false });

  if (gate === "in" && gateControl.pending) {
    const expected = gateControl.pending === "open" ? "barrier_opened" : "barrier_closed";
    if (type !== expected) return; // ack của lượt khác: vẫn chờ lệnh vừa gửi
    resetGateState();
    setGateStatus(`Barrier báo ${stateText} lúc ${time}.`, "ok");
  }

  if (manualControl.gate === gate && manualControl.expected) {
    if (manualControl.timer) {
      clearTimeout(manualControl.timer);
      manualControl.timer = null;
    }
    if (type !== manualControl.expected) return; // ack đóng của lượt khác: vẫn chờ mở
    manualControl.gate = null;
    manualControl.expected = null;
    setManualStatus(`Barrier cổng ${gate === "in" ? "vào" : "ra"} báo ${stateText} lúc ${time}.`, "ok");
  }
}

// ---- nhập biển thủ công ----
function setManualStatus(text, kind) {
  el.manualStatus.textContent = text;
  el.manualStatus.className = `gate-status ${kind}`;
}

function setManualBusy(busy) {
  el.manualIn.disabled = busy;
  el.manualOut.disabled = busy;
}

function readManualPlate() {
  const series = el.manualSeries.value.trim().toUpperCase();
  const number = el.manualNumber.value.trim();
  if (!/^\d{2}[A-Z]\d?$/.test(series)) {
    throw new Error("Ô 1 phải là 2 số + 1 chữ (hoặc 2 số + 1 chữ + 1 số), ví dụ 51F hoặc 59X2.");
  }
  if (!/^\d{4,5}$/.test(number)) {
    throw new Error("Ô 2 phải là 4 hoặc 5 số, ví dụ 5555 hoặc 12345.");
  }
  return `${series}-${number}`;
}

async function sendManual(gate) {
  if (gateControl.pending) return;
  if (manualControl.gate) return;
  let plate;
  try {
    plate = readManualPlate();
  } catch (err) {
    setManualStatus(err.message, "error");
    return;
  }

  const gateLabel = gate === "in" ? "cổng vào" : "cổng ra";
  setManualBusy(true);
  setManualStatus(`Đang gửi biển ${plate} tới ${gateLabel}…`, "pending");

  let res;
  let body = null;
  try {
    res = await fetch(`${API_BASE}/api/gate/${gate}/manual`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ plate }),
    });
    body = await res.json().catch(() => null);
  } catch (err) {
    console.error(`Không gọi được /api/gate/${gate}/manual`, err);
    setManualBusy(false);
    setManualStatus("Không gọi được backend.", "error");
    return;
  }

  if (!res.ok) {
    setManualBusy(false);
    const detail = body && typeof body.detail === "string" ? body.detail : `HTTP ${res.status}`;
    setManualStatus(`Không gửi được: ${detail}`, "error");
    return;
  }

  manualControl.gate = gate;
  manualControl.expected = "barrier_opened";
  manualControl.timer = setTimeout(() => {
    if (manualControl.gate !== gate) return;
    manualControl.gate = null;
    manualControl.expected = null;
    manualControl.timer = null;
    setManualBusy(false);
    setManualStatus("Đã gửi lệnh nhưng không nhận được phản hồi từ barrier sau 8 giây.", "error");
  }, GATE_ACK_TIMEOUT_MS);

  const actionText = gate === "in" ? "Đã tạo phiên vào" : "Đã đóng phiên ra";
  const sessionText = body && typeof body.session_id === "number" ? ` (phiên #${body.session_id})` : "";
  setManualStatus(`${actionText} cho biển ${body && body.plate ? body.plate : plate}${sessionText} — đang chờ barrier mở…`, "pending");
  if (body && typeof body.session_id === "number") {
    scheduleSessionRefresh();
    scheduleForecastRefresh();
  }
  setManualBusy(false);
}

// ---- gợi ý biển số ----
let plateSuggestTimer = null;

async function loadPlateSuggestions() {
  if (!el.manualSuggestions) return;
  const series = el.manualSeries.value.trim().toUpperCase();
  const number = el.manualNumber.value.trim();
  const q = series + (number ? `-${number}` : "");
  if (q.replace(/-/g, "").length < 2) {
    el.manualSuggestions.hidden = true;
    el.manualSuggestions.replaceChildren();
    return;
  }
  try {
    const plates = await apiGet(`/api/plates/suggest?q=${encodeURIComponent(q)}`);
    el.manualSuggestions.replaceChildren();
    if (!Array.isArray(plates) || plates.length === 0) {
      el.manualSuggestions.hidden = true;
      return;
    }
    for (const plate of plates) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "suggestion-chip";
      btn.textContent = plate;
      btn.addEventListener("click", () => {
        const parts = String(plate).split("-");
        if (parts.length === 2) {
          el.manualSeries.value = parts[0];
          el.manualNumber.value = parts[1];
        }
        el.manualSuggestions.hidden = true;
      });
      el.manualSuggestions.append(btn);
    }
    el.manualSuggestions.hidden = false;
  } catch (err) {
    console.error("Không tải được gợi ý biển số", err);
  }
}

function schedulePlateSuggestions() {
  if (plateSuggestTimer) clearTimeout(plateSuggestTimer);
  plateSuggestTimer = setTimeout(() => {
    plateSuggestTimer = null;
    loadPlateSuggestions();
  }, 250);
}

// ---- WebSocket ----
function setConn(status, text) {
  el.connDot.className = `dot ${status}`;
  el.connText.textContent = text;
}

function handleMessage(message) {
  if (!message || typeof message !== "object") return;

  if (message.type === "slot_update" && message.slot) {
    state.slots.set(message.slot.id, message.slot);
    renderSlots();
    markUpdated();
    return;
  }

  if (message.type === "event") {
    const topic = message.topic || "";
    const ackMatch = topic.match(/\/gate\/(in|out)\/ack$/);
    if (ackMatch) {
      onGateAck(ackMatch[1], message.payload && message.payload.type);
      return;
    }
    if (/\/gate\/(in|out)\/(event|passed)$/.test(topic)) {
      scheduleSessionRefresh();
      scheduleForecastRefresh();
    }
  }
}

function connect() {
  setConn("", "Đang kết nối…");
  let ws;
  try {
    ws = new WebSocket(WS_URL);
  } catch (err) {
    console.error("Không mở được WebSocket", err);
    setTimeout(connect, state.reconnectDelay);
    return;
  }
  state.ws = ws;

  ws.addEventListener("open", () => {
    state.reconnectDelay = 1000;
    setConn("online", "Đã kết nối");
    loadSlots();
    loadSessions();
    loadStats();
    loadForecast();
  });

  ws.addEventListener("message", (event) => {
    try {
      handleMessage(JSON.parse(event.data));
    } catch (err) {
      console.warn("Bản tin WebSocket không hợp lệ", err);
    }
  });

  ws.addEventListener("close", () => {
    setConn("offline", "Mất kết nối, đang thử lại…");
    state.ws = null;
    setTimeout(connect, state.reconnectDelay);
    state.reconnectDelay = Math.min(state.reconnectDelay * 2, 15000);
  });

  ws.addEventListener("error", () => {
    // đóng kết nối sẽ kích hoạt reconnect ở sự kiện close
    ws.close();
  });
}

// ---- khởi động ----
el.plateSearch.addEventListener("input", (event) => {
  state.filter = event.target.value;
  renderSessions();
});

el.gateOpen.addEventListener("click", () => sendBarrier("open"));
el.gateClose.addEventListener("click", () => sendBarrier("close"));
el.manualIn.addEventListener("click", () => sendManual("in"));
el.manualOut.addEventListener("click", () => sendManual("out"));
el.manualClear.addEventListener("click", () => {
  el.manualSeries.value = "";
  el.manualNumber.value = "";
  if (el.manualSuggestions) {
    el.manualSuggestions.hidden = true;
    el.manualSuggestions.replaceChildren();
  }
  el.manualSeries.focus();
});
el.manualSeries.addEventListener("input", (event) => {
  event.target.value = event.target.value.toUpperCase();
  schedulePlateSuggestions();
});
el.manualNumber.addEventListener("input", schedulePlateSuggestions);

loadSlots();
loadSessions();
loadStats();
loadForecast();
connect();
