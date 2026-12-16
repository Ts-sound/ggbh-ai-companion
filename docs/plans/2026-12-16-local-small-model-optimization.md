# GGBHCheat 本地小模型接入全面优化方案

| 项 | 值 |
|---|---|
| 日期 | 2026-12-16 |
| 状态 | 设计已获用户批准（回复「y」）；实现待另行授权后按 writing-plans 启动 |
| 范围 | 仅 `companion/`（Python 服务与工具层）+ `docs/`；**mod 零改动（冻结 v31）** |
| 目标模型 | 本地 OpenAI 兼容运行时（Ollama / llama.cpp / vLLM），档位自适应 ≤3B–8B |
| 角色定位 | 双模式统一层：聊天建议模式（现有 Web 同伴）+ 自主游玩模式（playbook 驱动） |
| 关联文档 | [companion-guide](../companion-guide.md)、[api-inventory](../api-inventory.md)、[api-test-results](../api-test-results.md)、[play-log](../play-log.md)、[scene-data-inventory](../scene-data-inventory.md) |
| Timeline | tree-9a473bf125d321d9 / local-model-plan |

## 1 Overview（目标与非目标）

**目标**：让本地小模型在不依赖云端强模型、不依赖人工临时脚本的前提下，稳定使用本项目的全部已验证玩法能力：

1. 每步只读一份 ≤~1200 token 的语义观测（含「当前能做什么」清单），不再灌原始 Unity 路径 JSON。
2. 每步只从一个**封闭动作 catalog**（~18 个语义动作）里选一个动作，参数为枚举/整数/受控字符串，服务端校验后执行。
3. 已验证的链式玩法（树妖魂珠交付、天道筑基、结晶突破等）codify 为**配方 recipe**：前置校验→步骤序列→后置验证→重试/恢复，小模型只在分支点决策。
4. 坑知识（丹药走 use_item、圆形突破按钮替代、月不足弹窗、天劫倒计时等）进机器可读 `playbook.yaml`，配 `lookup` 动作按需取用。
5. 弱模型档位自动降级为「编号菜单」协议；强档位用 JSON schema 约束输出。
6. 有评测 harness：mock_mod 剧本 + golden trace 回放，量化链成功率/步数/token/人工干预。

**非目标**：不改 mod（铁律三问见 §17）；不替换现有 Web UI 与建议卡确认流；不引入 LangChain 等通用 agent 框架；不做图像识别决策；不做云依赖；P2 之前不做存档 checkpoint 续跑。

## 2 术语表

| 术语 | 定义 |
|---|---|
| observe / 观测快照 | `observe()` 编译出的语义化当前状态 JSON，含 phase/玩家语义属性/任务步/告警/affordances/diff |
| phase | 场景语义枚举：`map / dialogue / battle / ui_block / upgrade / reward / dead / loading` |
| affordance | 观测里「当前可执行动作+现成参数+一句理由」清单，是模型决策的唯一候选来源 |
| catalog / 动作目录 | 封闭语义动作集合；每个动作= args schema + 前置 + 编译序列 + 后置 + 重试/超时 + 错误码 |
| recipe / 配方 | 多动作有序链（含验证点），codify 自 play-log 已验证玩法 |
| playbook | `playbook.yaml`：境界/物品/材料/丹药最优表/坑/配方索引，机器可读知识库 |
| JSON 协议 | 模型输出 `{"action","args","reason"}`，schema 约束（4B+ 档位） |
| 菜单协议 | 同一 catalog 渲染为编号选项，模型只回复编号（≤3B 档位） |
| guardrail / 护栏 | 白名单、禁读清单、速率限制、参数校验、单步单动作等强制约束 |
| watchdog | 桥接/主线程超时与游戏崩溃监测，触发恢复梯或 cold_start 重放 |
| golden trace | 从 play-log 提炼的命令级 jsonl 回放序列，用于评测与回归 |

## 3 现状缺口（实测证据）

