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

## 2026-12-15 第四段（23:45– 提升修为完成 → 前往城镇 → 琅琊阁）

| 时间 | 当前状态（读屏） | 动作 | 观察 / 结论 |
|---|---|---|---|
| 23:46 | 点 `get gprop=world path=...dynUnitData.gradeID` | 读修为 | **⚠️ main_thread_timeout，随后游戏进程崩溃**（Player.log: Crash!!!）。教训：不要用 `get` 去描述 `DynInt` 这类包装对象（枚举属性/读属性可能卡死主线程）；修为改用界面/奖励文本读 |
| 23:50 | 进程已退出 | `tools/debug_game.py flow --watch 6` 冷启动重进 | 读档成功：任务仍是「提升修为」0/1（23:41 的保存生效），但玩家位置是 (18,9)（不是保存时的 (11,5)）；flow 默认把玩家移到 (21,9) |
| 23:52 | 走到 (11,7)：HUD `经:11 纬:7 灵气:400`（=蓝色灵气格） | `ctl.py go 11 7` | 玩家站上蓝色灵气格（WGC 画面可见蓝色雾） |
| 23:53 | 找修炼入口 | `ctl.py cmd ui_click_text text=T`（误按 btnImmortal） | 打开了「仙法/器灵」界面（金虹破晓、剑一(0/10)…）→ **btnImmortal(T) 不是修炼按钮** |
| 23:55 | 读配置 `worldGridInfoTip`（灵气档位 0/30/100/200/300）、`worldTerrainType` | `get gprop=conf` | 辅助信息；未直接给出修炼条件 |
| 23:57 | 用 WGC 看游戏窗口：右下角出现「修」圆形图标，旁边 `灵气：400 风水：8 药材：8 金石：8` | `ctl.py wgc`（windows-capture） | 对照 decompiled `UIMapMainGridInfo`：`_OnAnimaClick → UnitActionGridGetExp` → **「修」= GridInfo 灵气项按钮 `btnAnima`**，点击=吸收灵气得修为 |
| 23:58 | 站在 (11,7)，block=false | `ui_click path=Group:GridInfo/LanguageGroup/Grid/Item/G:btnAnima` | 弹出「获得修为 +472」奖励 UI（「260/260」）→ `adv` 点 `Image/Image/G:btnOK`×2 关闭 → 任务仍 0/1（等突破） |
| 23:59 | 走到 (12,6) 新达镇 | 触发剧情对话「神秘人李四」：「修炼遇到瓶颈了吧？…一枚仙丹，定能助你一举突破至炼气中期！」 | visibleTexts=[] 纯文本；`talk` 点 btnNext 无进展——因为被「本月时间不足」弹窗挡住（点 是 跳过本月后重试成功）。之后出现选项「我买了（需要 灵石X400）」「算了」→ 选 0 |
| 00:00 | 李四台词「聚气丸是你的了！」visibleTexts=['确定'] | `talk` → 确定 | 得聚气丸 propsID=1011845 ×1；灵石 975→575 |
| 00:01 | 背包有聚气丸 | `use_item propsID=1011845` → 奖励 UI（`Image/Image/G:btnOK`）→ `adv` | 点确定后 **HP 315→361**（突破到炼气中期）、任务变为「前往城镇」：买一本绝技 |
| 00:02 | (12,6) 新达镇菜单：坊市 Fix/2001、客栈 Fix/2004、酒馆 Fix/2009、琅琊阁 Fix/2010、建木 Fix/2011 | 点「琅琊阁」 | 打开兑换列表（声望/兑换）；引导 UI：「点击 兑换一本武技和一本绝技」 |
| 00:03 | 琅琊阁 `.../goItemRoot/1/.../BtnBuy` | 点第一组第 1 个「兑换」 | 奖励 UI「获得道具」→ 确认后任务变为「购买琅琊阁中的功法并进行修炼」0/2（装备武技未达成/装备绝技未达成），当前任务是学习并装备 |
| 00:04 | 同界面 | 点第二组 `goItemRoot/2/.../1/Root/BtnBuy`「兑换」 | 又得一件；任务仍 0/2；灵石 575→450 |
| 00:05 | 关掉琅琊阁，点 X(btnMartial) 打开角色面板-技能 | `ctl.py click X` → 切 `tglProp`（物品） | 物品→书籍 分类（`goPropListRoot/2/Toggle`）可见两本秘籍（IconMartialPropItem） |
| 00:06 | 点秘籍图标 btnIcon / 背景 BG | `ui_click` | 无变化；ui_snapshot 中没有 MartialPropInfo/btnStudy（点击通过 Button.onClick，可能未触发指针事件）；`probe_bag` 只见 allProps 两条 `propsID=0 name="" count=1`（两本秘籍占位数据） |
| 00:07 | 关闭所有 UI | `use_item propsID=0` | 返回 ok，isCreate=2、createAction=0；但 2-3 秒后无界面/无变化，任务仍 0/2 → 待继续（秘籍学习方式） |

