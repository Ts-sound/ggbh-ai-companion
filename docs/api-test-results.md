# 接口实测记录（逐项验证）

> 前置：v12 桥接，存档「第一个存档」那鹤轩，出生点 (19,9)。方法：debug_game.py flow 冷启动进档后用 probe_test.py 调桥接命令，结果 JSON 存 companion/debug_shots/probe_latest.json。

## 第 1 轮（2026-12-15 20:48）

| 接口 | 调用 | 结果 | 结论/数据 |
|---|---|---|---|
| `WorldUnitMgr.GetUnit(point, range, false)` | range=2 / 6 | 两次返回相同列表，含 (0,0)、(1,8) 等远处单位 | ⚠️ range 参数似乎不按曼哈顿距离过滤（或取的是本区域单位）；同伴需自己按坐标算距离过滤。返回含 unitID/isDie/x/y/schoolID/step/relationType（读法已验，`u.data.unitData.GetPoint()`） |
| `DataProps.allProps` / `CloneAllShowProps()` | probe_bag | allProps=9 条，showProps=8 条 | ✅ 背包可读：propsID/count/soleID/中文名/worth/isOverlay 全对齐 UI。**灵石不在 showProps 里** |
| 灵石定位 | add_money +100 前后差分 | 仅 propsID=10001 一条变化：1008→1108 | ✅ **灵石 = propsID 10001 的堆叠条目，count 即余额**。读余额：`propData.GetPropsNum(10001)`；扣款预计 `CostPropItem(10001, n)`（待测） |
| `WorldBuildMgr.GetBuilds()` | probe_builds | 共 175 个建筑，含 name（中文）+ 原点坐标 | ✅ 最近：愚村 (19,9)、新达镇 (12,6) 等。注意部分建筑 name 为空 |
| `MapWorldMgr.PathSearch`（异步） | path_check (19,9)/(67,59) 从 (17,9) | ok=true，len=3 / len=101，回调约 1 秒内 | ✅ 可做移动预检；同帧连发两次以最后一次回调为准（脚本里要等回调） |
| `UnitActionPropUse` 负向 | use_item propsID=999999 | rejected / item_not_found | ✅ 校验在桥接层拦截，游戏未受影响 |
| `UnitActionRoleChat` + `CreateAction` | chat WIasf7（郑青，位于 (14,6)，玩家在 (17,9) 相距 6 格） | IsCreate=0、CreateAction=0，对话 UI 打开 | ✅ **远程也能开对话**（不要求相邻）。对话界面：(要与对方谈论什么？)，屏幕选项「谈论立场 / 闲聊」 |
| `UIDramaDialogue.OnNextClick()` | dialogue_next ×1 后读状态 | 选项列表无变化 | ⚠️ 当前选项页无下一句时无效果（或需先打字完成）；选项内容以画面为准，不以此判定 |
| `UIDramaBase.ClickOption(item)` | dialogue_option index=0 | 调用成功无异常 | ⚠️ 但 `activeOptionsData` 读到的 index0 raw="0"、index1 raw="drama_option1"(确定)，**与画面「谈论立场/闲聊」对不齐**——读到的可能是另一层数据，选项映射待第 2 轮深挖（疑 opGroupRoot.operationItems 才是画面按钮） |
| `UIDramaDialogue.CloseUI()` | dialogue_close | ✅ 对话关闭，state.dialogueActive=false | 已验 |
| `UnitActionPropUse` 正向 | use_item 造化丹 (8103650) | CreateAction=0，hp 未变（310/315），但日期从 2月1日 跳到 2月3日 | ⚠️ 造化丹不是回血丹（疑突破/养伤类，耗时 2 天）；丹药效果因种类而异，须按种类解读。第 2 轮测六品化瘀丹（回血）并验证数量增减 |

## 第 2–9 轮补记（2026-12-15 夜）

> 指导原则见 `docs/companion-guide.md`：先结构化读屏（state + dialogue_state + ui_snapshot）再动作，禁止盲点。

