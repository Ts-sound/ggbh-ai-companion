# AGENTS.md —— 鬼谷八荒模组 GGBH01 & AI 同伴项目

本仓库是《鬼谷八荒》1.2.104.259 的 MelonLoader 模组 `MOD_GGBH01`（命名空间 `MOD_GGBH01`，源码 `ModProject/ModCode/ModMain/`）
+ 外部 AI 同伴服务与桥接工具（`companion/`）+ 文档（`docs/`）。
目标：对话式 AI 同伴 / 逐个接口实测 / 文档指导 AI“在什么情况下能做什么”。

## 铁律（用户已多次强调，必须遵守）

1. **mod 一次性做全，非必要不改 mod**。
   - 新能力/新玩法优先在 `companion` 侧用已有桥接命令与脚本组合完成（`invoke/get/ui_click/ui_snapshot/probe_*/use_item/give_item/add_item/...`）。
   - 只有当现有接口确实做不到（崩溃 bug、缺数据读口、无法替代的操作）才改 mod；改就**一次把同类能力补齐（能拿到的都拿）**，然后冻结版本，别每步都改。
   - 当前冻结版本：**v31**（见 `ModMain.cs` 的加载日志）。
   - **教训（2026-12-16，用户批评）**：v23→v27 曾为「学书/装备/改属性/战斗」连续 5 次改 mod，被用户点名批评。用户明确要求：所有能改的数据一次性给出接口，之后**不许再为单个操作改 mod**，并让我把这条记下来自查是否再犯。
   - **改 mod 前必须过三问（三条全满足才许改，且一次改完）**：
     ① 现有 `set{path,value}` / `set_attr` / `attrs` / `invoke` / `get` / `find_item` / `add_item` / `remove_item` / `ui_click` / `probe_*` 是否真的做不到（或会崩）？
     ② 这缺的是**通用能力**，而不是某一个具体操作？
     ③ 这次能把同类能力一次补齐吗？
     只要有一问是「否」，就**不许改 mod**，改用 companion 侧组合完成。
   - 改完部署后立刻用真实数据验证新接口并写入 `docs/api-test-results.md`，然后冻结版本号；之后只允许修「真 bug / 游戏更新失效」，并且同类一并修。
2. **先读屏再决策（screen-aware）**：只信结构化数据（`state` / `dialogue_state` / `ui_snapshot` / `probe_quests` / `probe_bag` / `scene_snapshot` / `probe_units`…）。
   不凭截图或记忆猜界面；**不用图片识别按钮/坐标来决策**（WGC 截图只作辅助，定位非 Button 元素时才配合 `wgcclick`）。
3. **点击优先走接口**：`ui_click`（支持 `path` / `text` / `index`）、`ui_click_text`、`dialogue_option`。
   点击前先看 `ui_snapshot` 里 `active && interactable` 的元素；没有可点元素就等待/停下，不许盲点。
   鼠标坐标点击（`wgcclick`）只在元素不是 Unity Button（指针事件）时用，且先用结构化快照确认没有对应按钮。
4. **每一步都在文档里体现**（实时写，不要事后补）：
   - 操作/观察 → `docs/play-log.md`（时间 / 状态 / 动作 / 结论）
   - 接口实测结论 → `docs/api-test-results.md`（按轮次追加）
   - 状态→动作矩阵 → `docs/companion-guide.md`
   - 计划 → `docs/plans/YYYY-MM-DD-*.md`
5. **每完成一个任务就 commit + push**：`git add -A && git commit -m "..." && git push origin main`（提交信息写清任务与结果）。提交前跑 `cd companion && uv run pytest -q`。
6. **简短反馈**：每一步操作前/后给用户一句话说明在做什么。
7. **改含中文的文件用编辑工具/脚本（UTF-8），不要用 PowerShell `Get-Content/Set-Content` 替换**（会毁中文）。

## 环境速查

