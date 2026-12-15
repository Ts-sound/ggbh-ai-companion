## 2026-12-16 第九段（01:35–02:10 树妖 → 逃亡死档 → TaskComplete 修复 → 交魂珠 → 突破筑基境）

| 时间 | 当前状态（读屏） | 动作 | 观察 / 结论 |
|---|---|---|---|
| 01:35 | (16,12) 任务「击杀树妖」0/1 dest=(17,9) | `go 17 9` → 点「进入战斗」→ VS `btnBattle` → 点「开始战斗」→ `battle_skill` 1/2 连发 | 战斗内 HUD：大妖兽血条 **999999999/999999999**、「倒计时：99」「大妖兽将于{99}后进入狂暴状态」。连放 80+ 次技能（36s）战斗仍未结束 → **打不动**（测试存档大妖兽血量近乎无限或技能未命中） |
| 01:37 | 战斗中 | `battle_end win=1` | isBattle 变 false，但**无结算**、无对话、任务不变（卡在 Battle 场景）；`battle_exit` 可回地图 |
| 01:38 | 战斗中 Esc 暂停 → `Root/G:goExit/G:btnFlee`「逃离副本」→ 确认「是」 | 逃跑判定「自身脚力(500)…自身幸运(100)…逃跑成功！」→ 确定 → 战斗概况（耗时 05:09、探索房间 1/4）→ 确定 | 回地图 (9,10)；**任务仍「击杀树妖」0/1**，且 (17,9) 再走过去**不再弹出「进入战斗」面板** → 死档（副本入口一次性、逃跑后消失） |
| 01:39 | 死档后排查：`GetGridEvent((17,9))`=null；world.mapEvent.GetAllGridEvent 无对应点；specialModule.monstAreaTrigger.moevDis=0；scene_snapshot 该格无 build | 读数据确认树妖点不是 mapEvent/build | 树妖是「副本/大妖兽」一次性事件，逃跑即消耗 |
| 01:44 | 任务数据：`get targetKind=player path=allTask[0]` → TaskBase（id 1108116，state=Unfinished，curCount=0） | `members ... allTask[0]` 发现 `TaskComplete()` / `TaskFail()` / `AddCurValue(int)`；`invoke targetKind=player path=allTask[0] method=TaskComplete` | **死档恢复成功**：任务变为「寻找树妖魂珠」0/1 dest=(16,12)（desc「寻找…并将其送到太行山中给武罗」），魂珠 `propsID=5041015` |
| 01:45 | 任务「寻找/提交树妖魂珠」 | `add_item propsID=5041015 count=1` → 背包「树妖魂珠」；`go 16 12` → 面板「武罗应该还在山洞中，该怎么做？」[给予材料][我再想想] → 点「给予材料」 | 打开「选择道具」UI（UIPropSelect）：`已选择(0/1)`。`ui_click` 点物品格 `G:srItemRoot1/G:goItemRoot1/<soleID>/G:btnIcon` 返回 clicked 但**选中数不变**（该 UI 的选择不是 Button.onClick 实现的）；**试过 `wgcclick` 真实鼠标点物品格，也无效**（用户指出不该动鼠标，要求结构化） |
| 01:50 | 用户要求「所有场景/对象/数据的接口一次给全」+ 批评没做调研分析 | 写 `docs/scene-data-inventory.md`（场景→对象→数据→接口 盘点表）；改 mod **v28**：`get/set/invoke` 路径支持 `[索引]` 与 `方法(字面量参数)`、`members`、`battle_units`、DescribeValue 支持 DynInt；改 **v29**：`ui_get/ui_set/ui_members/ui_invoke`（按 `ui` 或 `text` 取活动 UI 实例，自动 TryCast 到真实类）+ `args` 里 `{"__ref":{targetKind,path}}` 传真实对象 | v28 实测：`get targetKind=gprop prop=scene path=allScene[0].sceneName`=Map ✓；`members ... prop=world` 列出全部域 ✓；`get ... playerUnit.data.dynUnitData.attack` = `{base:99999,value:99999}` ✓（不再崩） |
| 01:52 | 途中 `get ... path=__ref` 用旧 soleID 失败（重启后 soleID 会变） | 每次从 `probe_bag` 现取 soleID | 重启后 `add_item` 生成的 soleID 变（K76n0Q → 0AghHn → aAmN0c → AJZD4v…） |
| 01:54 | 读 `ui_get ui=UIPropSelect path=onOKCall` | ❌ 读 `Action` 委托导致 `main_thread_timeout`，桥接卡死（游戏主线程挂住）→ 重启 | 教训：**不要 get/ui_get 任何 Action/委托字段**（onOKCall 等）；Agent 侧没有对委托类型的 DescribeValue 防护 |
| 01:57 | 重启后存档回到「击杀树妖」0/1 (17,8)（调试存档=该点） | 重做：TaskComplete → add_item → go 16 12 → 给予材料 → 打开 UIPropSelect | `ui_get ui=UIPropSelect path=isSelectOK` → ok（false） |
| 02:00 | UIPropSelect：`ui_get allSlectDataProps.allProps` 空 | `ui_invoke ui=UIPropSelect method=AddSelectProps args=[{"__ref":{"targetKind":"player","path":"data.unitData.propData.GetProps(\"<soleID>\")"}}]` → 再 `ui_invoke ... method=UpdateUI` | AddSelectProps ok 后 `allSlectDataProps.allProps` 有 1 条（魂珠）；**必须再调 UpdateUI** → HUD `已选择(1/1)`、`isSelectOK=true` ✓（结构化选中，无需鼠标） |
| 02:02 | 已选择(1/1) | `ui_invoke ui=UIPropSelect method=OnOKClick` | ok → 魂珠被消耗（背包没了）→ 弹出「愚公移山」剧情确认 → 点「确定」×4 → 任务「**突破筑基境**」0/1 (dest -1,-1)，人被传到愚村 (19,9) |
| 02:03 | 中途误操作：对「提交树妖魂珠」任务也调了一次 TaskComplete | 该次 TaskComplete 无效果（任务不变），且随后 16,12 的「给予材料」面板不再触发（需重启重来） | 交付类任务只能走剧情/UI；TaskComplete 仅用于「卡死/无交互」任务推进，别对剧情交付任务用 |