| 轮次 | 接口/场景 | 结果 | 结论 |
|---|---|---|---|
| 2 | 移动同点连调：(19,9)→(16,9) / (22,9) | 向西 arrived；向东 stuck | ✅ SelectPosi+MovePlayerPosi 同点连调有效；(22,9) 是目标格不可达（东侧山地），不是接口问题 |
| 2 | 建筑 `GetBuilds()` 175 个；`enter_build` 愚村(19,9)；`close_all_ui` | enter_build 调用 ok 但 IsIntoBuild 前后均为 0（返回值语义未明）；close_all_ui 可用 | ⚠️ 进建筑状态判定待定 |
| 3 | 对话深读：当前台词 ptextInfo.text、左右名、节点配置（dialogue/options/function/nextDialogue）、goOptionRoot 全部 Text | 全部可读 | ✅ **visibleTexts 序号与 activeOptionsData 序号一一对应**，按画面文字选选项已验（点"谈论立场"跳对应应答句） |
| 4 | screen-aware 对话闭环（probe_test4） | ✅ 先读 uiText/visibleTexts 再点击，整链成功 | ✅ 决策流程定型：observe→decide→act |
| 5–6 | 给予物品 `UnitActionRoleGive` → 提示句"我这里有一个宗门推荐信*1准备赠于你…" | 第5轮：提示句结束（约6s）接对方应答句带"确定"选项，当时脚本关了对话没点成；第6轮长等24s 提示句不自动推进，与第5轮不一致。点 Next = 取消，数量不变 | ⚠️ 时序不稳定；正确链是推进到应答节点点"确定"，Round 10 用结构化读屏复验数量 2→1（推荐信 6071014，存档2本） |
| 5 | 吃物品 `UnitActionPropUse`：六品化瘀丹(1011051) / 造化丹(8103650) | 化瘀丹 hp 100→175、数量30→29 ✅；造化丹日期跳2天、hp 不变 | ✅ 回血丹已验；造化丹非回血慎用 |
| 7–8 | attack 相邻开战剧情UI 点"确定"（模板匹配版） | 激活游戏窗口后模板可命中，但窗口被切后台即失准（截到 DSH/开始菜单） | ❌ 模板点确定弃用，改接口点击 |
| 9 | 接口点击版（ui_click_text 按文字点 Button.onClick） | 代码就绪；运行中窗口被切走导致截图失真、流程中止 | ⚠️ Round 10 改为纯结构化读屏版（ui_snapshot/ui_click）复验 |
| 9 | 战斗接口 | `battle_start` 自造 battleData 卡加载画面、`battle_ctrl_not_found`、BattleExit 曾 NRE（v14 已修回调）；`battle_exit` 非战斗时调用 ok 无副作用 | ❌ battle_start 路线弃用；✅ 正规链为 attack 相邻→剧情确定→战斗 |
| 9 | 新增探针接口 | `ui_list`（枚举 g.ui.allUI，值是 List<UIBase> 需扁平化）、`ui_click_text{text}`（Text+TMP 双通道找按钮 invoke）、`attack`、`battle_diag` | 已部署 v16 |

## 第 10 轮（2026-12-15 21:36–21:39）：v17 结构化读屏全链验通

新增接口（CompanionBridge.cs，v17，SHA256 D7216AF4…2）：

- `ui_snapshot`：枚举全部活跃 UI 下的 Button/Toggle/InputField，输出 kind/text/name/path/active/interactable/extra + 该 UI 的 texts。注意所有 UI 的 GetType().Name 都是 "UIBase"（Il2Cpp 泛型擦除），区分 UI 靠 texts/elements 内容，不靠类型名。
- `ui_click{uiType,path,text,kind}`：按清单元素精确点击，不可交互直接 rejected（element_not_interactable）。只对 active&&interactable 元素 invoke。

实测链路（probe_test10 + 交互续测，每步先 observe）：

| 步骤 | 读屏所见 | 决策与动作 | 结果 |
|---|---|---|---|
| give 提示句 | uiText="我这里有一个宗门推荐信*1准备赠于你，你需要此物吗？"，visibleTexts=[]，Dialogue UI 可点元素仅 `G:btnNext`(+查看) | 文本稳定3次快照后 ui_click G:btnNext | ✅ 进入评估节点。结论修正：文本稳定后的 btnNext **按钮点击**是推进手段；打字中直调 OnNextClick 才是取消元凶 |
| give 评估UI | texts 含"对方接受了你的赠送！"，可点 `Root/Button/G:btnOK`（确定） | ui_click 确定 | ✅ |
| give 应答句 | uiText="我确实很需要宗门推荐信*1，谢谢你！"，visibleTexts=['确定'] | dialogue_option[0] | ✅ 对话关闭，**推荐信 2→1** |
| attack 相邻 | 剧情UI texts 含"对方决定与你开战！"，可点 `Root/Button/G:btnOK` | ui_click 确定 | ✅ 进 VS 备战界面（dialogue_state 读不到此UI，靠 ui_snapshot 才找到） |
| VS 界面 | 可点 `Grid/GameObject/G:btnBattle` | ui_click btnBattle | ✅ scene=Battle, battleActive=true, inputCtrlNull=false |
| 战斗中 | UI 含"开始战斗"按钮（观察间隙已自动消失）；倒计时正常 | battle_skill type=1 / type=2 | ✅ 均 ok=true |
| 退出战斗 | — | battle_exit | ✅ 回 SceneMap；⚠️ 此后一小段时间内 state.battleActive 仍报 true（残留），以 inMap/scene 为准 |

