# 主线游玩日志（逐步记录）

> 规则：每做一步操作都在这里记一行「状态 → 动作 → 观察/结论」，只记已发生的实测。
> 决策原则：先结构化读屏（state + dialogue_state + ui_snapshot + probe_quests + scene_snapshot），
> 只对 active&&interactable 的元素动作，禁止盲点。工具：`companion/tools/ctl.py`。
> 存档：第一个存档「那鹤轩」（出生 (19,9)，地图 200×200 areaId=1）。

## 2026-12-15 第一段（旧进程 v22，任务「前往太行山」→「提升修为」）

| 时间 | 当前状态（读屏） | 动作 | 观察 / 结论 |
|---|---|---|---|
| 22:10 | 战斗场景 Battle，玩家 hp 999999/999999（此前 `god`），已点「开始战斗」 | `play_fight.py`：技能左右槽轮换 30 轮 | 战斗概况「迷雾竹林 00:24 承受伤害 158 造成伤害 0」；战斗结束出现台词「（它似乎没有追上来的打算，就这样逃走吧！）」 |
| 22:13 | 结果 UI `Root/Item1/G:btnOK`「确 定」 | `ui_click` | 回 SceneMap (16,12)；对话「（凭我现在的状态，根本无法战胜敌人...先回城镇休整吧。）」 |
| 22:13 | 对话选项 ['确定'] | `dialogue_option[0]` | 对话关闭；任务变为「回城镇休整」dest=(12,6) |
| 22:24 | 地图 (16,12) | `move_to(12,6)` → arrived | 新达镇：子建筑 坊市/客栈/酒馆/琅琊阁/建木 |
| 22:25 | 新达镇菜单 | 点「客栈」(`Fix/2004/.../Icon`) → 点「投宿」(`G:btnOK`) | 客栈 UI 文本：休息一下…灵石-50 需要5天；投宿后 HP 999999/999999（`god` 残留 hpMax）|
| 22:25 | 对话「（在回去挑战敌人之前，我得先寻一处灵气充沛的修炼之地，提升自己的修为。）」 | `dialogue_option[0]` 确定 | 任务变为「提升修为」（type=111，无目的地）：寻找灵气充沛之地修炼 / 突破靠聚气丸（坊市购买） |
| 22:31 | (12,6) 新达镇 | 读 `probe_quests`、`ui_snapshot` | 出现修炼教学 UI：「移动至灵气充沛的地形（蓝色灵气）」「使用 T 点击右下方修炼图标 进行修炼」；`btnImmortal`(T) active=false |
| 22:52 | 读 `g.data.grid.allGrid`（`get` 前 25 项） | 只读 | GridData 字段：anima(灵气)/animaMax、geomancy/geomancyMax、medicinal…；row0 样例 anima 6~15 |
| 22:57 | (19,9) 愚村 | `get` HUD 对比 | HUD「灵气：0」；(`18,9`)=11、(`18,10`)=13 → HUD 灵气 = GridData.anima |
| 23:15 | 游戏进程已不存在、桥接不可达（Player.log 最后是对话操作，无崩溃栈） | `tools/debug_game.py flow --watch 8` 冷启动 → 模板匹配进档 | 自动进档成功；**存档回到「前往太行山」**（玩家 (19,9)，hp 310/315）→ 之前的进度未保存被丢弃 |

## 2026-12-15 第二段（23:15– 重走主线，v22）