## 当前状态（截至 2026-12-16 02:10）

- 游戏在跑（v29），SceneMap 愚村 (19,9)，hp 999996/999999、攻击 99999（god 残留），任务「突破筑基境」0/1。
- 调试存档点：重启会回到「击杀树妖」0/1 阶段（调试模式自动存档点），之后的进度只在当前进程内——**重启后可按上面的脚本快速重做**（TaskComplete→add 5041015→go 16,12→给予材料→AddSelectProps→UpdateUI→OnOKClick→对话确定）。
- 下一步：读屏看「突破筑基境」怎么触发（可能需要灵石/材料/修炼/找 NPC），继续推进。

## 2026-12-16 第十段（02:10–02:50 突破筑基境：+1000 修为 → use_item 集气丸 → 筑基方式 → 天劫 → 逆天改命 → 筑基境）

| 时间 | 当前状态（读屏） | 动作 | 观察 / 结论 |
|---|---|---|---|
| 02:10 | 任务「突破筑基境」0/1；gradeID=2（炼气中期） | 用户指导：测试允许金手指改属性/物品/传送；**修为要用「+1000 灵气」的加值方法**，不是直接 set | — |
| 02:20 | 修为 260 | `invoke targetKind=static typeName=CheatOps method=AddExp args=[1000]` 连发 → 260→1260→2260→3260；出现奖励 UI「减少修为 -660 / 1340/1340」等（点确定关掉）；界面「修为：2346/2346」 | AddExp 走游戏 addExp（Player.log 有时 `addExp fallback direct`）；修为值被游戏自身处理，不是 set_attr |
| 02:22 | 逆天改命（`btnFateFeature`=J）打开：UIFateFeature（左侧境界列表 + `Group:GradeInfo(Clone)` 详情块） | 读界面：下方「突破瓶颈」是**提示**（`btnBreakPoint1/2`），点它/点修为条 `btnUpLev` 都弹「选择道具·请选择一颗集气丸」；圆形「突破」按钮 WGC 截图在 (1407,1246) 帧坐标（不在 Button/Toggle/Input 清单内） | ⚠ 误以为「突破瓶颈」是可点按钮；实际突破入口是圆形「突破」/修为条/突破瓶颈提示都指向同一流程 |
| 02:24 | 选择界面「请选择一颗集气丸」 | 先加 集气丸 1011855（**≠ 聚气丸 1011845**），列表才出现；`AddSelectProps`+`UpdateUI` → 已选择(1/1)、isSelectOK=true → `OnOKClick`/点 G:btnOK | 界面关闭但**集气丸未消耗、修为/境界/任务无变化**（与树妖魂珠那次的成功不同；改走 `use_item`） |
| 02:26 | 背包有集气丸 | `use_item propsID=1011855`（聚气丸是 1011845） | isCreate=9, createAction=0 → 集气丸被消耗 → 弹出突破方式面板（Toggle 炼气中期/炼气后期 + 天道/地道/人道筑基）→ **自动突破到炼气后期**：gradeID 2→3、HP→1000090、HUD 显示「炼气后期」；任务仍「突破筑基境」0/1 |
| 02:30 | 修为 3260（界面 2346/2346），加 六品筑基丹 1011461、葬沙骨 5081015 | 点修为条 `btnUpLev` → 出现「筑基方式」界面（`Group:GradeList/...`，文本 天道/地道/人道筑基 成功率100%）：Toggle `Group:GradeList/G:goGradeRoot/G:goGradeItem(Clone)/Root/Anim/Toggle`（选 人道筑基）→ `G:btnAddRequire`、`G:btnAddRarity`（快速放入）→ 人道筑基 `ButtonUpGrade` 从 active=False 变 **True**（`Group:GradeList/G:goGradeRoot/G:goGradeItem(Clone)/Root/Anim/Root2/ButtonUpGrade`） | 选 Toggle 时 `ui_click` 用 `text=人道筑基 kind=toggle` 即可（三克隆同 path，用 text 区分）；快速放入后按钮变可点 |
| 02:32 | ButtonUpGrade 可点 | `ui_click path=.../Root/Anim/Root2/ButtonUpGrade text=人道筑基` | 弹出天劫剧情「轰轰轰！…护体材料承受不住…」→ 按钮「与天劫殊死一搏」→ 进入 Battle 场景（battle=True，倒计时 30） |
| 02:34 | 天劫战 | 点「开始战斗」→ `battle_units` 读单位：`那鹤轩`(UnitCtrlBase, type1 Player, hp 1000086/1000090, pos 3,4.8)、`天劫`(Monst, hp 63700/63700, pos 0,9.12)；`enemyAliveCount=1`；`stats{playerHitCount:2}` → `battle_skill` 1/2 连发约 70 次（40s）→ 结束后剧情「轰！只见最后一道天雷劈下…终于熬过去了吗」→ 点「离开」→ 战斗概况（迷雾竹林 00:03，承受伤害 34）→ `Root/Item1/G:btnOK` 确定 → 回地图 | ✅ `battle_units` 首次实测通过（能读到敌方/己方 hp、坐标、类型、存活数） |
| 02:38 | 回地图 (19,9)，界面「选择逆天改命」（疾速代谢 on/双修大法 off；`Root/Button/G:goOK/G:btnOK` 确定 / `G:btnRefresh` 重塑） | 保留疾速代谢 → 点确定 | 出现气运说明文本面板（button `Root/G:btnOK`，文本「在你突破后…」）→ 连点 `Root/G:btnOK` 走完所有说明 → **gradeID=4（筑基初期）**、HP 1000336、任务变「**突破结晶境**」0/1 |
| 02:40 | 游戏中途崩溃一次 | Player.log：`NullReferenceException at UIFateFeatureGradeInfo.UpdateGradeInfo`（TimerCoroutine）→ 只能重启（自动存档回「击杀树妖」）→ 重放到「突破筑基境」后重试 | 崩溃是游戏自身 UI 协程 NRE；重做脚本见第九段（`TaskComplete`→`add 5041015`→go 16,12→给予材料→UIPropSelect 结构化选→确定×4） |