截图教训：pyautogui 截图两次截到 DSH 窗口/开始菜单（activate() 后前台仍被抢）。结构化快照不受影响——决策以快照为准，截图仅辅助。

## 已验接口速查（给同伴指令集）

- 移动：`SelectPosi` + `MovePlayerPosi` 同点连调（v11 已验，向西 (19,9)->(16,9) 到达；向东 (22,9) stuck 是目标格不可达）
- 读状态：`/state`（位置/hp/exp/灵石点/道点/场景/阻挡/战斗/对话/active）
- 读背包与灵石：`probe_bag`；灵石条目 propsID=10001 只在 allProps
- 发灵石：`RewardPropMoney(n)` 已验（CheatOps 同法）
- 枚举人/建筑、寻路预检、开对话、关对话：均已验（见上表）

## 第 11 轮（v22 通用层，2026-12-15 21:56–）：一次性通用接口，之后不再为探接口改 mod

v22 新增（CompanionBridge.cs；SHA256 ADE2798F…）：

- `invoke{targetKind, unitID?, typeName?, prop?, method, args[]}`：反射调用任意目标对象的公开方法。
  - targetKind：`player`（g.world.playerUnit）、`unit`（需 unitID，走 g.world.unit.GetUnit）、
    `static`（typeName，Type.GetType(name+", Assembly-CSharp") 再兜底扫 AppDomain）、
    `gprop`（prop = `g` 类的直接属性，如 `world`/`data`/`conf`/`zone` 等）。
  - 参数转换：string/bool/int/long/float/double、枚举（int→enum）、Vector2Int（[x,y]）。
  - 返回经 `DescribeValue` 结构化描述（深度 3、成员上限 18、循环引用保护）。
  - 已验：`static GameTool.LS`、`player.GetTask(1)`。
- `get{targetKind..., path:"a.b.c"}`：按点分路径读属性/字段；支持列表/字典经 Count+Item 展开（前 25 项）。
  - 已验：`gprop=world path=playerUnit.data.unitData.unitID` → `ic2Mee`；
    `gprop=data path=grid.allGrid`（GridData 缩略，前 25 项）；
    `gprop=conf path=worldGridInfoTip._allConfList`（配置表前 25 项）。
- `scene_snapshot{radius}`：当前格点位、附近建筑（含子建筑 name/buildType/subType）、buildAtPoint、附近单位、trackedTask（恒 null，改用 probe_quests）。
- **能力边界（重要）**：
  - `gprop` 只能取 `g` 的直接属性，`get` 的 path 只能走属性/字段，**不支持方法/索引器**；`invoke` 只能调用目标对象自身的方法。
  - 因此够不到 `SceneMap.world`（MapWorldMgr）、`SceneBattle`、`g.data.grid.GetGridData(point)` 等深层对象；需要新能力就得改 mod（当前冻结 v22，不再改）。
  - `DescribeValue` 有循环保护与深度/数量上限（防无限递归卡死主线程，必须保留）。

主线任务实读（probe_quests）：

- 「前往太行山」type=110，desc「前往太行山中，调查村民口中的妖怪。任务目标：灵宣镇西方 难度：简单 进度 0/1」，dest=(16,12)（无名建筑，事件触发点）。
- 「回城镇休整」type=111，desc「回到新达镇中，前往客栈恢复自身状态。…」dest=(12,6)。
- 「提升修为」type=111，无目的地（hasDestination=false）：在大地图寻找灵气充沛之地提升修为/突破；瓶颈用聚气丸（坊市）。

## 第 12 轮（2026-12-15 22:00–23:40）：主线游玩 + 修炼条件探查

主线链路（事件 UI 靠 `ui_snapshot` 按钮文字决策，全程不盲点）：

1. 任务目的地 (16,12) → `path_check`+`move_to` arrived → 事件 UI「愚公移山」。
2. 事件按钮「确定」`Root/G:goAnim/Grid/Image/G:goBtnRoot/G:goBtnItem(Clone)/Button` 翻页 ×3 → 选项「接近山洞 / 暂且离开」（同 path，按文字）→ 选「接近山洞」。
3. 确定 → 「进入战斗」→ VS 界面空文本按钮 `Grid/GameObject/G:btnBattle` → 场景 Battle → 「开始战斗」`Group:StartBattle/Image/G:btnStart`。
4. **此战为剧情必败**：约 27 秒后出现台词「（唔…这样下去我必败无疑！必须要想办法逃走。)」→ 点 `G:btnNext` 继续 →「…」→ 确定 → 奖励 UI「获得道具/技能突破」`Image/Image/G:btnOK` → 战斗概况「确 定」`Root/Item1/G:btnOK` → 回地图。
   - 即使 `god`（hp 999999）也会败北（战后 hp≈154/315）。第一次打（22:10）耗时 00:24、承受伤害 158、造成伤害 0；第二次（23:20）耗时 00:27。**别反复重试**，这就是剧本。
