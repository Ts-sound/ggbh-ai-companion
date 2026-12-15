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

## 待续