## 当前状态（截至 2026-12-16 00:20）

- 游戏在跑（v22 桥接），玩家 (12,6) 新达镇，HP 361/361，灵石 450。
- 任务：「购买琅琊阁中的功法并进行修炼」0/2 —— 已兑换两本秘籍（背包里 propsID=0），下一步是学会武技/绝技并装备到技能栏。
- 未保存（最后一次保存是 23:41 的「提升修为」存档点）。

## 关键经验（本轮新增）

1. **修炼 = 点 GridInfo 灵气按钮（视觉是「修」图标）**，不是 btnImmortal(T)（那是仙法/器灵）。
2. 灵气格判定可读 HUD「灵气：N」= `GridData.anima`；蓝色灵气格实测 400（普通格 0~25）。
3. 突破：到城镇会触发神秘人李四卖聚气丸（400 灵石）剧情；`use_item propsID=1011845` 后可突破。
4. 兑换功法：新达镇→琅琊阁→`goItemRoot/<组>/LanguageGroup/G:goItemRoot/<序号>/Root/BtnBuy`。
5. 秘籍在背包里是 `propsID=0` 的条目（测试存档占位数据）；`use_item propsID=0` 返回成功但无界面，学习/装备路径待解。
6. 别用 `get` 读 DynInt（`dynUnitData.gradeID` 导致卡死/崩溃）。
7. 截图用 WGC（`ctl.py wgc`）不受遮挡；`wgcclick fx fy` 可按帧坐标真实点击（用于非 Button 的指针点击）。

## 2026-12-16 第五段（00:21–00:46 学习/装备秘籍 + mod v23–v25 + AGENTS.md）

