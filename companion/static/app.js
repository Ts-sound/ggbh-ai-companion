"use strict";
const chatEl = document.getElementById("chat");
const statusEl = document.getElementById("statusbar");
const suggEl = document.getElementById("suggestion");
const form = document.getElementById("composer");
const input = document.getElementById("input");
const sendBtn = document.getElementById("send");

let state = {};
let connected = false;
let llmConfigured = false;
let currentSuggestion = null;

function textNode(parent, text, cls) {
  const el = document.createElement(cls === "div" ? "div" : "span");
  if (cls) el.className = cls;
  el.textContent = text;
  parent.appendChild(el);
  return el;
}

function addMessage(msg) {
  const div = document.createElement("div");
  div.className = "msg " + (msg.role === "user" ? "user" : msg.role === "assistant" ? "assistant" : "system");
  div.textContent = msg.text;
  chatEl.appendChild(div);
  chatEl.scrollTop = chatEl.scrollHeight;
}

function renderStatus() {
  statusEl.textContent = "";
  const dot = document.createElement("span");
  dot.className = connected ? "ok" : "bad";
  dot.textContent = connected ? "● 模组已连接" : "● 模组未连接（请先进入游戏存档）";
  statusEl.appendChild(dot);
  const parts = [];
  if (state && state.inMap) {
    const p = state.player || {};
    const m = state.movement || {};
    parts.push(`位置 (${p.x ?? "?"}, ${p.y ?? "?"})`);
    if (p.hpMax) parts.push(`气血 ${p.hp}/${p.hpMax}`);
    parts.push(m.active ? `移动中 → (${m.targetX}, ${m.targetY})` : "未移动");
    if (state.battleActive) parts.push("战斗中");
    if (state.uiBlocking) parts.push("被 UI 阻挡");
  } else if (connected) {
    parts.push("不在地图场景");
  }
  parts.push(llmConfigured ? "AI 已配置" : "AI 未配置（请填写 config.json）");
  textNode(statusEl, "　" + parts.join(" · "));
}

function describeSuggestion(s) {
  if (s.type === "move_to") return `走到 (${s.args.x}, ${s.args.y})`;
  if (s.type === "stop") return "停止移动";
  return s.type;
}

function renderSuggestion(s) {
  currentSuggestion = s;
  suggEl.textContent = "";
  if (!s) { suggEl.classList.add("hidden"); return; }
  suggEl.classList.remove("hidden");
  const h = document.createElement("h3");
  h.textContent = "同伴建议：" + describeSuggestion(s);
  suggEl.appendChild(h);
  const p1 = document.createElement("p");
  p1.textContent = s.reason || "";
  suggEl.appendChild(p1);
  const meta = document.createElement("p");
  meta.className = "meta";
  const labels = { pending: "待确认", confirmed: "已执行，等待结果", executed: "已完成", failed: "失败", rejected: "已忽略", expired: "已过期", stale: "已失效（场景变化）" };
  meta.textContent = "状态：" + (labels[s.status] || s.status) + (s.resultMessage ? " — " + s.resultMessage : "");
  suggEl.appendChild(meta);
  if (s.status === "pending") {
    const actions = document.createElement("div");
    actions.className = "actions";
    const ok = document.createElement("button");
    ok.textContent = "确认执行";
    ok.onclick = async () => {
      ok.disabled = true;
      try {
        const r = await fetch(`/api/suggestions/${encodeURIComponent(s.id)}/confirm`, { method: "POST" });
        const data = await r.json();
        if (data.suggestion) renderSuggestion(data.suggestion);
      } catch (e) {
        ok.disabled = false;
        meta.textContent = "确认失败：" + e;
      }
    };
    const no = document.createElement("button");
    no.className = "secondary";
    no.textContent = "忽略";
    no.onclick = async () => {
      no.disabled = true;
      const r = await fetch(`/api/suggestions/${encodeURIComponent(s.id)}/reject`, { method: "POST" });
      const data = await r.json();
      if (data.suggestion) renderSuggestion(data.suggestion);
    };
    actions.appendChild(ok);
    actions.appendChild(no);
    suggEl.appendChild(actions);
  } else {
    const close = document.createElement("button");
    close.className = "secondary";
    close.textContent = "关闭";
    close.onclick = () => renderSuggestion(null);
    const actions = document.createElement("div");
    actions.className = "actions";
    actions.appendChild(close);
    suggEl.appendChild(actions);
  }
}

function handleEvent(ev) {
  if (ev.event === "snapshot") {
    connected = !!ev.data.connected;
    state = ev.data.state || {};
    llmConfigured = !!ev.data.llmConfigured;
    chatEl.textContent = "";
    (ev.data.messages || []).forEach(addMessage);
    renderStatus();
  } else if (ev.event === "state") {
    state = ev.data || {};
    renderStatus();
  } else if (ev.event === "connection") {
    connected = !!ev.data.connected;
    renderStatus();
  } else if (ev.event === "message") {
    addMessage(ev.data);
  } else if (ev.event === "suggestion") {
    renderSuggestion(ev.data);
  }
}

function connectSSE() {
  const es = new EventSource("/api/events");
  es.onmessage = (e) => { try { handleEvent(JSON.parse(e.data)); } catch (_) {} };
  es.onerror = () => { connected = false; renderStatus(); };
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const text = input.value.trim();
  if (!text) return;
  input.value = "";
  sendBtn.disabled = true;
  addMessage({ role: "user", text });
  try {
    const r = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });
    const data = await r.json();
    if (!r.ok) addMessage({ role: "system", text: "发送失败：" + (data.error || r.status) });
    else if (data.suggestion) renderSuggestion(data.suggestion);
    if (data.error) addMessage({ role: "system", text: "AI 暂时不可用：" + data.error });
  } catch (err) {
    addMessage({ role: "system", text: "网络错误：" + err });
  } finally {
    sendBtn.disabled = false;
    input.focus();
  }
});

renderStatus();
connectSSE();
input.focus();
