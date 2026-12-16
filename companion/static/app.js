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

// ---------- 实时观测面板 ----------
const dcardsEl = document.getElementById("dcards");
const dupdatedEl = document.getElementById("dupdated");

function card(title, bodyNode) {
  const c = document.createElement("div");
  c.className = "dcard";
  const h = document.createElement("h4");
  h.textContent = title;
  c.appendChild(h);
  c.appendChild(bodyNode);
  return c;
}

function kvNode(pairs) {
  const d = document.createElement("div");
  d.className = "kv";
  d.textContent = pairs
    .filter(([, v]) => v !== null && v !== undefined && v !== "")
    .map(([k, v]) => `${k}：${v}`).join("\n");
  return d;
}

function listNode(items) {
  const ul = document.createElement("ul");
  for (const it of items) {
    const li = document.createElement("li");
    li.textContent = it;
    ul.appendChild(li);
  }
  return ul;
}

function renderDashboard(d) {
  dupdatedEl.textContent = `${d.updated} · ${d.connected ? "已连接" : "未连接"}`;
  dcardsEl.textContent = "";

  const q = (d.quests || [])[0] || {};
  const dest = (typeof q.destX === "number" && q.destX >= 0) ? `(${q.destX},${q.destY})` : "";
  dcardsEl.appendChild(card("任务", kvNode([
    ["任务", q.confName],
    ["进度", `${q.curValue ?? "?"}/${q.maxValue ?? "?"}`],
    ["目的地", dest],
    ["描述", (q.desc || "").replace(/\n/g, " ").slice(0, 120)],
  ])));

  const p = d.player || {};
  const xw = d.xiuwei ? `${d.xiuwei[0]}/${d.xiuwei[1]}` : (d.bottleneck ? "已满（陷入瓶颈）" : "未知（按 J 面板读）");
  dcardsEl.appendChild(card("角色", kvNode([
    ["场景", d.scene], ["phase", d.phase], ["境界", d.grade],
    ["修为", xw], ["HP", `${p.hp ?? "?"}/${p.hpMax ?? "?"}`],
    ["exp", p.exp], ["位置", `(${p.x ?? "?"},${p.y ?? "?"})`],
    ["灵石", d.bag && d.bag.lingshi],
  ])));

  const uiNode = document.createElement("div");
  for (const u of d.uis || []) {
    const b = document.createElement("div");
    b.className = "kv";
    b.textContent = `▸ ${u.ui}\n  文本：${(u.texts || []).slice(0, 8).join(" | ").slice(0, 180)}\n  元素：${(u.elements || []).slice(0, 8).join(" ")}`;
    uiNode.appendChild(b);
  }
  if (!(d.uis || []).length) uiNode.appendChild(kvNode([["活动界面", "无"]]));
  dcardsEl.appendChild(card("界面", uiNode));

  const bag = d.bag || { items: [] };
  const bagNode = document.createElement("div");
  const grid = document.createElement("div");
  grid.className = "baggrid";
  for (const it of (bag.items || []).slice(0, 40)) {
    const s = document.createElement("span");
    s.textContent = `${it.name} ×${it.count}`;
    grid.appendChild(s);
  }
  bagNode.appendChild(grid);
  dcardsEl.appendChild(card(`背包（${bag.total ?? 0} 种）`, bagNode));

  const mem = d.memory || {};
  const memItems = Object.entries(mem.memo || {}).map(([k, v]) => `${k}：${v}`)
    .concat((mem.recent || []).map((r) => `日记：${r}`));
  dcardsEl.appendChild(card("记忆（备忘录+日记）",
    memItems.length ? listNode(memItems.slice(0, 10)) : kvNode([["内容", "空（模型探索中会自动记录）"]])));

  const ag = d.agent;
  if (ag) {
    const wrap = document.createElement("div");
    const goal = document.createElement("div");
    goal.className = "kv muted";
    goal.textContent = `目标：${ag.goal || "?"}`;
    wrap.appendChild(goal);
    for (const s of ag.steps || []) {
      const row = document.createElement("div");
      row.className = "kv";
      row.textContent = `${s.t} ${s.ok ? "✔" : "✘"} ${s.action || "?"} ${s.ok ? "" : `${s.code || ""} ${s.msg || ""}`} (${s.latency_ms ?? "?"}ms)`;
      if (!s.ok) row.style.color = "#f85149";
      wrap.appendChild(row);
    }
    if (!(ag.steps || []).length) wrap.appendChild(kvNode([["动作", "暂无"]]));
    dcardsEl.appendChild(card("Agent 动作流（审计）", wrap));
  } else {
    dcardsEl.appendChild(card("Agent 动作流", kvNode([["状态", "尚未运行（agent_cli.py run）"]])));
  }
}

async function pollDashboard() {
  try {
    const r = await fetch("/api/dashboard");
    renderDashboard(await r.json());
  } catch (e) { /* 下轮重试 */ }
}
setInterval(pollDashboard, 2500);
pollDashboard();
