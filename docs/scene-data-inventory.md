# 场景 / 对象 / 数据 盘点（调研分析，2026-12-16）

> 目的：在改 mod 之前先回答「有哪些场景、每个场景里有哪些对象、对象上有什么数据、现在用什么接口读/写」。
> 来源：`F:\workspace\dsh-ws\reverse\Assembly-CSharp_Decompiled\`（il2cpp 反编译）、`docs/api-inventory.md`、本轮实测。
> 结论先行：**之前只有零散的 api-inventory.md，没有按场景把对象和读写接口列全；v23–v27 是补丁式加接口，漏了战斗内单位、场景通用访问等。本文件是后续接口设计的唯一依据。**

## 1. 场景层（g.scene → SceneMgr）

| 场景（SceneType / SceneBase 子类） | 场景对象 | 里面有什么数据 | 当前的读写方式 |
|---|---|---|---|
| Empty | — | 无 | — |
| Login（SceneLogin） | `cache`（CacheMgr.CacheData）、读档/主界面 UI | 存档缓存、标题界面 | 只能读 UI（ui_snapshot）；**没有数据接口** |
| Game（SceneGame） | `errorLogStr` 等 | 调试错误日志 | 无 |
| **Map（SceneMap）** | `world`（MapWorldMgr）、`effect`、`cameraCtrl` | `WorldMapMgr`：`playerPoint`、`grid`/灵气等格子数据、寻路 `PathSearch`、`startPos/endPos/pathNode`… | `probe_quests` / `scene_snapshot`（builds）/ `probe_units`（range 内单位 x/y/isDie）/ `move_to` / `path_check` |
| **Battle（SceneBattle）** | `unit`（BattleUnitMgr）、`battleData`（BattleDataMgr）、`room`（BattleRoomMgr）、`battleEnd`（BattleEndMgr）、`battleMap`、`martial`、`effect`、`mulDestroy`、`dlcBattleMgr` | `unit.GetAllUnit(bool)` / `GetNearUnit` / `GetRangeUnit` / `GetUnit` → `List<UnitCtrlBase>`，每个有 `data`（UnitDataBase：`name`、`unitType`、`hp`、`maxHP(DynInt)`、`attack/defense(DynInt)`）、`isDie`、`transform.position`、`posiRoot`；`battleData`：`playerUnit`、`battleTime`、`playerAttackValue`、`playerHitCount`、`intoRoomCount`、`roomStayTime`、`playerBattleEndExp`；`room` 副本房间；`battleEnd`：`BattleEnd(bool)`、`OnWinCall`、`OnFailCall`、`OpenBattleEndUI` | **v27 之前完全没有读接口**（`battle_diag` 只有 isBattle/inputCtrl；`probe_units`/`scene_snapshot` 在战斗中分别返回 not_in_world/not_in_map）。v28 草案加 `battle_units`（见 §4） |
| 场景切换 | `g.scene.LoadSceneAsync / UnloadScene / allScene / GetSceneInIndex` | 场景列表 | `state.scene`；`scene_snapshot` |

`SceneBase` 公共字段：`sceneTypeBase`、`sceneName`、`scene`、`camera`、`root`、`timer`、`pool`。

## 2. 世界层（g.world → WorldMgr）

`WorldMgr` 顶层域（从反编译属性表）：

| 域（属性） | 对象类型 | 数据内容 | 现有接口 |
|---|---|---|---|
| `playerUnit` | WorldUnitBase | 玩家本体 | `state.player`（hp/hpMax/exp…）、`attrs`/`set_attr`/`set`/`invoke`、`probe_bag`、`probe_quests` |
| `unit` | WorldUnitMgr | `allUnit/allUnits` 全单位表；`GetUnit(playerPoint, range, bool)`；`GetUnits()` | `probe_units{range}`（unitID/x/y/isDie/schoolID/step/relationType；**无名字/类型**） |
| `battle` | WorldBattleMgr | `isBattle`、`data`(WorldBattleData: `npcUnit`/`npcUnits`/`point`/`isSelfBattle`/`dungeonBaseItem`…)、`IntoBattle`、`BattleEnd(bool)`、`BattleExit(Action)` | `battle_end`、`battle_exit`、`battle_diag`、`battle_skill`、`attack` |
| `run` | WorldRunMgr | 时间推进（年/月/日/旬）、`runComplete`、存档回调 | 无直接接口（世界日期只能从 UI 文本读） |
| `build` | WorldBuildMgr | `allBuildInPoint`、`GetBuilds()`、`GetBuild(point/id)` → `MapBuildBase`（`points`、`GetOpenBuildPoints`、`GetOrigiPoint`、`name`、子建筑） | `scene_snapshot`（builds）、`enter_build`、`probe_builds` |
| `terr` | WorldTerrMgr | 地图格数据（灵气/风水/药材/金石… = GridData） | 只能读 HUD（`hud`/`scan`）；`grid` 对象无直接接口 |
| `mapEvent` | WorldMapEventMgr | 地图事件/奇遇（**大妖兽/树妖事件点可能在此**） | 无 |
| `fortuitousTrigger` | WorldFortuitousTriggerMgr | 奇遇触发器 | 无 |
| `unitAI` | WorldUnitAIMgr | NPC AI 行为与目标 | 无 |
| `unitLog` | WorldUnitLogMgr | 单位日志 | 无 |
| `specialModule` / `guide` / `dramaTrigger` / `newTip` / `monthLog` / `achievement` / `system` / `pointResources` / `rivalLoveMgr` / `trouble` / `heresy` / `dramaPackage` / `immortalPoint` / `suitAbility` / `devilDemonMgr` / `soulDevourSword` | 各管理器 | 引导、剧情触发、提示、月志、成就、系统、资源点、情缘、麻烦、异端、剧情包、仙力点、套装能力、器灵、噬魂剑… | 无（仅能 `set/get/invoke` 按路径触达，前提是知道字段名） |
| `mapWidth/mapHeight` | int | 地图大小 | 无 |

## 3. 单位/玩家数据域（WorldUnitBase → data: WorldUnitData）

| 域 | 内容 | 现有接口 |
|---|---|---|
| `data.unitData`（UnitInfoData） | `unitID`、`step`、`schoolID`、`propData`（背包/装备）、`allActionMartial`（已学武学）、`allTask`（任务）、`skillLeft/skillRight/ultimate`（装备槽）、`soulID` 等 | `probe_bag`、`study_book`、`attrs`/`set`/`get`（具体字段用 `members`/`get`） |
| `data.dynUnitData`（WorldUnitDynData） | 全部 DynInt 属性：hp/hpMax/attack/defense/crit/mp/mpMax/sp/…/exp/immortalPoint/abilityPoint/luck/talent/资质…（`DynNames.cs` 全表） | `attrs`、`set_attr`、`set`（末尾 DynInt 自动写 baseValue）、`god`、`set_hp` |
| `data.relationData` | 关系（道侣/仇家/亲密度…） | 无专用接口（`set/get` 可触达） |
| `data.aiData` / `memoryData` / `objData` / `troubleData` / `elderData` / `fieldSkillData` / `artifactSpriteData` / `luckDyn` / `allEquips` | AI、记忆、目标、麻烦、长老、领域技能、法宝器灵、气运、已装备 | 无专用接口（`set/get` 可触达） |

## 4. 接口覆盖与缺口（v27 现状 → v28 计划）

| 能力 | v27 | 缺口 | v28 方案 |
|---|---|---|---|
| 场景列表 / 当前场景 | `state.scene` | 不能列/选场景对象 | 通用路径 `g.scene.allScene[i]`、`g.scene.GetSceneInIndex(i)`（v28 path 引擎） |
| 战斗内单位（位置/血量/存活/归属/类型） | **无** | 无法知道敌人是否杀完、无法瞄准 | `battle_units`：`SceneBattle.unit.GetAllUnit(true)` → 每个的 `ctrl/isPlayer/isDie/unitType/name/hp/hpMax/attack/defense/x/y/z`；`aliveCount`/`enemyAliveCount`；`stats`（battleTime/playerAttackValue/playerHitCount/intoRoomCount/roomStayTime） |
| 战斗内单位写入（改血量等） | **无** | 打不动时没法改敌血 | v28 path 引擎可 `set targetKind=gprop prop=world path=?`…（战斗单位需经 `SceneBattle.unit`，只能靠 `get/invoke` path 到不了 `g.scene` 层？——`g.scene` 是 g 属性，可 `get targetKind=gprop prop=scene path=allScene[0].unit...`） |
| 任意对象成员发现 | **无** | 不知道字段名 | `members{targetKind,path?}` 列属性/字段/方法签名 |
| 任意对象读写（含索引/方法链） | `get`/`set` 只支持点号成员 | 到不了 `allScene[0]`、`GetAllUnit(false)` 这类 | v28 `get/set/invoke` 支持 `[i]` 索引与 `方法(字面量参数)` |
| `get` 读 DynInt | ❌ 崩游戏 | — | v28 `DescribeValue` 对 DynInt 特判输出 `{base,value}` |
| 地图怪物/事件点 | 只有 `probe_quests` 的 dest | 没有事件/怪点列表 | 待用 `members`/`get` 查 `g.world.mapEvent`、`g.world.terr`（v28 后可在 companion 侧组合，无需再改 mod） |
| 时间/日期 | 只能读 UI | 无 | 同上（`g.world.run`） |
| 世界/NPC 数据 | `probe_units` 只有 x/y/isDie | 没有名字、属性 | v28 path + `members` 可读任意字段；`attrs unitID=...` 读 NPC 属性 |

## 5. v28 变更（未构建/未部署，等本盘点确认后一次做完）

1. `get/set/invoke` 增加路径引擎：`a.b[0].c`、`方法(args)`（字面量 int/long/double/bool/string/null，可省略默认参数）。
2. 新命令 `members{targetKind,unitID?,typeName?,prop?,path?}`：列出对象的属性/字段/方法签名。
3. 新命令 `battle_units`：战斗内全部单位的坐标/血量/存活/类型/归属 + 统计。
4. `DescribeValue` 支持 DynInt（不再需要绕开 `get`）。
5. 版本号 v28、AGENTS.md 命令表更新。

## 6. 教训

- 改 mod 前必须先做本文件这种场景→对象→数据→接口盘点，不能只凭「刚才遇到的问题」写接口。
- 用户明确要求「所有需要的都给出」「所有能改的数据都给出」；v27 的 `set/attrs/invoke` 不是「所有」——战斗内单位、场景对象、事件/时间等域都没覆盖。