| 时间 | 当前状态（读屏） | 动作 | 观察 / 结论 |
|---|---|---|---|
| 00:21 | 背包 2 本秘籍 `propsID=0`（soleID Q9Jhoj / gZLgAD）；任务 0/2 | 改 mod **v23**：`use_item` 对 `propsType==Martial` 改走 `UnitActionPropMartialStudy`；部署重启 | 读档后秘籍不在 bag，技能面板多出「玄枫清风剑」武技（此前点「学习秘籍」生效）；绝技页仍空 |
| 00:25 | 新达镇 → 琅琊阁（group1 剩 1 项、group2 剩 3 项） | 点 `goItemRoot/2/.../2/Root/BtnBuy` 兑换 | `probe_bag` 新书 `propsID=0 soleID=S52bBf` |
| 00:27 | 背包有 S52bBf | `use_item soleID=S52bBf`（v23） | 返回 `martial=true, isCreate=0, createAction=0`；但书仍在、技能列表没变 → 学习动作未生效（待改） |
| 00:30 | — | 改 mod **v24**：新增 `study_book{propsID|soleID}`（`player.data.unitData.StudyActionMartialProp(pd)`）、`add_item{propsID,count}`（CheatOps.GiveItem）、`find_item{name}`（扫 `g.conf.itemProps._allConfList` 本地化名）；部署重启 | — |
| 00:34 | `find_item name=魂石` | 读结果 | 下品魂石 **5021413**、中品 5021414、上品 5021415、噬魂石 5291101 |
| 00:35 | 背包无魂石 | `add_item propsID=5021413 count=5` | `probe_bag` 出现「下品魂石 x5」✓（接口加物品可用） |
| 00:36 | S52bBf 在背包 | `study_book soleID=S52bBf` | `studied=true`（返回 ActionMartialData）；书被消耗；绝技页出现 2 个绝技：震穹绝影剑、冲鸿地火术 ✓ |
| 00:37 | 技能面板「绝技」页（`tglSkill2`，注意 `tglUltimate` 是神通） | 点绝技技能格 `ActionMartial/.../IconSkillItem/G:btnIcon` | 「装备绝技 已达成」，任务进度 **1/2** ✓（点击技能格即可装备） |
| 00:40 | 技能面板「武技/灵技」页（`tglSkill1`） | 用户提示：**点技能格选中 + 点圆圈图标（槽位）** 才能装配；「修炼技能」需要**下品魂石** | 武技槽 = `Root/Group:Skill/Martial/G:goMartialRoot/G:goSkillLeftRoot/Image/<id>/G:btnIcon`，绝技槽 = `goSkillRightRoot/Image/<id>/G:btnIcon`（路径里的 `<id>` 随已装备技能变） |
| 00:42 | `ui_snapshot` 里技能格按钮 text 为空、两个格子同 path，`ui_click` 只能点第一个 | 改 mod **v25**：`ui_snapshot` 空文本按钮向上取 1–2 层父节点文字（技能名可读）；`ui_click` 新增 `index`（第 N 个匹配）；保存→部署→（重启被中断） | — |
| 00:46 | — | 新建 `AGENTS.md`：铁律「mod 一次性做全/非必要不改、结构化读屏、点击走接口、每步写文档、每任务 commit+push、简短反馈」 | 当前冻结版本 v25 |

## 当前状态（截至 2026-12-16 00:46）

- 游戏进程被关（部署 v25 后重启被打断），桥接不可达；v25 已复制到 `debug/.../dll/`，需要重新 `debug_game.py flow` 启动。
- 存档：00:42 保存过（任务「购买琅琊阁中的功法并进行修炼」1/2；绝技已装备；下品魂石 x5 已在包）。
- 下一步：重启进档 → 技能面板 tglSkill1（武技）→ `ui_click` 玄枫清风剑（text/index）→ 点圆圈槽位 `goSkillLeftRoot` → 进度 2/2 → 按引导点「修炼技能」用下品魂石修炼 → 完成任务。

## 2026-12-16 第六段（00:49–00:58 装备武技/绝技 → 主线推进到「重新挑战武罗」）

| 时间 | 当前状态（读屏） | 动作 | 观察 / 结论 |
|---|---|---|---|
| 00:49 | `debug_game.py flow` 重启（v25 loaded）；读档任务「购买琅琊阁中的功法并进行修炼」**0/2**、背包有书 S52bBf、无下品魂石 | 读 `probe_bag`+`probe_quests` | 00:42 保存时点早于装备/加物（那次保存未生效）→ 重做：学习 + 装备 |
| 00:51 | 背包书 S52bBf | `study_book soleID=S52bBf` | studied=true；技能面板绝技页：震穹绝影剑、冲鸿地火术 |
| 00:52 | 角色面板 技能 → `tglSkill2`（绝技） | `ui_click path=ActionMartial/.../IconSkillItem/G:btnIcon index=0`（快照里技能格 text 仍空，用 index 选第 1 个） | 「装备绝技 已达成」→ 1/2；槽位 `goSkillRightRoot/Image/gZLgAD` |
| 00:53 | `tglSkill1`（武技） | `ui_click ... IconSkillItem/G:btnIcon index=1`（第 2 个 = 玄枫清风剑） | 武技槽换成 `goSkillLeftRoot/Image/Q9Jhoj` → 2/2；弹出对话「（好！重新返回太行山中挑战武罗吧！）」 |
| 00:54 | 对话选项 ['确定'] | `dialogue_option[0]` | 新任务「重新挑战武罗」：重新回到太行山，挑战武罗；dest=(16,12) |
| 00:55 | — | ESC → 保存游戏 → 回到游戏 | 保存成功（菜单关闭、block=false）；进度：HP 361、新任务、已装备 |
| 00:56 | 「修炼技能」引导仍在（「进入修炼技能界面 / 选择一个可修炼的技能，点击 修炼」），需下品魂石 5021413 | 记录待用 | 主线没强制要求；后续若要提升技能再走 `btnMartialTrain` |

