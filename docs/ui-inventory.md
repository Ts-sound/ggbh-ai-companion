# 界面清单：每个界面有什么、支持什么操作

> 用途：给本地小模型（agent）和人看的**界面级操作手册**。所有内容来自实测记录
>（play-log.md 各段 / api-test-results.md 各轮 / 2026-12-16 12:36 实时观测），未实测项明确标注「待验」。
> 读口：`ui_list`（uiName + texts ≤200）/ `ui_snapshot`（可交互元素 kind=button/toggle/input/pointer）。
> agent 动作定义见 `companion/companion/catalog.py`；「坑」已沉淀进 `playbook.json` 与记忆模块。

## 0. 总表

| uiName / 类名 | 是什么 / 出现场景 | 关键内容（实测） | agent 动作 → 桥接命令 | 坑 |
|---|---|---|---|---|
| MapMain | 主界面 HUD，SceneMap 常驻 | 安定度、经:纬:坐标、灵气/风水/药材/金石 读数、任务指引 | `go`(move_to+path_check)、`add_exp`、`open_upgrade`、`battle_survive`、HUD 修炼 btnAnima | texts 很多，注意截断；修为按钮显示依赖（待验：ESC 菜单打开时读不到） |
| FateFeature (UIFateFeature) | 逆天改命面板，按 J 打开 | 左侧境界列表 + GradeInfo(Clone)：修为「修为：a/b」、btnBreakPoint1/2 突破瓶颈提示 | `open_upgrade`（按 J 后点 btnUpLev） | 圆形「突破」按钮不在任何结构化清单 → 只用 btnUpLev 替代 |
| UpGrade | 突破方式选择（点 btnUpLev 且修为满） | 方式名（天道筑基/人道筑基/结晶/金丹…）、材料需求、成功率 | `select_method`(ui_click toggle) → `quick_fill`(btnAddRequire/btnAddRarity) → `do_breakthrough`(ButtonUpGrade)；材料名→`search_item`→`add_materials` | ButtonUpGrade 是 Clone 路径；成功率低=换更高品丹药 |
| UpGradeAttr | 选择逆天改命（气运），突破确认后弹出 | 气运 toggle 列表（血祭入门/血祭进阶/体力之芽/妒火中烧…）+ Root/Button/G:goOK/G:btnOK | `select_fate{choice}` → 点 goOK | 没选 toggle 就点 goOK 的效果：待验 |
| PropSelect (UIPropSelect) | 选择道具（交付任务/「请选择一颗X丸」） | 「已选择(0/1)」、物品格 G:srItemRoot1/.../G:btnIcon | `submit_quest_item`：AddSelectProps(__ref)→UpdateUI→isSelectOK→OnOKClick | 物品格点击无效（Button.onClick 不是它的选中逻辑）；丹药走此界面**不生效**→`use_pill`；soleID 重启会变 |
| GetReward | 奖励/属性变化弹窗（AddExp、吃药后弹） | 属性变化文本；确定按钮 Image/Image/G:btnOK | `close_tip` / `confirm_popup` / `advance` | AddExp 每次弹一个；别把其它面板的确定误点掉 |
| FateFeatureTip | 气运/说明面板（选完气运后） | 气运说明文本；Root/G:btnOK | `close_tip` | 可能要连点几次（多次说明页） |
| DramaFortuitous | 天劫/奇遇剧情（结晶/金丹突破触发） | 天劫剧情文本；「与天劫殊死一搏」按钮 | `battle_survive`（第一步点它） | — |
| BattleEnd | 战斗概况（战斗结束） | 造成伤害/承受伤害/受击数；Root/Item1/G:btnOK「确 定」 | `battle_survive` 尾步 / `advance` | 按钮文字带空格「确 定」→ 按 path 点 |
| Battle | 战斗场景（scene=Battle） | battle_diag/battle_units：双方单位、hp、倒计时 | `battle_survive`（battle_skill type 1/2 轮换）；`battle_exit` | 天劫=撑倒计时不是击杀；剧情必败战照走流程；`battle_end win=1` 不结算别用 |
| PlayerInfo | 角色面板（HUD btnPlayer/L） | 境界名（筑基中期/结晶初期…）、属性列表 | 读境界验证突破结果（observe.grade 也可由 attrs 读） | 文本 >200 条仍会截断，境界名在前面一般能读到 |
| GameMemu | ESC 菜单 | 回到游戏/返回主界面/保存游戏/重新载入当前存档/游戏设置/关闭博物志/退出游戏（12:36 实测） | `close_ui`(回到游戏/ESC) / `save_game`(G:goButton/Grid/Button/G:btnSave) | 调试模式存档不可用（v27 段用户说明）→ save_game 在调试模式待验 |
| 月不足弹窗 | 移动多格后弹「本月时间不足」 | 是(Window/G:imgBg/G:btn1)/否(G:btn3) | `confirm_popup`（点是跳过本月） | 挡移动/对话，优先处理 |
| 剧情事件 UI | 事件文本+按钮排（愚公移山/神秘人李四…） | dialogue_state **读不到**，ui_snapshot 能读 | `advance`（按文字点 确定/继续/离开/接近山洞…）；选项用 `pick_option` | 打字未稳定点 Next 会取消剧情；同 path 多按钮按 text 区分 |
| 对话系统 | dialogue_state{active,uiText,visibleTexts} | 台词 + 选项文本 | `pick_option`(dialogue_option) / `advance`(btnNext) | 选项只信 visibleTexts；空文本按钮按 path 点 |
| 建筑菜单（城镇格） | 坊市/客栈/酒馆/琅琊阁… | 子建筑按钮（Fix/<id>/.../Icon） | `go`(12,6) → ui_click 建筑 → 内部操作（投宿/兑换/购买） | 兑换列表按 组/序号 定位 BtnBuy |
| 技能面板（btnMartial/X） | 装备/修炼技能 | tglSkill1 武技/tglSkill2 绝技/tglStep 身法/tglAbility 心法/tglUltimate 神通；技能格 ActionMartial/.../IconSkillItem；圆圈槽位 goSkillLeftRoot/goSkillRightRoot | ui_click 技能格 → ui_click 圆圈槽位；「修炼技能」btnMartialTrain（需下品魂石 find_item 魂石→5021413） | 只点技能格不装配；槽位路径里的图片名随已装备技能变，必须现读快照 |