| 时间 | 当前状态（读屏） | 动作 | 观察 / 结论 |
|---|---|---|---|
| 23:16 | 读档后 SceneMap (19,9)，block 瞬态 true→false | `probe_quests` | 任务「前往太行山」dest=(16,12)，desc「前往太行山中，调查村民口中的妖怪。任务目标：灵宣镇西方」 |
| 23:18 | (19,9) | `move_to(16,12)` → arrived | 触发事件 UI「愚公移山」 |
| 23:18 | 事件文本第 1 页 + 按钮「确定」`Root/G:goAnim/.../Button` | `ui_click` 确定 | 翻到第 2 页（阵法说明） |
| 23:19 | 第 2 页 | 确定 | 第 3 页 → 选项「接近山洞 / 暂且离开」 |
| 23:19 | 选项页 | `ui_click`「接近山洞」 | 「你刚靠近山洞，便感到了前所未有的危机！」确定页 |
| 23:20 | 连续「确定」 | `adv` 自动点 | 先「确定」→ 再出现「进入战斗」→ 点后进 VS 界面（`battleActive=true`） |
| 23:20 | VS 界面：`Grid/GameObject/G:btnBattle`（空文本按钮） | `ui_click` by path | 场景切 Battle；UI 出现「开始战斗」(Group:StartBattle/Image/G:btnStart) |
| 23:20 | Battle，`battle_diag`: isBattle=true、inputCtrlNull=false | 点「开始战斗」→ `fight 40` 技能轮换 | 约 27 秒后出现必败台词「（唔…这样下去我必败无疑！必须要想办法逃走。)」；玩家 hp 310/315→154/315 |
| 23:25 | 对话 active，visibleTexts=[]，清单有 `G:btnNext` | `ui_click G:btnNext` → `talk` | 下一句「…」（右名 武罗）→ 确定 → 对话结束；奖励 UI「获得道具/技能突破」`Image/Image/G:btnOK` |
| 23:25 | 奖励 UI | 点「确定」(`Image/Image/G:btnOK`) | 弹出战斗概况，按钮「确 定」`Root/Item1/G:btnOK` |
| 23:25 | 战斗概况 | `ui_click` by path | 回 SceneMap (16,12)；对话「（凭我现在的状态，根本无法战胜敌人...先回城镇休整吧。）」|
| 23:26 | 对话选项 ['确定'] | `dialogue_option[0]` | 任务「回城镇休整」dest=(12,6) |
| 23:26 | 地图 (16,12) | `move_to(12,6)` → arrived | 新达镇菜单出现 |
| 23:26 | 新达镇 | 点「客栈」`Fix/2004` → 点「投宿」`G:btnOK` | HP 154→315/315；对话「（在回去挑战敌人之前，我得先寻一处灵气充沛的修炼之地，提升自己的修为。）」|
| 23:26 | 对话选项 ['确定'] | `dialogue_option[0]` → `close_all_ui` | 任务「提升修为」(type=111，无目的地) |
| 23:27 | (18,9)，HUD 灵气=11 | 读 `btnImmortal` | active=false（未满足修炼条件）|
| 23:28 | (18,10)，HUD 灵气=13 | 读 `btnImmortal` | active=false（仍未满足，阈值待查）|
| 23:29 | 地图菜单 | 截图（Alt 解锁前台；当时误加了 topmost 置顶，后来已去掉并改回临时切前台+还原） | 看到了教学提示与「最新任务 主 提升修为(0/1)」；ESC 菜单含「保存游戏」|
| 23:30 | 读 `g.conf.worldGridInfoTip._allConfList`（前 25 项） | `get` | 灵气(type=1)档位：level1 value=0 白、level2 30 白、level3 100 绿、level4 200 品红、level5 300 橙 |
| 23:31 | (18,9) 周围 radius 4 扫描 | `scan 18 9 4 20` | 灵气 11~13（(17,9)=11、(18,8)=11、(18,10)=13）；移动耗天数，弹「本月时间不足，是否跳过本月」→ 点「是」(`Window/G:imgBg/G:btn1`) 跳过本月后可继续 |
| 23:35 | 整理 companion | 建立 `tools/ggbh` 包、移动 probes/、play/、删除临时脚本 | `uv run pytest -q` 13 passed；`tools/ctl.py obs` 可用（当前 (18,10)，block=false）|

## 2026-12-15 第三段（23:40– 保存进度 / 界面整理）

| 时间 | 当前状态（读屏） | 动作 | 观察 / 结论 |
|---|---|---|---|
| 23:40 | 整理提交后复查：ESC 菜单开着，玩家 (11,5)，block=true；任务「提升修为」0/1 | `ctl.py obs` | ESC 菜单按钮清单：回到游戏 `G:goButton/Grid/Button/G:btnClose`、保存游戏 `G:btnSave`、重新载入当前存档 `G:btnReloadCache`、游戏设置 `G:btnSetting`、返回主界面 `G:btnReturnMain`、退出游戏 `G:btnExit` |
| 23:41 | 同上 | `ctl.py click 保存游戏 G:btnSave` | 点击成功；2 秒后 `uiBlocking` 变 false、菜单自动关闭 → 保存完成（PASS：保存不再依赖键盘 ESC 手动开菜单，菜单开着时直接 `ui_click` 即可） |
| 23:43 | 发现游戏窗口被设成了 topmost（WS_EX_TOPMOST 一直置前） | `SetWindowPos(HWND_NOTOPMOST)` 清除 + 修改 `tools/ggbh/actions.py` 的 `shot()`（不再 `HWND_TOPMOST`，改为临时切前台、截完还原原前台） | exstyle 0x108 → 0x100，topmost=false；README/guide/api-test 同步改掉"置顶"说法 |

## 当前状态（截至 2026-12-15 23:45）

- 游戏进程在跑（v22 桥接 127.0.0.1:18765）；存档「那鹤轩」，玩家在 (11,5)，hp 315/315。
- 主线任务：「提升修为」0/1（寻找灵气充沛之地修炼）。
- **已点「保存游戏」**（菜单关闭、block=false）；若存档生效，退出重进应停在 (11,5)「提升修为」。
- 待解开：修炼条件的精确阈值/蓝色灵气地形；找到后点修炼（T）走完突破流程。

## 待续