5. 回地图对话「（凭我现在的状态，根本无法战胜敌人...先回城镇休整吧。）」确定 → 任务「回城镇休整」。
6. 到 (12,6) 新达镇 → 点建筑「客栈」`.../Fix/2004/G:goBuildItem(Clone)/Icon` → 点「投宿」`G:btnOK` → HP 回满 → 对话确定 → 任务「提升修为」。

修炼/灵气探查：

- HUD 文本含「经:x 纬:y」「灵气：N」「风水：N」「药材：N」；随选中格变化。**灵气 = GridData.anima**：(19,9) 愚村=0、(18,9)=11、(18,10)=13。
- `btnImmortal`（快捷键 T，右下角修炼图标）在灵气 11/13 的格子上仍 `active=false`；条件未明，阈值待查。
- 配置 `worldGridInfoTip`（type=1 灵气）档位：value 0 白 / 30 白 / 100 绿 / 200 品红 / 300 橙。蓝色灵气可能来自地形渲染，不是该档位。
- 移动消耗天数：连走多格后弹「本月时间不足，是否跳过本月」（是=`Window/G:imgBg/G:btn1`，否=`G:btn3`）→ 点「是」跳过本月可继续；跳过月可能刷新 NPC/事件。
- 视图截图：临时把游戏切前台（`Alt` 键解锁前台 + `SetForegroundWindow`）再 `pyautogui.screenshot`，截完还原原前台窗口；**不要用 `SetWindowPos(HWND_TOPMOST)` 置顶**（会让游戏窗一直压在其它窗口上、前台被固定，已去掉）。
- ESC 菜单：回到游戏 / **保存游戏** / 重新载入当前存档 / 游戏设置 / 返回主界面 / 退出游戏。**未保存的进度在重启后回到上一个存档点**（本轮 23:15 重进后回到「前往太行山」）。
- 世界地图（M 按钮 `Group:PlayerInfo/G:goPlayerInfo/G:btnMinMap`）：永宁州/雷泽/白源区，未探索区域是黑雾；地图 UI 有地点分类筛选。

## 第 13 轮（2026-12-15 23:45– 2026-12-16 00:20）：修炼/突破/兑换的读取路径 + 工具

**读完「提升修为」全链**（每一步都先读屏）：

1. 蓝色灵气格 = HUD `经:11 纬:7 灵气:400`（`GridData.anima`；普通格 0~25）。站上去后 HUD 底部出现「修」圆形图标（旁边 `灵气：400 风水：8 药材：8 金石：8`）。
2. **修炼入口 = `Group:GridInfo/LanguageGroup/Grid/Item/G:btnAnima`**（decompiled：`UIMapMainGridInfo._OnAnimaClick → UnitActionGridGetExp`）。`ui_click` 后弹出「获得修为 +472」（「260/260」），点 `Image/Image/G:btnOK` 关闭；任务要等突破后才完成。
3. 突破：到新达镇触发剧情「神秘人李四」（纯文本，`talk` 点 btnNext；被「本月时间不足」弹窗挡住时先点「是」`Window/G:imgBg/G:btn1`），选项「我买了（需要 灵石X400）」`dialogue_option[0]` → 得聚气丸 `propsID=1011845`（灵石 975→575）。`use_item propsID=1011845` → 奖励 UI 确定 → **HP 315→361，任务 →「前往城镇」**。
4. 「前往城镇」（买一本绝技）→ (12,6) 新达镇建筑按钮：坊市 Fix/2001、客栈 Fix/2004、酒馆 Fix/2009、琅琊阁 Fix/2010、建木 Fix/2011。点「琅琊阁」→ 兑换列表 `root/G:srItemRoot/G:goItemRoot/<组>/LanguageGroup/G:goItemRoot/<序号>/Root/BtnBuy`（文字「兑换」）→ 点后「获得道具」UI 确定；换两本后任务 →「购买琅琊阁中的功法并进行修炼」0/2（装备武技/装备绝技 未达成）。
5. 秘籍：`probe_bag` 的 `allProps` 出现两条 `propsID=0 name="" count=1`（测试存档占位数据）。角色面板（X btnMartial）→ 物品（`Root/Meum/Grid/G:tglProp`）→ 书籍（`goPropListRoot/2/Toggle`）可见两本 `IconMartialPropItem`。**`ui_click` 点图标/BG 无反应，快照无 MartialPropInfo/btnStudy**；`use_item propsID=0` 返回 ok（isCreate=2）但无界面 → 学习/装备路径待续。