## 1. 主线突破链的界面流转（已实测：炼气→筑基→结晶）

```
MapMain(修为满) ──open_upgrade(必要时按J)──▶ FateFeature
  └─ 点 btnUpLev ──▶ UpGrade(选方式/快速放入/成功率) ──do_breakthrough──▶
       ├─ 筑基: 直接 UpGradeAttr(选气运) ──goOK──▶ FateFeatureTip ──确定──▶ MapMain(新境界)
       └─ 结晶/金丹: DramaFortuitous(天劫) ──殊死一搏──▶ Battle(撑倒计时)
            └─▶ BattleEnd(确定) ──▶ UpGradeAttr(选气运) ──▶ FateFeatureTip ──▶ MapMain
  小境界（炼气后期/筑基中后期/结晶中后期）：点 btnUpLev 弹 PropSelect「请选择一颗X丸」
       └─ 读 X丸名 → search_item 查 ID → use_pill（不走 PropSelect！）
```

## 2. 各界面详解（内容与操作均实测）

### 2.1 MapMain（主界面 HUD）
- **内容**（12:36 实测 texts）：`安定度：100/安定度:94`、`经:10 纬:2`、`灵气：19`、`风水：9`、`药材：11`、`金石：8`、`9999`（灵石）等；任务指引文本。
- **elements**：灵气格「修」按钮 `Group:GridInfo/LanguageGroup/Grid/Item/G:btnAnima`；修为按钮 `Image/G:srInfo/G:goInfoRoot/Group:GradeInfo(Clone)/GameObject/G:textExp/G:btnUpLev`（text=「修为：a/b」）；角色按钮 `Group:PlayerInfo/G:goPlayerInfo/G:btnPlayer`。
- **操作**：`go`（path_check→move_to→轮询 movement）、HUD 修炼（站灵气格点 btnAnima，读数 `灵气：`≥400 优）、`open_upgrade`。
- **坑**：12:36 实测 ESC 菜单打开时 MapMain elements 为空、修为文本读不到（xiuwei=null）——阻挡 UI 打开时先处理阻挡再读 HUD。

