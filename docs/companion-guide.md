# AI 同伴指导手册：什么状态下能做什么

> 界面级操作手册（每个界面有什么/支持什么操作/坑）另见 [ui-inventory.md](ui-inventory.md)；
> 本手册是「状态信号 → 允许动作」矩阵。小模型 agent 层见 `companion/companion/{observe,catalog,agent,protocol,memory}.py`。

> 核心原则（用户 2026-12-15 纠正）：**先结构化读屏，再决策动作**。
> 任何点击前必须先拿到当前界面的结构化清单（`state` + `dialogue_state` + `ui_snapshot`），
> 只对清单里 `active && interactable` 的元素动手；清单里没有明确可点项就等待或停下截图看，不许盲点、模板点、盲发 `dialogue_next`。
> 正常人游玩也是这个逻辑：先看屏幕有什么（选项文字/按钮），再决定点哪个。

## 0. 决策循环（observe → decide → act → observe）

```
observe(): GET /state + dialogue_state + ui_snapshot
  → 结构化快照 { state:{inMap,uiBlocking,battleActive,dialogueActive,scene,player,movement},
                 dialogue:{active,uiText,visibleTexts[],options[]},
                 uis:[{type, texts[], elements:[{kind,text,path,active,interactable}]}] }
decide(): 只从快照里挑元素（按钮文字 / 对话选项序号），找不到就等
act():    ui_click(uiType,path,text) / dialogue_option(index) / move_to / chat / attack ...
再 observe() 复核结果，再决定下一步
```

## 1. 状态信号 → 允许动作 → 前置条件 → 禁忌

| 状态信号（来自 /state） | 允许动作 | 前置条件 | 禁忌 / 已知失败模式 |
|---|---|---|---|
| `inMap=true, uiBlocking=false, dialogueActive=false, battleActive=false` | 移动、读背包、枚举附近NPC/建筑、发起 chat/give/attack、使用物品、进建筑 | 目标格先 `path_check` 预检可达；物品先在背包清单里核对 propsID/count | 刚读档一瞬 `uiBlocking` 可能瞬态 true，要等它变 false 再动 |
| `uiBlocking=true`（任何全屏UI打开时） | 只读屏（observe），等它消失 | — | 不能移动：面板阻挡时移动状态机会失败 |
| `dialogueActive=true` 且有选项（visibleTexts 非空） | 按画面文字选选项：`visibleTexts` 序号 ↔ `activeOptionsData` 同序号，用 `dialogue_option` | 先看 `uiText`（当前台词）和 visibleTexts 全文，确认选中项就是想要的 | `activeOptions` 的 raw 文本（"0"/"drama_option1"）与画面对不齐，不可信，只信 visibleTexts |
| `dialogueActive=true` 且纯文本句（无选项） | 等打字完成、文本稳定后，点快照清单里的 `G:btnNext` 推进按钮（Round 10 已验：give 提示句稳定后点它进入评估节点） | 文本先变稳定（≥3次快照不变）才点；点后必须重新 observe 确认下一节点 | ❌ 打字中调 `dialogue_next`/`OnNextClick` 会跳过/取消整场（早期 give 被取消即此故）；选项页点 Next 无效。区分：**按钮点击（ui_click btnNext，文本稳定后）可以，接口直调 OnNextClick（打字中）不行** |
| `battleActive=true` / battle_diag.inputCtrl 非空 | `battle_skill` 放技能（type 1=左槽 2=右槽） | 先 battle_diag 确认 inputCtrl 就绪 | 自造 battleData 的 `battle_start` 路线不可靠（卡加载画面），弃用 |
| `hp` 低（hp/hpMax 偏低）且背包有回血丹 | 建议吃回血丹（六品化瘀丹 1011051 已验：hp 100→175、数量−1） | 先读背包确认丹在、数量>0；propsID 不存在桥接层会 item_not_found 拦截 | 造化丹(8103650)不是回血丹（耗时2天）慎用；按种类解读效果 |
| 附近有 NPC（自己按坐标算距离 ≤ 约6格） | `chat` 开对话（远程6格已验） | 先枚举单位并按坐标过滤（GetUnit 的 range 不按距离过滤） | 不按坐标过滤会误认远处单位为"附近" |
| 要给予物品 | `give_item` 后按读屏推进：提示句（纯文本，稳定后点 `G:btnNext`）→ 评估UI"对方接受了你的赠送！"点 `Root/Button/G:btnOK` → 应答句"我确实很需要…谢谢你！"点选项"确定"（Round 10 全链验通，推荐信 2→1） | 每一步推进后重新 observe；最后核对背包数量−1 | 打字未停就点 Next 会取消（早期失败模式）；数量没变=没给成功，别宣称成功 |
| 要攻击 NPC | 先走到相邻格，再 `attack`，剧情UI里点"确定"进战斗 | 远程 attack 无效（CreateAction=0 但不进战斗）；须相邻 | 剧情确认UI 不是 UIDramaDialogue（dialogue_state 读不到），用 `ui_snapshot` 找其中的 Button 点确定；模板点确定已弃用（窗口切后台就失准） |
| `scene` 非 SceneMap（如标题/加载） | 只读屏等待 | — | 不发移动/对话命令 |
| 面板/物品UI等任意全屏界面开着 | 先读 `ui_snapshot` 清单，优先用 `ui_click` 点清单里的按钮；不需要的界面用对应关闭方式 | — | ❌ 不许用鼠标模板/坐标盲点（前台被切到别的窗口时截到的是别的程序，probe7/9 踩过） |