| # | 缺口 | 证据 |
|---|---|---|
| 1 | 服务侧 LLM 仅 `propose_move_to/propose_stop` 两工具；玩法链在 docs 散文与 tmp 脚本，机器不可执行 | `companion/companion/app.py`、`llm.py` TOOLS、`companion/tmp_play.py` |
| 2 | 观测为原始 JSON：clone 长路径、texts≤200/界面、无 affordance；全量 state 进 system prompt | v31 `ui_snapshot`；`app.py _build_messages` |
| 3 | ~50 条自由 path/args 桥接命令，无前置/后置校验与错误分类；选错即崩/卡 | AGENTS 桥接命令表；`main_thread_timeout` 实测坑 |
| 4 | 链式玩法无断点续跑；重启回固定存档点需人工重放 A→B→C | play-log 第十一段 |
| 5 | 坑知识仅 prose：PropSelect 对丹药无效、圆形突破按钮不在任何清单、月不足弹窗、天劫=撑倒计时 | AGENTS「已知坑」、api-test-results 第 16–18 轮 |
| 6 | 无弱模型协议/token 预算/agent 评测；13 个 pytest 只覆盖服务逻辑 | `tests/mock_mod.py`、`tests/test_companion.py` |

## 4 Technical Decisions（方案对比与取舍）

| 方案 | 内容 | 权衡 | 结论 |
|---|---|---|---|
| 1 companion 侧三层编译 | mod 不动；companion 增观测编译器+封闭 catalog/配方+agent 协议/运行器+playbook | 符合冻结铁律；已验证链全部 codify；mock_mod 可测；代价 companion 增 ~2–3k 行 | ✅ 采纳 |
| 2 mod 侧加语义命令 | mod 增 `breakthrough/submit/auto_battle` 高层命令与事件推送 | 路径最短，但三问第①问=「companion 组合能做到」→ 违反铁律 | ❌ |
| 3 RAG 文档+自由工具调用 | 小模型检索 docs 后自由调 ~50 命令 | 新代码最少；弱模型驾驭不了自由 path 面，链成功率预期极低 | ❌（仅保留 lookup 思想） |

取舍说明（YAGNI）：菜单协议不是额外功能而是同一 catalog 的另一种渲染（~100 行），≤3B 必需；GBNF grammar 为可选项（llama.cpp 才有收益），默认关闭；不建向量库，playbook 规模小（<200 条）用键值 lookup 足够。

## 5 Architecture

```mermaid
flowchart TD
  MOD[mod CompanionBridge v31 冻结<br/>127.0.0.1:18765 /state /command] --> BC[BridgeClient + Poller 0.3s]
  BC --> OBS[observe.py 观测编译器<br/>phase/语义属性/affordances/diff ≤1200tok]
  PB[playbook.yaml 知识库] --> OBS
  PB --> CAT[catalog.py 封闭动作+校验]
  PB --> REC[recipes.py 配方执行器]
  OBS --> RUN[agent.py 运行器<br/>单步单动作+token预算+历史摘要]
  CAT --> RUN
  REC --> RUN
  RUN --> PROTO[protocol.py JSON/菜单 双协议+档位自适应]
  PROTO --> LLM[llm.py OpenAI 兼容适配<br/>Ollama / llama.cpp / vLLM]
  RUN --> GUARD[guard.py 护栏+watchdog+恢复梯]
  GUARD --> BC
  RUN --> WEB[Web UI 聊天建议模式<br/>建议卡确认流不变]
  EVAL[eval harness: mock_mod 剧本 + golden trace] --> RUN
```

模块清单（新增/修改）：

| 模块 | 职责 | 非职责 |
|---|---|---|
| `companion/companion/observe.py`（新） | 读口→语义快照；affordance 计算；diff；token 预算裁剪 | 不执行任何写操作 |
| `companion/companion/catalog.py`（新） | 动作注册表：args schema/pre/post/编译序列/错误码；校验器 | 不含多步链（归 recipes） |
| `companion/companion/recipes.py`（新） | 配方 DSL 解析与执行器；验证点；重试/恢复调用 | 不直接发桥接命令（走 catalog） |
| `companion/companion/agent.py`（新） | step 循环；自主模式 goal stack；分支点策略；历史摘要 | 不解析模型原始文本（归 protocol） |
| `companion/companion/protocol.py`（新） | JSON/菜单渲染与解析；schema/grammar 生成；档位选择 | 不调 LLM（归 llm.py） |
| `companion/companion/guard.py`（新） | 白名单/禁读/速率/单步单动作；watchdog；恢复梯 | 不做业务决策 |
| `companion/companion/playbook.yaml`（新） | 境界/物品/材料/最优丹药/坑/配方索引 | 不含执行逻辑 |
| `app.py / llm.py / session.py / config.py`（改） | 接入 runner；TOOLS 由 catalog 生成；建议卡泛化；档位配置 | 见 §13 迁移点 |
| `tools/`（不变） | 人工/强模型宏层保留，作为 catalog 编译序列的来源与对照 | 不被小模型直接调用 |