**接口/工具经验**：

| 项 | 结论 |
|---|---|
| `get` 读 DynInt | ❌ `get gprop=world path=playerUnit.data.dynUnitData.gradeID` → `main_thread_timeout`，随后游戏进程崩溃（Player.log `Crash!!!`）。不要再对 `DynInt` 等包装对象用 `get` 的 DescribeValue；修为读界面文本即可 |
| `ui_click_text` | 只查文字不查 active；实测 `ui_click_text text=T` 触发了 `btnImmortal`（仙法/器灵 UI：金虹破晓/剑一…），说明它可探测隐藏按钮，但**不是修炼按钮** |
| WGC 截图 | 新增 `companion/tools/ggbh/capture.py`（依赖 `windows-capture`，`uv pip install windows-capture`）：`ctl.py wgc <name>` 抓游戏窗口一帧（不受遮挡/不需切前台）→ `debug_shots/<name>.png`；`ctl.py wgcclick fx fy` 把 WGC 帧坐标换算成屏幕坐标，切前台真实点击再还原（用于非 Button 的指针点击） |
| 打开角色面板/标签 | `btnMartial`(X) 打开角色面板；`Root/Meum/Grid/G:tglProp`(物品)、`tglSkill`(技能)、`goPropListRoot/2/Toggle`(书籍) 都是 Toggle，可用 `ui_click kind=toggle` |
| 秘籍/功法数据 | 不在 `probe_bag`（allProps/showProps 只列道具）；秘籍在 `allProps` 里表现为 `propsID=0` 的占位条目（测试存档） |

## 第 14 轮（2026-12-16 00:21–00:45）：v23–v25 接口 + 学习/装备验证

新增命令（v23–v25，一次补齐后冻结）：

| 命令 | 说明 | 实测 |
|---|---|---|
| `use_item{propsID\|soleID}` | v23：`propsType==Martial`(2) 的秘籍改 `new UnitActionPropMartialStudy(pd)`；其它仍 `UnitActionPropUse` | 返回 `{martial,isCreate,createAction}`；对秘籍创建动作后**无观察效果**（书没消耗、技能没变），改用 study_book |
| `study_book{propsID\|soleID}` | v24：`player.data.unitData.StudyActionMartialProp(pd)`（UnitInfoData 方法，返回 `DataUnit.ActionMartialData`） | `studied:true`；书被消耗；技能面板绝技页出现 2 个绝技（震穹绝影剑/冲鸿地火术）✓ |
| `add_item{propsID,count}` | v24：CheatOps.GiveItem → `data.RewardPropItem(id,count,false)` | `add_item propsID=5021413 count=5` → 背包「下品魂石 x5」✓ |
| `find_item{name}` | v24：扫 `g.conf.itemProps._allConfList` 按本地化名/键匹配（≤30 条）→ id/name/desc/type | `魂石` → 下品 5021413 / 中品 5021414 / 上品 5021415 / 噬魂石 5291101 ✓ |
| `ui_snapshot` 文字回退 | v25：按钮自身无文字时向上取 1–2 层父节点文字作 `text`（技能格子可读技能名） | 技能格 text=「玄枫清风剑」等 ✓ |
| `ui_click` `index` | v25：同 path/text 多个匹配时选第 N 个（0 起） | — |

学习/装备/修炼（本轮实测）：

- 技能面板标签：`tglSkill1`=武技/灵技、`tglSkill2`=绝技、`tglStep`=身法、`tglAbility`=心法、`tglUltimate`=**神通**（别把 tglUltimate 当绝技）。
- 装备：点技能格（`Root/Group:Skill/ActionMartial/.../IconSkillItem/G:btnIcon`）→ 再点圆圈槽位：武技槽 `Root/Group:Skill/Martial/G:goMartialRoot/G:goSkillLeftRoot/Image/<图片名>/G:btnIcon`；绝技槽 `goSkillRightRoot/Image/<图片名>/G:btnIcon`。路径里 `<图片名>` 随已装备技能变，必须从快照动态取。
- 实测：点绝技格（`ui_click`）后任务「装备绝技 已达成」，进度 1/2；清单里同时出现「遗配技能/参悟技能/修炼技能」按钮。
- 修炼技能：`Root/Group:Skill/ActionMartial/G:btnMartialTrain`（「修炼技能」），引导文本「进入修炼技能界面 / 选择一个可修炼的技能，点击 修炼」；**需要下品魂石 5021413**（可用 add_item 加）。
- `use_item`（v23）创建的 UnitActionPropMartialStudy 不产生可见效果（isCreate=0 createAction=0），直接调 StudyActionMartialProp 才是有效学习。

