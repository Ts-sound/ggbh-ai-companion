# 《鬼谷八荒》Assembly-CSharp 接口盘点：能控制玩家人物行为的接口

> 用途：供后续 AI 同伴模组调用。盘点范围：移动/寻路、NPC 交互、背包物品、对话系统、战斗、场景地图切换、玩家状态读取。
> 方法：`Assembly-CSharp_Decompiled\`（Il2CppDumper 桩，方法体为空壳）按关键词 grep 定位类型 → `tmpinspect` 对 Managed DLL（`G:\game\Tale of Immortal 1.2.104.259\MelonLoader\Managed\Assembly-CSharp.dll`）核对字段/公开方法签名 → `Tale_export\ExportedProject\Assets\Scripts\Assembly-CSharp\` 交叉核泛型参数原文。
> **签名以 Managed DLL 为准**；ExportedProject 仅用于补全泛型实参（如 `Action<bool, List<Vector2Int>>`，Managed DLL 只显示 `Action\`2`）。
> 已实测来源：`modwork\GGBHCheat\ModProject\ModCode\ModMain\CheatOps.cs`、`CompanionBridge.cs`（下文标注「已验」）。

## 通用约定（先读）

| 项 | 说明 |
|---|---|
| 全局入口 | 单例 `g`（`MonoBehaviour`）。`g.world` = `WorldMgr`（玩家/单位/战斗）；`g.scene` = `SceneMgr`；`g.ui` = `UIMgr`；`g.conf` = `ConfMgr`（配置表，如 `g.conf.itemProps.GetItem(id)`，CheatOps 已用）。 |
| **命名坑** | `g.world` 是 `WorldMgr`；`SceneMap.world` 才是 `MapWorldMgr`（地图移动）。两者完全不同，取错必崩。 |
| 地图对象获取 | 遍历 `g.scene.allScene`（`List<SceneBase>`），`TryCast<SceneMap>()` 取地图场景，再取 `.world`（`CompanionBridge.FindSceneMap` 已验）。 |
| 玩家对象获取 | `g.world.playerUnit`（`WorldUnitBase`，CheatOps 已验）。同理 NPC 都是 `WorldUnitBase`。 |
| 玩家数据链 | `playerUnit.data`（`WorldUnitData`）→ `.dynUnitData`（`WorldUnitDynData`，动态属性）、`.unitData`（`UnitInfoData`，存档数据：位置/背包/关系）。 |
| `MapWorldMgr` 获取 | `SceneMap.world`（见上）。无场景时为 null（不在地图场景，如主菜单/战斗中）。 |
| 线程 | 全部须在游戏主线程调用（Unity/Il2Cpp 对象）。CompanionBridge 的模式：HTTP 服务收命令 → 主线程 `Tick()`/Pump 执行。 |
| Il2Cpp 类型名 | Managed DLL 里 `List\`1` = `Il2CppSystem.Collections.Generic.List<T>`，`Dictionary\`2`、`Action\`1` 同理；字符串数组多为 `Il2CppStringArray`。C# 模组通过 Il2CppInterop 引用时用 Il2Cpp 版集合（CheatOps/CompanionBridge 均如此，如 `g.scene.allScene`）。 |
| 嵌套类型 | `DataProps.PropsData`（背包条目）、`WorldUnitData.PropsListData`、`DataUnit.UnitInfoData`、`DataUnit.UnitDataProps` 都是嵌套类，tmpinspect 需传全名（带 `/`）。 |
| 调用方信息可信度 | 反编译桩无方法体，**无法从源码看调用方**；只能靠：①已有模组实测；②Il2CppDumper 的 `CallerCount`/`XrefRange` 属性（在 `Assembly-CSharp_Decompiled\` 对应方法上）；③方法名与字段语义推测。下文「推测」处均已标注，未实测。 |

接口数量统计口径：按「可直接调用的方法 + 关键字段组」逐条计数（字段组指同一语义的一组字段，如 DynData 全部属性算一组条目内分列）。详见文末统计表。

---

## 1. 移动与寻路（`MapWorldMgr`）

实例：`SceneMap.world`（`g.scene.allScene` 中 `TryCast<SceneMap>()`）。已验：`SelectPosi`+`MovePlayerPosi` 组合触发移动（CompanionBridge v11，单用 SelectPosi 不出发）、`StopPlayerMove`、`IsCanMove`、`playerPoint`、`mapWidth/mapHeight`、`curAreaBaseId`。

关键字段：

| 字段 | 类型 | 含义（推测） |
|---|---|---|
| `playerPoint` | `Vector2Int` | 玩家当前格子坐标（已验，轮询判到达） |
| `mapWidth` / `mapHeight` | `int` | 地图格子尺寸（已验，用于越界校验） |
| `curAreaBaseId` | `int` | 当前区域基础 ID（已验，移动中途区域变化→判失败） |
| `curSelectPoint` | `Vector2Int` | 当前选中格 |
| `curSelectPath` | `List<Vector2Int>` | 当前选中路径（寻路结果缓存） |
| `isMove` | `bool`（get-only） | 是否正在移动 |
| `isStopMove` | `bool` | 是否停止移动标志 |
| `isEnableMap` | `bool`（static get） | 地图是否启用 |
| `playerMoveSpeed` | `float` | 玩家移动速度（世界单位/秒，推测） |
| `lastOpenBuild` | `MapBuildBase` | 最近打开的建筑（点建筑交互相关） |

方法：

| 签名 | 参数/返回值说明 | 风险/未知 |
|---|---|---|
| `bool IsCanMove()` | 无参→能否移动。已有模组用作「无 UI 阻挡」总闸：面板打开或返回 false 时禁止下移动命令（已验语义近似）。**不只是寻路可行**，具体判定条件（对话中/战斗中/加载中是否 false）未逐项验证。 | 高频轮询便宜；语义需实测补全 |
| `void SelectPosi(Vector2Int point)` | 选中格子。已验：先调它选中、再同点调 `MovePlayerPosi` 才真正移动。单独调不出发（双击同点也无效，实测结论）。 | 与_move 配对使用 |
| `void MovePlayerPosi(Vector2Int p)` | 触发玩家沿 A* 路径移动到目标格（已验，与 `SelectPosi` 配对）。 | 路径不可达/目标被占时行为未知（是否自动找邻格？） |
| `void StopPlayerMove()` | 停止当前移动（已验，多处兜底调用）。 | — |
| `void SetPlayerPosi(Vector2Int point)` / `void SetPlayerPosi(Vector2Int point, bool isUpdateModel)` | 直接设置玩家格子位置（传送）。第二个重载 `isUpdateModel` 推测控制是否同步刷新模型 transform。 | **瞬移**，无寻路/代价；可能与 `unitData.SetPoint` 双写冲突，同伴模组慎用，优先用 MovePlayerPosi；是否触发格子事件未知 |
| `void CancelSelectGrid()` | 取消选中格/路径高亮。 | — |
| `void PathSearch(Vector2Int startPos, Vector2Int endPos, Action<bool, List<Vector2Int>> call, bool ingoreNotOpen = false, bool isCustimF = true)` | 异步寻路，回调 `(是否成功, 路径)`。`ingoreNotOpen` 推测忽略未探索区，`isCustimF` 推测用自定义 F 代价（省体力/避险路）。 | 回调时机（下一帧？）未知 |
| `DataStruct<bool, List<Vector2Int>> PathSearchSync(Vector2Int startPos, Vector2Int endPos, bool ingoreNotOpen = false, bool isCustimF = true)` | 同步版寻路，返回 `(成功, 路径)`。大地图同步寻路可能卡顿。 | 同伴模组做路径预检可用；注意线程/耗时 |
| `Vector2Int WorldToPoint(Vector2 vec)` / `Vector2 PointToWorld(Vector2Int point)` | 世界坐标↔格子坐标互转。 | — |
| `GridBase GetGrid(Vector2Int point)` | 取格子对象（数据+UI）。`GridBase.point`/`data`（`GridData`）为格子内容。 | 越界返回未知 |
| `bool IsSafe(Vector2Int point)` / `Vector2Int SafePosi(Vector2Int point)` | 格子是否安全区 / 把坐标修正到最近安全格。 | 安全区定义（城镇/门派范围）未知 |
| `void OpenMask(Vector2Int point)` / `void OpenMask(Vector2Int point, int view, bool setViewPoint = true)` | 打开该格的探索遮罩/视野（黑雾）。 | 同伴「探索新格」可能需要配套触发未知 |
| `void OpenMapMainUI()` / `void CloseAllUI(bool isForceClose, UIType.UITypeBase[] ingoreUI)` | 开大地图 UI / 关全部 UI（可忽略指定 UI）。`CloseAllUI` 是打断对话的潜在手段。 | — |

调用方提示：正常的玩家点击移动应走 `SelectPosi`+`MovePlayerPosi`（原生输入在 `MapWorldMgr` 内部处理鼠标/键盘移动，`FastKey()` 为其私有方法）；模组复制这一对调用即可。移动中途任意 UI 打开（`IsCanMove()==false`）应视为失败（CompanionBridge 已实现此状态机：`stuck`3 秒无位移判定、`battle_started`、`scene_changed` 区域变更判定）。

---

## 2. NPC / 单位交互

### 2.1 单位管理器与附近单位枚举（`WorldUnitMgr`，入口 `g.world.unit`）

| 签名 | 说明 |
|---|---|
| `List<WorldUnitBase> GetUnit(Vector2Int point, int range, bool isGetHideUnit)` / `GetUnit(Vector2Int point, int range)` | ★按点+曼哈顿范围取单位列表——**同伴枚举附近 NPC 的首选**。第二重载默认含隐藏与否未知。 |
| `List<WorldUnitBase> GetUnitExact(Vector2Int point, int range, bool isGetHideUnit, bool isGetPlayer)` | 精确版，可控制是否含玩家自己，做交互候选列表时有用。 |
| `List<WorldUnitBase> GetUnitsInArea(int areaBaseID, bool isGetHideUnit)` | 取某区域（`curAreaBaseId` 对应值）全部单位——同伴「找本区所有人」用。 |
| `List<WorldUnitBase> GetUnits(bool isGetHideUnit)` | 全图全部单位（量大，慎用）。 |
| `WorldUnitBase GetUnit(string unitID, bool isGetHideUnit)` | 按 `UnitInfoData.unitID`（字符串唯一 ID）取单位。 |
| `List<WorldUnitBase> GetUnit(List<string> unitID, bool isGetHideUnit)` | 按 ID 列表批量取。 |
| `Dictionary<string, WorldUnitBase> allUnit` / `ConcurrentDictionary<string, WorldUnitBase> allUnits` | 单位总表（key 推测为 unitID）。 |
| `void GetUnitsNotHide(List<WorldUnitBase> units)` | 把非隐藏单位填入传入列表。 |
| `void UpdateAreaUnits()` + `WorldUnitMgrFastArea fastAreaUnit` | 区域单位索引维护（内部用，模组只读时无需调）。 |

单位身份字段（`WorldUnitBase` → `unitData` 即 `UnitInfoData`）：`unitID`（`string`，全局唯一，交互/存档/日志都用它）、`GetPoint()` → `Vector2Int`（当前格，含 `pointX/pointY`/`pointGridData`，直接取格更可靠）、`schoolID`（门派）、`step`（境界字符串）、`residueDay`（剩余天数/寿命扣减，推测）。`WorldUnitBase.isDie`（`bool`）判生死。

### 2.2 交互动作：统一入口 `WorldUnitBase.CreateAction`

| 签名 | 说明 |
|---|---|
| `int CreateAction(UnitActionBase action, bool isTip)` | **所有玩家→NPC/用道具/装备等动作的统一发起入口**。`action` 是构造好的 `UnitActionXxx` 对象（先 `Init(player)` 或经其子类构造器绑单位）；`isTip` 推测控制失败提示；返回值 `int` 推测为错误码（0=成功，`IsCreateAction(action, isTip)` 为只校验不执行版）。CheatOps 已间接证明此模式可行（走的是 DramaFunctionTool 字符串 DSL，见 §4）。 |

`UnitActionBase` 基类关键成员：`unit`（发起者 `WorldUnitBase`）、`Init(WorldUnitBase unit)`、`int IsCreate(bool isTip)`（前置校验，返回码语义未知）、`void Create()`（正式执行）、`void OnCreate()`（子类重写，通常不直调——**模组应调 `CreateAction` 而非 `OnCreate`**）。

### 2.3 常用动作子类（均继承 `UnitActionRoleToUnitBase` 或 `UnitActionBase`）

`UnitActionRoleToUnitBase` 是「双人交互」基类：`toUnit`（对方）、`playerUnit`/`npcUnit`（按方向自动分派的别名）、`Init(unit)` 后须设 `toUnit`，再 `CreateAction`；内部按发起方/接收方分派到 `PlayerToNPCAction()`/`NPCToPlayerAction()`/`NPCToNPCAction()` 三条路，**模组不要直调这三个**，调 `CreateAction` 即可。`isInteraction` 字段疑为「本次是否真交互成功」。

| 子类 | 关键字段 | 用途（推测） |
|---|---|---|
| `UnitActionRoleChat` | `toUnit`；`chatType`、`eventType`、`costEnergy`、`isRepetChat`、`unitC`（第三方在场者）；方法 `ChatTalkAbout`/`ChatSchool`/`ChatStand`/`ChatSlander`（各类聊天分支，内部用） | ★与 NPC 对话。玩家发起时 `PlayerToNPCAction` 应自动开对话 UI（Drama）。`costEnergy` 推测每次聊天耗精力（`dyn.energy`）。是聊天、闲聊、打听、门派话题等的总入口 |
| `UnitActionRoleGive` | `toUnit`；`giveProps`/`receiveProps`/`refuseProps`（`List<PropsData>`）、`propsData`（单个）、`isCheckUnitProps`；`PropsItemCanGive(unit, toUnit, propsData)` 静态校验 | ★给予物品。构造后塞 `giveProps` 再 `CreateAction`；对方是否收看好感/性格。喂药给同伴、送礼亦走此路（推测） |
| `UnitActionRoleAttack` | `toUnit`；`roleBattle`（`UnitActionRoleBattle`）、`onAttackCallHandler` 回调 | 对 NPC 开战（≈点「攻击」菜单）。应内部转入战斗（见 §5）。是否弹确认对话未知 |
| `UnitActionRoleBattle` | （战斗动作本体，详情未单列 inspect） | 与 NPC 切磋/决斗的动作类 |
| `UnitActionRoleChat` 之外的双人动作 | 见 `Assembly-CSharp_Decompiled\UnitActionRole*.cs` 全集：Invite（邀请同行）、Marry、StealItem（偷窃）、Kill、HelpSeekProp、GroupSeekProp、TeachSkill、Trains（切磋传功）、Invite、RollDiceBet（赌博）、Release（放人）、RoleSchoolRecruit、RoleGive 等 | 同伴社交行为可按需挑子类试，与 Chat 同一发起方式 |

### 2.4 地图事件点上的 NPC

| 签名 | 说明 |
|---|---|
| `WorldUnitBase MapEventBase.GetDramaCurPointNPCUnit()` / `bool IsDramaCurPointNPCUnit()` / `void SetDramaCurPointNPCUnit(string unitID)` | 地图事件（奇遇点）绑定的当前格 NPC。做「走到事件点自动对话」时用。 |
| `void MapEventBase.OpenEvent()` | 打开该地图事件（应内部开 Drama）。事件列表经 `g.world.mapEvent`（`WorldMapEventMgr`）获取（类型名已确认，方法明细未展开）。 |

关系查询（`WorldUnitData`，`player.data`）：`GetRelationType(toUnit)` → `UnitBothRelationType`、`GetRelation(type)` → `List<WorldUnitBase>`（如列出道侣/仇家）、`GetRelationCharacterWeight(toUnit)`（性格合不合）。同伴做「别招惹仇人」类决策可用；枚举值含义未展开。

---

## 3. 背包 / 物品

### 3.1 背包数据结构

玩家背包在 `player.data.unitData.propData`，类型 `DataUnit.UnitDataProps : DataProps`（也可经 `WorldUnitData.GetPropsList` 走视图层，见下）。

`DataProps`（背包本体）关键成员：

| 成员 | 说明 |
|---|---|
| `List<PropsData> allProps` | 全部条目（堆叠后每类一条，推测） |
| `IReadOnlyList<PropsData> allShowProps` | UI 显示列表（已过滤隐藏类如灵石？）——**同伴展示背包首选此** |
| `List<PropsData> GetProps(int propsID)` / `IReadOnlyList<PropsData> GetPropsRead(int propsID)` | 按配置 ID 取条目（堆叠物品通常 1 条；装备按 soleID 多条时回多条） |
| `PropsData GetProps(string soleID)` | 按唯一实例 ID 取单条 |
| `int GetPropsNum(int propsID)` / `GetPropsNum(string soleID)` | 数量查询 |
| `bool IsHasProps(string soleID)` | 是否持有 |
| `int GetGridCurNum()` / `GetGridCurNum(bool ingoreDropAndDieDropZero)` / `GetGridMaxNum()` | 当前占用格数 / 总格数（`dyn.propGridNum` 应对应上限） |
| `List<PropsData> CloneAllProps()` / `CloneAllShowProps()` | 克隆全部（做快照对比用） |
| `List<PropsData> AddProps(int propsID, int addCount, string customSoleID)` | 加物品（`customSoleID` 空=自动生成）。返回值=实际新增条目列表 |
| `List<PropsData> AddProps(PropsData propData)` | 加已构造条目 |
| `PropsData DelProps(string soleID)` / `DelProps(string soleID, int delCount)` / `void DelProps(int propsID, int count)` | 按实例/按 ID 删除（丢弃走此路或下文 UnitActionPropDel） |
| `void DelPropsItem(PropsData)` / `AddPropsItem(PropsData[, bool isCheckSoleID])` / `SetProps(List<PropsData>)` | 底层增删（UI/内部用） |
| `unitInfo` / `unit`（`UnitDataProps` 侧） | 反指 소속 单位 |

`UnitDataProps` 额外：`lastUsePropsPillMonth`（丹药上次使用月份，推测丹药防重复吃）、`totalSchoolMoney`/`totalAchievement`（累计统计，**非当前灵石**）。

视图层（`WorldUnitData`，在 `player.data` 上）：

| 签名 | 说明 |
|---|---|
| `PropsListData GetPropsList(WorldUnitBase lookUnit, bool isHasMoney)` | 从「某单位看某单位」视角取其背包视图。返回 `PropsListData { List<PropsData> props; int showPropsCount; bool HasProps(int propsID); bool HasProps(string soleID); }`。`isHasMoney` = 是否包含灵石条目——**由此推测灵石本身也是一条 `PropsData` 特殊物品**（见 §3.4 未知点）。 |
| `List<PropsData> RewardPropItem(PropsData propData, bool showUI)` / `(PropsData, int propsCount, bool)` / `(List<PropsData> propDatas, bool)` / `void RewardPropItem(int id, int count, bool showUI)` | 获得物品（CheatOps 已验 `RewardPropItem(id, count, false)`）。 |
| `void RewardPropMoney(int moneyCount)` | 加灵石（CheatOps 已验）。负数行为未知（不可当扣款用，见下）。 |
| `PropsData CostPropItem(string soleID, int propsCount, bool showUI)` / `CostPropItem(PropsData, bool)` / `void CostPropItem(int id, int count, bool)` / `CostPropItem(List<PropsData>, bool)` | 按实例 ID/按类扣除物品。注意签名打头的 `CostPropItem(PropsData...)` 返回被扣条目。 |
| `bool CostItem(int costID, bool showUI)` / `CostItem(List<int> costID, bool)` / `string IsCostItem(int costID)` | 校验并扣「消耗类」物品（按类不用实例 ID）。`IsCostItem` 返回该类物品的 soleID 字符串（空=不足，推测）。 |
| `List<string> CostItemCountLowWorth(int count)` | 按价值从低到高扣若干件杂物（推测为卖/献祭凑数用）。 |

### 3.2 单个物品条目 `DataProps.PropsData`

| 字段/成员 | 说明 |
|---|---|
| `string soleID` | **唯一实例 ID**（装备/特殊物品区分用，所有按实例操作都用它） |
| `int propsID` | 配置表 ID（`ConfItemPropsItem.id`，CheatOps 以此发物） |
| `int propsCount` | 数量（堆叠类 >1，装备类 =1） |
| `PropsDataType propsType` | 条目类型枚举（普通/装备/功法等，枚举值未展开） |
| `ConfItemPropsItem propsItem`（只读，经 `_propsItem`） | 配置行：`name`、`type`、`className`、`level`、`worth`（价值）、`isOverlay`（可堆叠）、`drop`/`dieDrop`（死亡掉落开关）、`desc`、`icon`、`sale`/`auction`。名字语言文本需 `GameTool.LS(it.name)`（CheatOps 已验）。 |
| `Il2CppStructArray<int> values` / `GetValues(int index)` / `SetValues(...)` / `GetValuesStr()` / `SetValuesStr(string)` | 物品数值数组（装备词条/功法层数等因物品而异，索引含义由配置类型决定，未知） |
| `DynInt dynDurable` | 耐久（装备类） |
| `string soleIDHashData` / `int valuesHashIndex` | 内部索引，模组勿用 |
| `new PropsData()` + 静态工厂 | `PropsData.NewProps(propsID, propsCount)`、`NewMartial(MartialType, values)` / `NewMartial(MartialData)`（造功法条目）、`Clone()` |

存档侧原始链表：`UnitInfoData.props` / `equips` 是 `Il2CppStringArray`（soleID 数组字符串形式，存档序列化面）——运行时读写背包不要用它，用 `propData`。

### 3.3 使用 / 装备 / 丢弃 / 给予（走 `CreateAction` 路）

| 动作类 | 关键字段与方法 | 说明 |
|---|---|---|
| `UnitActionPropUse` | `string propsSoleID`、`PropsData propsData`、`WorldUnitBase propsOwer`（持有者，注意拼写是游戏原文 `propsOwer`）、`bool isIngoreOperUse`（忽略「操作限制」校验，推测）、`bool isCheckCondition`；`void SetUse(int id)`（按配置 ID 设定要用的物品，内部转 soleID）；`int GetPropsPillCD(unit, propsID)` | ★吃药/用道具。流程推测：`var a = new UnitActionPropUse(); a.Init(player); a.SetUse(propsID); player.CreateAction(a, true)`。丹药有月份 CD（`lastUsePropsPillMonth`）。`PiilIsEffective(pillItem)`（原文拼写）判丹药是否有效 |
| `UnitActionPropEquip` | `string propsSoleID`、`int index`（装备栏位）；`int GetEquipArtifactUseSP(unit)` | 穿装备。`index` 含义（部位枚举序号）未知，需实测 |
| `UnitActionPropUnequip` | `int index` | 卸装备（按栏位） |
| `UnitActionPropDel` | `string propsSoleID`、`PropsData delPropsData`、`int count` | 丢弃/删除物品 |
| `UnitActionRoleGive` | 见 §2.3 | 给予 NPC |
| `UnitActionPropArtifactShapeMade/Repair/Upgrade` 等 | 一类「器物锻造/修复/升级」动作（文件名见 `UnitActionProp*.cs`、`UnitActionSprite*`） | 形态类操作，本盘点范围外，仅登记 |

### 3.4 灵石（货币）存储——主要未知点

`RewardPropMoney(int)` 是唯一确认的货币增接口（CheatOps 已验）。**当前灵石余额读取方式未确认**：`GetPropsList(lookUnit, isHasMoney=true)` 的参数强烈暗示灵石是背包里一条特殊 `PropsData`（某个固定 propsID，数量即余额）。实测法：加灵石前后对比 `allProps` 各 `propsID/propsCount` 变化，即可定位。`negative` 增量是否被钳制未知，不要假设可扣款；扣款走 `CostPropItem(灵石ID, n)`（若灵石确为条目）测试。

---

## 4. 对话系统（Drama）

### 4.1 对话 UI 对象与推进/选项

对话 UI 是 `UIDramaDialogue : UIDramaDialogueBase : UIDramaBase : UIBase` 家族。取实例：`g.ui.GetUI<UIDramaDialogue>(UIType.DramaDialogue)`（`UIType.DramaDialogue` 是 `UIType` 静态类中的 `UITypeBase` 静态字段，已确认存在；也可用 `g.ui.GetAllUI(...)` 遍历）。是否已打开用同一 `GetUI` 返回 null 判（推测）。

`UIDramaBase`（操作面）：

| 成员 | 说明 |
|---|---|
| `DramaData dramaData` | 当前对话数据（见 §4.2） |
| `List<ConfDramaOptionsItem> activeOptionsData` | 当前激活选项列表（读它列选项给 AI 选） |
| `ConfDramaOptionsItem lastClickOptionItem` | 上一次点击的选项 |
| `void ClickOption(ConfDramaOptionsItem optionsItem)` | ★点选选项。参数就是 `activeOptionsData` 里的项 |
| `void NextDialogue(string nextDialogue)` | 跳下一句对话（按 ID）。快速推进对话可用，`string` 参数是对话节点 ID（配置表 `ConfDramaDialogueItem.id` 的字符串形，推测） |
| `string GetDialogueText(ConfDramaDialogueItem item, DramaData dramaData)` | 取当前文本（变量替换后） |
| `void CloseUI()` / `void UpdateUI()` | 关对话 / 刷新 |
| `void InitData(int id, DramaData data)` | 初始化一场对话（配置 ID + 数据）。**这是开的路径之一**（内部或模组都可走） |

`UIDramaDialogue` 具体按钮方法（等价于点 UI 按钮）：

| 方法 | 说明 |
|---|---|
| `void OnNextClick()` | ★点「下一句」按钮（btnNext）。同伴自动推进对话首选 |
| `void OnSkipDialogue()` | 点跳过按钮（btnSkip）——跳过整场或跳过当前句（语义以字段 `lastSkipTime` 推测，慎用） |
| `void CloseUI()` | 关本 UI（基类也有） |
| 字段 `btnNext`/`btnSkip`/`ptextInfo`（正文 TextMeshPro）、`textLeftName`/`textRightName`（左右说话者名）、`goOptionRoot`/`goOptionItem`（选项容器/模板） | 读当前台词/选项/说话者时用（`UIDramaDialogueBase` 字段全集） |

推进方式优先级（推测）：`OnNextClick()`（最贴近原生点击）> `NextDialogue(id)`（直跳节点）> `ClickOption(item)`（选分支）。对话文本逐字打字时 `OnNextClick` 可能「先打完当前句」而非跳句（常见 UI 模式，未验）。

### 4.2 `DramaData`（一场对话的数据）

| 成员 | 说明 |
|---|---|
| `WorldUnitBase unitLeft` / `unitRight` / `unit`（只读别名） | 对话双方（`unitLeftID`/`unitRightID` 为 int 序号，`unitLeftName`/`unitRightName` 为显示名） |
| `Dictionary` 族：`dialogueText`、`dialogueOptions`、`dialogueOptionsText`、`dialogueOptionsAddText`、`nextDialogue`、`dialogueValues` | 节点文本/选项/跳转表（key=对话节点 ID；值类型混杂，未展开） |
| `Action<ConfDramaOptionsItem> onOptionsClickCall` | 选项被点回调 |
| `Action onDramaEndCall` | 对话结束回调——同伴「等对话结束」应挂它而非轮询 |
| `DramaFunctionData functionData` | 本场对话的函数上下文（见下） |
| `bool notShowDialogueOptions` / `List<string> hideDialogueOptions` | 隐藏选项控制 |

### 4.3 函数 DSL：`DramaFunctionTool`（CheatOps 已验的主通道）

| 成员 | 说明 |
|---|---|
| `static void DramaFunctionTool.OptionsFunction(string function, DramaFunctionData functionData)` | ★以字符串 DSL 执行函数，如 CheatOps 实测 `OptionsFunction("addExp_0_" + amount + "_" + amount, fd)`、`("unitAddImmortalPoint_0_" + amount, fd)`。函数名表在配置 `ConfDramaFunctionGroup`/`ConfModFunctionItem` 与 `UnitAction*` 类名对应（`addExp`、`unitAddImmortalPoint`）。**这是同伴「控制行为」的最高优先探针**：几乎全部游戏行为（给物、加好感、开战、传送…）都应有对应 DSL 字符串，查 `ConfModFunctionItem` 配置可枚举 |
| `static void OptionsFunctionDramaData(string function, DramaData dramaData)` | 从 DramaData 版（内部用） |
| `DramaFunctionData` 字段 | `unitA`（主角/发起方，CheatOps 必设）、`unitLeft`/`unitRight`（对话双方）、`unit`（当前上下文单位）、`point`（`Vector2Int` 关联格）、`customParams`（`Dictionary<string,object>` 自定义参）、`fucntionReturn`（游戏原文拼写，函数返回值袋）、`skillValueData`、`battleData`、`taskDataBase`、`unitProps`（`Dictionary<string, List<PropsData>>`，交易类函数用）、`onCmdEndCall`（命令完成回调） |

构造惯例（CheatOps 已验）：`var fd = new DramaFunctionData(player); fd.unitA = player;`（构造参疑为上下文单位）。

### 4.4 对话开/关与「快速对话」

- 开：① 走交互动作（`UnitActionRoleChat`，见 §2）或地图事件 `MapEventBase.OpenEvent()`，游戏内部建 `DramaData` 开 `UIType.DramaDialogue`；② 模组直调 `UIDramaBase.InitData(id, dramaData)` 需自备 `DramaData`（复杂，不推荐）。**未发现独立的 `OpenDialogue(unitId)` 一步式 API**，以 `CreateAction(Chat)` 为主路径。
- 关：`UIDramaDialogue.CloseUI()` 或 `g.ui.CloseUI(UIType.DramaDialogue, true)`；`MapWorldMgr.CloseAllUI(true, null)` 可强制关全部（会连带关同伴面板以外界面，慎用）。
- 判活：CompanionBridge 现无此项（`dialogueActive: null` 待补）。可用信号：`g.ui.GetUI<UIDramaDialogue>(UIType.DramaDialogue) != null`；或 `MapWorldMgr.IsCanMove()==false` 的粗判（§1）。
- 「快速对话」（一键连点）：循环 `OnNextClick()` + 遇选项自动 `ClickOption(activeOptionsData[0])`，需等打字完成间隔（未验实现细节）。

---

## 5. 战斗（实时制，非回合制）

关键结论先行：**战斗是实时动作制**（移动 WASD、技能键、朝向），无回合（round）控制 API。搜到的 Round 相关是世界日推进（`WorldUnitBase.RoundStart(day)`/`RoundEnd()`、`WorldRunMgr` 日/月推进），与战斗回合无关。

### 5.1 进入/退出（`WorldBattleMgr`，入口 `g.world.battle`）

| 成员 | 说明 |
|---|---|
| `bool isBattle` | 是否在战斗（CompanionBridge 已验读它做事件） |
| `WorldBattleData data` | 当前战斗数据：`point`（发生格）、`npcUnit`（对手单位）、`dungeonBaseItem`+`dungeonLevel`（副本）、`isSelfBattle`/`isRealBattle`（推测：玩家亲战 vs 模拟战标志）、`npcUnits`（敌方 NPC 列表）、`playerPotmons`（出战灵宠） |
| `void IntoBattle(WorldUnitBase toUnit, int dungeonID, Action onInitCall, WorldBattleData battleData)` | ★对指定 NPC 开战（`dungeonID` 传 0 推测为野外；`battleData` 可传新建 `WorldBattleData` 或 null 按内部默认，须实测）。`onInitCall` = 进战斗场景初始化后回调 |
| `void IntoBattle(MonstData monstData, Action onInitCall, WorldBattleData battleData)` / `IntoBattle(Vector2Int point, MonstData monstData, ...)` | 对怪物开战（按格子/按怪数据） |
| `void IntoBattleInit(Vector2Int point, MonstData monstData, WorldBattleData)` / `(point, ConfDungeonBaseItem dungeonBaseItem, int level, WorldBattleData)` | 只初始化不切场景版（副本/预演用，推测） |
| `void BattleEnd(bool isWin)` | 结算结束（内部走结算 UI；模组直调慎用） |
| `void BattleExit(Action onLoadMapCall)` | 退出战斗回地图，回调在地图加载完 |

也可经 `UnitActionRoleAttack`/`UnitActionRoleBattle` 的 `CreateAction` 开战（§2.3），内部应转到 `IntoBattle`。两路择一实测。

### 5.2 战斗内控制（`SceneBattle`，入口 `g.scene.GetScene<SceneBattle>(...)` 或 `allScene` 里找 `SceneBattle`）

| 对象 | 成员 | 说明 |
|---|---|---|
| `SceneBattle.unit` | `BattleUnitMgr.list` 型 | `List<UnitCtrlBase> GetAllUnit(bool)`、`GetUnit(UnitType type, UnitCtrlBase[] ignoreUnit, bool)`、`GetNearUnit(posi, type, ...)`、`GetRangeUnit(posi, radius, ...)` — 战斗内单位枚举（`UnitCtrlBase` 是战斗内实体，与 `WorldUnitBase` 不同层） |
| `SceneBattle.battleData` | `BattleDataMgr` | `UnitCtrlPlayer playerUnit`（玩家战斗实体）、`battleTime`、`playerAttackValue`/`playerHitCount` 等统计、`OnBattleEndCall` |
| `UnitCtrlPlayer.inputCtrl` | `UnitPlayerInputCtrl` | ★技能释放主入口（下行） |
| `UnitCtrlPlayer` | `bool CreateSkillAttack(MartialType martialType)`、`void CreateUltimate(Vector2 mousePosi, Vector2 dire)`、`void CreateStep()`（身法/闪避）、`bool Die(bool isEffect, HitData)`、`bool Resurge(float delayTime, Action)` | 按武学类型放技能；`CreateUltimate` 需要目标点+方向（鼠标语义，模组传敌方位置即可，推测） |
| `UnitPlayerInputCtrl` | `void UseSkill(MartialType martialType)`、`void UseUltimate()`、`void UseProp(string soleID, Vector2 mousePosi)`（战斗内吃药/用道具，soleID + 鼠标点）、`UseGodEye()`/`UsePiscesPendant()`/`UseDevilDemon()`/`UseRule()`（神通类）、`UseArtifactSpriteSkill()`、`void Skill()`/`Move()`（输入总入口，内部调） | 同伴在战斗中放技能优先用 `UseSkill(MartialType)`（原生输入层，用它最 fidelity）；`MartialType` 枚举（左技能/右技能/身法/绝技等槽）值未展开，须查枚举定义 |
| `SceneBattle.room` | `BattleRoomMgr`（`room` 副本房间）/ `battleEnd`（`BattleEndMgr`） | 副本内房间推进与结算判定（内部用） |

技能配置侧：玩家装备的武学在 `UnitInfoData.skillLeft`/`skillRight`/`ultimate`（soleID 字符串数组，§7）+ `allActionMartial`（已学武学表）。放技能前应先确认槽位有货。`UnitCtrlPlayer` 的 `CreateSkillAttack` 带 bool 返回（成=`true`，CD/无气则 false，推测可用于同伴试探）。

逃跑/认输：未发现独立公开 API（`UnitActionRoleEscape` 类存在于战斗外行为表推测）。战斗内退出以 `BattleExit` 为准，强退可能丢结算。

---

## 6. 场景 / 地图切换

### 6.1 场景管理器（`SceneMgr`，入口 `g.scene`）

| 成员 | 说明 |
|---|---|
| `List<SceneBase> allScene` | 当前所有活动场景（CompanionBridge 已用它找 `SceneMap`） |
| `T GetScene(SceneTypeBase type)` / `SceneBase GetSceneInIndex(int index)` | 按类型取场景（取 `SceneMap`/`SceneBattle` 用；泛型版需配 `SceneType.Map` 等静态实例） |
| `void LoadSceneAsync(SceneTypeBase sceneType, Action<float> progressCall, Action onCompleteCall, LoadSceneMode loadSceneMode, UIType.UITypeBase[] ingoreCloseUI, bool delayCloseLoadingBig)` | ★切场景主接口（如切回地图、进战斗场景）。参数多，`loadSceneMode` 与 `ingoreCloseUI` 细节须实测 |
| `void UnloadScene(SceneTypeBase sceneType, Action onCompleteCall, bool isEmpty)` | 卸场景 |
| `bool isLoadScene` | 是否加载中（同伴动作总闸候选） |
| `SceneType` 静态类 | `SceneType.Empty/Login/Map/Battle`（`SceneTypeBase` 静态实例）+ `login`/`map`/`battle` 字段。**切场景先枚举确认这四个实例在当前 DLL 均初始化**（静态构造时机未知） |

### 6.2 地图区域与建筑进入

| 成员 | 说明 |
|---|---|
| `MapWorldMgr.curAreaBaseId`（§1） | 当前大区域 ID——**大地图区域间移动（去隔壁城/门派）不是 LoadScene，而是同一 SceneMap 内换 area**（移动出界触发 area 切换加载，机制在原生移动里）。同伴做跨区移动 = 向边界格发 `MovePlayerPosi` 自然过区（推测），或有专用传送（未查到） |
| `WorldBuildMgr`（入口 `g.world.build`）：`GetBuild(Vector2Int point)` / `GetBuild(string id)`、`List<MapBuildBase> GetBuilds()`、`Dictionary<Vector2Int, MapBuildBase> allBuildInPoint` | 建筑索引。找「最近的客栈/商店」先 `GetBuilds()` 全表按 `buildData` 类型筛，再看距离 |
| `MapBuildBase.OpenBuild()` | 打开/进入该建筑（内部按子类开对应子建筑 UI：商店、客栈、门派等）。★同伴「去茶馆」类动作的主接口候选：先 `MovePlayerPosi` 到建筑格，再 `build.OpenBuild()`（顺序须实测） |
| `MapBuildBase.IsIntoBuild(WorldUnitBase unit) -> int` / `NpcIsIntoBuild(unit) -> bool` | 单位是否已在该建筑内（返回值语义未知：int 疑为建筑内子区域索引） |
| `MapBuildBase.points` / `GetOpenBuildPoints()` / `GetNamePoint()` / `GetOrigiPoint()` | 建筑占格、可交互格、名牌格、原点格（寻路目标点计算用） |
| `MapWorldMgr.OpenSchoolAreaUI(SchoolData school)` / `CloseSchoolAreaUI()` | 门派区域面板开关（`SchoolData` 取法见建筑 `buildData`） |
| `MapBuildSchool.ExitSchool(WorldUnitBase unit)`（`MapBuildSchool : MapBuildBase`） | 退出门派（危险操作，登记不推荐） |

区域单位与建筑均为只读友好接口，风险低。真正的「切 area」若需传送点，进入建筑的另一个隐含通道是格子事件（`MapEventBase`，§2.4）。

### 6.3 编程式移动（Drama/动作侧）

| 类 | 字段 | 说明 |
|---|---|---|
| `UnitActionMovePlayer` | `Vector2Int point`（目标）、`oldPoint`、`float costDay` | 按「天数」计价的远距离移动（门派迁移/剧情用，与 `MapWorldMgr` 格子移动不是一回事） |
| `UnitActionSetPoint` | `point`、`oldPoint`、`playerLastPoint`、`UpdateGimpedPoint(unit, point)` | 直接设定单位坐标（剧情跳点），≈ `SetPlayerPosi` 的动作版；`gimped` 疑为瘸腿状态修正（原文） |

---

## 7. 玩家状态（读取）

数据链（已验 CheatOps）：`g.world.playerUnit`（`WorldMgr.playerUnit : WorldUnitBase`）→ `.data`（`WorldUnitData`）→ `.dynUnitData`（`WorldUnitDynData`）。

### 7.1 `WorldUnitDynData`（全 `DynInt`，含 base/effective 双读法）

`DynInt` 读法（已验）：`.baseValue`（基础值）、`.value`（含加成/钳制后的有效值）、还有 `.minValue`/`.maxValue`、`.Value(忽略标签)` 进阶读法、`.AddValue(call, tag)` 加修饰器。CheatOps 的 `ReadBase/ReadValue` 即此二者。**同伴展示玩家状态用 `.value`，改数值用 `.baseValue=`**（注意 exp/immortalPoint 有额外逻辑，见下备注）。

全字段分组（`WorldUnitDynData` 成员全集，均为 `DynInt` 除标注者）：

| 组 | 字段 |
|---|---|
| 生存 | `hp`、`hpMax`、`hpRestore`、`mp`、`mpMax`、`mpRestore`、`sp`、`spMax`、`spRestore`、`dp`、`dpMax`、`health`、`healthMax`（健康）、`energy`、`energyMax`（精力）、`mood`、`moodMax`（心情）、`life`（寿命上限，推测）、`hpUpRate`/`hpDownRate`、`mpUpRate`… 系列成长率 |
| 战斗属性 | `attack`、`defense`、`crit`、`critValue`、`guard`、`guardValue`、`moveSpeed`、`footSpeed`（脚力/移动速度）、`phycicalFree`/`magicFree`（肉体/法术抗性解放？原文） |
| 境界成长 | `gradeID`、`exp`、`expGrowRate`、`stepGrowRate`、`lockInitScore` |
| 资质/点数 | `abilityPoint`（道点）、`immortalPoint`（仙力点）、`talent`（悟性）、`luck`（气运）、`abilityExp` |
| 灵根/武器亲和（基础值） | `basisFire/Froze/Thunder/Wind/Earth/Wood`（灵根）、`basisBlade/Spear/Sword/Fist/Palm/Finger`（武学基础）+ 各自 `*GrowRate`、`allBasWp`/`allBasMg`（数组） |
| 生活技能 | `refineElixir`（炼丹）、`refineWeapon`（炼器）、`geomancy`（风水）、`symbol`（画符）、`herbal`（灵植）、`mine`（采矿） |
| 身份与杂项 | `sex`、`race`、`age`、`beauty`（容貌）、`standUp`/`standDown`（正邪声望上/下）、`reputation`（名望）、`inTrait`/`outTrait1`/`outTrait2`（内外性情）、`playerView`（视野）、`propGridNum`（背包格数）、`propEquipNum`（装备栏数）、`healthUpRate`/`energyUpRate`/`moodUpRate` 等速率、`townBuyDeclineRate`/`schoolBuyDeclineRate`（购买折扣）、`intimRate`/`hateRate`（亲密/仇恨率） |
| 非 DynInt | `int isHide`、`UnitInfoData unitData`、`BattleModelHumanData battleModelData`、`PortraitModelData modelData`、`Dictionary<string,DynInt> dynIntTab`（按名取字段的表）、`int curGrade`、`int lastUpdateGradeID`；方法：`GetGrade()`、`GetCurUseAbilityPoint()`、`GetUsedImmortalPoint()`、`GetBasWp(type)`/`GetBasMg(type)` |

备注（CheatOps 实测禁忌）：`exp`、`immortalPoint` 不可裸改 `baseValue`——`exp` 有升级结算要走 `DramaFunctionTool.OptionsFunction("addExp_0_{n}_{n}", fd)`；`immortalPoint` 须走 `unitAddImmortalPoint_0_{n}`；其余属性裸改 `baseValue` 可用。灵石走 `RewardPropMoney`（§3.4）。

### 7.2 `WorldUnitBase`（玩家及一切单位的运行时对象）

| 成员 | 说明 |
|---|---|
| `WorldUnitData data` | 见上链（背包在 `data.unitData.propData`，关系在 `data` 自身） |
| `WorldUnitLuckDyn luckDyn`、`List<WorldUnitLuckBase> allLuck`、`GetLuck(int id)` | 气运（天赋词条运行时表） |
| `Dictionary<string, WorldUnitEquipBase> allEquips`（推测 key=soleID） | 已装备表（查玩家穿什么用它，与背包 `GetEquipProps` 互证） |
| `List<TaskBase> allTask` + `GetTask(type)/GetTask(id)`/`DelTask` | 任务列表（`List` 型推测为 `List<TaskBase>` 的 Il2Cpp `List\`1`） |
| `List<WorldUnitEffectBase> allEffects` / `allEffectsCustom`、`AddEffect(int effectID, BattleSkillValueData, Action)` | 效果表（buff/debuff/特殊效果） |
| `List<UnitTroubleBase> allTroubles` | 麻烦事件表 |
| `WorldUnitBehavior behavior` | 行为回调对象（`OnBeKill` 等事件挂点，内部用） |
| `bool isDie`、`void Die()`/`DieSecret()`、`Action onDieCall` | 死亡（模组别碰 Die） |
| `ConfMgrVariant conf` | 该单位的运行时配置（门派/地形等聚合） |
| `int CreateAction(UnitActionBase, bool)` / `IsCreateAction(...)` | 见 §2.2（行为总入口放这里列一次） |
| `void RoundStart(int day)` / `RoundEnd()` / `AddResidueDay(int day, bool)` | 世界日推进钩子（寿命 `-residueDay` 相关；同伴「去闭关 N 天」可能走 `AddResidueDay`，推测） |