## 6 Data Model 与格式规范

### 6.1 observe 快照（≤~1200 token；超出按 diff>alerts>affordances>quest>player 顺序裁剪）

```json
{
  "v": 1,
  "tick": 1842,
  "phase": "upgrade",
  "player": {"grade": "结晶初期", "gradeID": 9, "hp": [1000628, 1000628], "exp": 9260, "expCap": 11520, "xy": [17, 8]},
  "quest": {"title": "突破金丹境", "step": "0/1", "need": ["金丹材料", "最高品丹药"]},
  "alerts": [{"kind": "popup", "text": "本月时间不足", "auto": "confirm_popup"}],
  "affordances": [
    {"action": "breakthrough_best", "args": {"target": "金丹"}, "why": "修为满且材料在包"},
    {"action": "add_exp_1000", "args": {"n": 3}, "why": "修为未满"},
    {"action": "save_game", "args": {}}
  ],
  "diff": ["exp +1000", "ui UpGrade 打开"]
}
```

来源映射：phase←`state.scene/inMap/uiBlocking`+`dialogue_state`+`battle_diag`；grade←`attrs`+境界映射表（不读 DynInt 对象）；exp/expCap←UpGrade/PlayerInfo texts（截断时 `ui_get` 补）；quest←`probe_quests`；alerts←`ui_snapshot` 弹窗模式；affordances←catalog.pre 逐条求值。

### 6.2 动作请求/响应（JSON 协议）

```json
{"action": "breakthrough_best", "args": {"target": "金丹"}, "reason": "修为满，选天道方式"}
```

```json
{"ok": true, "action": "breakthrough_best", "steps": 12, "verify": {"gradeID": 10}, "error": null, "observe": {"v": 1, "phase": "map"}}
```

失败：`{"ok": false, "error": {"code": "E_PRECONDITION", "msg": "修为未满", "hint": "add_exp_1000"}, "observe": {...}}`。**每次响应必带最新 observe**，模型无需另读。

### 6.3 错误码

| code | 含义 | 默认恢复 |
|---|---|---|
| E_INVALID_ARG | 参数不在 schema/枚举/边界内 | 回 affordances 重选 |
| E_PRECONDITION | 前置不满足 | 回 hint 动作 |
| E_NOT_FOUND | 界面元素/物品不存在 | 重读 observe；禁盲点 |
| E_BLOCKED_UI | 非预期 UI 阻挡 | close_ui / confirm_popup 后重试 1 次 |
| E_DIALOGUE_ACTIVE | 对话中禁止该动作 | advance_dialogue |
| E_BATTLE_ACTIVE | 战斗中禁止该动作 | auto_battle |
| E_TIMEOUT_MAIN | 主线程超时（桥接无响应） | watchdog：重连→close_all_ui→cold_start 重放 |
| E_BRIDGE_DOWN | 桥接/游戏进程不在 | cold_start |
| E_STEP_FAILED | 配方步骤重试耗尽 | 中止配方，报验证点差异 |
| E_RATE_LIMIT | 超速率限制 | 等待后重试 |
| E_FORBIDDEN | 触禁读/白名单外动作 | 拒绝并记录审计 |

### 6.4 菜单协议（≤3B 档位；同一 catalog 渲染）

```text
状态：结晶初期 | 任务：突破金丹境 0/1 | 修为 9260/11520
1 breakthrough_best(target=金丹)  修为满且材料在包
2 add_exp_1000(n=3)               修为未满
3 save_game()
4 wait()
只回复编号。
```

解析规则：仅接受 `^\s*\d+\s*$`；越界/非数字→重发菜单（最多 2 次）后转 wait。

### 6.5 playbook.yaml（片段）

```yaml
grades: {3: 炼气后期, 6: 筑基初期, 7: 筑基中期, 8: 筑基后期, 9: 结晶初期, 10: 金丹初期}
exp_offset: 2346          # 修为 = exp - 2346（筑基起实测）
pills_best: {筑基: 1011461, 化晶: 1011476, 金丹: null}   # null=待实测后补
breakthrough_materials:
  筑基天道: [5031726, 5031736, 5031746, 5031756, 5031766, 5031776, 5081015, 5081025, 5081035]
  结晶: [5081075, 5081085, 5081095, 5081105]
pitfalls:
  - id: propselect_pill
    rule: 丹药不进 PropSelect 选择流，直接 use_item
  - id: round_break_btn
    rule: 圆形突破按钮不在任何清单；用 btnUpLev（text=修为数字）替代
  - id: tribulation
    rule: 天劫战=撑倒计时（battle_skill 轮换），不是击杀
  - id: month_popup
    rule: 「本月时间不足」点 是（G:imgBg/G:btn1）
recipes: [chain_a_shuyao, chain_b_tiandao, chain_c_jiejing]
```

