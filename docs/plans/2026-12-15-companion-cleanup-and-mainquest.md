# 计划：整理 companion 目录 + 文档化 + 继续主线游玩验证

- 日期：2026-12-15
- 状态：执行中
- 归属：主线验证树 `tree-9a473bf125d321d9`（子任务 quest-anima / quest-next / closeout）

## 1. 现状（问题）

- `companion/` 根目录散落着临时脚本，没有索引，看不出做什么：
  - `probe_test*.py`（第 1–11 轮接口实测，历史留档）
  - `play_main_quest.py` / `play_fight.py`（主线游玩）
  - `step1.py` / `step2.py` / `step3.py` / `click_ok.py` / `obs_now.py`（本次调试的临时脚本，一次性）
  - `ctl.py`（340 行大杂烩：读屏/点击/移动/对话/战斗/扫描/截图都在里面）
- 文档只有 `docs/api-test-results.md`、`docs/companion-guide.md`、`docs/api-inventory.md`；第 11 轮之后（v22 通用层、主线游玩链路、灵气/修炼发现、月不足弹窗）**尚未回写**。
- 没有逐步游玩日志：每步交互只留在对话里，无法追溯。

## 2. 边界（不做什么）

- 模组源码保持 v22 冻结，不改；游戏内桥接已是 v22。
- 不改动同伴服务 `companion/companion/`、`static/`、`tests/` 的业务逻辑。

## 3. 目录整理（拆分）

```
companion/
  README.md            # 更新：目录地图 + 每个工具一句话 + 文档索引
  companion/ static/ tests/ templates/     # 同伴服务，保持不动
  tools/
    ctl.py             # 统一 CLI：cmd/obs/hud/watch/click/go/adv/talk/fight/scan/shot
    debug_game.py      # 冷启动自动进档（模板图像点击）
    ggbh/__init__.py
    ggbh/bridge.py     # 桥接 HTTP 客户端：cmd() / state()
    ggbh/screen.py     # 结构化读屏：dump / hud / read_anima / find_button
    ggbh/actions.py    # 动作：go / click / adv / talk / fight / scan / watch / shot
  probes/              # 历史接口实测脚本（probe_test*）只留档 + README 轮次表
  play/                # 游玩脚本（play_main_quest.py、play_fight.py）+ README
  debug_shots/         # 运行输出（截图/日志）
```

- 删除本次临时脚本：`step1.py`、`step2.py`、`step3.py`、`click_ok.py`、`obs_now.py`（功能已被 `tools/ctl.py` 子命令覆盖）。
- 移动脚本时修正 `Path(__file__).parent` 相对路径（改 `parent.parent`）。

## 4. 文档规范

- **每完成一个任务（Timeline 子任务）就 `git commit` 并 `git push`**；提交前跑 `uv run pytest -q`，提交信息写清任务与结果。
- `docs/play-log.md`（新建）：主线游玩逐步日志。每步格式：时间 / 当前状态（场景、坐标、HP、UI 阻挡）/ 动作 / 观察结论。
- `docs/api-test-results.md`：追加 Round 11–12：v22 通用层（invoke/get/scene_snapshot）能力与边界、主线链路、灵气读取（HUD 灵气 = GridData.anima）与修炼条件调查。
- `docs/companion-guide.md`：更新状态→动作矩阵（事件 UI 按按钮文字决策、月不足/跳过本月弹窗、剧情必败战斗、找蓝色灵气格修炼）。
- `docs/plans/*.md`：计划文档（本文件）。

## 5. 主线验证步骤（整理完继续）

1. 游戏内保存当前进度（ESC → 保存游戏），确认存档点。
2. 完成「提升修为」：用 HUD 灵气读数 / 地图蓝色灵气找灵气充沛格 → 点修炼（T）→ 突破 → 任务进度变化。
3. 推进到下一主线任务（回太行山或新任务），按同样"读屏→决策→动作"记录。
4. 收尾：保存、文档回写、git commit + push、Timeline 更新。

## 6. 验收标准

- companion 根目录只剩项目文件与目录（无临时脚本）；README 能查到每个脚本用途。
- `uv run pytest -q` 仍全过。
- 每步操作都能在 `docs/play-log.md` 追溯。
- 主线至少推进到下一条任务并留下证据。