### 7.3 `WorldUnitData`（`player.data`）关键补充

| 成员 | 说明 |
|---|---|
| `UnitInfoData unitData` | 存档数据面（§3.1 bag、§7.4 全表） |
| `WorldUnitDynData dynUnitData` | §7.1 |
| `WorldUnitBase unit`（只读反指） | 所属单位 |
| `MapBuildSchool school` / `int schoolStand`（立场，推测值域） | 所属门派对象与立场 |
| `GetPropsList(...)`、`RewardPropItem(...)`、`RewardPropMoney(...)`、`CostPropItem/CostItem`（全 §3.1） | 物品增删主面 |
| `RewardItem(int rewardID, ...)` / `RewardItem(GameItemRewardData, bool)` / `RewardItem(List<...>, bool)` | 按奖励表 ID 发放一整包奖励（`rewardID` 是配置表 `ConfGameItemReward` 行号） |
| `GetRelationType/GetRelation/GetRelationCharacterWeight`（§2.4） | 关系查询 |
| `GetCharacter()` / `GetCharacterWeight()` / `GetHobbyItems()` / `IsHobby(int)` / `GetUnitStand()` | 性格/爱好/立场（社交决策数据） |
| `EffectMmoneyExp(int propsCount)` | 效果类「钱/经验」折算（内部，名字原文如此） |

