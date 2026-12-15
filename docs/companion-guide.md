# AI 同伴指导手册：什么状态下能做什么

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