## 2. 已验证能力清单（截至 v17，Round 1–9，详见 api-test-results.md）

✅ 已验：进档流程全自动（templates 模板匹配，仅限启动流程）｜移动（SelectPosi+MovePlayerPosi 同点连调）｜寻路预检 path_check｜读背包/灵石（灵石=propsID 10001 的 count）｜枚举 NPC/建筑（须自算距离）｜远程开对话、深读台词与选项、按画面文字选选项、关对话｜吃回血丹｜进建筑接口可调｜面板默认隐藏

✅ Round 10 已验：结构化读屏 `ui_snapshot/ui_click`（枚举 Button/Toggle/Input 的文字/路径/active/interactable，按清单精确点击）｜给予物品全链路（推荐信 2→1）｜attack 相邻→剧情UI点确定(G:btnOK)→VS界面点 G:btnBattle→进战斗→battle_skill 左/右槽 ok→battle_exit 回地图（注意退出后 `state.battleActive` 可能残留 true，以 `inMap/scene` 为准，battle_diag.isBattle 复核）

❌ 已知不可靠/弃用：`battle_start` 自造 battleData 路线；鼠标模板点"确定"（改用 ui_click_text/ui_click 接口点按钮）；单用/双击 SelectPosi 移动；对话中盲点 Next

## 3. 同伴服务护栏（写进 LLM system 提示的规则）

1. 只能生成建议卡（propose_move_to / propose_stop），绝不直接执行；用户确认后才发命令。
2. 建议前先看状态信号：uiBlocking=true 或对话/战斗进行中时，不建议移动。
3. 涉及点击类动作（对话选项/确认按钮），必须引用最近一次 observe 快照里的具体文字/序号，引用不出就先要求读屏，不许猜。
4. 目标格不可达（path_check 不通过或历史 stuck）时，先建议可行邻近格或说明不可达。
5. 低血量且背包有回血丹时可建议吃丹（须注明丹名与数量变化的预期）。
6. 攻击类建议须明确：需先相邻、剧情确认后才进战斗；远程攻击无效不要建议。

## 4. 待测清单（按正常游玩顺序）

- [x] Round 10：give 全链路（结构化读屏推进到应答"确定"，背包数量 2→1）
- [x] Round 10：attack 相邻→剧情"确定"(ui_click)→战斗→battle_skill 左/右槽→battle_exit 回地图
- [ ] 读屏覆盖：背包UI/建筑内部/面板界面下 ui_snapshot 元素是否完整（按钮文字都能读到吗）
- [ ] 截图可靠性：pyautogui 截图偶尔截到 DSH/开始菜单（activate() 不保证前台），截图只作辅助，决策以结构化快照为准
- [ ] 正常游玩长线：出生点→郑青对话全流程→给予→回血丹补给→相邻战斗→回地图→进愚村，整段 observe→decide→act 不盲点

## 5. 主线游玩补充（Round 11–12，v22 实测）