### 2.2 FateFeature（逆天改命面板）
- **打开**：按 J（open_upgrade 自动做，需游戏窗口前台）。
- **内容**：境界列表；GradeInfo(Clone)：修为 textExp；`btnBreakPoint1/2`「突破瓶颈」**只是材料提示**，点了不突破。
- **操作**：点 `btnUpLev`（=圆形「突破」按钮的结构化替代）→ 修为满时弹 UpGrade；未满时弹「请选择一颗X丸」PropSelect。
- **坑**：圆形突破按钮既非 Button/Toggle/Input 也非 pointer（UIEventListener），**任何结构化清单都没有** → 禁盲点坐标。

### 2.3 UpGrade（突破方式选择）
- **内容**（第十一段实测）：方式 toggle（人道筑基/天道筑基…结晶/金丹…）、材料/丹药需求文本、成功率（六品化晶丹 30% → 一品 80%）。
- **elements**：`G:btnAddRequire`（突破材料快速放入）、`G:btnAddRarity`（天材地宝快速放入）、`Group:GradeList/G:goGradeRoot/G:goGradeItem(Clone)/Root/Anim/Root2/ButtonUpGrade`（选中方式后变 active）。
- **操作序列**：`select_method{天道筑基|结晶|金丹}` → `quick_fill` →（看成功率文本，不够就 `search_item` 更高品丹药→`add_materials`→再 quick_fill）→ `do_breakthrough`。
- **坑**：材料必须已在背包（快速放入只放已有的）；丹药用了会被真消耗。

### 2.4 UpGradeAttr（选择逆天改命/气运）
- **内容**：气运 toggle（第一轮：血祭入门/小跟屁虫/跑得很帅/灵力之种/黄巾天师/水力四射；结晶轮：体力之芽/妒火中烧/血祭进阶/灵力之芽/老而弥坚…）；确认 `Root/Button/G:goOK/G:btnOK`。
- **操作**：`select_fate{choice}`（内部：点 toggle → 点 goOK）。
- **坑**：choice 必须来自界面文本；选完记 remember 备忘（选了什么、什么境界出现的）。

### 2.5 PropSelect（选择道具，UIPropSelect）
- **出现**：「给予材料」面板（任务交付）；「请选择一颗X丸」。
- **内容**：「已选择(0/1)」、物品名列表；物品格 `G:srItemRoot1/G:goItemRoot1/<soleID>/G:btnIcon`。
- **操作**（唯一可靠路线，v29 实测）：`submit_quest_item` = `ui_invoke UIPropSelect.AddSelectProps([{__ref player.data.unitData.propData.GetProps("<soleID>")}])` → `ui_invoke UpdateUI` → `ui_get isSelectOK` 必须 true → `ui_invoke OnOKClick` → 后续确定/对话用 `advance`。
- **坑**：物品格 ui_click/wgcclick 都点不中；**对丹药不生效**（集气丸实测：界面关了但丹没消耗、境界没变）→ 丹药直接 `use_pill`（use_item）；物品要先在背包（`add_materials`）；soleID 每次重启变。