## 当前状态（截至 2026-12-16 00:58）

- 游戏在跑（v25），玩家 (15,6)，HP 361/361，任务「重新挑战武罗」0/1 dest=(16,12)。
- 已保存（00:55 ESC 保存）。
- 下一步：去 (16,12) 太行山 → 重走山洞事件 → 与武罗战斗（这次也许能打赢；如仍必败记录之）。

## 2026-12-16 第七段（00:58–01:10 路遇事件 → 战败 → 脱离）

| 时间 | 当前状态（读屏） | 动作 | 观察 / 结论 |
|---|---|---|---|
| 00:58 | (15,6) 往 (16,12) 走 | `move_to(16,12)` | 中途触发路遇事件：女子被追杀（闾丘韶阳求救，卜永长辩称道侣吵架）；对话大量点 btnNext 总被「是否跳过本月」弹窗打断 → 已让 `talk` 自动点弹窗「是」；最终选项「出手相救 / 不救」→ 选「出手相救」 |
| 01:02 | 对话结束 → VS 界面（那鹤轩 vs 卜永长） | `ui_click` `Grid/GameObject/G:btnBattle` → Battle → `god` → 点「开始战斗」→ `fight` | 战斗中途被用户中止；结算为**战败**（虽 `god` 使 hp=999999/999999）。说明 `god` 不能阻止本场事件战的失败判定（和之前剧情必败类似；猜测与技能没打中、造成伤害 0 有关） |
| 01:05 | 战败对话：「我想要弄死你…」→ 选项「给予物品求饶 / 我既已战败，要杀要剐，任凭处置」 | 试「给予物品求饶」→ 打开「选择道具」UI（`已选择(0/0)`）；`ui_click` 点道具图标/G:btnOK 未选中 → 关掉该 UI 改选「任凭处置」 | 「选择道具」的物品格子用 `ui_click`(Button.onClick) 选不中（可能指针事件）；待后续解决（结构化 texts 前 12 条看不到「已选择」计数） |
| 01:08 | 结果 UI：「对方目光一冷，决定将你斩杀！」→ 确定 → 对话「既然如此，那么你便去死吧！」→ 确定 | 点确定 | 出现「炼妖壶自动祭出/为你挡下致命一击」→ 点「脱离战斗」`G:btnResurge` → 回 SceneMap，位置 (8,1)，hp 699999/999999（god 后扣了 300000） |
| 01:09 | 已回地图 | 读 `probe_quests` | 任务仍「重新挑战武罗」0/1；god 的 999999 hp 仍残留 |

## 当前状态（截至 2026-12-16 01:10）

- SceneMap，玩家 (8,1)，hp 699999/999999（god 残留）；任务「重新挑战武罗」0/1。
- 最近存档：00:55（hp 361、无 god、任务「重新挑战武罗」0/1）。
- 经验：`god` 不能避免事件战失败；战败→求饶界面「选择道具」的点击未解；技能伤害 0 的问题待查（battle_skill 可能需瞄准/方向）。

## 待续

## 2026-12-16 第八段（01:10–01:35 重战武罗：改属性接口上线 → 调高血量/攻击 → 技能连发获胜）

> 用户说明：**当前是调试模式，存档无法保存**（别再花时间研究保存/重载，进度以当前进程为准）。