| 状态信号 | 允许动作 | 前置条件 | 禁忌 / 已知失败模式 |
|---|---|---|---|
| 事件/剧情 UI（文本长句 + 一排按钮，`dialogue_state` 读不到，`ui_snapshot` 能读） | 按按钮文字决策：推进类「确定/进入战斗/继续」；选项类选推进剧情的（如「接近山洞」而不是「暂且离开」） | 每次点击后重新 `ui_snapshot` 读页（文字会变）；同 path 的多个选项按 text 区分 | 不要按坐标盲点；不要连点不看文字；`btnNext` 等空文本按钮按 path 点 |
| 战斗场景 Battle，`battle_diag.isBattle=true` | 点「开始战斗」→ `battle_skill` 1/2 轮换；或按剧情 | `inputCtrlNull=false` 再放技能 | 主线「太行山」第一战是**剧情必败**（约 27s 后出败北台词「必败无疑…逃走」），按 `G:btnNext`/确定 走完即可；即使 `god` 也会败，别重试；boss 战/普通战另论 |
| 战斗结算 UI（「战斗概况」`Root/Item1/G:btnOK`「确 定」，奖励「获得道具」`Image/Image/G:btnOK`） | 按 path 点确定，回到地图继续读屏 | 点击后等 2–3 秒场景切换 | 「确 定」带空格，按文字匹配 `确定` 会失败——用 path 匹配 |
| 对话（`dialogueActive=true`）含「先回城镇休整吧」「寻一处灵气充沛的修炼之地」 | `dialogue_option[0]` 确定 → 读 `probe_quests` 看新任务 | — | 不要用 `close_all_ui` 代替选项，可能丢剧情推进 |
| 新达镇建筑菜单（子建筑按钮 坊市/客栈/酒馆/建木） | 按文字点「客栈」`Fix/2004/.../Icon` → 点「投宿」`G:btnOK` | 在城镇格 (12,6) | 投宿花灵石 50 + 5 天；HP 回满；会触发主线对话 |
| 移动多格后弹「本月时间不足，是否跳过本月」 | 点「是」`Window/G:imgBg/G:btn1` 跳过本月继续走 | 想继续移动时 | 点「否」`G:btn3` 取消；跳过月可能刷新世界事件/NPC |
| 任务「提升修为」：寻找灵气充沛地形 | 读 HUD「灵气：N」（=GridData.anima，蓝色灵气格实测 400、普通格 0~25）；走到蓝色灵气格 → 点 `Group:GridInfo/LanguageGroup/Grid/Item/G:btnAnima`（即右下「修」图标，`_OnAnimaClick→UnitActionGridGetExp`）→ 「获得修为 +N」奖励 UI 点 `Image/Image/G:btnOK` | 站在灵气格且 `uiBlocking=false`；btnAnima 必须 active | ❌ 不要点 `btnImmortal`(T)：那是「仙法/器灵」界面（金虹破晓/剑一…），不是修炼；灵气 11/13 的普通格不算灵气充沛 |
| 修为到瓶颈（奖励文本 260/260 之类） | 去城镇触发/购买聚气丸（实测：到新达镇触发「神秘人李四」400 灵石卖聚气丸；选项「我买了」）→ 背包有聚气丸 propsID=1011845 → `use_item propsID=1011845` → 奖励 UI 确定 → 突破（HP 315→361、任务换新） | 背包有聚气丸；灵石足够 | 对话纯文本用 btnNext；若被「本月时间不足」弹窗挡住，先点「是」；李四选项『算了』会错过 |
| 前往城镇买绝技（新达镇） | 到 (12,6) → 点「琅琊阁」`Fix/2010/.../Icon` → 兑换列表 `root/G:srItemRoot/G:goItemRoot/<组>/LanguageGroup/G:goItemRoot/<序号>/Root/BtnBuy`（「兑换」）→ 奖励 UI 确定 | 在城镇格；组 1/2 各有条目 | 兑换后任务变「购买琅琊阁中的功法并进行修炼」0/2（要装备武技+绝技） |
| 学会秘籍（武功书） | 背包里秘籍 `propsID=0`，用 `probe_bag` 拿 `soleID` → `study_book soleID=<...>`（v24；`player.data.unitData.StudyActionMartialProp`） | `propsType==Martial` 的书 | `use_item`(v23) 对秘籍创建学习动作无观察效果；直接 `study_book` 才有效：书被消耗、技能面板对应分类出现该技能。也可 UI：物品→书籍→点书→「学习秘籍」 |
| 装备技能（武技/绝技…） | 打开角色面板 `btnMartial`(X) → 切标签 `tglSkill1`（武技/灵技）、`tglSkill2`（绝技）、`tglStep`（身法）、`tglAbility`（心法）、`tglUltimate`（神通！）→ `ui_click` 点技能格（`ActionMartial/.../IconSkillItem/G:btnIcon`，v25 起 text=技能名，可加 `index`）→ 再点**圆圈槽位** `Root/Group:Skill/Martial/G:goMartialRoot/G:goSkillLeftRoot/Image/<名>/G:btnIcon`（武技）或 `goSkillRightRoot/...`（绝技） | 点技能格选中后再点圆圈槽位 | 只点技能格不会装配；槽位路径里的图片名随已装备技能变，必须从 `ui_snapshot` 动态读；点完读 `probe_quests` 看「装备XX 已达成」 |
| 修炼技能（技能→修炼技能） | 技能面板点 `Root/Group:Skill/ActionMartial/G:btnMartialTrain`（「修炼技能」）→ 修炼界面 → 选可修炼技能 → 点「修炼」；需材料 **下品魂石**（`find_item name=魂石` → 5021413；`add_item propsID=5021413 count=N` 加，v24） | 有材料 | 引导文本：「进入修炼技能界面 / 选择一个可修炼的技能，点击 修炼」 |
| 需要点「非 Button」或指针事件元素（如秘籍格子） | 用 WGC 截图定位后 `ctl.py wgcclick <帧x> <帧y>`（WGC 帧→窗口→屏幕坐标，切前台后真实点击再还原） | 有 WGC 截图；坐标在 WGC 帧上量 | ui_click/ui_click_text 只走 Button.onClick，不触发 IPointerClickHandler |
| ESC 菜单（回到游戏/保存游戏/重新载入…） | 需要保存时点「保存游戏」；返回点「回到游戏」 | — | **不保存就退出，进度会回到上一个存档点**（本轮踩过：重进后回到「前往太行山」）|
| 截图 | 临时切前台（Alt 解锁 + SetForegroundWindow）再 `pyautogui.screenshot`，截完还原前台 | — | 不要设 topmost 把游戏窗固定在最前；台前是 DSH/别的程序时截到的是它们，不能当游戏画面 |
| 通用层需要深层对象（SceneBattle/MapWorldMgr/GridData 按坐标） | 接受 v22 边界：够不到就换游玩/UI 路线（如 HUD 读数） | — | 不要为此改 mod（v22 已冻结）；`get` 不支持索引器/方法 |