### 7.4 `UnitInfoData`（存档数据面，`DataUnit.UnitInfoData`）

| 字段 | 说明 |
|---|---|
| `string unitID` | 全局唯一单位 ID（§2 一切按 ID 操作的键） |
| `Vector2Int GetPoint()` / `SetPoint(Vector2Int)`，`pointX`/`pointY`/`pointGridData` | 坐标（`GetPoint()` 是官方读法，建议用它替代手拼 pointX/Y） |
| `string schoolID` | 门派 ID |
| `int residueDay` | 剩余寿命天数（推测，配合 `AddResidueDay`） |
| `int createDay` / `int indexNum` | 创建日/序号 |
| `string step` | 境界字符串（如「炼气」期别编码，枚举需查配置） |
| `Il2CppStringArray props` / `equips` | 背包/装备 soleID 的存档序列化数组（**运行时勿直写**，用 `propData` 的方法） |
| `Il2CppStringArray abilitys`、`string skillLeft/skillRight/ultimate` | 已学功法与三槽武学 soleID（§5 技能面前置校验源） |
| `Dictionary<string, ActionMartialData> allActionMartial` + `GetActionMartial(id/MartialType)`、`StudyActionMartialProp(PropsData)`、`AddMartialExp(id, exp)` | 武学库（学功法、给武学加经验） |
| `UnitDataProps propData`、`RelationData relationData`、`AIData aiData`、`MemoryData memoryData`、`DataObjectData objData`、`TroubleData troubleData`、`ElderData elderData`、`FieldSkillData fieldSkillData`、`ArtifactSpriteData artifactSpriteData`（法宝器灵）、`TaoistHeart heart`、`ImmortalCard immortalCard`、`LotusSwordData lotusSword`、`FairyChicken fairyChicken` | 各子系统存档块（同伴若要碰器灵/道心/仙牌类行为，从对应块的方法入手，本盘点未展开） |
| `List<TaskData> allTask` + `AddTask(int id)` / `GetTask(id)` / `DelTask(TaskData)` | 存档侧任务（运行时另有 `WorldUnitBase.allTask` 的 `TaskBase` 活对象） |
| `PropertyData propertyData` / `InitPropertyData initPropertyData` | 静态属性存档（与 `dynUnitData` 的动态面对应，模组读动态面即可） |