## 第 15 轮（2026-12-16 01:10–01:35）：v26/v27 通用改数据接口 + 重战武罗获胜

新增命令（v27，一次补齐「所有能改的数据」后冻结）：

| 命令 | 说明 | 实测 |
|---|---|---|
| `set_attr{field,value,unitID?}` | 按字段名设置玩家/任意单位 `WorldUnitDynData` 的 DynInt（`baseValue`；exp/immortalPoint 走 CheatOps.SetAttr 的专门处理） | 未单独测（走 `god`/`attrs` 验证了同一套 FindDynInt 代码） |
| `attrs{match?,unitID?}` | 列出单位全部 DynInt 字段：`field/label/base/value`，可按字段名或中文名过滤；不走会崩的 `get` | `attrs match=attack` → `attack base 22 value 25`；god 后 `base 99999 value 99999`（DynInt 上限 99999）；`attrs match=hp` → hp/hpMax 999999 ✓ |
| `set{targetKind=player\|unit\|static\|gprop, unitID?, typeName?, prop?, path, value}` | 通用反射写：按点路径写任意属性/字段；末级是 DynInt 则写 baseValue；其它按类型转换（int/float/bool/string/enum/Vector2Int…）；只读/类型不符返回 rejected | 仅编译通过，未实测（需要时优先用它） |
| `remove_item{propsID\|soleID,count}` | 删背包物品：`propData.DelProps(soleID[,count])` / `DelProps(propsID,count)` | 未实测 |
| `god`（改进） | 现在同时把 **attack=999999**（实际被 DynInt 限成 99999）与 hp/hpMax/defense=999999 | `attrs` 验证：attack base 22→99999，hp/hpMax 999999 ✓ |

战斗结论（重战武罗）：

- 之前「战败」的原因是技能没命中/没打够伤害（`battle_skill` 只是 `inputCtrl.UseSkill(MartialType)`，不瞄准）；`god` 只加血防时伤害仍打不动。
- v27 起 `god` 把攻击也拉满（99999）+ `battle_skill type=1/2` 每 0.45s 轮换 → 3–4 次技能即结束战斗，**「你最终战胜了武罗！」**（战斗概况：造成伤害 510、耗时 00:01、受击 1 次）✓
- `battle_end win=1`：能把 `isBattle` 置 false，但**不会触发胜利结算**（场景停在 Battle、无对话、任务不变），只能当「中止战斗」用；战斗要靠真打。
- `battle_exit`：从 Battle 场景强退回 SceneMap；不会重开事件（需走开再回到 (16,12) 重新触发确认框）。
- `god` 改的是持久 `baseValue`，战斗结束不恢复（战斗后 hp 999996/999999、攻击 99999 残留到地图）。
- 剧情路遇「女子被追杀」选「不救」（选项 index=1）可跳过战斗，无惩罚（至少本次如此）。

其他观察：

- `ui_click text=确定` 可点到事件面板的确认按钮（路径 `Root/G:goAnim/Grid/Image/G:goBtnRoot/G:goBtnItem(Clone)/Button`）；战斗概况的确认是 `Root/Item1/G:btnOK`（文字带空格「确 定」），按 text 匹配失败、要按 path。
- 战后战胜武罗的剧情选项：「杀了它」/「询问前往外界的方法」→ 选后者推进到「你翻阅了书籍…」→ 新任务「击杀树妖」0/1 dest=(17,9)。
- 调试模式存档不可用（用户说明）；「保存游戏」点了无落盘，重载/重启回到旧存档。

## 第 16 轮（2026-12-16 01:35–02:10）：v28/v29 通用路径 + 界面对象 + 死档恢复