### 本轮已验证主线步骤（可作同伴记忆）

1. 「前往太行山」→ 去 (16,12) → 事件「愚公移山」→ 确定×3 → 选「接近山洞」→ 确定 → 进入战斗 → VS btnBattle → 开始战斗 → 剧情必败 → 走完对话/结算 → 「回城镇休整」。
2. 「回城镇休整」→ 去 (12,6) 新达镇 → 客栈 → 投宿 → HP 回满 → 确定 → 「提升修为」。
3. 「提升修为」→ 到蓝色灵气格 (11,7)（HUD 灵气 400）→ 点 GridInfo 灵气按钮 `btnAnima`（「修」图标）→ 获得修为 +472（260/260）→ 确定。
4. 到新达镇触发「神秘人李四」→ 选「我买了（400 灵石）」→ 得聚气丸 → `use_item propsID=1011845` → 突破（炼气中期，HP 315→361）→ 任务「前往城镇」。
5. 「前往城镇」→ 新达镇「琅琊阁」→ 兑换秘籍（`goItemRoot/<组>/.../BtnBuy`）→ 任务「购买琅琊阁中的功法并进行修炼」0/2 → `study_book soleID=...` 学习（书被消耗、技能出现）→ 技能面板 `tglSkill2` 点技能格 + 点圆圈槽位 → 「装备绝技 已达成」1/2 → （进行中）`tglSkill1` 装备武技 → 「修炼技能」用下品魂石修炼。