| 时间 | 当前状态（读屏） | 动作 | 观察 / 结论 |
|---|---|---|---|
| 01:10 | 重载后回到更早存档：新达镇 (12,6)，任务「购买琅琊阁中的功法并进行修炼」0/2，背包有书 S52bBf（此前“保存”的 1/2、新进度都没落盘——调试模式存档不可用） | `study_book soleID=S52bBf` → 技能面板 `tglSkill1` 点技能格 index=1（武技）→ `tglSkill2` 点技能格 index=0（绝技） | 武技槽 `goSkillLeftRoot/Image/Q9Jhoj`、绝技槽 `goSkillRightRoot/Image/gZLgAD`；对话「（好！重新返回太行山中挑战武罗吧！）」→ 确定 → 任务「重新挑战武罗」0/1 dest=(16,12) |
| 01:12 | (12,6) | `go 16 12` → 弹出「是否要继续挑战武罗？」→ 点「进入战斗」→ VS `Grid/GameObject/G:btnBattle` → 点「开始战斗」 | 进入 Battle 场景；此时 `battle_diag.isBattle=true`（上一轮 `battle_exit` 后未真正开打的战斗被卡住） |
| 01:13 | 战斗刚开始 | 试 `battle_end win=1` 想强制胜利 | 返回 ok，但**只把 isBattle 变 false，战斗场景不结算**（UI 仍停在倒计时/开始战斗），任务不变；`battle_exit` 可回到地图（16,12）。教训：`battle_end` 不能代替真打，战斗要靠 `battle_skill` |
| 01:15 | 在 (16,12) 事件消失；离开再回来 (17,12)→(16,12) 才再次弹出确认 | 确认：战斗界面一离场需重新「进入战斗」触发 | 事件由站上 (16,12) 触发；`battle_exit` 后直接原地不触发，走开再回来才触发 |
| 01:17 | 用户要求：「把血量和攻击力提高，一直攻击就行」；并批评 v23→v27 连续改 mod | 改 mod **v26**（set_attr/attrs，god 含 attack）→ 用户要求「所有能改的数据一次给出」→ 再改 **v27**（`set{path,value}` 通用写、`set_attr{field,value,unitID?}`、`attrs{match?,unitID?}`、`remove_item{propsID\|soleID,count}`）→ 构建、部署、重启（`debug_game.py flow`，加载 v27 成功） | 教训已写入 AGENTS.md 铁律：改 mod 前过三问（现有接口能否做到/是否通用缺失/能否一次补齐），之后不再按步改 mod |
| 01:27 | 重启后存档又回到 0/2（调试模式不保存），背包还有书 S52bBf | 再走一遍：`study_book soleID=S52bBf` → 技能面板 tglSkill1/tglSkill2 点格子装备 → 途中弹路遇事件「女子被追杀」 | 这次选「不救」（选项 index=1）→ 对话确定→ 无战斗；任务「重新挑战武罗」0/1 |
| 01:29 | (14,6)，hp 361/361 | `attrs match=attack` → 攻击 base 22 → `god` → 再 `attrs` | 攻击 base **99999**（DynInt 上限 99999），hp/hpMax/defense **999999**；v27 接口实测通过 |
| 01:31 | (14,6) hp 999999 | `go 16 12` → 确认「进入战斗」→ `btnBattle` → `开始战斗` → 确认 `isBattle=true` → `battle_skill` type 1/2 每 0.45s 轮换 | 第 4 次左右战斗结束：**「你最终战胜了武罗！」**（`battle_skill` 命中了：战斗概况「造成伤害 510」，耗时 00:01、受击 1 次） |
| 01:32 | 战胜剧情 | 确定 ×7 推进对话 → 选项「杀了它 / 询问前往外界的方法」选「询问前往外界的方法」 | 剧情「我：我并不想伤害你…」→ 走完对话；地图 (16,12) 继续读「你翻阅了书籍…」对话（btnNext + 确定） |
| 01:34 | 战斗概况 `Root/Item1/G:btnOK`「确 定」 | 按 path 点确定 → 回 SceneMap (16,12) | 新任务「**击杀树妖**」0/1，dest=(17,9)；hp 999996/999999（god 残留，攻击 99999 保留） |

## 当前状态（截至 2026-12-16 01:35）

- 游戏在跑（v27），SceneMap，玩家 (16,12)，hp 999996/999999、攻击 99999（god 残留），任务「击杀树妖」0/1 dest=(17,9)。
- 调试模式**不能存档**；进度只存在于当前进程。
- 下一步：去 (17,9) 处理树妖任务（先读屏看是对话/战斗），继续用现有接口推进；文档/提交后继续。