| 命令 / 能力 | 说明 | 实测 |
|---|---|---|
| `get` 路径 `[索引]`/`方法(args)` | v28：`get targetKind=gprop prop=scene path=allScene[0].sceneName`；方法可带字面量参数、可省略默认参数 | ✓ 返回 `Map`；`get ... path=data.unitData.propData.GetProps("soleID")` 能拿到 PropsData |
| `get` 读 DynInt | DescribeValue 特判输出 `{__type:DynInt,base,value}` | ✓ `playerUnit.data.dynUnitData.attack` → `{base:99999,value:99999}`，不再崩 |
| `members{targetKind,path?}` | 列对象属性/字段/方法签名 | ✓ world 的 30+ 域、TaskBase、UnitDataBase 等都能列 |
| `battle_units` | v28：战斗内 `SceneBattle.unit.GetAllUnit(true)` 的单位（坐标/血量/存活/类型/归属）+ stats | ⚠ 已编译但**本轮未在战斗中实测**（打树妖时还没部署 v28；下次进战斗先验证） |
| `ui_get/ui_set/ui_members/ui_invoke` | v29：按 `ui`（类名/uiName/前缀或 `text` 内容包含）取活动 UI 实例并 TryCast 到真实类；`path` 引擎同上；`args` 支持 `{"__ref":{targetKind,path}}` 传真实对象 | ✓ `ui_get ui=UIPropSelect path=isSelectOK` → false；`ui_members ui=UIPropSelect` 列出 `allSlectDataProps/allSlectItems/AddSelectProps/UpdateUI/OnOKClick`；`ui_invoke AddSelectProps(args=[__ref 魂珠 PropsData])` + `ui_invoke UpdateUI` → `已选择(1/1)`、`isSelectOK=true`；`ui_invoke OnOKClick` → 魂珠被消耗、剧情推进 ✓ |
| `__ref` 参数 | `{"__ref":{"targetKind":"player","path":"...GetProps(\"soleID\")"}}` 在 `invoke`/`ui_invoke` args 都可用 | ✓（soleID 必须现取，重启后会变） |
| `DescribeValue` 读 Action 委托 | ❌ `ui_get path=onOKCall` → `main_thread_timeout`，桥接卡死、游戏主线程挂住 → 只能重启 | **禁止 get/ui_get 任何委托字段（Action/Func/ReturnAction）** |
| 死档恢复：`TaskComplete` | `invoke targetKind=player path=allTask[0] method=TaskComplete` 完成卡住的任务（树妖副本逃跑后入口消失→任务卡死） | ✓ 任务 1108116 →「寻找树妖魂珠」→ 可正常继续；但对「提交树妖魂珠」这类剧情交付任务调用无效，且会让 16,12 的「给予材料」面板消失（需重启） |
| 界面「选择道具」UIPropSelect | 物品格按钮 `ui_click` 返回 clicked 但选中数不变（选择非 Button.onClick）；`wgcclick` 真实鼠标点也未选中 | 结构化路线：`AddSelectProps` + `UpdateUI` + `OnOKClick` 成功 |
| 树妖战斗 | 大妖兽血条 `999999999/999999999`，`battle_skill` 连放 80+ 次不结束；`battle_end win=1` 只置 isBattle=false 不结算；Esc→`btnFlee`「逃离副本」→ 确认→逃跑判定→「逃跑成功！」→ 战斗概况→回地图，**副本入口消失（一次性）** | 逃跑不算击杀；任务卡死 → 用 TaskComplete 恢复 |
| 调试存档 | 重启会回到固定自动存档点（本轮 = 「击杀树妖」0/1、hp 999996、位置 (17,8)）；重启后先前内存里的进度丢失 | 重启后按 play-log 第九段脚本快速重做（约 6 步） |

## 第 17 轮（2026-12-16 02:10–02:50）：v30 指针元素 + battle_units 实测 + 筑基突破全流程

| 命令 / 能力 | 说明 | 实测 |
|---|---|---|
| `ui_snapshot`/`ui_click` kind=`pointer` | v30：额外枚举无 Selectable 的 `UIEventListener`（onClick/onClickCall），ui_click 触发 onClick→onClickCall→OnPointerClick | ⚠ 逆天改命界面里没有这类元素（圆形「突破」按钮既非 Button 也非 UIEventListener —— 结构化清单仍未覆盖它；其行为与「修为」按钮 `btnUpLev` 相同，可用 btnUpLev 替代） |
| `battle_units` | 战斗内单位：ctrl/name/unitType/unitTypeName/hp/hpMax/attack/defense/x/y/z/isDie/isPlayer + aliveCount/enemyAliveCount + stats | ✅ 天劫战：2 单位（那鹤轩 Player hp 1000086/1000090；天劫 Monst hp 63700/63700，pos 0,9.12）；`isPlayer` 判断对包装对象恒 False（改用 unitType 判断） |
| `invoke targetKind=static typeName=CheatOps method=AddExp args=[1000]` | 调 mod 自己的 AddExp（走游戏 addExp；失败时 fallback 直接加 baseValue） | ✅ 修为 260→1260→2260→3260；会弹奖励/提示 UI，需关掉 |
| 突破流程（炼气→筑基） | ① 修为满（界面 修为：2346/2346）② 逆天改命（J）点修为条 `btnUpLev`（或圆形突破）→「选择道具·请选择一颗集气丸」③ 直接用 `use_item propsID=1011855`（集气丸，**不是**聚气丸 1011845）→ 消耗并突破到炼气后期（gradeID 2→3，HP→1000090）④ 再点修为条 →「筑基方式」界面：`text=人道筑基 kind=toggle` 选方式 → `G:btnAddRequire`+`G:btnAddRarity` 快速放入 → 人道筑基 `ButtonUpGrade`（`Group:GradeList/G:goGradeRoot/G:goGradeItem(Clone)/Root/Anim/Root2/ButtonUpGrade`）变可用 → 点击 → 天劫剧情 →「与天劫殊死一搏」→ Battle → 开始战斗 → `battle_skill` 1/2 连发（约 40s）→「熬过去了吗」→ 离开 → 战斗概况确定 →「选择逆天改命」选疾速代谢 → G:btnOK → 气运说明面板 `Root/G:btnOK` 连点 → gradeID=4 筑基境，任务→「突破结晶境」 | ✅ 全链验证通过 |
| 选择道具界面（请选择一颗集气丸） | `AddSelectProps`+`UpdateUI` 可让 已选择(1/1)、isSelectOK=true；但 `OnOKClick`/`G:btnOK` 确认后**不消耗、不生效**（树妖魂珠那次有效） | 改用 `use_item` 直接吃对应丹药即可 |
| 修为值 | 界面「修为：2346/2346」= 当前境圆满；`attrs exp` base 可 > 2346（AddExp 不截断，界面钳制显示） | 突破判定看界面状态，不只看 baseValue |
| 游戏崩溃 | `NullReferenceException at UIFateFeatureGradeInfo.UpdateGradeInfo`（TimerCoroutine，游戏自身 UI 协程）→ 重启回自动存档点 | 不是 mod 直接引起，但重做会丢进度 |

