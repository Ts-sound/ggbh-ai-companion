# AI 游戏同伴（外部服务 + 桥接工具）

与模组内桥接配合：模组提供 `GET /state`、`POST /command`（默认 `127.0.0.1:18765`），本服务负责 LLM 对话、主动建议和网页确认；
`tools/` 下的 CLI 用于像真人一样**读屏→决策→动作**地操作游戏（主线游玩、接口实测）。

## 目录结构

```
companion/
├── companion/          # 同伴服务本体（FastAPI + LLM + 建议卡会话）
├── static/             # 网页聊天前端
├── tests/              # pytest（含 mock_mod 模拟模组）
├── templates/          # 自动进游戏用的图像模板（announcement_ok 等）
├── tools/
│   ├── ctl.py          # 统一 CLI：读屏/点击/移动/对话/战斗/扫描/截图
│   ├── debug_game.py   # 冷启动自动进档（模板图像点击）
│   └── ggbh/
│       ├── bridge.py   # 桥接 HTTP 客户端：cmd() / state() / health()
│       ├── screen.py   # 结构化读屏：dump/hud/read_anima/find_button
│       ├── actions.py  # 动作：go/click/adv/talk/fight/scan/watch/shot
│       └── capture.py  # WGC 按窗口截图（wgc）+ 帧坐标真实点击（wgcclick）
├── probes/             # 历史接口实测脚本（第 1–11 轮），只留档；README 有轮次表
├── play/               # 主线游玩脚本（整段自动流程）
└── debug_shots/        # 运行产物：截图、probe/play 日志（体积大，按需保留）
```

文档在仓库 `../docs/`：`api-test-results.md`（接口实测结论）、`companion-guide.md`（状态→动作矩阵）、
`api-inventory.md`（游戏接口盘点）、`play-log.md`（主线游玩逐步日志）、`plans/`（计划）。

## 启动服务

```powershell
cd F:\workspace\dsh-ws\reverse\modwork\GGBHCheat\companion
uv sync
# 复制并填写配置（不要把真实 Key 提交到仓库）
Copy-Item config.example.json config.json
uv run python server.py
```

打开 `http://127.0.0.1:8765/`。服务启动后会轮询模组桥接；进入游戏存档后顶部显示“模组已连接”。
局域网访问：把 `config.json` 的 `host` 改为本机局域网 IP（当前为 `192.168.0.102`），即可用
`http://192.168.0.102:8765/` 从同一局域网的其它设备打开。注意不要把该端口暴露到公网。

配置字段：`bridgeUrl`、`llm.baseUrl/apiKey/model`、`persona`、`proactive`；可用环境变量覆盖
（`COMPANION_LLM_BASE_URL` 等）。

## 工具用法（在 companion 目录下）

### 统一 CLI：`tools/ctl.py`

所有读屏与动作走这一个入口（**每步先读屏再决定，不盲点**）：

```powershell
uv run python tools/ctl.py obs                        # 结构化读屏：state+dialogue+ui+quests+场景
uv run python tools/ctl.py hud                        # 全部 UI 文本（看面板/格子读数，如 灵气：）
uv run python tools/ctl.py click 确定                 # 按文字点 active 按钮（可加 path 片段）
uv run python tools/ctl.py click 客栈 Fix/2004
uv run python tools/ctl.py go 18 10                   # path_check → move_to → 等站立
uv run python tools/ctl.py adv 6                      # 连点 确定/开始战斗/进入/继续/投宿
uv run python tools/ctl.py talk 15                    # 推进剧情对话（选项/btnNext）
uv run python tools/ctl.py fight 40                   # 战斗技能左右槽轮换直到结束
uv run python tools/ctl.py scan 18 9 --radius 6 --threshold 20   # 按环扫 HUD 灵气值
uv run python tools/ctl.py watch 2 5                  # 每 2 秒读屏 5 次
uv run python tools/ctl.py wgc name                   # WGC 按窗口截图（不受遮挡/不用切前台）→ debug_shots/name.png
uv run python tools/ctl.py wgcclick 1342 565          # 按 WGC 帧坐标换算屏幕坐标并真实点击（切前台后还原）
uv run python tools/ctl.py shot name                  # 临时切前台整屏截图到 debug_shots/，截完还原前台（不设 topmost）
uv run python tools/ctl.py cmd probe_quests           # 发任意桥接命令（key=value 或 JSON）
```

PowerShell 注意：给 `cmd` 传参用 `key=value`（如 `uiType=UIBase path=G:btnOK kind=button`），
直接传 JSON 会被 PowerShell 吞引号。

WGC 截图（`wgc` / `wgcclick`）依赖 `windows-capture`（本机已装：`uv pip install windows-capture`）。
它按窗口抓帧，不受前台窗口遮挡影响；`wgcclick` 用于 Button.onClick 触发不了的指针点击。

### 自动进游戏：`tools/debug_game.py`

冷启动 → 公告确认 → 模组菜单 → 开始游戏 → 存档 → 进图，全程模板匹配（`templates/`）：

```powershell
uv run python tools/debug_game.py flow --watch 8
```

### 游玩脚本：`play/`

整段自动流程的旧脚本（`play_main_quest.py`、`play_fight.py`），细节见 `play/README.md`。
日常单步操作优先用 `tools/ctl.py`。

### 历史实测脚本：`probes/`

第 1–11 轮接口实测脚本，仅供复现与留档；轮次表见 `probes/README.md`。

## 测试与模拟模组

```powershell
uv run pytest -q
# 无游戏时用模拟模组验证完整链路：
uv run python tests\mock_mod.py 18765   # 另一个终端
$env:COMPANION_BRIDGE_URL='http://127.0.0.1:18765'
uv run python server.py
```

## 已知限制

- 会话只保存在内存，重启服务会清空；建议卡也会丢失。
- 修改器面板打开或任意全屏 UI/对话打开时 `uiBlocking=true`，模组拒绝移动。
- LLM 延迟决定回复速度；主动建议不是实时控制。
- 游戏窗口截图走 `tools/ctl.py shot`：临时切前台（Alt 解锁），截完还原原前台窗口，**不设 topmost**；决策以结构化快照为准。
- 同伴服务仅监听本机回环地址；不要把端口暴露到局域网/公网。