- 桥接：`http://127.0.0.1:18765`（模组 `CompanionBridge`，仅回环）。
- companion CLI（在 `companion/` 下）：`uv run python tools/ctl.py <子命令>`
  `obs` 读屏 / `hud` 文本 / `click 文字 [path]` / `go x y` / `adv` / `talk` / `fight` / `scan` / `watch` / `shot` / `wgc` / `wgcclick fx fy` /
  `cmd <type> key=value ...`（PowerShell 下用 key=value，JSON 会被吞引号）。
- 冷启动进档：`uv run python tools/debug_game.py flow --watch 8`（模板匹配，流程结束会把玩家移动 +dx）。
- 运行输出：`companion/debug_shots/`（gitignore）。
- 游戏存档：ESC 菜单 → 「保存游戏」`G:goButton/Grid/Button/G:btnSave`（菜单需打开；可用 `pyautogui.press('esc')` 打开，等 2 秒再读 `ui_snapshot`）；不保存退出会回档。
- 构建/部署（只在改 mod 时）：`dotnet build modwork\GGBHCheat\ModProject\ModCode\ModMain\ModMain.csproj -c Release`
  → 关游戏 → 复制 `bin\Release\MOD_GGBH01.dll` 到 `debug\Mod_GGBH01\ModCode\dll\`（MelonLoader 从这里加载；另同步 `F:\temp\mod_project\GGBHCheat\...`）。
- 测试：`cd companion && uv run pytest -q`（13 passed）。

## 已知坑（实测）

- ❌ `get` 读 `DynInt` 包装对象（如 `playerUnit.data.dynUnitData.gradeID`）会 `main_thread_timeout` 并崩游戏；修为/属性从界面文本/奖励 UI 读。
- ❌ 不要把游戏窗口设 `HWND_TOPMOST` 置顶（会一直压在别的窗口上）；截图用 `wgc`（windows-capture）。
- `ui_click_text` 只按文字、不查 active（可触发隐藏按钮，但可能不是你要的 UI）；`ui_click` 只点 `active&&interactable` 的 Button。
- 秘籍（琅琊阁兑换/书籍）在 `probe_bag` 里是 `propsID=0 name=""`，靠 `soleID` 定位；`use_item`(v23+) 对 `propsType==Martial` 自动走 `UnitActionPropMartialStudy`。
- 修炼 = 站在蓝色灵气格（HUD 灵气 400）→ 点 GridInfo 灵气「修」按钮 `btnAnima`；`btnImmortal`(T) 是仙法/器灵，不是修炼。
- 剧情必败战斗（太行山）别重试；「本月时间不足」弹窗点「是」`Window/G:imgBg/G:btn1`。
- 当前主线：「购买琅琊阁中的功法并进行修炼」0/2 → 点技能格选中 + 点圆圈槽位装配（`goSkillLeftRoot` 武技槽 / `goSkillRightRoot` 绝技槽）；「修炼技能」需下品魂石 propsID=5021413（`find_item` 可搜、`add_item` 可加）。

## 桥接命令（v31）

`stop / move_to / chat / dialogue_state / dialogue_next / dialogue_option / dialogue_close / use_item{propsID|soleID} / study_book{propsID|soleID} / add_item{propsID,count} / remove_item{propsID|soleID,count} / find_item{name} / give_item / add_money / path_check / set_hp / god / set_attr{field,value,unitID?} / attrs{match?,unitID?} / set{targetKind,unitID?,typeName?,prop?,path,value} / enter_build / close_all_ui / probe_units / probe_bag / probe_builds / probe_quests / battle_diag / battle_units / battle_skill / battle_exit / battle_end{win} / attack / members{targetKind,unitID?,typeName?,prop?,path?} / ui_list / ui_click_text / ui_snapshot / ui_click{uiType,path,text,kind,index} / ui_get{ui,path} / ui_set{ui,path,value} / ui_members{ui,path?} / ui_invoke{ui,path?,method,args[]} / invoke{targetKind,unitID?,typeName?,prop?,path?,method,args[]} / get{targetKind,path} / scene_snapshot{radius}`

- v29 界面结构化读写：`ui` = 活动 UIBase 的类名（如 `UIPropSelect`；支持 `Foo*` 前缀通配）。`ui_members` 列该 UI 实例的属性/字段/方法；`ui_get`/`ui_set` 用 path 引擎读写其数据（如 `ui_get ui=UIPropSelect path=isSelectOK`）；`ui_invoke` 调它的方法；任何 `args` 元素可写成 `{"__ref":{"targetKind":"player","path":"data.unitData.propData.GetProps(\"K76n0Q\")"}}` 传入真实对象（`invoke` 也支持）。例：`ui_invoke ui=UIPropSelect method=AddSelectProps args=[{"__ref":{...}}]` → `ui_invoke ui=UIPropSelect method=OnOKClick`。
- v30 指针元素：`ui_snapshot` 额外枚举无 Selectable 的 `UIEventListener`（kind=`pointer`，extra 标 onClick/onClickCall）；`ui_click kind=pointer` 触发 onClick → onClickCall → OnPointerClick。实测逆天改命圆形「突破」按钮不在 Button/Toggle/Input/pointer 任何清单里（用同功能的 `btnUpLev` 修为按钮替代）。`battle_units` 首次实测通过（天劫战 2 单位，Player/Monst 类型、hp、坐标、存活数）；`isPlayer` 对包装对象恒 false，用 `unitType`(1=Player,3=Monst) 判断。
- v31 界面文本全量：`ui_list`/`ui_snapshot` 的 `texts` 上限从 8/12 提到 **200**；`ui_list` 新增 `uiName`（MapMain/FateFeature/Guide/UpGrade/UpGradeAttr/PropSelect/GetReward/PlayerInfo/FateFeatureTip/DramaFortuitous/BattleEnd…）。读境界/境界修为/成功率等直接用结构化 texts，不要再看图。PlayerInfo 文本可能 >200 仍会被截。

- v27 通用改数据：`set{targetKind=player|unit|static|gprop, unitID?, typeName?, prop?, path, value}` 按点路径写任意属性/字段（末尾是 DynInt 时写 baseValue；其余按成员类型转换后赋值）；`set_attr{field,value,unitID?}` 只改一个 DynInt 属性；`attrs{match?,unitID?}` 列出指定单位全部 DynInt 字段（`field/label/base/value`，不会因 `get` 读 DynInt 崩溃）；`remove_item{propsID|soleID,count}` 删物品；`god` 现同时把攻击力设为 999999。
- v28 场景通用访问（先看 `docs/scene-data-inventory.md` 的「场景→对象→数据→接口」表）：
  - `get/set/invoke` 的 `path` 支持 `[索引]` 与方法调用（字面量参数，可省略默认参数），例如 `targetKind=gprop prop=scene path=allScene[0].unit.GetAllUnit(true)`、`targetKind=gprop prop=world path=build.GetBuilds()`；`invoke` 新增 `path`（先走到对象再调 `method`）。
  - `members{targetKind,unitID?,typeName?,prop?,path?}`：列出对象的属性（含可读写、索引参数）/字段/方法签名——**不知道字段名时先用它探**。
  - `battle_units`：战斗内全部单位（`ctrl/isPlayer/isDie/unitType/name/hp/hpMax/attack/defense/x/y/z`）+ `aliveCount/enemyAliveCount` + `stats{battleTime,playerAttackValue,playerHitCount,intoRoomCount,roomStayTime}`。
  - `DescribeValue` 对 DynInt 特判输出 `{base,value}`：`get` 读 DynInt 不再崩。

## 规划与协作

- Timeline 树 `tree-9a473bf125d321d9` 跟踪「跟主线任务游玩验证」；任务状态用 `timeline_tasks` 更新。
- 大改动前先写 `docs/plans/`；不要跳过规划直接动手。