## 第 18 轮（2026-12-16 02:50–03:10）：v31 全量界面文本 + 天道筑基/结晶突破

| 命令 / 能力 | 说明 | 实测 |
|---|---|---|
| `ui_list` texts 上限 | v31：`CollectTexts` 8→200；新增 `uiName` 字段（活动界面名：MapMain/FateFeature/Guide/UpGrade/UpGradeAttr/PropSelect/GetReward/PlayerInfo/FateFeatureTip/DramaFortuitous/BattleEnd…） | ✅ 可读「境界：筑基中期/结晶初期」「修为：5976/5976」「成功率 80%」等；PlayerInfo 文本仍可能 >200 条被截（境界在属性页） |
| `ui_snapshot` texts 上限 | v31：12→200 | — |
| 修为加值 | `invoke targetKind=static typeName=CheatOps method=AddExp args=[1000]`；修为（界面）= exp − 2346（炼气累计）；加多了界面钳到上限 | ✅ 炼气 2346/2346；筑基 5976/5976；突破后 exp 不清零 |
| 突破丹按阶段 | 炼气后期瓶颈→集气丸 1011855；筑基初期→洗髓丸 1011865；筑基中期→涤髓丸 1011875；结晶→化晶丹（六品 1011471…**一品 1011476** 最高品，成功率 30%→80%） | ✅ 均 `use_item` 消耗后即突破（isCreate 9/8/0 不一，但都消耗）；「请选择一颗X丸」的 UIPropSelect 选中确认不生效，直接 use_item 即可 |
| 筑基方式选择（天道） | UpGrade 界面：`ui_click text=天道筑基 kind=toggle` → `G:btnAddRequire`+`G:btnAddRarity` → 天道筑基 `ButtonUpGrade` active → 点 → 直接进 UpGradeAttr「选择逆天改命」 | ✅ 必选材料：6 个 5031726/36/46/56/66/76 + 3 天材地宝 5081015/25/35；成功结果 **gradeID=6**（人道=4），确认天道更高 |
| 结晶突破 | UpGrade(结晶)：toggle 结晶 → 快速放入 → 一品化晶丹 → 成功率 80% → ButtonUpGrade → `DramaFortuitous` 天劫「与天劫殊死一搏」→ Battle 开始战斗 → 32s → BattleEnd 确定 → UpGradeAttr 选「血祭进阶」→ 确定 → FateFeatureTip(说明，`Root/G:btnOK`) | ✅ gradeID=9 结晶初期，任务→「突破金丹境」0/1 |
| 逆天改命气运 | UpGradeAttr：toggle 选项（血祭入门…/血祭进阶…）→ `Root/Button/G:goOK/G:btnOK` 确定 → FateFeatureTip 说明（`Root/G:btnOK` 连点）；确定第一次点可能时序未到（返回 ok 但稍后才出 tip），若 rejected element_not_interactable 等 1-2 秒再读 | ✅ |
| 化晶丹被消耗 | `use_item 1011471` 返回 isCreate=0/createAction=0 但仍消耗化晶丹（勿在 UI 填好材料前误用） | ⚠ |
