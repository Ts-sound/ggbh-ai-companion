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