### 6.6 配置档位（config.json 增量）

```json
{"agent": {"mode": "chat", "tier": "auto",
  "profiles": {
    "small": {"max_ctx": 4096, "protocol": "menu", "observe_budget": 900},
    "mid":   {"max_ctx": 8192, "protocol": "json", "observe_budget": 1200},
    "large": {"max_ctx": 16384, "protocol": "json", "observe_budget": 1600, "grammar": false}},
  "auto_rule": "模型名含 1.5b/3b → small；4b/7b/8b → mid；其余 large",
  "rate_limit_per_min": 30, "step_timeout_sec": 120}}
```

### 6.7 golden trace（jsonl，评测与回归）

```json
{"tick": 120, "cmd": "invoke", "args": {"targetKind": "static", "typeName": "CheatOps", "method": "AddExp", "args": [1000]}, "expect": {"exp_delta": 1000}}
```

## 7 Interfaces（对外 API）

| 方法/路径 | 入参 | 出参 | 说明 |
|---|---|---|---|
| GET `/api/observe` | — | observe 快照 | 人/模型共用读口 |
| GET `/api/catalog` | — | 动作表+args schema+当前 affordances | 菜单/grammar 生成源 |
| POST `/api/agent/step` | `{mode?, user_text?}` | `{reply?, action_result, observe}` | 单步：observe→LLM→校验→执行→验证 |
| POST `/api/agent/run` | `{goal, mode:"auto", max_steps}` | run_id | 自主模式启动；goal stack+配方驱动 |
| POST `/api/agent/stop` | `{run_id}` | ok | 停止自主运行 |
| GET `/api/lookup?q=` | 关键词 | playbook 条目 | 小模型按需取知识 |
| POST `/api/chat`（改） | 不变 | 建议卡改由 catalog 背书（`propose_action`） | 确认流不变 |
| GET `/api/events`（不变） | — | SSE | 增加 `action_result` 事件 |

## 8 动作 catalog（18）

| action | args | 前置 | 后置 | 编译要点（v31 命令） | 主要错误 |
|---|---|---|---|---|---|
| navigate | x,y:int | inMap 且无阻挡/战斗/对话 | movement=arrived | path_check→move_to→轮询 state | E_BLOCKED_UI |
| advance_dialogue | policy:enum | dialogue active | dialogue 结束 | talk 循环（TALK_ORDER+月不足弹窗） | E_STEP_FAILED |
| pick_option | index:int | visibleTexts 非空 | 选项被消费 | dialogue_option | E_NOT_FOUND |
| confirm_popup | — | alerts 有 popup | popup 消失 | ui_click 是/btn1 或 GetReward btnOK | E_NOT_FOUND |
| submit_quest_item | slot:int | 任务需材料且包内有 | 任务步+1 | probe_bag soleID→PropSelect AddSelectProps(__ref)→UpdateUI→OnOKClick→btnOK | E_PRECONDITION |
| use_best_pill | kind:enum | playbook 有最优 id | 境界/效果生效 | find_item→缺则 add_item→use_item | E_NOT_FOUND |
| add_exp_1000 | n:int 1..10 | — | exp+=1000n | invoke CheatOps.AddExp 循环+关 GetReward | E_TIMEOUT_MAIN |
| breakthrough_best | target:enum | 修为满+材料齐 | gradeID 提升 | 配方：btnUpLev→UpGrade 最优 toggle→btnAddRequire/btnAddRarity→ButtonUpGrade→天劫 auto_battle→UpGradeAttr→FateFeatureTip | E_PRECONDITION |
| auto_battle | strategy:enum(survive/kill) | battle active | battle 结束 | battle_skill 轮换+battle_diag 轮询+BattleEnd btnOK | E_STEP_FAILED |
| equip_skill | slot:enum, book:str | 包内有书 | 槽位装配 | probe_bag→ui_click 技能格+槽位 | E_NOT_FOUND |
| cultivate | tiles:int | 灵气格可达 | 修为增长 | scan→move→btnAnima | E_BLOCKED_UI |
| save_game | — | inMap | 存档成功 | esc→ui_click btnSave | E_BLOCKED_UI |
| cold_start | — | 游戏进程可启动 | inMap 存档点 | debug_game flow | E_BRIDGE_DOWN |
| close_ui | — | 有活动 UI | 无阻挡 | close_all_ui | E_TIMEOUT_MAIN |
| wait | sec:int 1..60 | — | 时间经过 | sleep+observe | — |
| lookup | q:str | — | 知识片段 | playbook 键值检索 | E_NOT_FOUND |
| stop | — | — | 移动停止 | stop | — |
| chat_reply | text:str | 聊天模式 | 消息入 session | session.add_message | — |