### 重要教训

- **不要用 `get` 读 `DynInt` 包装对象**（如 `playerUnit.data.dynUnitData.gradeID`）：实测会 `main_thread_timeout` 并导致游戏进程崩溃。修为用奖励文本/界面读。
- `ui_click_text` 能触发 `active=false` 的按钮（只按文字、不查 active），可用于探测隐藏按钮；`btnImmortal`（T）=仙法/器灵，不是修炼。
- 游戏窗口被别的前台遮挡时用 WGC（`ctl.py wgc`）截图，不再用置顶/整屏截图。
- 存档：ESC 菜单「保存游戏」= `G:goButton/Grid/Button/G:btnSave`；不保存退出会回档（本轮 23:15 踩过）。

### v27：改属性 / 改任意数据 / 重战武罗（2026-12-16）

| 状态 | 动作 | 结果 / 注意 |
|---|---|---|
| 想提升战力（血量/攻击/防御/灵力/资质…） | `attrs match=<字段或中文名>` 读当前值 → `set_attr field=<字段> value=<整数>`；或直接 `god`（一次性 hp/hpMax/defense/attack 拉满） | 实测：`god` 后 attack base=99999（DynInt 上限）、hp/hpMax=999999；`attrs match=attack` 可验证。NPC 可加 `unitID=` |
| 改任意可达属性/字段（不是 DynInt 也能改） | `set targetKind=player|unit|static|gprop path=a.b.c value=<值>`（末级 DynInt 自动写 baseValue；其余按类型转换） | 只读/类型不符会 rejected；`get` 读 DynInt 仍会崩，用 `attrs` |
| 战斗想赢（重战武罗等普通战） | `god`（攻击也满）→ 进入战斗点「开始战斗」→ 确认 `battle_diag.isBattle=true` → `battle_skill type=1/2` 每 0.45s 轮换 | 实测 3–4 次技能即胜（造成伤害 510）；之前没升攻击时伤害不足会败 |
| 想跳过战斗 | ❌ 不要用 `battle_end win=1`：只把 isBattle 置 false，**不结算、不出对话、任务不变**，场景卡在 Battle | 用 `battle_exit` 退回地图；再走开回到事件格重新触发 |
| 战胜武罗后的选项 | 「杀了它 / 询问前往外界的方法」→ 选「询问前往外界的方法」 | 走完对话 → 战斗概况 `Root/Item1/G:btnOK` → 新任务「击杀树妖」0/1 dest=(17,9) |
| 路遇「女子被追杀」事件 | 对话选项「出手相救 / 不救」→ 选「不救」(`dialogue_option index=1`) | 无战斗直接结束 |
| 调试模式（当前） | 存档不可用（用户说明）：别再点保存/重载排查；重启会回旧档 | 进度只在当前进程；文档要实时写 |

### v28/v29：通用路径 / 界面对象 / 死档恢复（2026-12-16 02:10）