---

## 8. 接口数量统计

| 类别 | 计数对象 | 数量 |
|---|---|---|
| 1 移动与寻路 | 方法 14（IsCanMove/SelectPosi/MovePlayerPosi/StopPlayerMove/SetPlayerPosi×2/CancelSelectGrid/PathSearch/PathSearchSync/WorldToPoint/PointToWorld/GetGrid/IsSafe+SafePosi/OpenMask×2/Open+Close UI）+ 字段 10 | 24 |
| 2 NPC/单位交互 | 管理器方法 9 + 字段 2；CreateAction/IsCreateAction 2；Chat/Give/Attack 三子类及基类成员 8；MapEvent 3；关系查询 3 | 27 |
| 3 背包/物品 | DataProps 方法 16 + 字段 2；PropsListData/视图层 6；PropsData 字段/工厂 11；使用/装备/卸下/丢弃/给予动作 5 类 | 40 |
| 4 对话系统 | UIDramaBase 方法 7 + 字段 3；UIDramaDialogue 方法/字段 6；DramaData 字段组 6；DramaFunctionTool/Data 11 | 33 |
| 5 战斗 | WorldBattleMgr 7；WorldBattleData 字段 6；BattleUnitMgr 5；UnitCtrlPlayer/UnitPlayerInputCtrl 技能面 11 | 29 |
| 6 场景/地图 | SceneMgr 5 + SceneType 4；WorldBuildMgr/MapBuildBase 11；编程式移动 2 类 | 22 |
| 7 玩家状态 | DynData 字段 10 组（约 90 个 DynInt）；WorldUnitBase 15；WorldUnitData 9；UnitInfoData 11 组 | 45 |
| **合计** | | **约 220 条**（含字段组分列计数，方法条目约 110） |