注册校验（catalog 加载时强制）：每动作必须有 args schema、pre、post、timeout、retry、错误码映射；编译序列只能引用 v31 已有命令；缺任一项拒绝注册（pytest 覆盖）。

## 9 Recipes 与执行器

DSL（yaml）：

```yaml
id: chain_b_tiandao
pre: {gradeID: 3, exp_full: true}
steps:
  - {do: add_item, args: {ids: [5031726, 5031736, 5031746, 5031756, 5031766, 5031776, 5081015, 5081025, 5081035, 1011461]}}
  - {do: ui_click, args: {text: "修为"}, post: {ui: UpGrade}}
  - {do: ui_click, args: {text: "天道筑基", kind: toggle}}
  - {do: ui_click, args: {text: "快速放入"}}
  - {do: ui_click, args: {path: "Group:GradeList/.../ButtonUpGrade"}, post: {ui: UpGradeAttr}}
  - {do: pick_fate, args: {prefer: [血祭入门]}}
  - {do: confirm_chain, args: {uis: [FateFeatureTip]}}
verify: {gradeID: 6}
on_fail: {retry: 1, then: abort}
```

已 codify 配方：`chain_a_shuyao`（TaskComplete→add_item 5041015→go(16,12)→PropSelect 交付）、`chain_b_tiandao`、`chain_c_jiejing`（洗髓丸/涤髓丸→一品化晶丹→天劫 survive）；`chain_d_jindan` 占位，实测后补（playbook pills_best.金丹 同补）。

执行器伪代码（可行性验证）：

```python
def run_recipe(r, ctx):
    if not check(r.pre, observe()): return err("E_PRECONDITION")
    for s in r.steps:
        for attempt in range(s.retry + 1):
            res = catalog.execute(s.do, s.args, ctx)      # 含 guard
            if res.ok and check(s.post, observe()): break
            if res.error.code in FATAL: return res
            guard.recover(res.error, ctx)                # popup/close_ui/wait
        else:
            return err("E_STEP_FAILED", step=s.id)
    return ok() if check(r.verify, observe()) else err("E_STEP_FAILED", verify=r.verify)
```

分支点策略：配方内固定步骤不询问模型；仅 `pick_fate`（气运选择）、对话选项偏好、突破方式确认（默认最优）三类节点允许模型决策，且候选来自 observe/playbook 枚举。

## 10 Agent 运行器与协议

step 伪代码：

```python
obs = observe()
excerpt = playbook.lookup(obs.phase, obs.quest)          # ≤400 tok
msgs = [system(persona + rules + excerpt + obs)] + summary(history)   # ≤600 tok
out = llm.generate(msgs, schema=CATALOG_SCHEMA if tier != "small" else None,
                   max_tokens=150, temperature=0)
act = protocol.parse(out, obs.affordances)               # json 或菜单编号
if not catalog.validate(act, obs): return feedback("E_INVALID_ARG", obs.affordances)
res = catalog.execute(act.action, act.args)              # guard 包裹
return {"action_result": res, "observe": observe()}
```

token 预算（单步合计 ≤~2.8k）：system+rules ≤400、playbook 摘录 ≤400、observe ≤1200、历史摘要 ≤600、输出 ≤150。历史摘要=每 10 步把旧消息压成「目标/已完成/失败」三行。

档位自适应：config `tier=auto` 按模型名规则（§6.6）；small=菜单协议；mid/large=JSON；llama.cpp 且 large 可选 GBNF（由 catalog schema 生成，默认关）。