## 当前状态（截至 2026-12-16 02:50）

- 游戏在跑（v30），SceneMap 愚村 (19,9)，**筑基境初期**（gradeID=4），HP 1000336/1000336，修为 3260，任务「**突破结晶境**」0/1。
- 调试存档重启仍回「击杀树妖」；本轮所有校验以当前进程为准。
- 下一步：读「突破结晶境」desc → 继续用 `CheatOps.AddExp`(+1000) 加修为、`add_item` 材料、`use_item` 突破、必要时传送。

## 2026-12-16 第十一段（02:50–03:10 用户要求走最好方式：天道筑基 → 洗髓/涤髓丸 → 结晶境）

> 用户指示：**突破要选最好的方式（天道筑基），后面突破同理**；加修为用 `CheatOps.AddExp(+1000)` 加值法，不用 set 直接改。

| 时间 | 当前状态（读屏） | 动作 | 观察 / 结论 |
|---|---|---|---|
| 02:30 | 用户指出：`ui_list`/`ui_snapshot` 的界面文本只截前 8/12 条，境界等文本看不到 | 改 mod **v31**：`CollectTexts` 上限 8/12→**200**；`ui_list` 增加 `uiName` 字段（如 MapMain/FateFeature/UpGrade/PropSelect/GetReward/PlayerInfo…） | 之后读界面文本用结构化 `ui_list.texts`（≤200）；`PlayerInfo` 文本仍可能超 200 条 |
| 02:56 | 调试存档回「击杀树妖」0/1 | 重放第九段修复链（`TaskComplete`→`add 5041015`→`go 16,12`→「给予材料」→ UIPropSelect `AddSelectProps`+`UpdateUI`+`OnOKClick`→确定） | 回到「突破筑基境」0/1 |
| 02:58 | 修为 260 | `CheatOps.AddExp(1000)` ×3 → exp 3260（界面修为 2346/2346）；`add_item 1011855` 集气丸 → `use_item 1011855` → **炼气后期**（gradeID 3） | 与第十段一致 |
| 03:00 | 任务「突破筑基境」；加 6 个天道材料 5031726/5031736/5031746/5031756/5031766/5031776 + 3 个天材地宝 5081015/5081025/5081035 + 六品筑基丹 1011461 | 开逆天改命 J → 点修为 `btnUpLev` → 出现 **UpGrade** 界面（筑基方式，成功率）；`ui_click text=天道筑基 kind=toggle` 选中 → `G:btnAddRequire`+`G:btnAddRarity`（快速放入）→ 天道筑基 `ButtonUpGrade` active → 点它 | 之后直接出现 **UpGradeAttr「选择逆天改命」**（血祭入门/小跟屁虫/跑得很帅/灵力之种/黄巾天师/水力四射）→ 选血祭入门 → 确定 → FateFeatureTip 说明面板（`Root/G:btnOK`）→ **gradeID=6**（天道筑基，比人道 gradeID=4 高） |
| 03:02 | 筑基境（角色面板文本「筑基初期」） | `AddExp(1000)` 补满：修为=exp-2346；加 洗髓丸 1011865 → 点修为 → 提示「请选择一颗洗髓丸」→ 关选择界面，`use_item 1011865` → 确定「属性变化」GetReward 面板（`Image/Image/G:btnOK`） | 角色面板文本：**筑基中期**（gradeID 7） |
| 03:05 | 筑基中期 | 点修为 → 提示「请选择一颗涤髓丸」→ `find_item 名=涤髓丸` 得 1011875 → `use_item 1011875` → 关奖励面板 | **gradeID=8（筑基后期）**；修为 5976/5976（=exp 9260-2346） |
| 03:06 | 任务「突破结晶境」；加 六品化晶丹 1011471 + 4 天材地宝 5081075/5081085/5081095/5081105 | 点修为 `btnUpLev` → **UpGrade（结晶方式，成功率）**；`text=结晶 kind=toggle` → 快速放入 → 但化晶丹被前面 `use_item` 消耗了 → 成功率 0% → 再 `add_item 1011471` + 快速放入 → 30% | 注意 `use_item 1011471` 返回 isCreate=0/createAction=0 但**化晶丹仍被消耗**（别乱用） |
| 03:07 | 结晶成功率 30% | `find_item 名=化晶丹` → 六品…一品共 6 个（1011471～1011476）；加**一品化晶丹 1011476** + 快速放入 → 成功率 **80%** | 选最高品丹药提升成功率 |
| 03:08 | 结晶 80% | 点结晶 `ButtonUpGrade` → `DramaFortuitous` 天劫剧情 → 「与天劫殊死一搏」→ Battle（开始战斗）→ `battle_skill` 连发约 32s → 战斗概况（造成伤害 0、承受 796、受击 151，`Root/Item1/G:btnOK` 确定） | 战斗内 `battle_units` 可读（前面验证过）；天劫按倒计时结束 |
| 03:09 | 天劫结束 | 出现 **UpGradeAttr「选择逆天改命」**（体力之芽/妒火中烧/血祭进阶/灵力之芽/灵力之种/老而弥坚）→ 选「血祭进阶」toggle → `Root/Button/G:goOK/G:btnOK` → FateFeatureTip（`Root/G:btnOK`）→ 关说明 | **gradeID=9（结晶初期）**，任务 →「**突破金丹境**」0/1；角色面板结构化文本确认「结晶初期」 |

## 当前状态（截至 2026-12-16 03:10）

- 游戏在跑（v31），SceneMap，**结晶境初期**（gradeID=9），HP 1000628/1000628，exp 9260，任务「**突破金丹境**」0/1。
- 调试存档重启仍回「击杀树妖」；本轮进度在当前进程内。
- 经验：天道筑基（gradeID 6）> 人道筑基（4）；一品化晶丹把结晶成功率从 30%→80%；瓶颈丹按提示：炼气后期用集气丸，筑基中/后期用洗髓丸/涤髓丸（均在「请选择一颗X丸」提示里给名字）。

## 待续