> 盘点深度边界：§5 的 `UnitActionRoleBattle` 本体、§6 的 `WorldMapEventMgr` 方法表、`MartialType`/`UnitType` 等枚举值域、`LoadSceneMode` 参数语义、`battleData` 传 null 是否合法，均为「已登记、未展开」，同伴开发到对应功能时再专项 inspect。

## 9. 最值得优先实测的 Top 10

| # | 接口 | 理由 | 首测方法 |
|---|---|---|---|
| 1 | `MapWorldMgr.SelectPosi` + `MovePlayerPosi`（同点连调） | 已最接近实测（CompanionBridge v11 在用）；同伴一切行为的位移动作底座 | 造不同距离/跨区目标点，测不可达格、建筑格、NPC 格落点行为；补 `PathSearchSync` 是否可做预检 |
| 2 | `WorldUnitMgr.GetUnit(playerPoint, range)` 枚举附近 NPC | 全部社交行为的前提；签名一目了然 | 已知玩家格 ±N，核对返回是否含玩家自己、隐藏单位、怪物等过滤语义 |
| 3 | `UnitActionRoleChat` 经 `player.CreateAction(chat, true)` | 对话/交互总闸，无它同伴只能位移 | 相邻 NPC 调用，观察是否自动开 Drama UI、是否扣 energy、失败时返回码 |
| 4 | `DataProps.GetAllShowProps / propData.allShowProps` + `PropsData.propsID/propsCount/soleID` | 吃药/送礼/交易的前提（先能看见背包） | 与游戏背包 UI 逐项对账；装备类条目 `values` 内容解读 |
| 5 | `WorldUnitData.GetPropsList(lookUnit, isHasMoney: true)` 对比差分 | 破解灵石存储之谜（0 成本定位余额读法） | 加/扣灵石前后全量 `allProps` 差分，定位灵石 propsID |
| 6 | `UIDramaBase.ClickOption(ConfDramaOptionsItem)` + `UIDramaDialogue.OnNextClick()` | 对话推进/分支决策核心 | 开任意 NPC 对话，读 `activeOptionsData` 文本；测连点打字中行为、跳过按钮语义 |
| 7 | `UnitActionPropUse`（`SetUse(propsID)` 后 `CreateAction`） | 同伴「受伤吃丹」核心动作 | 选一颗回血丹，核对 hp 与背包数量变化、丹药 CD 拦截返回值 |
| 8 | `WorldBattleMgr.IntoBattle(toUnit, 0, null, data)` + `BattleEnd/BattleExit` | 主动开战/收尾全流程 | 对野怪或假人 NPC 各测一路，确认 `dungeonID=0`、`battleData` 传 null 的合法性与回调时机 |
| 9 | `UnitPlayerInputCtrl.UseSkill(MartialType)` （必要时退 `UnitCtrlPlayer.CreateSkillAttack`） | 战斗内唯一可控输出；同伴站桩输出能力 | 战斗中枚举 `MartialType` 值域，逐槽试放，核对 CD 返回与特效时序 |
| 10 | `MapBuildBase.OpenBuild()`（先走到建筑格） | 商店/客栈/门派等一切「进入场所」社交场景 | 选一家客栈：走格→OpenBuild 看是否开子 UI、`IsIntoBuild` 返回值含义、`curAreaBaseId` 是否变化 |

次优先（Top 10 外）：
- `DramaFunctionTool.OptionsFunction` DSL 词表枚举——函数名全表在 `ConfModFunctionItem`/`ConfDramaFunctionGroup` 配置里，Dump 配置后可离线拼出「同伴可调用的全部行为字符串」，价值可能超过上面任何单点，建议在同伴指令集设计阶段专门做一轮。
- `MapWorldMgr.SetPlayerPosi`：只做传送兜底（卡死自救），不要当常规移动。
- `UIDramaDialogue.OnSkipDialogue()`：跳过语义未明，易丢剧情奖励，先不用。

---

**证据索引**：签名权威源为 Managed DLL 经 `tmpinspect\Program.cs` 输出（盘点时产物：`docs\_inspect1f.txt`～`_inspect6f.txt`，临时文件，读后可删）；泛型原文见 `Tale_export\ExportedProject\Assets\Scripts\Assembly-CSharp\` 同名文件；已验用法出处 `modwork\GGBHCheat\ModProject\ModCode\ModMain\CheatOps.cs`、`CompanionBridge.cs`。