聊天模式接入：`agent_turn` 改调 runner；建议卡类型泛化为 `propose_action{action,args,reason}`，Web 确认后才执行（现状不变）；`validate_tool_call` 保留 move/stop 兼容别名。

自主模式：goal stack（当前主线任务→配方索引）；配方确定性执行为主，模型仅分支点；每步审计 jsonl（tick/action/args/verify/error）。

## 11 Security Considerations（护栏）

- 仅回环桥接；无凭据入库；审计日志不含敏感值。
- 白名单分档：聊天模式=全部建议卡需人确认；自主测试模式=自动执行白名单（navigate/对话/战斗/交付/use_best_pill/add_exp_1000/breakthrough_best/save_game…），`set_attr/god/set` 默认仍需确认（防小模型误改坏档）。
- 禁读清单：Action/委托字段（onOKCall 等）、DynInt 包装对象直接 get（用 attrs/set 特判路径）。
- 单步单动作；速率 ≤30 动作/分；坐标边界校验（map width/height）；枚举外参数一律 E_INVALID_ARG。
- 禁盲点：点击前必须来自最新 observe 的 affordance/元素清单（继承 AGENTS 铁律 2/3）。

## 12 Error Handling 与恢复梯

恢复梯（由轻到重，每级最多 1 次）：① confirm_popup/close_ui → ② wait+重读 observe → ③ 重试当前步骤 → ④ 中止配方报验证点差异 → ⑤ watchdog：桥接重连 → ⑥ cold_start + 从最近配方起点重放（A→B→C 索引在 playbook）。游戏自身空引用崩溃（曾现于 UIFateFeatureGradeInfo.UpdateGradeInfo）走 ⑥。E_TIMEOUT_MAIN 立即停发命令等 watchdog，避免连发压垮主线程。

## 13 迁移点清单（不替换核心技术，仅扩展）

| 文件/函数 | 变更 | 兼容策略 |
|---|---|---|
| `app.py _system_prompt` | 规则文本迁 protocol/persona 配置 | 保留原规则语义 |
| `app.py _build_messages` | 改 observe+预算+摘要 | 单条 system 在前（Ollama Jinja 约束保留） |
| `app.py agent_turn / maybe_proactive` | 改调 runner | 返回结构 {reply,suggestion} 不变 |
| `app.py validate_tool_call` | 扩展为 catalog.validate 入口 | move/stop 别名保留 |
| `llm.py TOOLS / chat` | TOOLS 由 catalog 生成（聊天子集）；chat 增 schema/grammar 参数 | 未配置 LLM 行为不变 |
| `session.py` | suggestion 泛化 propose_action | 旧 move_to/stop 卡仍可确认 |
| `static/index.html` | 建议卡渲染泛化 action+args | 旧卡字段兼容 |
| `config.py` | 增 agent/tier/profiles | 缺省=chat+mid，旧 config 可用 |
| `tests/` | 增 catalog/observe/recipe/protocol 用例 | 原 13 用例不删 |
| `tools/*` | 不变 | 人工层继续可用 |

## 14 Testing Strategy 与评测

- 单测：catalog 注册校验、args 校验边界（bool/越界/枚举外）、observe 裁剪与预算、菜单解析、配方执行器（mock_mod）、错误恢复梯。
- 集成：mock_mod 剧本场景=交任务链/筑基链/结晶链/天劫战/月不足弹窗/桥接断开。
- 评测：golden trace 回放（play-log 提炼）+ 真实游戏无人值守重放 A→B→C；指标=链成功率、平均步数、单步 token、人工干预次数、E_* 分布；报告落 `docs/api-test-results.md` 新轮次。
- 验收门槛：P0 pytest 全绿（≥25 用例）；P1 真实重放干预 0；P2 small 档链 B 成功率 ≥80%（5 次）、mid 档 ≥90%。

## 15 Deployment 与运行时适配

同机部署：游戏+mod → companion 服务(:8000) → 本地推理（Ollama 默认 `http://127.0.0.1:11434/v1`；llama.cpp `:8080/v1`；vLLM 自定义）。档位参考：≤3B≈4G VRAM（菜单）、4B≈6G、7B/8B≈10G（JSON）。全离线可行；温度 0；超时 120s/步；LLM 断开时聊天模式回退提示、自主模式暂停 goal（不盲跑）。

## 16 Roadmap