| 状态 | 动作 | 结果 / 注意 |
|---|---|---|
| 想知道某对象有哪些字段/方法 | `members{targetKind,unitID?,typeName?,prop?,path?}`；不知道 UI 内部字段时 `ui_members{ui="UIPropSelect"}` | 先 `members` 再 `get/set/invoke`，别再靠猜字段名 |
| 读任意对象成员/数据 | `get{targetKind=gprop prop=world|scene|ui|conf, path="a.b[0].c.GetX(\"str\")"}`；读 DynInt 返回 `{base,value}` 已安全 | ❌ **不要读 Action/Func/ReturnAction 等委托字段**（`onOKCall` 等）→ 主线程卡死，只能重启 |
| 写任意对象成员 | `set{...path,value}`（末级 DynInt 写 baseValue；支持 `[i]`、方法链） | 只读/类型不符返回 rejected |
| 战斗内读敌人 | `battle_units`（坐标/血量/存活/类型/归属 + stats） | ⚠ 还没在实战里验过；`battle_diag` 仍可用于 isBattle |
| 操作任意打开的游戏 UI | `ui_get/ui_set/ui_members/ui_invoke`，`ui` 可写类名（`UIPropSelect`）/uiName/前缀，或 `text`（包含的界面文字）；`args` 里可 `{"__ref":{targetKind,path}}` 传真实对象 | 「选择道具」UIPropSelect：`ui_invoke AddSelectProps args=[__ref 道具PropsData]` → `ui_invoke UpdateUI` → `isSelectOK=true`、`已选择(1/1)` → `ui_invoke OnOKClick` 提交 ✓ |
| 道具选择界面（给予材料等）物品格点不中 | 不要用 `ui_click`/`wgcclick`；用上面的 `ui_invoke` 结构化路线 | 物品 soleID 重启后会变，每次从 `probe_bag` 现取 |
| 任务卡死（副本入口消失、事件一次性消耗） | `invoke targetKind=player path=allTask[0] method=TaskComplete` 完成卡住的任务 | 实测树妖逃跑死档可恢复；**只用于无交互的卡死任务**，剧情交付任务（提交树妖魂珠）调它无效且会让后续面板不再触发 |
| 树妖副本逃脱后死档 | 恢复链：`TaskComplete` → `add_item 5041015` → `go 16 12` → 点「给予材料」→ UIPropSelect 选魂珠(AddSelectProps+UpdateUI)→OnOKClick → 确定×4 | 完成后任务「突破筑基境」0/1，人被传到愚村 (19,9) |
| `battle_end win=1` | ❌ 只把 isBattle 置 false，不结算；战斗要靠 `battle_skill`（真打）或 Esc→`btnFlee` 逃跑 | 逃跑会让一次性副本入口消失 → 用 TaskComplete 恢复任务 |
| 重启（调试模式） | 回到固定自动存档点（本轮=「击杀树妖」0/1 (17,8)、hp 999996、攻击 99999）；之后进度只在内存 | 重启后按 play-log 第九段脚本 6 步快速重做 |

### v30：突破流程（炼气→筑基）与指针元素（2026-12-16 02:50）

| 状态 | 动作 | 结果 / 注意 |
|---|---|---|
| 想加修为（测试） | `invoke targetKind=static typeName=CheatOps method=AddExp args=[1000]` 反复调；奖励/提示 UI 用 `ui_click text=确定` 关 | 走游戏 addExp（有时 fallback 直接加 base）；界面「修为：N/N」满即瓶颈 |
| 逆天改命界面（J） | UIFateFeature：左侧境界列表 + `Group:GradeInfo(Clone)` 详情块；`btnBreakPoint1/2`「突破瓶颈」只是**提示**；真正入口是**圆形「突破」按钮**（不在结构化元素里）或**修为条 `btnUpLev`**（Button） | 点 btnUpLev 即弹突破材料选择；圆形按钮只能用 WGC 帧坐标（本轮 (1407,1246)） |
| 选择道具界面（请选择一颗集气丸） | 物品要**先有**（集气丸 1011855，不是聚气丸 1011845）才列出；如选中后确认不生效，改用 `use_item propsID=<丹药>` 直接吃 | 集气丸 use_item → 消耗并突破到炼气后期（gradeID 2→3） |
| 突破到筑基 | 修为满 + 六品筑基丹 1011461 + 天材地宝（如葬沙骨 5081015）→ 点 `btnUpLev` → 筑基方式界面：`ui_click text=人道筑基 kind=toggle` → `G:btnAddRequire` + `G:btnAddRarity`（快速放入）→ `ButtonUpGrade`（克隆 path）变可用后点击 → 天劫剧情「与天劫殊死一搏」→ Battle 开始战斗 → battle_skill 连发 → 剧情「熬过去了吗」→ 离开 → 战斗概况确定 →「选择逆天改命」选气运→确定 → 气运说明 `Root/G:btnOK` 连点 → 筑基境（gradeID=4），任务「突破结晶境」 | 天劫战前 `battle_units` 可确认敌方 Monst hp 63700 与存活数 |
| 界面元素枚举缺口 | 逆天改命圆形「突破」既非 Button/Toggle/Input 也非 UIEventListener；v30 起补了 `UIEventListener`（kind=pointer）但该按钮仍不在清单 | 用同功能的 Button 替代（btnUpLev）；不要盲点坐标，除非 WGC 截图确认 |
| `isPlayer`（battle_units） | 对包装对象比较恒 false；用 `unitType`（1=Player, 3=Monst）判断归属 | — |