### 2.6 GetReward / FateFeatureTip（奖励与说明）
- **GetReward**：AddExp/吃药/修炼后弹属性变化；确定=`Image/Image/G:btnOK`。`add_exp`、`use_pill` 内部已自动关。
- **FateFeatureTip**：选气运后说明页；确定=`Root/G:btnOK`，可能多页连点。`close_tip` 处理（只在 FateFeatureTip/GetReward 活跃时点确定，避免误点别的）。

### 2.7 DramaFortuitous → Battle → BattleEnd（天劫链）
- **DramaFortuitous**：天劫剧情，按钮「与天劫殊死一搏」→ **Battle**：`开始战斗` 按钮 → battle_skill type 1/2 每 0.45s 轮换；`battle_diag.isBattle` 轮询；敌人高血打不死，**倒计时（约30）到即结束**。`battle_units` 可读双方（unitType 1=Player/3=Monst，isPlayer 恒 false 不可信）→ **BattleEnd**：`Root/Item1/G:btnOK`（「确 定」带空格，按 path 点）。
- **坑**：剧情必败战（太行山）照常走完别重试；`battle_end win=1` 只置 isBattle=false 不结算，禁用；战斗后若 UpGradeAttr 出现，停止无脑点确定（battle_survive 内部已做检测）。

### 2.8 GameMemu（ESC 菜单）与存档
- **内容**（12:36 实测）：回到游戏/返回主界面/保存游戏/重新载入当前存档/游戏设置/关闭博物志/退出游戏。
- **操作**：保存=`G:goButton/Grid/Button/G:btnSave`；关闭=再按 ESC 或点回到游戏（`close_ui`）。
- **坑**：**调试模式存档不可用**（v27 段用户说明），调试模式下重启回固定存档点——save_game 动作在调试模式的效果：待验；正常模式才可靠。

### 2.9 弹窗与剧情事件（非固定 uiName）
- **月不足**：`Window/G:imgBg/G:btn1`=是 / `G:btn3`=否 → `confirm_popup`。
- **剧情事件 UI**（愚公移山/李四/女子被追杀…）：dialogue_state 读不到，ui_snapshot 能读；`advance` 按文字推进（确定/继续/离开/接近山洞/给予材料…），无偏好词的选项留给 `pick_option` 由模型决策。
- **树妖「给予材料」面板**：到任务点自动弹，按钮文字「给予材料」→ 触发 PropSelect。

## 3. 界面 ↔ agent 动作映射（catalog.afford 的静态对照）

| 当前界面/相位 | 可用动作（affordances） |
|---|---|
| map（无阻挡） | go(任务目的地)、add_exp、use_pill、add_materials、open_upgrade、save_game、search_item、lookup、remember、wait、stop_move |
| ui_block / GameMemu | close_ui、confirm_popup、close_tip、lookup、remember、wait |
| dialogue | advance、pick_option、confirm_popup |
| PropSelect / 给予材料面板 | submit_quest_item、advance、close_ui |
| UpGrade | select_method、quick_fill、do_breakthrough、add_materials、search_item、lookup、remember |
| UpGradeAttr | select_fate（choice 从界面文本选） |
| DramaFortuitous / Battle | battle_survive、wait |
| BattleEnd | advance（确定）、close_tip |
| GetReward / FateFeatureTip | close_tip、confirm_popup、advance |

## 4. 待验清单（下一步实测补记）

- [ ] GameMemu 打开时 MapMain 修为按钮为何读不到（12:36 xiuwei=null）→ 复测：ESC 关闭后是否恢复。
- [ ] UpGradeAttr 不选 toggle 直接点 goOK 的行为。
- [ ] save_game 在调试模式（存档不可用说明）下的实际行为。
- [ ] 金丹 UpGrade 界面的材料/丹药文本（金丹天材地宝 ID 未知，靠界面实测 + search_item）。
- [ ] PlayerInfo >200 文本截断时境界名是否稳定可见。