| 阶段 | 交付 | 验收 | 估时 |
|---|---|---|---|
| P0 | observe.py+catalog.py+protocol.py+config 档位+聊天模式接入；清理 tmp_play/tmp_step | pytest ≥25 全绿；真实游戏 /api/observe ≤1200 tok；聊天卡可提议并确认执行 catalog 动作 | 1.5–2 人日 |
| P1 | recipes.py（A/B/C）+agent 自主运行器+guard/watchdog/恢复梯 | 真实游戏从存档点无人值守重放 A→B→C 成功、干预 0；单步 ≤2.8k tok | 2–3 人日 |
| P2 | 菜单档位+grammar 可选+playbook.yaml+lookup+eval harness+golden trace+checkpoint 续跑 | small 档链 B ≥80%、mid ≥90%（各 5 次）；评测报告入 docs | 2 人日 |

## 17 mod 零改动声明与三问记录

① 现有 v31 接口组合能否做到全部所需？=能（observe 读口、catalog 编译序列、配方均已有命令覆盖）。② 缺的是通用能力？=不适用（无缺口）。③ 能否一次补齐同类？=不适用。→ **本次不改 mod**。后续若真缺通用读口（如批量聚合读），按铁律一次补齐同类→实测→写 api-test-results→冻结新版本。

## 18 风险与边界情况

| 风险/边界 | 对策 |
|---|---|
| PlayerInfo texts>200 截断 | attrs+ui_get 补读；observe 不依赖截断文本 |
| 圆形突破按钮不在任何清单 | btnUpLev 替代已 codify 进 breakthrough_best |
| PropSelect 对丹药无效 | use_best_pill 直走 use_item（playbook pitfall） |
| 天劫战敌高血打不死 | auto_battle strategy=survive 撑倒计时 |
| 游戏自身空引用崩溃 | watchdog→cold_start+配方重放 |
| 重启回固定存档点 | P1 重放索引；P2 checkpoint（save_game+配方进度持久化） |
| 小模型幻觉参数 | 封闭枚举+affordance 候选+validate+失败回候选 |
| 上下文溢出 | 预算裁剪+diff+历史摘要 |
| Ollama 模板 system 位置 | 单条 system 置顶（沿用现状注释约束） |
| 主线程阻塞 | 禁读清单+E_TIMEOUT_MAIN 停发+watchdog |
| 并发写冲突 | 沿用 _agent_lock；自主运行与聊天互斥 |

## 19 工程清理与文档同步

P0 删除 `companion/tmp_play.py`、`companion/tmp_step.py`（链知识已在 play-log/配方）。同步更新：`docs/companion-guide.md` 增 catalog/observe 章节（P0）、`docs/api-inventory.md` 增服务侧 API（P0）、`README.md` 增本地模型接入说明（P2）、AGENTS.md 桥接表不变（mod 未改）。

## 20 批准记录

2026-12-16：澄清角色=双模式统一层（用户选择）；分节设计呈现后用户回复「y」批准。实现启动需另行授权，按 writing-plans 产出分批实施计划（P0→P1→P2，每批人工审查检查点）。

## 21 修订记录

| 日期 | 修订 | 触发 |
|---|---|---|
| 2026-12-16 12:40 | **playbook v2**：删除写死的材料/丹药 ID 表（原 §6.5 pills_best/breakthrough_materials），只保留「规则+教训+流程」；一切需求以游戏界面实际文本为准，ID 由模型用 `search_item` 现场发现 | 用户纠正：不能写死，要像日记/备忘录一样由模型探索记录（冷启动后任务直接是「突破筑基境」而非「击杀树妖」，证明写死流程必然过期） |
| 2026-12-16 12:44 | **新增本地记忆模块** `companion/memory.py`（entries 备忘录 + log 日记，存 `memory.json` 随仓库提交）：模型用 `remember{key,value}` 记录探索发现，`lookup` 检索，观测时注入 `view.memory`；运行结束自动写日记摘要（游戏重启回存档点后靠日记恢复"玩到哪了"） | 同上 |
| 2026-12-16 12:47 | **新增界面清单** `docs/ui-inventory.md`：每个界面（MapMain/FateFeature/UpGrade/UpGradeAttr/PropSelect/GetReward/FateFeatureTip/DramaFortuitous/Battle/BattleEnd/PlayerInfo/GameMemu/弹窗/剧情/建筑/技能面板）的实测内容、支持操作与坑 + 界面↔agent 动作映射 | 用户要求：先总结都有什么界面、每个界面有什么、支持什么操作 |
