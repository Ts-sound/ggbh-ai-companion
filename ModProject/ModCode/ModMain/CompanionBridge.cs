using System;
using System.Collections.Generic;
using System.Reflection;
using System.Text;
using UnityEngine;

namespace MOD_GGBH01
{
    /// <summary>
    /// 同伴桥接的业务层：状态采集、移动命令与状态机、事件缓冲。
    /// 所有方法都应在游戏主线程调用（BridgeServer.Pump 与 ModMain 的定时器）。
    /// </summary>
    public static class CompanionBridge
    {
        private const int MaxEvents = 256;
        private const int StuckMs = 3000;
        private const int MoveTimeoutMs = 120000;

        private sealed class BridgeEvent
        {
            public int Seq;
            public string Type;
            public long Ts;
            public string DataJson;
        }

        private static readonly List<BridgeEvent> events = new List<BridgeEvent>();
        private static int seq;

        private static bool movementActive;
        private static int targetX;
        private static int targetY;
        private static int moveAreaId;
        private static string moveStatus = "idle";
        private static string moveError = "";
        private static int lastX;
        private static int lastY;
        private static long lastMoveMs;
        private static long moveStartMs;

        private static bool hpLow;
        private static bool prevBattle;
        private static bool hasPrevBattle;
        private static string prevScene;
        private static bool prevBlocking;
        private static bool hasPrevBlocking;
        private static string lastTickError;

        public static int Seq { get { return seq; } }

        private static long NowMs()
        {
            return DateTimeOffset.UtcNow.ToUnixTimeMilliseconds();
        }

        private static void Emit(string type, string dataJson)
        {
            seq++;
            BridgeEvent e = new BridgeEvent();
            e.Seq = seq;
            e.Type = type;
            e.Ts = NowMs();
            e.DataJson = string.IsNullOrEmpty(dataJson) ? "{}" : dataJson;
            events.Add(e);
            if (events.Count > MaxEvents) events.RemoveAt(0);
            Debug.Log("[GGBH01] bridge event " + seq + " " + type + " " + e.DataJson);
        }

        private static SceneMap FindSceneMap()
        {
            try
            {
                if (g.scene == null) return null;
                Il2CppSystem.Collections.Generic.List<SceneBase> list = g.scene.allScene;
                if (list == null) return null;
                for (int i = 0; i < list.Count; i++)
                {
                    SceneBase sb = list[i];
                    if (sb == null) continue;
                    SceneMap m = sb.TryCast<SceneMap>();
                    if (m != null) return m;
                }
            }
            catch { }
            return null;
        }

        private static string CurrentSceneName(SceneMap map)
        {
            if (map != null) return "SceneMap";
            try
            {
                if (g.scene != null)
                {
                    Il2CppSystem.Collections.Generic.List<SceneBase> list = g.scene.allScene;
                    if (list != null)
                    {
                        for (int i = 0; i < list.Count; i++)
                        {
                            SceneBase sb = list[i];
                            if (sb == null) continue;
                            string name = sb.sceneName;
                            if (!string.IsNullOrEmpty(name)) return name;
                        }
                    }
                }
            }
            catch { }
            return "unknown";
        }

        private static bool SafeCanMove(MapWorldMgr world)
        {
            if (world == null) return false;
            try { return world.IsCanMove(); } catch { return false; }
        }

        private static bool SafeBattle()
        {
            try
            {
                if (g.world == null || g.world.battle == null) return false;
                return g.world.battle.isBattle;
            }
            catch { return false; }
        }

        private static void SafeStopWorld(MapWorldMgr world)
        {
            if (world == null) return;
            try { world.StopPlayerMove(); } catch (Exception ex) { Debug.Log("[GGBH01] StopPlayerMove failed: " + ex.Message); }
        }

        private static void FailMove(MapWorldMgr world, string error)
        {
            if (world != null) SafeStopWorld(world);
            movementActive = false;
            moveStatus = "failed";
            moveError = error;
            Emit("move_failed", "{\"x\":" + targetX + ",\"y\":" + targetY + ",\"error\":" + MiniJson.Quote(error) + "}");
            Debug.Log("[GGBH01] move failed: " + error + " target=(" + targetX + "," + targetY + ")");
        }

        /// <summary>每帧调用：推进移动状态机并采集事件。</summary>
        public static void Tick()
        {
            try
            {
                SceneMap map = FindSceneMap();
                MapWorldMgr world = map != null ? map.world : null;
                bool panel = InputGate.BlockGame;
                bool blocked = panel || (map != null && !SafeCanMove(world));
                bool battle = SafeBattle();
                string scene = CurrentSceneName(map);
                WorldUnitDynData dyn = CheatOps.Dyn();

                // 场景事件
                if (prevScene != null && prevScene != scene)
                    Emit("scene_changed", "{\"scene\":" + MiniJson.Quote(scene) + "}");
                prevScene = scene;

                // 阻挡状态事件
                if (hasPrevBlocking && prevBlocking != blocked)
                    Emit("ui_blocking_changed", "{\"blocking\":" + (blocked ? "true" : "false") + "}");
                prevBlocking = blocked;
                hasPrevBlocking = true;

                // 战斗事件
                if (hasPrevBattle && prevBattle != battle)
                    Emit(battle ? "battle_started" : "battle_ended", "{}");
                prevBattle = battle;
                hasPrevBattle = true;

                // 血量事件
                if (dyn != null)
                {
                    int hp = CheatOps.ReadBase(dyn.hp);
                    int hpMax = CheatOps.ReadBase(dyn.hpMax);
                    if (hpMax > 0)
                    {
                        bool low = (long)hp * 100 <= (long)hpMax * 30;
                        if (low && !hpLow)
                        {
                            hpLow = true;
                            Emit("hp_low", "{\"hp\":" + hp + ",\"hpMax\":" + hpMax + "}");
                        }
                        else if (hpLow && (long)hp * 100 >= (long)hpMax * 50)
                        {
                            hpLow = false;
                            Emit("hp_recovered", "{\"hp\":" + hp + ",\"hpMax\":" + hpMax + "}");
                        }
                    }
                }
                else
                {
                    hpLow = false;
                }

                // 移动状态机
                if (movementActive)
                {
                    long now = NowMs();
                    if (map == null || world == null)
                    {
                        FailMove(null, "not_in_map");
                    }
                    else if (panel)
                    {
                        SafeStopWorld(world);
                        movementActive = false;
                        moveStatus = "failed";
                        moveError = "ui_blocking";
                        Emit("move_failed", "{\"x\":" + targetX + ",\"y\":" + targetY + ",\"error\":\"ui_blocking\"}");
                    }
                    else if (world.curAreaBaseId != moveAreaId)
                    {
                        FailMove(world, "scene_changed");
                    }
                    else
                    {
                        Vector2Int p = world.playerPoint;
                        if (p.x != lastX || p.y != lastY)
                        {
                            lastX = p.x;
                            lastY = p.y;
                            lastMoveMs = now;
                        }
                        if (p.x == targetX && p.y == targetY)
                        {
                            movementActive = false;
                            moveStatus = "arrived";
                            moveError = "";
                            Emit("arrived", "{\"x\":" + p.x + ",\"y\":" + p.y + "}");
                        }
                        else if (battle)
                        {
                            FailMove(world, "battle_started");
                        }
                        else if (now - lastMoveMs > StuckMs)
                        {
                            bool adjacent = Math.Abs(p.x - targetX) <= 1 && Math.Abs(p.y - targetY) <= 1;
                            if (adjacent)
                            {
                                movementActive = false;
                                moveStatus = "arrived";
                                moveError = "";
                                Emit("arrived", "{\"x\":" + p.x + ",\"y\":" + p.y + "}");
                            }
                            else
                            {
                                FailMove(world, "stuck");
                            }
                        }
                        else if (now - moveStartMs > MoveTimeoutMs)
                        {
                            FailMove(world, "timeout");
                        }
                    }
                }
            }
            catch (Exception ex)
            {
                if (lastTickError != ex.Message)
                {
                    lastTickError = ex.Message;
                    Debug.LogError("[GGBH01] bridge tick error: " + ex);
                }
            }
        }

        public static string HandleState(int since)
        {
            StringBuilder sb = new StringBuilder(1024);
            StringBuilder ev = new StringBuilder();
            int evCount = 0;
            for (int i = 0; i < events.Count; i++)
            {
                BridgeEvent e = events[i];
                if (e.Seq <= since) continue;
                if (evCount > 0) ev.Append(',');
                evCount++;
                ev.Append("{\"seq\":").Append(e.Seq)
                    .Append(",\"type\":").Append(MiniJson.Quote(e.Type))
                    .Append(",\"ts\":").Append(e.Ts)
                    .Append(",\"data\":").Append(e.DataJson).Append('}');
            }

            SceneMap map = FindSceneMap();
            MapWorldMgr world = map != null ? map.world : null;
            WorldUnitBase player = CheatOps.Player();
            WorldUnitDynData dyn = CheatOps.Dyn();
            bool panel = InputGate.BlockGame;
            bool blocked = panel || (map != null && !SafeCanMove(world));
            bool battle = SafeBattle();

            sb.Append("{\"ok\":true,\"seq\":").Append(seq).Append(",\"state\":{");
            sb.Append("\"inWorld\":").Append(player != null ? "true" : "false");
            sb.Append(",\"inMap\":").Append(map != null ? "true" : "false");
            sb.Append(",\"scene\":").Append(MiniJson.Quote(CurrentSceneName(map)));
            sb.Append(",\"map\":");
            if (map != null && world != null)
            {
                sb.Append("{\"width\":").Append(world.mapWidth)
                    .Append(",\"height\":").Append(world.mapHeight)
                    .Append(",\"areaId\":").Append(world.curAreaBaseId).Append('}');
            }
            else
            {
                sb.Append("null");
            }
            sb.Append(",\"player\":");
            if (player != null)
            {
                sb.Append("{\"x\":").Append(world != null ? world.playerPoint.x : 0)
                    .Append(",\"y\":").Append(world != null ? world.playerPoint.y : 0)
                    .Append(",\"hp\":").Append(dyn != null ? CheatOps.ReadBase(dyn.hp) : 0)
                    .Append(",\"hpMax\":").Append(dyn != null ? CheatOps.ReadBase(dyn.hpMax) : 0)
                    .Append(",\"exp\":").Append(dyn != null ? CheatOps.ReadBase(dyn.exp) : 0)
                    .Append(",\"immortalPoint\":").Append(dyn != null ? CheatOps.ReadBase(dyn.immortalPoint) : 0)
                    .Append(",\"abilityPoint\":").Append(dyn != null ? CheatOps.ReadBase(dyn.abilityPoint) : 0)
                    .Append(",\"dead\":").Append(dyn != null && CheatOps.ReadBase(dyn.hp) <= 0 ? "true" : "false")
                    .Append('}');
            }
            else
            {
                sb.Append("null");
            }
            sb.Append(",\"movement\":{\"active\":").Append(movementActive ? "true" : "false")
                .Append(",\"targetX\":").Append(targetX)
                .Append(",\"targetY\":").Append(targetY)
                .Append(",\"status\":").Append(MiniJson.Quote(moveStatus))
                .Append(",\"error\":").Append(MiniJson.Quote(moveError))
                .Append('}');
            sb.Append(",\"pathCheck\":").Append(HandlePathResult());
            sb.Append(",\"uiBlocking\":").Append(blocked ? "true" : "false");
            sb.Append(",\"battleActive\":").Append(battle ? "true" : "false");
            sb.Append(",\"dialogueActive\":").Append(SafeDialogue() ? "true" : "false");
            sb.Append("},\"events\":[").Append(ev).Append("]}");
            return sb.ToString();
        }

        private static string CommandResult(bool ok, string id, string status, string error, string message)
        {
            StringBuilder sb = new StringBuilder(160);
            sb.Append("{\"ok\":").Append(ok ? "true" : "false")
                .Append(",\"id\":").Append(MiniJson.Quote(id))
                .Append(",\"status\":").Append(MiniJson.Quote(status));
            if (error != null) sb.Append(",\"error\":").Append(MiniJson.Quote(error));
            if (message != null) sb.Append(",\"message\":").Append(MiniJson.Quote(message));
            sb.Append('}');
            return sb.ToString();
        }

        public static string HandleCommand(string body)
        {
            string id = null;
            try
            {
                Dictionary<string, object> o = MiniJson.Obj(MiniJson.Parse(body));
                if (o == null) return CommandResult(false, null, "rejected", "bad_request", "请求必须是 JSON 对象");
                id = MiniJson.Str(o, "id");
                string type = MiniJson.Str(o, "type");
                object argsObj;
                Dictionary<string, object> args = null;
                if (o.TryGetValue("args", out argsObj)) args = argsObj as Dictionary<string, object>;
                if (string.IsNullOrEmpty(id)) return CommandResult(false, id, "rejected", "bad_request", "缺少 id");
                if (string.IsNullOrEmpty(type)) return CommandResult(false, id, "rejected", "bad_request", "缺少 type");

                if (type == "stop") return HandleStop(id);
                if (type == "move_to") return HandleMoveTo(id, args);
                if (type == "probe_units") return HandleProbeUnits(id, args);
                if (type == "probe_bag") return HandleProbeBag(id);
                if (type == "probe_builds") return HandleProbeBuilds(id);
                if (type == "probe_quests") return HandleProbeQuests(id);
                if (type == "chat") return HandleChat(id, args);
                if (type == "dialogue_state") return HandleDialogueState(id);
                if (type == "dialogue_next") return HandleDialogueNext(id);
                if (type == "dialogue_option") return HandleDialogueOption(id, args);
                if (type == "dialogue_close") return HandleDialogueClose(id);
                if (type == "use_item") return HandleUseItem(id, args);
                if (type == "study_book") return HandleStudyBook(id, args);
                if (type == "add_item") return HandleAddItem(id, args);
                if (type == "remove_item") return HandleRemoveItem(id, args);
                if (type == "find_item") return HandleFindItem(id, args);
                if (type == "give_item") return HandleGiveItem(id, args);
                if (type == "add_money") return HandleAddMoney(id, args);
                if (type == "path_check") return HandlePathCheck(id, args);
                if (type == "set_hp") return HandleSetHp(id, args);
                if (type == "god") return HandleGod(id);
                if (type == "set_attr") return HandleSetAttr(id, args);
                if (type == "attrs") return HandleAttrs(id, args);
                if (type == "set") return HandleSet(id, args);
                if (type == "enter_build") return HandleEnterBuild(id, args);
                if (type == "close_all_ui") return HandleCloseAllUI(id);
                if (type == "battle_start") return HandleBattleStart(id, args);
                if (type == "battle_exit") return HandleBattleExit(id);
                if (type == "battle_end") return HandleBattleEnd(id, args);
                if (type == "battle_skill") return HandleBattleSkill(id, args);
                if (type == "attack") return HandleAttack(id, args);
                if (type == "battle_diag") return HandleBattleDiag(id);
                if (type == "battle_units") return HandleBattleUnits(id);
                if (type == "members") return HandleMembers(id, args);
                if (type == "ui_list") return HandleUiList(id);
                if (type == "ui_click_text") return HandleUiClickText(id, args);
                if (type == "ui_snapshot") return HandleUiSnapshot(id);
                if (type == "ui_click") return HandleUiClick(id, args);
                if (type == "ui_get") return HandleUiGet(id, args);
                if (type == "ui_set") return HandleUiSet(id, args);
                if (type == "ui_members") return HandleUiMembers(id, args);
                if (type == "ui_invoke") return HandleUiInvoke(id, args);
                if (type == "invoke") return HandleInvoke(id, args);
                if (type == "get") return HandleGet(id, args);
                if (type == "scene_snapshot") return HandleSceneSnapshot(id, args);
                return CommandResult(false, id, "rejected", "unsupported_command", "不支持的命令: " + type);
            }
            catch (Exception ex)
            {
                Debug.LogError("[GGBH01] bridge command error: " + ex);
                return CommandResult(false, id, "rejected", "bad_request", ex.Message);
            }
        }

        private static string HandleStop(string id)
        {
            SceneMap map = FindSceneMap();
            MapWorldMgr world = map != null ? map.world : null;
            if (world != null) SafeStopWorld(world);
            if (movementActive)
            {
                movementActive = false;
                moveStatus = "cancelled";
                moveError = "";
                Emit("stopped", "{}");
            }
            Debug.Log("[GGBH01] bridge command stop id=" + id);
            return CommandResult(true, id, "accepted", null, "");
        }

        private static string HandleMoveTo(string id, Dictionary<string, object> args)
        {
            int? x = MiniJson.Int(args, "x");
            int? y = MiniJson.Int(args, "y");
            if (!x.HasValue || !y.HasValue)
                return CommandResult(false, id, "rejected", "bad_request", "move_to 需要整数 x 和 y");
            SceneMap map = FindSceneMap();
            MapWorldMgr world = map != null ? map.world : null;
            if (map == null || world == null)
                return CommandResult(false, id, "rejected", "not_in_map", "当前不在可移动的地图场景");
            if (InputGate.BlockGame)
                return CommandResult(false, id, "rejected", "ui_blocking", "修改器面板打开中，无法执行移动");
            if (!SafeCanMove(world))
                return CommandResult(false, id, "rejected", "ui_blocking", "当前有界面阻挡，无法移动");
            if (x.Value < 0 || y.Value < 0 || x.Value >= world.mapWidth || y.Value >= world.mapHeight)
                return CommandResult(false, id, "rejected", "out_of_range", "坐标超出地图范围");

            if (movementActive)
            {
                SafeStopWorld(world);
                Emit("stopped", "{\"reason\":\"superseded\"}");
            }

            Vector2Int p = world.playerPoint;
            try
            {
                // 实测：SelectPosi 只选中格子不出发（双击同点也无效，v9/v10 均卡住）。
                // 改用 SelectPosi 选中 + MovePlayerPosi 触发移动（v11）。
                Vector2Int target = new Vector2Int(x.Value, y.Value);
                world.SelectPosi(target);
                world.MovePlayerPosi(target);
            }
            catch (Exception ex)
            {
                movementActive = false;
                moveStatus = "failed";
                moveError = "internal_error";
                Debug.LogError("[GGBH01] move API error: " + ex);
                return CommandResult(false, id, "rejected", "internal_error", ex.Message);
            }
            long now = NowMs();
            movementActive = true;
            targetX = x.Value;
            targetY = y.Value;
            moveAreaId = world.curAreaBaseId;
            moveStatus = "moving";
            moveError = "";
            lastX = p.x;
            lastY = p.y;
            lastMoveMs = now;
            moveStartMs = now;
            Debug.Log("[GGBH01] bridge command move_to id=" + id + " target=(" + targetX + "," + targetY + ") from=(" + p.x + "," + p.y + ") area=" + moveAreaId);
            return CommandResult(true, id, "accepted", null, "");
        }

        // ---- 接口探针（逐项实测用，见 docs/api-test-results.md）----

        private static string ProbeResult(bool ok, string id, string status, string error, string dataJson)
        {
            StringBuilder sb = new StringBuilder(1024);
            sb.Append("{\"ok\":").Append(ok ? "true" : "false")
                .Append(",\"id\":").Append(MiniJson.Quote(id))
                .Append(",\"status\":").Append(MiniJson.Quote(status));
            if (error != null) sb.Append(",\"error\":").Append(MiniJson.Quote(error));
            if (dataJson != null) sb.Append(",\"data\":").Append(dataJson);
            sb.Append('}');
            return sb.ToString();
        }

        private static bool SafeDialogue()
        {
            try { return g.ui != null && g.ui.GetUI<UIDramaDialogue>(UIType.DramaDialogue) != null; }
            catch { return false; }
        }

        private static UIDramaDialogue GetDialogue()
        {
            try { return g.ui.GetUI<UIDramaDialogue>(UIType.DramaDialogue); }
            catch { return null; }
        }

        private static string UnitJson(WorldUnitBase u, WorldUnitBase player)
        {
            StringBuilder sb = new StringBuilder();
            sb.Append("{");
            try
            {
                var d = u != null && u.data != null ? u.data.unitData : null;
                Vector2Int pt = new Vector2Int(0, 0);
                try { if (d != null) pt = d.GetPoint(); } catch { }
                sb.Append("\"unitID\":").Append(MiniJson.Quote(d != null ? d.unitID : "?"));
                sb.Append(",\"isPlayer\":").Append(u != null && u == player ? "true" : "false");
                sb.Append(",\"isDie\":").Append(u != null && u.isDie ? "true" : "false");
                sb.Append(",\"x\":").Append(pt.x).Append(",\"y\":").Append(pt.y);
                sb.Append(",\"schoolID\":").Append(MiniJson.Quote(d != null ? d.schoolID : ""));
                sb.Append(",\"step\":").Append(MiniJson.Quote(d != null ? d.step : ""));
                int rel = -999;
                try { if (player != null && player.data != null && u != null && u != player) rel = Convert.ToInt32(player.data.GetRelationType(u)); } catch { }
                sb.Append(",\"relationType\":").Append(rel);
            }
            catch (Exception ex) { sb.Append("\"error\":").Append(MiniJson.Quote(ex.Message)); }
            sb.Append("}");
            return sb.ToString();
        }

        private static string HandleProbeUnits(string id, Dictionary<string, object> args)
        {
            int? range = MiniJson.Int(args, "range");
            int r = range.HasValue ? range.Value : 5;
            try
            {
                WorldUnitBase player = CheatOps.Player();
                SceneMap map = FindSceneMap();
                MapWorldMgr world = map != null ? map.world : null;
                if (player == null || world == null || g.world == null || g.world.unit == null)
                    return ProbeResult(false, id, "rejected", "not_in_world", null);
                Il2CppSystem.Collections.Generic.List<WorldUnitBase> list = g.world.unit.GetUnit(world.playerPoint, r, false);
                StringBuilder sb = new StringBuilder();
                sb.Append("{\"range\":").Append(r).Append(",\"units\":[");
                int n = list != null ? list.Count : 0;
                for (int i = 0; i < n; i++)
                {
                    if (i > 0) sb.Append(',');
                    sb.Append(UnitJson(list[i], player));
                }
                sb.Append("]}");
                Debug.Log("[GGBH01] probe_units range=" + r + " count=" + n);
                return ProbeResult(true, id, "ok", null, sb.ToString());
            }
            catch (Exception ex) { Debug.LogError("[GGBH01] probe_units error: " + ex); return ProbeResult(false, id, "rejected", "internal_error", null); }
        }

        private static string PropsJson(DataProps.PropsData pd)
        {
            StringBuilder sb = new StringBuilder();
            sb.Append("{");
            try
            {
                string nm = "";
                int worth = 0; int overlay = 0;
                try
                {
                    ConfItemPropsItem it = pd.propsItem;
                    if (it != null) { nm = GameTool.LS(it.name); worth = it.worth; overlay = it.isOverlay; }
                }
                catch { }
                sb.Append("\"propsID\":").Append(pd.propsID);
                sb.Append(",\"count\":").Append(pd.propsCount);
                sb.Append(",\"soleID\":").Append(MiniJson.Quote(pd.soleID));
                sb.Append(",\"name\":").Append(MiniJson.Quote(nm));
                sb.Append(",\"worth\":").Append(worth);
                sb.Append(",\"isOverlay\":").Append(overlay);
            }
            catch (Exception ex) { sb.Append("\"error\":").Append(MiniJson.Quote(ex.Message)); }
            sb.Append("}");
            return sb.ToString();
        }

        private static string HandleProbeBag(string id)
        {
            try
            {
                WorldUnitBase player = CheatOps.Player();
                if (player == null || player.data == null || player.data.unitData == null || player.data.unitData.propData == null)
                    return ProbeResult(false, id, "rejected", "not_in_world", null);
                DataProps bag = player.data.unitData.propData;
                StringBuilder sb = new StringBuilder();
                sb.Append("{\"allProps\":[");
                Il2CppSystem.Collections.Generic.List<DataProps.PropsData> all = bag.allProps;
                int n = all != null ? all.Count : 0;
                for (int i = 0; i < n; i++) { if (i > 0) sb.Append(','); sb.Append(PropsJson(all[i])); }
                sb.Append("],\"showProps\":[");
                try
                {
                    Il2CppSystem.Collections.Generic.List<DataProps.PropsData> show = bag.CloneAllShowProps();
                    int m = show != null ? show.Count : 0;
                    for (int i = 0; i < m; i++) { if (i > 0) sb.Append(','); sb.Append(PropsJson(show[i])); }
                }
                catch { }
                sb.Append("]}");
                Debug.Log("[GGBH01] probe_bag all=" + n);
                return ProbeResult(true, id, "ok", null, sb.ToString());
            }
            catch (Exception ex) { Debug.LogError("[GGBH01] probe_bag error: " + ex); return ProbeResult(false, id, "rejected", "internal_error", null); }
        }

        private static string HandleProbeBuilds(string id)
        {
            try
            {
                if (g.world == null || g.world.build == null)
                    return ProbeResult(false, id, "rejected", "not_in_world", null);
                Il2CppSystem.Collections.Generic.List<MapBuildBase> builds = g.world.build.GetBuilds();
                StringBuilder sb = new StringBuilder();
                sb.Append("{\"builds\":[");
                int n = builds != null ? builds.Count : 0;
                for (int i = 0; i < n; i++)
                {
                    MapBuildBase b = builds[i];
                    if (i > 0) sb.Append(',');
                    Vector2Int pt = new Vector2Int(0, 0);
                    try { pt = b.GetOrigiPoint(); } catch { }
                    string nm = "";
                    try { nm = b.name; } catch { }
                    sb.Append("{\"name\":").Append(MiniJson.Quote(nm))
                      .Append(",\"x\":").Append(pt.x).Append(",\"y\":").Append(pt.y).Append("}");
                }
                sb.Append("]}");
                Debug.Log("[GGBH01] probe_builds count=" + n);
                return ProbeResult(true, id, "ok", null, sb.ToString());
            }
            catch (Exception ex) { Debug.LogError("[GGBH01] probe_builds error: " + ex); return ProbeResult(false, id, "rejected", "internal_error", null); }
        }

        private static WorldUnitBase FindUnit(string unitID)
        {
            try { return g.world.unit.GetUnit(unitID, false); } catch { return null; }
        }

        private static string TaskTypeName(int t)
        {
            if (t == 1) return "Main";
            if (t == 2) return "School";
            if (t == 3) return "Town";
            if (t == 4) return "Fortuitous";
            return "type" + t;
        }

        private static string SubBrief(object sub)
        {
            // 子建筑紧凑描述:名称+功能类型+子类名(完整 Describe 太冗长且含回引用)
            string nm = "", bt = "", tn2 = "?";
            try { tn2 = sub != null ? sub.GetType().Name : "?"; } catch { }
            try
            {
                var pi = sub.GetType().GetProperty("name");
                if (pi != null) { object v = pi.GetValue(sub, null); nm = v != null ? v.ToString() : ""; }
            }
            catch { }
            try
            {
                var pi = sub.GetType().GetProperty("buildType");
                if (pi != null) bt = DescribeValue(pi.GetValue(sub, null), 2);
            }
            catch { }
            return "{\"name\":" + MiniJson.Quote(nm) + ",\"buildType\":" + bt + ",\"subType\":" + MiniJson.Quote(tn2) + "}";
        }

        private static string TaskTypeOf(WorldUnitBase player, TaskBase task)
        {
            try
            {
                for (int i = 1; i <= 4; i++)
                {
                    var list = player.GetTask((TaskType)i);
                    if (list == null) continue;
                    for (int j = 0; j < list.Count; j++)
                    {
                        if (list[j] == task) return TaskTypeName(i);
                    }
                }
            }
            catch { }
            return "";
        }

        private static string TaskJson(TaskBase task, TaskBase curTask, TaskBase pathTask)
        {
            StringBuilder sb = new StringBuilder();
            sb.Append("{");
            try
            {
                TaskDataBase d = task != null ? task.data : null;
                string title = "", desc = "";
                try { title = d != null ? (d.GetTitle() ?? "") : ""; } catch { }
                try { desc = d != null ? (d.GetDesc() ?? "") : ""; } catch { }
                if (desc.Length == 0) { try { desc = d != null ? (d.GetDescs(true) ?? "") : ""; } catch { } }
                int ttype = -1;
                string cname = "";
                try
                {
                    if (d != null && d.taskBaseItem != null)
                    {
                        ttype = d.taskBaseItem.type;
                        string raw = d.taskBaseItem.name ?? "";
                        cname = raw;
                        try { cname = GameTool.LS(raw); } catch { }
                    }
                }
                catch { }
                int cur = -1, max = -1;
                try { cur = task.GetCurValue(); } catch { }
                try { max = task.GetMaxValue(); } catch { }
                bool isDest = false;
                int dx = 0, dy = 0;
                try
                {
                    isDest = d != null && d.isDestination;
                    if (d != null) { dx = d.destination.x; dy = d.destination.y; }
                }
                catch { }
                string resolvedType = TaskTypeOf(CheatOps.Player(), task);
                sb.Append("\"type\":").Append(ttype)
                  .Append(",\"typeName\":").Append(MiniJson.Quote(string.IsNullOrEmpty(resolvedType) ? TaskTypeName(ttype) : resolvedType))
                  .Append(",\"confName\":").Append(MiniJson.Quote(cname))
                  .Append(",\"title\":").Append(MiniJson.Quote(title))
                  .Append(",\"desc\":").Append(MiniJson.Quote(desc))
                  .Append(",\"curValue\":").Append(cur)
                  .Append(",\"maxValue\":").Append(max)
                  .Append(",\"isCur\":").Append(curTask != null && task == curTask ? "true" : "false")
                  .Append(",\"isPath\":").Append(pathTask != null && task == pathTask ? "true" : "false")
                  .Append(",\"hasDestination\":").Append(isDest ? "true" : "false")
                  .Append(",\"destX\":").Append(dx).Append(",\"destY\":").Append(dy)
                  .Append(",\"targets\":[");
                try
                {
                    var tus = d != null ? d.GetTargetUnits() : null;
                    if (tus != null)
                    {
                        for (int i = 0; i < tus.Count && i < 10; i++)
                        {
                            if (i > 0) sb.Append(',');
                            sb.Append(UnitJson(tus[i], CheatOps.Player()));
                        }
                    }
                }
                catch { }
                sb.Append("]");
            }
            catch (Exception ex) { sb.Append("\"error\":").Append(MiniJson.Quote(ex.Message)); }
            sb.Append("}");
            return sb.ToString();
        }

        private static string HandleProbeQuests(string id)
        {
            try
            {
                WorldUnitBase player = CheatOps.Player();
                if (player == null) return ProbeResult(false, id, "rejected", "no_player", null);
                // HUD 追踪任务(UIMapMainTask 组件,可能挂在 MapMain UI 下)
                TaskBase curTask = null, pathTask = null;
                string hudTexts = "";
                try
                {
                    foreach (UIBase ui in AllUiBases())
                    {
                        if (ui == null) continue;
                        GameObject go = null;
                        try { go = ui.gameObject; } catch { }
                        if (go == null) continue;
                        UIMapMainTask mt = null;
                        try { mt = ui.TryCast<UIMapMainTask>(); } catch { }
                        if (mt == null)
                        {
                            try
                            {
                                var comps = go.GetComponentsInChildren<UIMapMainTask>(true);
                                if (comps != null && comps.Length > 0) mt = comps[0];
                            }
                            catch { }
                        }
                        if (mt == null) continue;
                        try { curTask = mt.taskCur; } catch { }
                        try { pathTask = mt.taskPath; } catch { }
                        try { hudTexts = CollectTexts(go, 20); } catch { }
                        break;
                    }
                }
                catch { }
                StringBuilder sb = new StringBuilder();
                sb.Append("{\"hudTexts\":[").Append(hudTexts).Append("],\"quests\":[");
                bool first = true;
                try
                {
                    var all = player.allTask;
                    if (all != null)
                    {
                        for (int i = 0; i < all.Count && i < 60; i++)
                        {
                            TaskBase t = all[i];
                            if (t == null) continue;
                            if (!first) sb.Append(',');
                            first = false;
                            sb.Append(TaskJson(t, curTask, pathTask));
                        }
                    }
                }
                catch (Exception ex) { Debug.LogError("[GGBH01] probe_quests list error: " + ex); }
                sb.Append("]}");
                return ProbeResult(true, id, "ok", null, sb.ToString());
            }
            catch (Exception ex) { Debug.LogError("[GGBH01] probe_quests error: " + ex); return ProbeResult(false, id, "rejected", "internal_error", null); }
        }

        private static string HandleChat(string id, Dictionary<string, object> args)
        {
            string unitID = MiniJson.Str(args, "unitID");
            try
            {
                WorldUnitBase player = CheatOps.Player();
                WorldUnitBase npc = string.IsNullOrEmpty(unitID) ? null : FindUnit(unitID);
                if (player == null || npc == null) return ProbeResult(false, id, "rejected", "unit_not_found", null);
                UnitActionRoleChat act = new UnitActionRoleChat(player);
                act.Init(player);
                act.toUnit = npc;
                int pre = player.IsCreateAction(act, false);
                int rc = player.CreateAction(act, true);
                Debug.Log("[GGBH01] chat to=" + unitID + " IsCreate=" + pre + " CreateAction=" + rc);
                string data = "{\"isCreate\":" + pre + ",\"createAction\":" + rc + "}";
                return ProbeResult(rc == 0, id, rc == 0 ? "ok" : "rejected", rc == 0 ? null : "create_action_failed", data);
            }
            catch (Exception ex) { Debug.LogError("[GGBH01] chat error: " + ex); return ProbeResult(false, id, "rejected", "internal_error", null); }
        }

        private static string HandleDialogueState(string id)
        {
            try
            {
                UIDramaDialogue dlg = GetDialogue();
                if (dlg == null) return ProbeResult(true, id, "ok", null, "{\"active\":false}");
                StringBuilder sb = new StringBuilder();
                sb.Append("{\"active\":true");
                try
                {
                    DramaData dd = dlg.dramaData;
                    if (dd != null)
                    {
                        sb.Append(",\"leftName\":").Append(MiniJson.Quote(dd.unitLeftName ?? ""));
                        sb.Append(",\"rightName\":").Append(MiniJson.Quote(dd.unitRightName ?? ""));
                    }
                }
                catch { }
                // 深读:画面现成文本(ptextInfo)+左右名+当前节点配置 + 选项容器内全部 Text(画面按钮文字)
                try { sb.Append(",\"uiText\":").Append(MiniJson.Quote(dlg.ptextInfo != null ? (dlg.ptextInfo.text ?? "") : "")); } catch { }
                try { sb.Append(",\"uiLeftName\":").Append(MiniJson.Quote(dlg.textLeftName != null ? (dlg.textLeftName.text ?? "") : "")); } catch { }
                try { sb.Append(",\"uiRightName\":").Append(MiniJson.Quote(dlg.textRightName != null ? (dlg.textRightName.text ?? "") : "")); } catch { }
                try
                {
                    ConfDramaDialogueItem item = dlg.item;
                    if (item != null)
                    {
                        string processed = "";
                        try { processed = UIDramaBase.GetDialogueText(item, dlg.dramaData); } catch { }
                        sb.Append(",\"nodeText\":").Append(MiniJson.Quote(processed ?? ""));
                        sb.Append(",\"nodeDialogueRaw\":").Append(MiniJson.Quote(item.dialogue ?? ""));
                        sb.Append(",\"nodeOptionsRaw\":").Append(MiniJson.Quote(item.options ?? ""));
                        sb.Append(",\"nodeFunction\":").Append(MiniJson.Quote(item.function ?? ""));
                        sb.Append(",\"nodeNext\":").Append(MiniJson.Quote(item.nextDialogue ?? ""));
                    }
                }
                catch { }
                sb.Append(",\"visibleTexts\":[");
                try
                {
                    if (dlg.goOptionRoot != null)
                    {
                        UnityEngine.UI.Text[] texts = dlg.goOptionRoot.GetComponentsInChildren<UnityEngine.UI.Text>(true);
                        for (int i = 0; i < texts.Length; i++)
                        {
                            if (i > 0) sb.Append(',');
                            string t = "";
                            try { t = texts[i].text ?? ""; } catch { }
                            sb.Append(MiniJson.Quote(t));
                        }
                    }
                }
                catch { }
                sb.Append("]");
                sb.Append(",\"options\":[");
                try
                {
                    Il2CppSystem.Collections.Generic.List<ConfDramaOptionsItem> opts = dlg.activeOptionsData;
                    int n = opts != null ? opts.Count : 0;
                    for (int i = 0; i < n; i++)
                    {
                        if (i > 0) sb.Append(',');
                        string raw = "";
                        try { raw = opts[i].text; } catch { }
                        string loc = raw;
                        try { loc = GameTool.LS(raw); } catch { }
                        sb.Append("{\"index\":").Append(i).Append(",\"text\":").Append(MiniJson.Quote(loc)).Append(",\"raw\":").Append(MiniJson.Quote(raw)).Append("}");
                    }
                }
                catch { }
                sb.Append("]}");
                return ProbeResult(true, id, "ok", null, sb.ToString());
            }
            catch (Exception ex) { Debug.LogError("[GGBH01] dialogue_state error: " + ex); return ProbeResult(false, id, "rejected", "internal_error", null); }
        }

        private static string HandleDialogueNext(string id)
        {
            try
            {
                UIDramaDialogue dlg = GetDialogue();
                if (dlg == null) return ProbeResult(false, id, "rejected", "no_dialogue", null);
                dlg.OnNextClick();
                Debug.Log("[GGBH01] dialogue_next clicked");
                return ProbeResult(true, id, "ok", null, "{}");
            }
            catch (Exception ex) { Debug.LogError("[GGBH01] dialogue_next error: " + ex); return ProbeResult(false, id, "rejected", "internal_error", null); }
        }

        private static string HandleDialogueOption(string id, Dictionary<string, object> args)
        {
            int? idx = MiniJson.Int(args, "index");
            try
            {
                UIDramaDialogue dlg = GetDialogue();
                if (dlg == null || !idx.HasValue) return ProbeResult(false, id, "rejected", "bad_request", null);
                Il2CppSystem.Collections.Generic.List<ConfDramaOptionsItem> opts = dlg.activeOptionsData;
                if (opts == null || idx.Value < 0 || idx.Value >= opts.Count) return ProbeResult(false, id, "rejected", "option_out_of_range", null);
                dlg.ClickOption(opts[idx.Value]);
                Debug.Log("[GGBH01] dialogue_option clicked=" + idx.Value);
                return ProbeResult(true, id, "ok", null, "{}");
            }
            catch (Exception ex) { Debug.LogError("[GGBH01] dialogue_option error: " + ex); return ProbeResult(false, id, "rejected", "internal_error", null); }
        }

        private static string HandleDialogueClose(string id)
        {
            try
            {
                UIDramaDialogue dlg = GetDialogue();
                if (dlg == null) return ProbeResult(false, id, "rejected", "no_dialogue", null);
                dlg.CloseUI();
                Debug.Log("[GGBH01] dialogue_close");
                return ProbeResult(true, id, "ok", null, "{}");
            }
            catch (Exception ex) { Debug.LogError("[GGBH01] dialogue_close error: " + ex); return ProbeResult(false, id, "rejected", "internal_error", null); }
        }

        private static string HandleUseItem(string id, Dictionary<string, object> args)
        {
            int? propsID = MiniJson.Int(args, "propsID");
            string soleID = MiniJson.Str(args, "soleID");
            try
            {
                WorldUnitBase player = CheatOps.Player();
                if (player == null) return ProbeResult(false, id, "rejected", "not_in_world", null);
                DataProps.PropsData pd = null;
                if (!string.IsNullOrEmpty(soleID))
                {
                    pd = player.data.unitData.propData.GetProps(soleID);
                    if (pd == null) return ProbeResult(false, id, "rejected", "item_not_found", null);
                }
                else if (propsID.HasValue)
                {
                    Il2CppSystem.Collections.Generic.List<DataProps.PropsData> list = player.data.unitData.propData.GetProps(propsID.Value);
                    if (list == null || list.Count == 0) return ProbeResult(false, id, "rejected", "item_not_found", null);
                    pd = list[0];
                }
                else return ProbeResult(false, id, "rejected", "bad_request", null);

                // 秘籍(propsType==Martial) 走学习动作 UnitActionPropMartialStudy；其它道具走 UnitActionPropUse（丹药等）
                bool isMartial = false;
                try { isMartial = (int)pd.propsType == 2; } catch { }
                UnitActionBase act;
                if (isMartial)
                {
                    act = new UnitActionPropMartialStudy(pd);
                }
                else if (!string.IsNullOrEmpty(soleID))
                {
                    act = new UnitActionPropUse(soleID);
                }
                else
                {
                    act = new UnitActionPropUse(pd);
                }
                act.Init(player);
                int pre = player.IsCreateAction(act, false);
                int rc = player.CreateAction(act, true);
                Debug.Log("[GGBH01] use_item propsID=" + propsID + " soleID=" + soleID + " martial=" + isMartial + " IsCreate=" + pre + " CreateAction=" + rc);
                string data = "{\"martial\":" + (isMartial ? "true" : "false") + ",\"isCreate\":" + pre + ",\"createAction\":" + rc + "}";
                return ProbeResult(rc == 0, id, rc == 0 ? "ok" : "rejected", rc == 0 ? null : "create_action_failed", data);
            }
            catch (Exception ex) { Debug.LogError("[GGBH01] use_item error: " + ex); return ProbeResult(false, id, "rejected", "internal_error", null); }
        }

        private static string HandleStudyBook(string id, Dictionary<string, object> args)
        {
            int? propsID = MiniJson.Int(args, "propsID");
            string soleID = MiniJson.Str(args, "soleID");
            try
            {
                WorldUnitBase player = CheatOps.Player();
                if (player == null) return ProbeResult(false, id, "rejected", "not_in_world", null);
                DataProps.PropsData pd = null;
                if (!string.IsNullOrEmpty(soleID))
                {
                    pd = player.data.unitData.propData.GetProps(soleID);
                    if (pd == null) return ProbeResult(false, id, "rejected", "item_not_found", null);
                }
                else if (propsID.HasValue)
                {
                    Il2CppSystem.Collections.Generic.List<DataProps.PropsData> list = player.data.unitData.propData.GetProps(propsID.Value);
                    if (list == null || list.Count == 0) return ProbeResult(false, id, "rejected", "item_not_found", null);
                    pd = list[0];
                }
                else return ProbeResult(false, id, "rejected", "bad_request", null);

                // 秘籍道具 → 数据层直接学习（等效于 UnitActionPropMartialStudy 的动作效果）
                DataUnit.ActionMartialData amd = player.data.unitData.StudyActionMartialProp(pd);
                Debug.Log("[GGBH01] study_book soleID=" + soleID + " propsID=" + propsID + " -> " + (amd != null ? "ok" : "null"));
                string data = "{\"studied\":" + (amd != null ? "true" : "false") + ",\"result\":" + DescribeValue(amd, 0) + "}";
                return ProbeResult(amd != null, id, amd != null ? "ok" : "rejected", amd != null ? null : "study_failed", data);
            }
            catch (Exception ex) { Debug.LogError("[GGBH01] study_book error: " + ex); return ProbeResult(false, id, "rejected", "internal_error", null); }
        }

        private static string HandleAddItem(string id, Dictionary<string, object> args)
        {
            int? propsID = MiniJson.Int(args, "propsID");
            int? count = MiniJson.Int(args, "count");
            if (!propsID.HasValue) return ProbeResult(false, id, "rejected", "bad_request", null);
            int c = count.HasValue ? count.Value : 1;
            try
            {
                CheatOps.GiveItem(propsID.Value, c);
                Debug.Log("[GGBH01] add_item propsID=" + propsID.Value + " count=" + c);
                string data = "{\"propsID\":" + propsID.Value + ",\"count\":" + c + "}";
                return ProbeResult(true, id, "ok", null, data);
            }
            catch (Exception ex) { Debug.LogError("[GGBH01] add_item error: " + ex); return ProbeResult(false, id, "rejected", "internal_error", null); }
        }

        private static string HandleFindItem(string id, Dictionary<string, object> args)
        {
            string kw = MiniJson.Str(args, "name");
            try
            {
                if (string.IsNullOrEmpty(kw)) return ProbeResult(false, id, "rejected", "bad_request", null);
                var list = g.conf.itemProps._allConfList;
                StringBuilder sb = new StringBuilder();
                sb.Append("{\"items\":[");
                int n = 0;
                try
                {
                    for (int i = 0; i < list.Count; i++)
                    {
                        ConfItemPropsItem it = list[i];
                        if (it == null) continue;
                        string raw = it.name ?? "";
                        string nm = raw;
                        try { nm = GameTool.LS(raw) ?? raw; } catch { }
                        if (nm.IndexOf(kw, StringComparison.Ordinal) < 0 && raw.IndexOf(kw, StringComparison.Ordinal) < 0) continue;
                        if (n > 0) sb.Append(',');
                        string d = it.desc ?? "";
                        if (d.Length > 200) d = d.Substring(0, 200);
                        sb.Append("{\"id\":").Append(it.id).Append(",\"name\":").Append(MiniJson.Quote(nm)).Append(",\"desc\":").Append(MiniJson.Quote(d)).Append(",\"type\":").Append(it.type).Append('}');
                        n++;
                        if (n >= 30) break;
                    }
                }
                catch { }
                sb.Append("],\"count\":").Append(n).Append('}');
                return ProbeResult(true, id, "ok", null, sb.ToString());
            }
            catch (Exception ex) { Debug.LogError("[GGBH01] find_item error: " + ex); return ProbeResult(false, id, "rejected", "internal_error", null); }
        }

        private static string HandleGiveItem(string id, Dictionary<string, object> args)
        {
            string unitID = MiniJson.Str(args, "unitID");
            int? propsID = MiniJson.Int(args, "propsID");
            int? count = MiniJson.Int(args, "count");
            try
            {
                WorldUnitBase player = CheatOps.Player();
                WorldUnitBase npc = string.IsNullOrEmpty(unitID) ? null : FindUnit(unitID);
                if (player == null || npc == null || !propsID.HasValue) return ProbeResult(false, id, "rejected", "bad_request", null);
                int cnt = count.HasValue && count.Value > 0 ? count.Value : 1;
                Il2CppSystem.Collections.Generic.List<DataProps.PropsData> give = new Il2CppSystem.Collections.Generic.List<DataProps.PropsData>();
                Il2CppSystem.Collections.Generic.List<DataProps.PropsData> owned = player.data.unitData.propData.GetProps(propsID.Value);
                if (owned == null || owned.Count == 0) return ProbeResult(false, id, "rejected", "item_not_found", null);
                give.Add(owned[0]);
                UnitActionRoleGive act = new UnitActionRoleGive(player, give);
                act.Init(player);
                act.toUnit = npc;
                act.giveProps = give;
                int pre = player.IsCreateAction(act, false);
                int rc = player.CreateAction(act, true);
                Debug.Log("[GGBH01] give_item to=" + unitID + " propsID=" + propsID.Value + " IsCreate=" + pre + " CreateAction=" + rc);
                string data = "{\"isCreate\":" + pre + ",\"createAction\":" + rc + "}";
                return ProbeResult(rc == 0, id, rc == 0 ? "ok" : "rejected", rc == 0 ? null : "create_action_failed", data);
            }
            catch (Exception ex) { Debug.LogError("[GGBH01] give_item error: " + ex); return ProbeResult(false, id, "rejected", "internal_error", null); }
        }

        private static string HandleAddMoney(string id, Dictionary<string, object> args)
        {
            int? amount = MiniJson.Int(args, "amount");
            try
            {
                WorldUnitBase player = CheatOps.Player();
                if (player == null || player.data == null || !amount.HasValue) return ProbeResult(false, id, "rejected", "bad_request", null);
                player.data.RewardPropMoney(amount.Value);
                Debug.Log("[GGBH01] add_money " + amount.Value);
                return ProbeResult(true, id, "ok", null, "{\"amount\":" + amount.Value + "}");
            }
            catch (Exception ex) { Debug.LogError("[GGBH01] add_money error: " + ex); return ProbeResult(false, id, "rejected", "internal_error", null); }
        }

        private static bool? pathOk;
        private static int pathLen = -1;

        private static string HandlePathCheck(string id, Dictionary<string, object> args)
        {
            int? x = MiniJson.Int(args, "x");
            int? y = MiniJson.Int(args, "y");
            try
            {
                SceneMap map = FindSceneMap();
                MapWorldMgr world = map != null ? map.world : null;
                if (world == null || !x.HasValue || !y.HasValue) return ProbeResult(false, id, "rejected", "bad_request", null);
                pathOk = null; pathLen = -1;
                Action<bool, Il2CppSystem.Collections.Generic.List<Vector2Int>> cb = (bool ok, Il2CppSystem.Collections.Generic.List<Vector2Int> p) =>
                {
                    pathOk = ok;
                    pathLen = p != null ? p.Count : -1;
                    Debug.Log("[GGBH01] path_check cb ok=" + ok + " len=" + pathLen);
                };
                world.PathSearch(world.playerPoint, new Vector2Int(x.Value, y.Value), cb);
                return ProbeResult(true, id, "pending", null, "{\"x\":" + x.Value + ",\"y\":" + y.Value + "}");
            }
            catch (Exception ex) { Debug.LogError("[GGBH01] path_check error: " + ex); return ProbeResult(false, id, "rejected", "internal_error", null); }
        }

        private static string HandleSetHp(string id, Dictionary<string, object> args)
        {
            int? hp = MiniJson.Int(args, "hp");
            try
            {
                WorldUnitDynData dyn = CheatOps.Dyn();
                if (dyn == null || !hp.HasValue) return ProbeResult(false, id, "rejected", "bad_request", null);
                dyn.hp.baseValue = hp.Value;
                Debug.Log("[GGBH01] set_hp = " + dyn.hp.baseValue);
                return ProbeResult(true, id, "ok", null, "{\"hp\":" + dyn.hp.baseValue + "}");
            }
            catch (Exception ex) { Debug.LogError("[GGBH01] set_hp error: " + ex); return ProbeResult(false, id, "rejected", "internal_error", null); }
        }

        private static string HandleGod(string id)
        {
            try
            {
                CheatOps.GodStats();
                return ProbeResult(true, id, "ok", null, "{}");
            }
            catch (Exception ex) { Debug.LogError("[GGBH01] god error: " + ex); return ProbeResult(false, id, "rejected", "internal_error", null); }
        }

        private static FieldInfo[] DynIntFields(WorldUnitDynData dyn)
        {
            return typeof(WorldUnitDynData).GetFields(BindingFlags.Public | BindingFlags.Instance);
        }

        private static PropertyInfo[] DynIntProps()
        {
            return typeof(WorldUnitDynData).GetProperties(BindingFlags.Public | BindingFlags.Instance);
        }

        private static DynInt FindDynInt(WorldUnitDynData dyn, string field)
        {
            if (dyn == null || string.IsNullOrEmpty(field)) return null;
            try
            {
                PropertyInfo[] props = DynIntProps();
                for (int i = 0; i < props.Length; i++)
                {
                    PropertyInfo p = props[i];
                    if (p.Name != field) continue;
                    if (p.PropertyType != typeof(DynInt) || !p.CanRead) return null;
                    return p.GetValue(dyn, null) as DynInt;
                }
                FieldInfo[] fields = DynIntFields(dyn);
                for (int i = 0; i < fields.Length; i++)
                {
                    FieldInfo f = fields[i];
                    if (f.Name != field) continue;
                    if (f.FieldType != typeof(DynInt)) return null;
                    return f.GetValue(dyn) as DynInt;
                }
            }
            catch (Exception ex) { Debug.LogError("[GGBH01] FindDynInt error: " + ex); }
            return null;
        }

        private static string HandleSetAttr(string id, Dictionary<string, object> args)
        {
            string field = MiniJson.Str(args, "field");
            int? value = MiniJson.Int(args, "value");
            string unitID = MiniJson.Str(args, "unitID");
            try
            {
                WorldUnitDynData dyn = DynOf(unitID);
                if (dyn == null || string.IsNullOrEmpty(field) || !value.HasValue)
                    return ProbeResult(false, id, "rejected", dyn == null ? "unit_not_found" : "bad_request", null);
                DynInt di = FindDynInt(dyn, field);
                if (di == null) return ProbeResult(false, id, "rejected", "attr_not_found:" + field, null);
                int before = CheatOps.ReadValue(di);
                string msg = CheatOps.SetAttr(field, di, value.Value);
                int after = CheatOps.ReadValue(di);
                Debug.Log("[GGBH01] set_attr unit=" + (unitID ?? "player") + " field=" + field + " " + before + " -> " + after + " (" + msg + ")");
                string data = "{\"unitID\":" + MiniJson.Quote(unitID ?? "") + ",\"field\":" + MiniJson.Quote(field) + ",\"before\":" + before + ",\"after\":" + after + ",\"message\":" + MiniJson.Quote(msg) + "}";
                return ProbeResult(true, id, "ok", null, data);
            }
            catch (Exception ex) { Debug.LogError("[GGBH01] set_attr error: " + ex); return ProbeResult(false, id, "rejected", "internal_error", null); }
        }

        private static string HandleAttrs(string id, Dictionary<string, object> args)
        {
            string match = MiniJson.Str(args, "match");
            string unitID = MiniJson.Str(args, "unitID");
            try
            {
                WorldUnitDynData dyn = DynOf(unitID);
                if (dyn == null) return ProbeResult(false, id, "rejected", "no_player", null);
                StringBuilder sb = new StringBuilder();
                sb.Append("{\"attrs\":[");
                int n = 0;
                HashSet<string> seen = new HashSet<string>();
                Action<string, DynInt> add = (name, di) =>
                {
                    if (di == null || n >= 260) return;
                    if (!seen.Add(name)) return;
                    if (!string.IsNullOrEmpty(match))
                    {
                        string label = CheatOps.Label(name);
                        if (name.IndexOf(match, StringComparison.OrdinalIgnoreCase) < 0 && label.IndexOf(match, StringComparison.OrdinalIgnoreCase) < 0) return;
                    }
                    if (n > 0) sb.Append(',');
                    sb.Append("{\"field\":").Append(MiniJson.Quote(name))
                      .Append(",\"label\":").Append(MiniJson.Quote(CheatOps.Label(name)))
                      .Append(",\"base\":").Append(CheatOps.ReadBase(di))
                      .Append(",\"value\":").Append(CheatOps.ReadValue(di)).Append('}');
                    n++;
                };
                try
                {
                    PropertyInfo[] props = DynIntProps();
                    for (int i = 0; i < props.Length; i++)
                    {
                        PropertyInfo p = props[i];
                        if (p.PropertyType != typeof(DynInt) || !p.CanRead) continue;
                        DynInt di = null;
                        try { di = p.GetValue(dyn, null) as DynInt; } catch { }
                        add(p.Name, di);
                    }
                }
                catch { }
                try
                {
                    FieldInfo[] fields = DynIntFields(dyn);
                    for (int i = 0; i < fields.Length; i++)
                    {
                        FieldInfo f = fields[i];
                        if (f.FieldType != typeof(DynInt)) continue;
                        DynInt di = null;
                        try { di = f.GetValue(dyn) as DynInt; } catch { }
                        add(f.Name, di);
                    }
                }
                catch { }
                sb.Append("],\"count\":").Append(n).Append('}');
                return ProbeResult(true, id, "ok", null, sb.ToString());
            }
            catch (Exception ex) { Debug.LogError("[GGBH01] attrs error: " + ex); return ProbeResult(false, id, "rejected", "internal_error", null); }
        }

        private static WorldUnitDynData DynOf(string unitID)
        {
            if (string.IsNullOrEmpty(unitID)) return CheatOps.Dyn();
            try
            {
                WorldUnitBase u = FindUnit(unitID);
                return u != null && u.data != null ? u.data.dynUnitData : null;
            }
            catch { return null; }
        }

        private static string HandleSet(string id, Dictionary<string, object> args)
        {
            string path = MiniJson.Str(args, "path");
            object rawValue;
            bool hasValue = args.TryGetValue("value", out rawValue);
            object target; Type targetType; string error;
            if (!ResolveTarget(args, out target, out targetType, out error))
                return ProbeResult(false, id, "rejected", error, null);
            if (string.IsNullOrEmpty(path) || !hasValue || target == null)
                return ProbeResult(false, id, "rejected", "bad_request", null);
            try
            {
                string perr;
                List<PathOp> ops = ParsePath(path, out perr);
                if (perr != null) return ProbeResult(false, id, "rejected", perr, null);
                if (ops.Count == 0 || ops[ops.Count - 1].Kind != 0)
                    return ProbeResult(false, id, "rejected", "set_needs_member_leaf", null);
                string leaf = ops[ops.Count - 1].Name;
                ops.RemoveAt(ops.Count - 1);
                object cur; Type curType;
                if (!ApplyPathOps(target, targetType, ops, out cur, out curType, out perr))
                    return ProbeResult(false, id, "rejected", perr, null);
                if (cur == null || curType == null)
                    return ProbeResult(false, id, "rejected", "null_in_path", null);
                PropertyInfo lp = curType.GetProperty(leaf);
                FieldInfo lf = lp == null ? curType.GetField(leaf) : null;
                if (lp == null && lf == null) return ProbeResult(false, id, "rejected", "member_not_found:" + leaf, null);
                Type memberType = lp != null ? lp.PropertyType : lf.FieldType;
                if (memberType == typeof(DynInt))
                {
                    DynInt di = null;
                    try { di = (lp != null ? lp.GetValue(cur, null) : lf.GetValue(cur)) as DynInt; } catch { }
                    if (di == null) return ProbeResult(false, id, "rejected", "dynint_null:" + leaf, null);
                    int beforeBase = CheatOps.ReadBase(di);
                    int beforeVal = CheatOps.ReadValue(di);
                    int nv = Convert.ToInt32(rawValue);
                    di.baseValue = nv;
                    Debug.Log("[GGBH01] set " + path + " (DynInt) base=" + beforeBase + " -> " + nv);
                    string dd = "{\"path\":" + MiniJson.Quote(path) + ",\"dynInt\":true,\"beforeBase\":" + beforeBase + ",\"beforeValue\":" + beforeVal
                        + ",\"afterBase\":" + CheatOps.ReadBase(di) + ",\"afterValue\":" + CheatOps.ReadValue(di) + "}";
                    return ProbeResult(true, id, "ok", null, dd);
                }
                object before = null;
                try { before = lp != null ? lp.GetValue(cur, null) : lf.GetValue(cur); } catch { }
                object conv;
                try { conv = ConvertArg(rawValue, memberType); }
                catch (Exception cex) { return ProbeResult(false, id, "rejected", "bad_value_type:" + memberType.Name + ":" + cex.Message, null); }
                try
                {
                    if (lp != null)
                    {
                        if (!lp.CanWrite) return ProbeResult(false, id, "rejected", "read_only:" + leaf, null);
                        lp.SetValue(cur, conv, null);
                    }
                    else
                    {
                        if (lf.IsInitOnly || lf.IsLiteral) return ProbeResult(false, id, "rejected", "read_only:" + leaf, null);
                        lf.SetValue(cur, conv);
                    }
                }
                catch (Exception sex)
                {
                    Exception inner = sex.InnerException != null ? sex.InnerException : sex;
                    return ProbeResult(false, id, "rejected", "set_failed:" + inner.Message, null);
                }
                string data = "{\"path\":" + MiniJson.Quote(path) + ",\"before\":" + DescribeValue(before, 0) + ",\"after\":" + DescribeValue(conv, 0) + "}";
                Debug.Log("[GGBH01] set " + path + " ok");
                return ProbeResult(true, id, "ok", null, data);
            }
            catch (Exception ex) { Debug.LogError("[GGBH01] set error: " + ex); return ProbeResult(false, id, "rejected", "internal_error", null); }
        }

        private static string HandleMembers(string id, Dictionary<string, object> args)
        {
            object target; Type targetType; string error;
            if (!ResolveTarget(args, out target, out targetType, out error))
                return ProbeResult(false, id, "rejected", error, null);
            string path = MiniJson.Str(args, "path");
            if (!string.IsNullOrEmpty(path))
            {
                string perr;
                List<PathOp> ops = ParsePath(path, out perr);
                if (perr != null) return ProbeResult(false, id, "rejected", perr, null);
                if (!ApplyPathOps(target, targetType, ops, out target, out targetType, out perr))
                    return ProbeResult(false, id, "rejected", perr, null);
            }
            if (targetType == null) return ProbeResult(false, id, "rejected", "null_type", null);
            try
            {
                StringBuilder sb = new StringBuilder();
                sb.Append("{\"type\":").Append(MiniJson.Quote(targetType.Name)).Append(",\"properties\":[");
                bool first = true;
                foreach (PropertyInfo pi in targetType.GetProperties(BindingFlags.Public | BindingFlags.Instance | BindingFlags.Static))
                {
                    if (!first) sb.Append(',');
                    first = false;
                    sb.Append("{\"name\":").Append(MiniJson.Quote(pi.Name))
                      .Append(",\"type\":").Append(MiniJson.Quote(pi.PropertyType.Name))
                      .Append(",\"canRead\":").Append(pi.CanRead ? "true" : "false")
                      .Append(",\"canWrite\":").Append(pi.CanWrite ? "true" : "false")
                      .Append(",\"indexParams\":").Append(pi.GetIndexParameters().Length).Append('}');
                }
                sb.Append("],\"fields\":[");
                first = true;
                foreach (FieldInfo fi in targetType.GetFields(BindingFlags.Public | BindingFlags.Instance | BindingFlags.Static))
                {
                    if (!first) sb.Append(',');
                    first = false;
                    sb.Append("{\"name\":").Append(MiniJson.Quote(fi.Name))
                      .Append(",\"type\":").Append(MiniJson.Quote(fi.FieldType.Name))
                      .Append(",\"canWrite\":").Append(!(fi.IsInitOnly || fi.IsLiteral) ? "true" : "false").Append('}');
                }
                sb.Append("],\"methods\":[");
                first = true;
                int mcount = 0;
                foreach (MethodInfo mi in targetType.GetMethods(BindingFlags.Public | BindingFlags.Instance | BindingFlags.Static))
                {
                    if (mi.IsSpecialName) continue;
                    if (!first) sb.Append(',');
                    first = false;
                    sb.Append("{\"name\":").Append(MiniJson.Quote(mi.Name))
                      .Append(",\"static\":").Append(mi.IsStatic ? "true" : "false")
                      .Append(",\"ret\":").Append(MiniJson.Quote(mi.ReturnType.Name))
                      .Append(",\"params\":").Append(MiniJson.Quote(ParamSig(mi.GetParameters()))).Append('}');
                    mcount++;
                    if (mcount >= 250) break;
                }
                sb.Append("]}");
                return ProbeResult(true, id, "ok", null, sb.ToString());
            }
            catch (Exception ex) { Debug.LogError("[GGBH01] members error: " + ex); return ProbeResult(false, id, "rejected", "internal_error", null); }
        }

        private static string ParamSig(ParameterInfo[] ps)
        {
            StringBuilder sb = new StringBuilder();
            for (int i = 0; i < ps.Length; i++)
            {
                if (i > 0) sb.Append(',');
                sb.Append(ps[i].ParameterType.Name);
                sb.Append(' ');
                sb.Append(ps[i].Name);
            }
            return sb.ToString();
        }

        private static string BattleUnitJson(UnitCtrlBase u, UnitCtrlPlayer player)
        {
            StringBuilder sb = new StringBuilder();
            sb.Append("{");
            try
            {
                UnitDataBase d = null;
                try { d = u.data; } catch { }
                sb.Append("\"ctrl\":").Append(MiniJson.Quote(u.GetType().Name));
                sb.Append(",\"isPlayer\":").Append(player != null && u == player ? "true" : "false");
                bool dead = false;
                try { dead = u.isDie; } catch { }
                sb.Append(",\"isDie\":").Append(dead ? "true" : "false");
                int ut = 0; string utn = "";
                try { if (d != null) { ut = (int)d.unitType; utn = d.unitType.ToString(); } } catch { }
                sb.Append(",\"unitType\":").Append(ut).Append(",\"unitTypeName\":").Append(MiniJson.Quote(utn));
                string nm = "";
                try { if (d != null) nm = d.name ?? ""; } catch { }
                sb.Append(",\"name\":").Append(MiniJson.Quote(nm));
                int hp = 0, hpMax = 0, atk = 0, def = 0;
                try { if (d != null) hp = d.hp; } catch { }
                try { if (d != null) hpMax = CheatOps.ReadValue(d.maxHP); } catch { }
                try { if (d != null) atk = CheatOps.ReadValue(d.attack); } catch { }
                try { if (d != null) def = CheatOps.ReadValue(d.defense); } catch { }
                sb.Append(",\"hp\":").Append(hp).Append(",\"hpMax\":").Append(hpMax).Append(",\"attack\":").Append(atk).Append(",\"defense\":").Append(def);
                float px = 0, py = 0, pz = 0; bool hasPos = false;
                try { if (u.transform != null) { Vector3 p = u.transform.position; px = p.x; py = p.y; pz = p.z; hasPos = true; } } catch { }
                if (!hasPos)
                {
                    try { if (u.posiRoot != null) { Vector3 p = u.posiRoot.position; px = p.x; py = p.y; pz = p.z; hasPos = true; } } catch { }
                }
                sb.Append(",\"hasPos\":").Append(hasPos ? "true" : "false")
                  .Append(",\"x\":").Append(px.ToString("0.###", System.Globalization.CultureInfo.InvariantCulture))
                  .Append(",\"y\":").Append(py.ToString("0.###", System.Globalization.CultureInfo.InvariantCulture))
                  .Append(",\"z\":").Append(pz.ToString("0.###", System.Globalization.CultureInfo.InvariantCulture));
            }
            catch (Exception ex) { sb.Append("\"error\":").Append(MiniJson.Quote(ex.Message)); }
            sb.Append("}");
            return sb.ToString();
        }

        private static string HandleBattleUnits(string id)
        {
            try
            {
                SceneBattle sb = FindBattleScene();
                if (sb == null) return ProbeResult(false, id, "rejected", "no_battle_scene", null);
                bool isBattle = g.world != null && g.world.battle != null && g.world.battle.isBattle;
                UnitCtrlPlayer me = null;
                try { if (sb.battleData != null) me = sb.battleData.playerUnit; } catch { }
                Il2CppSystem.Collections.Generic.List<UnitCtrlBase> list = null;
                try { if (sb.unit != null) list = sb.unit.GetAllUnit(true); } catch { }
                if (list == null) { try { if (sb.unit != null) list = sb.unit.GetAllUnit(false); } catch { } }
                int n = list != null ? list.Count : 0;
                int alive = 0, enemies = 0;
                StringBuilder us = new StringBuilder();
                for (int i = 0; i < n; i++)
                {
                    UnitCtrlBase u = list[i];
                    if (u == null) continue;
                    bool dead = false; int ut = 0;
                    try { dead = u.isDie; } catch { }
                    try { if (u.data != null) ut = (int)u.data.unitType; } catch { }
                    if (!dead) alive++;
                    if (!dead && ut != 1 && ut != 2) enemies++;
                    if (us.Length > 0) us.Append(',');
                    us.Append(BattleUnitJson(u, me));
                }
                StringBuilder sb2 = new StringBuilder();
                sb2.Append("{\"isBattle\":").Append(isBattle ? "true" : "false");
                sb2.Append(",\"unitCount\":").Append(n).Append(",\"aliveCount\":").Append(alive).Append(",\"enemyAliveCount\":").Append(enemies);
                sb2.Append(",\"units\":[").Append(us).Append("]");
                try
                {
                    BattleDataMgr bd = sb.battleData;
                    if (bd != null)
                    {
                        sb2.Append(",\"stats\":{\"battleTime\":").Append(bd.battleTime.ToString("0.##", System.Globalization.CultureInfo.InvariantCulture))
                           .Append(",\"playerAttackValue\":").Append(bd.playerAttackValue)
                           .Append(",\"playerHitCount\":").Append(bd.playerHitCount)
                           .Append(",\"intoRoomCount\":").Append(bd.intoRoomCount)
                           .Append(",\"roomStayTime\":").Append(bd.roomStayTime.ToString("0.##", System.Globalization.CultureInfo.InvariantCulture))
                           .Append("}");
                    }
                }
                catch { }
                sb2.Append("}");
                return ProbeResult(true, id, "ok", null, sb2.ToString());
            }
            catch (Exception ex) { Debug.LogError("[GGBH01] battle_units error: " + ex); return ProbeResult(false, id, "rejected", "internal_error", null); }
        }

        private static string HandleRemoveItem(string id, Dictionary<string, object> args)
        {
            int? propsID = MiniJson.Int(args, "propsID");
            string soleID = MiniJson.Str(args, "soleID");
            int? count = MiniJson.Int(args, "count");
            try
            {
                WorldUnitBase player = CheatOps.Player();
                if (player == null) return ProbeResult(false, id, "rejected", "not_in_world", null);
                if (!string.IsNullOrEmpty(soleID))
                {
                    DataProps.PropsData pd = player.data.unitData.propData.GetProps(soleID);
                    if (pd == null) return ProbeResult(false, id, "rejected", "item_not_found", null);
                    int c = count.HasValue && count.Value > 0 ? count.Value : 1;
                    if (c <= 1) player.data.unitData.propData.DelProps(soleID);
                    else player.data.unitData.propData.DelProps(soleID, c);
                    Debug.Log("[GGBH01] remove_item soleID=" + soleID + " count=" + c);
                    return ProbeResult(true, id, "ok", null, "{\"soleID\":" + MiniJson.Quote(soleID) + ",\"count\":" + c + "}");
                }
                if (propsID.HasValue)
                {
                    Il2CppSystem.Collections.Generic.List<DataProps.PropsData> list = player.data.unitData.propData.GetProps(propsID.Value);
                    if (list == null || list.Count == 0) return ProbeResult(false, id, "rejected", "item_not_found", null);
                    int c = count.HasValue && count.Value > 0 ? count.Value : 1;
                    player.data.unitData.propData.DelProps(propsID.Value, c);
                    Debug.Log("[GGBH01] remove_item propsID=" + propsID.Value + " count=" + c);
                    return ProbeResult(true, id, "ok", null, "{\"propsID\":" + propsID.Value + ",\"count\":" + c + "}");
                }
                return ProbeResult(false, id, "rejected", "bad_request", null);
            }
            catch (Exception ex) { Debug.LogError("[GGBH01] remove_item error: " + ex); return ProbeResult(false, id, "rejected", "internal_error", null); }
        }

        private static string HandleEnterBuild(string id, Dictionary<string, object> args)
        {
            int? x = MiniJson.Int(args, "x");
            int? y = MiniJson.Int(args, "y");
            try
            {
                WorldUnitBase player = CheatOps.Player();
                if (player == null || g.world == null || g.world.build == null || !x.HasValue || !y.HasValue)
                    return ProbeResult(false, id, "rejected", "bad_request", null);
                MapBuildBase b = g.world.build.GetBuild(new Vector2Int(x.Value, y.Value));
                if (b == null) return ProbeResult(false, id, "rejected", "build_not_found", null);
                int intoBefore = -999;
                try { intoBefore = b.IsIntoBuild(player); } catch { }
                string nm = "";
                try { nm = b.name; } catch { }
                b.OpenBuild();
                int intoAfter = -999;
                try { intoAfter = b.IsIntoBuild(player); } catch { }
                Debug.Log("[GGBH01] enter_build (" + x.Value + "," + y.Value + ") name=" + nm + " into " + intoBefore + "->" + intoAfter);
                string data = "{\"name\":" + MiniJson.Quote(nm) + ",\"intoBefore\":" + intoBefore + ",\"intoAfter\":" + intoAfter + "}";
                return ProbeResult(true, id, "ok", null, data);
            }
            catch (Exception ex) { Debug.LogError("[GGBH01] enter_build error: " + ex); return ProbeResult(false, id, "rejected", "internal_error", null); }
        }

        private static string HandleCloseAllUI(string id)
        {
            try
            {
                SceneMap map = FindSceneMap();
                MapWorldMgr world = map != null ? map.world : null;
                if (world == null) return ProbeResult(false, id, "rejected", "not_in_map", null);
                world.CloseAllUI(true, null);
                Debug.Log("[GGBH01] close_all_ui");
                return ProbeResult(true, id, "ok", null, "{}");
            }
            catch (Exception ex) { Debug.LogError("[GGBH01] close_all_ui error: " + ex); return ProbeResult(false, id, "rejected", "internal_error", null); }
        }

        private static string HandleBattleStart(string id, Dictionary<string, object> args)
        {
            string unitID = MiniJson.Str(args, "unitID");
            try
            {
                WorldUnitBase npc = string.IsNullOrEmpty(unitID) ? null : FindUnit(unitID);
                if (npc == null || g.world == null || g.world.battle == null) return ProbeResult(false, id, "rejected", "unit_not_found", null);
                WorldBattleData bd = new WorldBattleData();
                bd.npcUnit = npc;
                bd.isSelfBattle = true;
                try { bd.point = npc.data.unitData.GetPoint(); } catch { }
                Il2CppSystem.Action initCb = UnhollowerRuntimeLib.DelegateSupport.ConvertDelegate<Il2CppSystem.Action>(new System.Action(() => { Debug.Log("[GGBH01] battle init callback"); }));
                g.world.battle.IntoBattle(npc, 0, initCb, bd);
                Debug.Log("[GGBH01] battle_start to=" + unitID);
                return ProbeResult(true, id, "ok", null, "{\"unitID\":" + MiniJson.Quote(unitID) + "}");
            }
            catch (Exception ex) { Debug.LogError("[GGBH01] battle_start error: " + ex); return ProbeResult(false, id, "rejected", "internal_error", null); }
        }

        private static string HandleBattleExit(string id)
        {
            try
            {
                if (g.world == null || g.world.battle == null) return ProbeResult(false, id, "rejected", "not_in_battle", null);
                Il2CppSystem.Action exitCb = UnhollowerRuntimeLib.DelegateSupport.ConvertDelegate<Il2CppSystem.Action>(new System.Action(() => { Debug.Log("[GGBH01] battle exit callback"); }));
                g.world.battle.BattleExit(exitCb);
                Debug.Log("[GGBH01] battle_exit");
                return ProbeResult(true, id, "ok", null, "{}");
            }
            catch (Exception ex) { Debug.LogError("[GGBH01] battle_exit error: " + ex); return ProbeResult(false, id, "rejected", "internal_error", null); }
        }

        private static string HandleBattleEnd(string id, Dictionary<string, object> args)
        {
            int? win = MiniJson.Int(args, "win");
            try
            {
                if (g.world == null || g.world.battle == null) return ProbeResult(false, id, "rejected", "not_in_battle", null);
                g.world.battle.BattleEnd(win.HasValue && win.Value != 0);
                Debug.Log("[GGBH01] battle_end win=" + win);
                return ProbeResult(true, id, "ok", null, "{}");
            }
            catch (Exception ex) { Debug.LogError("[GGBH01] battle_end error: " + ex); return ProbeResult(false, id, "rejected", "internal_error", null); }
        }

        private static string HandleBattleSkill(string id, Dictionary<string, object> args)
        {
            int? slot = MiniJson.Int(args, "type");
            try
            {
                SceneBattle sb = FindBattleScene();
                if (sb == null || sb.battleData == null || sb.battleData.playerUnit == null || sb.battleData.playerUnit.inputCtrl == null)
                    return ProbeResult(false, id, "rejected", "battle_ctrl_not_found", null);
                int t = slot.HasValue ? slot.Value : 1;
                sb.battleData.playerUnit.inputCtrl.UseSkill((MartialType)t);
                Debug.Log("[GGBH01] battle_skill MartialType=" + t);
                return ProbeResult(true, id, "ok", null, "{\"martialType\":" + t + "}");
            }
            catch (Exception ex) { Debug.LogError("[GGBH01] battle_skill error: " + ex); return ProbeResult(false, id, "rejected", "internal_error", null); }
        }

        private static string HandleAttack(string id, Dictionary<string, object> args)
        {
            string unitID = MiniJson.Str(args, "unitID");
            try
            {
                WorldUnitBase player = CheatOps.Player();
                WorldUnitBase npc = string.IsNullOrEmpty(unitID) ? null : FindUnit(unitID);
                if (player == null || npc == null) return ProbeResult(false, id, "rejected", "unit_not_found", null);
                UnitActionRoleAttack act = new UnitActionRoleAttack(player);
                act.Init(player);
                act.toUnit = npc;
                int pre = player.IsCreateAction(act, false);
                int rc = player.CreateAction(act, true);
                Debug.Log("[GGBH01] attack to=" + unitID + " IsCreate=" + pre + " CreateAction=" + rc);
                string data = "{\"isCreate\":" + pre + ",\"createAction\":" + rc + "}";
                return ProbeResult(rc == 0, id, rc == 0 ? "ok" : "rejected", rc == 0 ? null : "create_action_failed", data);
            }
            catch (Exception ex) { Debug.LogError("[GGBH01] attack error: " + ex); return ProbeResult(false, id, "rejected", "internal_error", null); }
        }

        private static SceneBattle FindBattleScene()
        {
            try
            {
                Il2CppSystem.Collections.Generic.List<SceneBase> scenes = g.scene.allScene;
                for (int i = 0; i < scenes.Count; i++)
                {
                    SceneBattle sb = scenes[i].TryCast<SceneBattle>();
                    if (sb != null) return sb;
                }
            }
            catch { }
            return null;
        }

        private static string HandleBattleDiag(string id)
        {
            StringBuilder sb = new StringBuilder();
            sb.Append("{");
            try
            {
                sb.Append("\"scenes\":[");
                try
                {
                    Il2CppSystem.Collections.Generic.List<SceneBase> scenes = g.scene.allScene;
                    for (int i = 0; i < scenes.Count; i++)
                    {
                        if (i > 0) sb.Append(',');
                        string nm = "?";
                        try { nm = scenes[i].sceneName; } catch { }
                        sb.Append(MiniJson.Quote(nm));
                    }
                }
                catch { }
                sb.Append("]");
                SceneBattle sb2 = FindBattleScene();
                sb.Append(",\"battleSceneFound\":").Append(sb2 != null ? "true" : "false");
                if (sb2 != null)
                {
                    sb.Append(",\"battleDataNull\":").Append(sb2.battleData == null ? "true" : "false");
                    if (sb2.battleData != null)
                    {
                        sb.Append(",\"playerUnitNull\":").Append(sb2.battleData.playerUnit == null ? "true" : "false");
                        if (sb2.battleData.playerUnit != null)
                            sb.Append(",\"inputCtrlNull\":").Append(sb2.battleData.playerUnit.inputCtrl == null ? "true" : "false");
                    }
                }
                sb.Append(",\"isBattle\":").Append(g.world != null && g.world.battle != null && g.world.battle.isBattle ? "true" : "false");
            }
            catch (Exception ex) { sb.Append("\"error\":").Append(MiniJson.Quote(ex.Message)); }
            sb.Append("}");
            return ProbeResult(true, id, "ok", null, sb.ToString());
        }

        private static System.Collections.Generic.List<UIBase> AllUiBases()
        {
            var result = new System.Collections.Generic.List<UIBase>();
            try
            {
                foreach (var kv in g.ui.allUI)
                {
                    var list = kv.Value as Il2CppSystem.Collections.Generic.List<UIBase>;
                    if (list == null) continue;
                    for (int i = 0; i < list.Count; i++) result.Add(list[i]);
                }
            }
            catch { }
            return result;
        }

        private static string CollectTexts(GameObject root, int max)
        {
            StringBuilder sb = new StringBuilder();
            int n = 0;
            try
            {
                UnityEngine.UI.Text[] ts = root.GetComponentsInChildren<UnityEngine.UI.Text>(true);
                for (int i = 0; i < ts.Length && n < max; i++)
                {
                    string t = "";
                    try { t = ts[i].text ?? ""; } catch { }
                    if (t.Length == 0) continue;
                    if (n > 0) sb.Append(',');
                    sb.Append(MiniJson.Quote(t));
                    n++;
                }
                TMPro.TextMeshProUGUI[] ps = root.GetComponentsInChildren<TMPro.TextMeshProUGUI>(true);
                for (int i = 0; i < ps.Length && n < max; i++)
                {
                    string t = "";
                    try { t = ps[i].text ?? ""; } catch { }
                    if (t.Length == 0) continue;
                    if (n > 0) sb.Append(',');
                    sb.Append(MiniJson.Quote(t));
                    n++;
                }
            }
            catch { }
            return sb.ToString();
        }

        private static string HandleUiList(string id)
        {
            StringBuilder sb = new StringBuilder();
            sb.Append("{\"uis\":[");
            int count = 0;
            try
            {
                bool first = true;
                foreach (UIBase ui in AllUiBases())
                {
                    if (ui == null) continue;
                    GameObject go = null;
                    try { go = ui.gameObject; } catch { }
                    if (go == null) continue;
                    bool active = false;
                    try { active = go.activeInHierarchy; } catch { }
                    if (!first) sb.Append(',');
                    first = false;
                    string tn = "?";
                    try { tn = ui.GetType().Name; } catch { }
                    string ut = "?";
                    try { ut = ui.uiType != null ? ui.uiType.GetType().Name : "?"; } catch { }
                    string un = "";
                    try { un = ui.uiType != null ? (ui.uiType.uiName ?? "") : ""; } catch { }
                    sb.Append("{\"type\":").Append(MiniJson.Quote(tn))
                      .Append(",\"uiType\":").Append(MiniJson.Quote(ut))
                      .Append(",\"uiName\":").Append(MiniJson.Quote(un))
                      .Append(",\"active\":").Append(active ? "true" : "false")
                      .Append(",\"texts\":[").Append(CollectTexts(go, 200)).Append("]}");
                    count++;
                    if (count >= 40) break;
                }
            }
            catch (Exception ex) { Debug.LogError("[GGBH01] ui_list error: " + ex); }
            sb.Append("]}");
            return ProbeResult(true, id, "ok", null, sb.ToString());
        }

        private static string HandleUiClickText(string id, Dictionary<string, object> args)
        {
            string target = MiniJson.Str(args, "text");
            try
            {
                if (string.IsNullOrEmpty(target)) return ProbeResult(false, id, "rejected", "bad_request", null);
                foreach (UIBase ui in AllUiBases())
                {
                    if (ui == null) continue;
                    GameObject go = null;
                    try { go = ui.gameObject; } catch { }
                    if (go == null) continue;
                    bool active = false;
                    try { active = go.activeInHierarchy; } catch { }
                    if (!active) continue;
                    UnityEngine.UI.Button[] btns = go.GetComponentsInChildren<UnityEngine.UI.Button>(true);
                    for (int i = 0; i < btns.Length; i++)
                    {
                        UnityEngine.UI.Button btn = btns[i];
                        string found = null;
                        try
                        {
                            UnityEngine.UI.Text[] ts = btn.GetComponentsInChildren<UnityEngine.UI.Text>(true);
                            for (int j = 0; j < ts.Length; j++)
                            {
                                string t = ts[j].text ?? "";
                                if (t == target || t.Contains(target)) { found = t; break; }
                            }
                            if (found == null)
                            {
                                TMPro.TextMeshProUGUI[] ps = btn.GetComponentsInChildren<TMPro.TextMeshProUGUI>(true);
                                for (int j = 0; j < ps.Length; j++)
                                {
                                    string t = ps[j].text ?? "";
                                    if (t == target || t.Contains(target)) { found = t; break; }
                                }
                            }
                        }
                        catch { }
                        if (found != null)
                        {
                            string tn = "?";
                            try { tn = ui.GetType().Name; } catch { }
                            string bn = "?";
                            try { bn = btn.gameObject.name; } catch { }
                            btn.onClick.Invoke();
                            Debug.Log("[GGBH01] ui_click_text '" + target + "' ui=" + tn + " btn=" + bn + " found=" + found);
                            string data = "{\"clicked\":true,\"uiType\": " + MiniJson.Quote(tn) + ",\"button\": " + MiniJson.Quote(bn) + ",\"matched\": " + MiniJson.Quote(found) + "}";
                            return ProbeResult(true, id, "ok", null, data);
                        }
                    }
                }
                Debug.Log("[GGBH01] ui_click_text not found: " + target);
                return ProbeResult(false, id, "rejected", "button_not_found", null);
            }
            catch (Exception ex) { Debug.LogError("[GGBH01] ui_click_text error: " + ex); return ProbeResult(false, id, "rejected", "internal_error", null); }
        }

        private static string HandlePathResult()
        {
            string okStr = pathOk.HasValue ? (pathOk.Value ? "true" : "false") : "null";
            return "{\"ok\":" + okStr + ",\"len\":" + pathLen + "}";
        }

        // ---- 结构化读屏:枚举活跃 UI 的可交互元素(Button/Toggle/InputField/Slider/Dropdown) ----
        // 决策方先拿 elements 清单(文字/路径/是否可点),再按清单里的元素发起 ui_click,禁止盲点。

        private static string OwnText(GameObject go)
        {
            try
            {
                UnityEngine.UI.Text[] ts = go.GetComponentsInChildren<UnityEngine.UI.Text>(true);
                for (int i = 0; i < ts.Length; i++)
                {
                    string t = "";
                    try { t = ts[i].text ?? ""; } catch { }
                    if (t.Length > 0) return t;
                }
                TMPro.TextMeshProUGUI[] ps = go.GetComponentsInChildren<TMPro.TextMeshProUGUI>(true);
                for (int i = 0; i < ps.Length; i++)
                {
                    string t = "";
                    try { t = ps[i].text ?? ""; } catch { }
                    if (t.Length > 0) return t;
                }
            }
            catch { }
            return "";
        }

        private static string ElementText(GameObject go)
        {
            // 自身子树没文字时(如技能格子只有图标按钮)，向上取 1~2 层父节点的文字作为可读名称
            string t = OwnText(go);
            if (t.Length > 0) return t;
            try
            {
                Transform p = go.transform.parent;
                for (int level = 0; level < 2 && p != null; level++)
                {
                    string pt = OwnText(p.gameObject);
                    if (pt.Length > 0)
                    {
                        if (pt.Length > 60) pt = pt.Substring(0, 60);
                        return pt;
                    }
                    p = p.parent;
                }
            }
            catch { }
            return "";
        }

        private static string ElementPath(Transform t, Transform root)
        {
            var parts = new System.Collections.Generic.List<string>();
            Transform cur = t;
            while (cur != null && cur != root)
            {
                parts.Add(cur.name);
                cur = cur.parent;
            }
            parts.Reverse();
            return string.Join("/", parts.ToArray());
        }

        private static void AppendElement(StringBuilder sb, ref bool first, string kind, GameObject go, Transform root, string extra)
        {
            if (!first) sb.Append(',');
            first = false;
            bool active = false;
            bool interactable = false;
            try { active = go.activeInHierarchy; } catch { }
            try
            {
                UnityEngine.UI.Selectable sel = go.GetComponent<UnityEngine.UI.Selectable>();
                if (sel != null) interactable = sel.IsInteractable();
            }
            catch { }
            if (kind == "pointer") interactable = active;
            string path = "?";
            try { path = ElementPath(go.transform, root); } catch { }
            string nm = "?";
            try { nm = go.name; } catch { }
            sb.Append("{\"kind\":").Append(MiniJson.Quote(kind))
              .Append(",\"text\":").Append(MiniJson.Quote(ElementText(go)))
              .Append(",\"name\":").Append(MiniJson.Quote(nm))
              .Append(",\"path\":").Append(MiniJson.Quote(path))
              .Append(",\"active\":").Append(active ? "true" : "false")
              .Append(",\"interactable\":").Append(interactable ? "true" : "false")
              .Append(",\"extra\":").Append(MiniJson.Quote(extra ?? ""))
              .Append("}");
        }

        private static string HandleUiSnapshot(string id)
        {
            StringBuilder sb = new StringBuilder();
            sb.Append("{\"uis\":[");
            int total = 0;
            try
            {
                bool firstUi = true;
                foreach (UIBase ui in AllUiBases())
                {
                    if (ui == null) continue;
                    GameObject go = null;
                    try { go = ui.gameObject; } catch { }
                    if (go == null) continue;
                    bool active = false;
                    try { active = go.activeInHierarchy; } catch { }
                    if (!active) continue;
                    if (!firstUi) sb.Append(',');
                    firstUi = false;
                    string tn = "?";
                    try { tn = ui.GetType().Name; } catch { }
                    sb.Append("{\"type\":").Append(MiniJson.Quote(tn))
                      .Append(",\"texts\":[").Append(CollectTexts(go, 200)).Append("]")
                      .Append(",\"elements\":[");
                    bool firstEl = true;
                    Transform root = null;
                    try { root = go.transform; } catch { }
                    UnityEngine.UI.Button[] btns = go.GetComponentsInChildren<UnityEngine.UI.Button>(true);
                    for (int i = 0; i < btns.Length && total < 300; i++)
                    {
                        AppendElement(sb, ref firstEl, "button", btns[i].gameObject, root, "");
                        total++;
                    }
                    UnityEngine.UI.Toggle[] togs = go.GetComponentsInChildren<UnityEngine.UI.Toggle>(true);
                    for (int i = 0; i < togs.Length && total < 300; i++)
                    {
                        string ex = "";
                        try { ex = togs[i].isOn ? "on" : "off"; } catch { }
                        AppendElement(sb, ref firstEl, "toggle", togs[i].gameObject, root, ex);
                        total++;
                    }
                    UnityEngine.UI.InputField[] inputs = go.GetComponentsInChildren<UnityEngine.UI.InputField>(true);
                    for (int i = 0; i < inputs.Length && total < 300; i++)
                    {
                        string ex = "";
                        try { ex = inputs[i].text ?? ""; } catch { }
                        AppendElement(sb, ref firstEl, "input", inputs[i].gameObject, root, ex);
                        total++;
                    }
                    UIEventListener[] listeners = go.GetComponentsInChildren<UIEventListener>(true);
                    for (int i = 0; i < listeners.Length && total < 400; i++)
                    {
                        try { if (listeners[i].GetComponent<UnityEngine.UI.Selectable>() != null) continue; } catch { }
                        string ex = "";
                        try { if (listeners[i].onClick != null) ex += "onClick;"; } catch { }
                        try { if (listeners[i].onClickCall != null) ex += "onClickCall;"; } catch { }
                        AppendElement(sb, ref firstEl, "pointer", listeners[i].gameObject, root, ex);
                        total++;
                    }
                    sb.Append("]}");
                    if (total >= 400) break;
                }
            }
            catch (Exception ex) { Debug.LogError("[GGBH01] ui_snapshot error: " + ex); }
            sb.Append("]}");
            return ProbeResult(true, id, "ok", null, sb.ToString());
        }

        private static string HandleUiClick(string id, Dictionary<string, object> args)
        {
            string wantType = MiniJson.Str(args, "uiType");
            string wantPath = MiniJson.Str(args, "path");
            string wantText = MiniJson.Str(args, "text");
            string wantKind = MiniJson.Str(args, "kind");
            try
            {
                if (string.IsNullOrEmpty(wantPath) && string.IsNullOrEmpty(wantText))
                    return ProbeResult(false, id, "rejected", "bad_request", null);
                int? idxArg = MiniJson.Int(args, "index");
                int wantIdx = idxArg.HasValue ? idxArg.Value : 0;
                int matchNo = 0;
                foreach (UIBase ui in AllUiBases())
                {
                    if (ui == null) continue;
                    GameObject go = null;
                    try { go = ui.gameObject; } catch { }
                    if (go == null) continue;
                    bool active = false;
                    try { active = go.activeInHierarchy; } catch { }
                    if (!active) continue;
                    string tn = "?";
                    try { tn = ui.GetType().Name; } catch { }
                    if (!string.IsNullOrEmpty(wantType) && tn != wantType) continue;
                    Transform root = go.transform;
                    UnityEngine.UI.Button[] btns = go.GetComponentsInChildren<UnityEngine.UI.Button>(true);
                    for (int i = 0; i < btns.Length; i++)
                    {
                        if (!string.IsNullOrEmpty(wantKind) && wantKind != "button") break;
                        UnityEngine.UI.Button btn = btns[i];
                        string path = "";
                        try { path = ElementPath(btn.gameObject.transform, root); } catch { }
                        string txt = ElementText(btn.gameObject);
                        bool pathHit = string.IsNullOrEmpty(wantPath) || path == wantPath;
                        bool textHit = string.IsNullOrEmpty(wantText) || txt == wantText || txt.Contains(wantText);
                        if (!pathHit || !textHit) continue;
                        if (matchNo < wantIdx) { matchNo++; continue; }
                        bool can = false;
                        try { can = btn.gameObject.activeInHierarchy && btn.IsInteractable(); } catch { }
                        if (!can) return ProbeResult(false, id, "rejected", "element_not_interactable", null);
                        btn.onClick.Invoke();
                        Debug.Log("[GGBH01] ui_click ui=" + tn + " path=" + path + " text=" + txt);
                        string data = "{\"clicked\":true,\"uiType\":" + MiniJson.Quote(tn) + ",\"path\":" + MiniJson.Quote(path) + ",\"text\":" + MiniJson.Quote(txt) + "}";
                        return ProbeResult(true, id, "ok", null, data);
                    }
                    UnityEngine.UI.Toggle[] togs = go.GetComponentsInChildren<UnityEngine.UI.Toggle>(true);
                    for (int i = 0; i < togs.Length; i++)
                    {
                        if (!string.IsNullOrEmpty(wantKind) && wantKind != "toggle") break;
                        UnityEngine.UI.Toggle tog = togs[i];
                        string path = "";
                        try { path = ElementPath(tog.gameObject.transform, root); } catch { }
                        string txt = ElementText(tog.gameObject);
                        bool pathHit = string.IsNullOrEmpty(wantPath) || path == wantPath;
                        bool textHit = string.IsNullOrEmpty(wantText) || txt == wantText || txt.Contains(wantText);
                        if (!pathHit || !textHit) continue;
                        bool can = false;
                        try { can = tog.gameObject.activeInHierarchy && tog.IsInteractable(); } catch { }
                        if (!can) return ProbeResult(false, id, "rejected", "element_not_interactable", null);
                        try { tog.isOn = !tog.isOn; } catch { }
                        string data = "{\"clicked\":true,\"uiType\":" + MiniJson.Quote(tn) + ",\"path\":" + MiniJson.Quote(path) + ",\"text\":" + MiniJson.Quote(txt) + "}";
                        return ProbeResult(true, id, "ok", null, data);
                    }
                    UIEventListener[] listeners = go.GetComponentsInChildren<UIEventListener>(true);
                    for (int i = 0; i < listeners.Length; i++)
                    {
                        if (!string.IsNullOrEmpty(wantKind) && wantKind != "pointer") break;
                        UIEventListener el = listeners[i];
                        try { if (el.GetComponent<UnityEngine.UI.Selectable>() != null) continue; } catch { }
                        string path = "";
                        try { path = ElementPath(el.gameObject.transform, root); } catch { }
                        string txt = ElementText(el.gameObject);
                        bool pathHit = string.IsNullOrEmpty(wantPath) || path == wantPath;
                        bool textHit = string.IsNullOrEmpty(wantText) || txt == wantText || txt.Contains(wantText);
                        if (!pathHit || !textHit) continue;
                        if (matchNo < wantIdx) { matchNo++; continue; }
                        bool can = false;
                        try { can = el.gameObject.activeInHierarchy && el.enabled; } catch { }
                        if (!can) return ProbeResult(false, id, "rejected", "element_not_interactable", null);
                        bool fired = false;
                        try { if (el.onClick != null) { el.onClick.Invoke(); fired = true; } } catch { }
                        try { if (el.onClickCall != null) { el.onClickCall.Invoke(); fired = true; } } catch { }
                        if (!fired) { try { el.OnPointerClick(null); fired = true; } catch { } }
                        Debug.Log("[GGBH01] ui_click pointer ui=" + tn + " path=" + path + " text=" + txt + " fired=" + fired);
                        string data = "{\"clicked\":true,\"pointer\":true,\"uiType\":" + MiniJson.Quote(tn) + ",\"path\":" + MiniJson.Quote(path) + ",\"text\":" + MiniJson.Quote(txt) + "}";
                        return ProbeResult(true, id, "ok", null, data);
                    }
                }
                return ProbeResult(false, id, "rejected", "element_not_found", null);
            }
            catch (Exception ex) { Debug.LogError("[GGBH01] ui_click error: " + ex); return ProbeResult(false, id, "rejected", "internal_error", null); }
        }
        // ---- 通用反射层(一次性做全,后续非必要不改 mod) ----
        // invoke:按目标(player/unit/static/gprop)+方法名+参数调用任意游戏方法。
        // get:从目标出发按点分路径读属性/字段。返回值经 DescribeValue 结构化序列化。
        // 设计动机:游戏全部接口都在 Assembly-CSharp 里,桥接不做白名单;新玩法先用 invoke/get 探,跑通了在 companion 侧沉淀。

        private static Type ResolveGameType(string typeName)
        {
            if (string.IsNullOrEmpty(typeName)) return null;
            try { Type t = Type.GetType(typeName + ", Assembly-CSharp"); if (t != null) return t; } catch { }
            try { Type t = Type.GetType(typeName); if (t != null) return t; } catch { }
            try
            {
                foreach (var asm in AppDomain.CurrentDomain.GetAssemblies())
                {
                    Type[] types = null;
                    try { types = asm.GetTypes(); } catch { continue; }
                    if (types == null) continue;
                    foreach (Type t in types)
                    {
                        if (t.Name == typeName) return t;
                    }
                }
            }
            catch { }
            return null;
        }

        private static bool ResolveTarget(Dictionary<string, object> args, out object target, out Type targetType, out string error)
        {
            target = null;
            targetType = null;
            error = null;
            string kind = MiniJson.Str(args, "targetKind") ?? "player";
            try
            {
                if (kind == "player")
                {
                    target = CheatOps.Player();
                    if (target == null) { error = "no_player"; return false; }
                    targetType = target.GetType();
                    return true;
                }
                if (kind == "unit")
                {
                    string uid = MiniJson.Str(args, "unitID");
                    target = FindUnit(uid);
                    if (target == null) { error = "unit_not_found"; return false; }
                    targetType = target.GetType();
                    return true;
                }
                if (kind == "static")
                {
                    string tn = MiniJson.Str(args, "typeName");
                    targetType = ResolveGameType(tn);
                    if (targetType == null) { error = "type_not_found:" + tn; return false; }
                    return true;
                }
                if (kind == "gprop")
                {
                    Type gt = ResolveGameType("g");
                    string prop = MiniJson.Str(args, "prop");
                    if (gt == null || string.IsNullOrEmpty(prop)) { error = "bad_gprop"; return false; }
                    var pi = gt.GetProperty(prop);
                    if (pi == null) { error = "g_prop_not_found:" + prop; return false; }
                    target = pi.GetValue(null, null);
                    if (target == null) { error = "g_prop_null:" + prop; return false; }
                    targetType = target.GetType();
                    return true;
                }
            }
            catch (Exception ex) { error = "resolve_error:" + ex.Message; return false; }
            error = "bad_target_kind:" + kind;
            return false;
        }

        private static object ConvertArg(object raw, Type paramType)
        {
            if (raw == null) return null;
            if (paramType != null && paramType.IsAssignableFrom(raw.GetType())) return raw;
            if (paramType == typeof(string)) return raw.ToString();
            if (paramType == typeof(bool)) return Convert.ToBoolean(raw);
            if (paramType.IsEnum) return Enum.ToObject(paramType, Convert.ToInt32(raw));
            if (paramType.Name == "Vector2Int" && raw is List<object>)
            {
                var l = (List<object>)raw;
                int x = l.Count > 0 ? Convert.ToInt32(l[0]) : 0;
                int y = l.Count > 1 ? Convert.ToInt32(l[1]) : 0;
                return new Vector2Int(x, y);
            }
            if (paramType == typeof(int)) return Convert.ToInt32(raw);
            if (paramType == typeof(long)) return Convert.ToInt64(raw);
            if (paramType == typeof(float)) return (float)Convert.ToDouble(raw);
            if (paramType == typeof(double)) return Convert.ToDouble(raw);
            if (paramType == typeof(object)) return raw;
            return Convert.ChangeType(raw, paramType, System.Globalization.CultureInfo.InvariantCulture);
        }

        private static string DescribeValue(object obj, int depth)
        {
            return DescribeValue(obj, depth, new System.Collections.Generic.List<object>());
        }

        private static string DescribeValue(object obj, int depth, System.Collections.Generic.List<object> seen)
        {
            if (obj == null) return "null";
            if (obj is DynInt)
            {
                DynInt di0 = (DynInt)obj;
                return "{\"__type\":\"DynInt\",\"base\":" + CheatOps.ReadBase(di0) + ",\"value\":" + CheatOps.ReadValue(di0) + "}";
            }
            if (depth > 3) return "\"(深度限制)\"";
            foreach (object s in seen)
            {
                if (object.ReferenceEquals(s, obj)) return "\"(循环引用)\"";
            }
            seen.Add(obj);
            Type t = obj.GetType();
            string tn = t.Name;
            try
            {
                if (obj is string)
                {
                    string s = (string)obj;
                    if (s.Length > 300) s = s.Substring(0, 300);
                    return MiniJson.Quote(s);
                }
                if (t.IsEnum) return "{\"enum\":" + MiniJson.Quote(obj.ToString()) + ",\"value\":" + Convert.ToInt32(obj) + "}";
                if (obj is bool)
                    return (bool)obj ? "true" : "false";
                if (obj is float || obj is double)
                {
                    double dv = Convert.ToDouble(obj);
                    if (double.IsNaN(dv) || double.IsInfinity(dv)) return MiniJson.Quote(dv.ToString(System.Globalization.CultureInfo.InvariantCulture));
                    return dv.ToString("R", System.Globalization.CultureInfo.InvariantCulture);
                }
                if (obj is int || obj is long || obj is short || obj is byte || obj is uint || obj is ulong)
                    return Convert.ToString(obj, System.Globalization.CultureInfo.InvariantCulture);
                if (tn == "Vector2Int")
                {
                    int x = 0, y = 0;
                    try { x = (int)t.GetField("x").GetValue(obj); } catch { }
                    try { y = (int)t.GetField("y").GetValue(obj); } catch { }
                    return "{\"x\":" + x + ",\"y\":" + y + "}";
                }
                // Il2Cpp 泛型集合包装类不实现非泛型 IEnumerable,用 Count+默认索引器展开
                var countPi = t.GetProperty("Count");
                System.Reflection.PropertyInfo defProp = null;
                try
                {
                    foreach (var cand in t.GetProperties())
                    {
                        if (cand.GetIndexParameters().Length == 1 && cand.Name == "Item") { defProp = cand; break; }
                    }
                }
                catch { }
                if (countPi != null && defProp != null && defProp.GetIndexParameters().Length == 1 && tn != "String")
                {
                    var sb3 = new StringBuilder();
                    sb3.Append("{\"__list\":[");
                    int cnt = 0;
                    try { cnt = Convert.ToInt32(countPi.GetValue(obj, null)); } catch { cnt = 0; }
                    int lim = Math.Min(cnt, 25);
                    bool f3 = true;
                    for (int idx = 0; idx < lim; idx++)
                    {
                        object item = null;
                        try { item = defProp.GetValue(obj, new object[] { idx }); } catch { }
                        if (!f3) sb3.Append(',');
                        f3 = false;
                        sb3.Append(DescribeValue(item, depth + 1, seen));
                    }
                    sb3.Append("],\"count\":").Append(cnt).Append('}');
                    return sb3.ToString();
                }
                if (obj is System.Collections.IEnumerable)
                {
                    var sb = new StringBuilder();
                    sb.Append("{\"__list\":[");
                    int n = 0;
                    bool first = true;
                    foreach (object item in (System.Collections.IEnumerable)obj)
                    {
                        n++;
                        if (n > 25) break;
                        if (!first) sb.Append(',');
                        first = false;
                        sb.Append(DescribeValue(item, depth + 1, seen));
                    }
                    sb.Append("],\"count\":").Append(n).Append("}");
                    return sb.ToString();
                }
                var sb2 = new StringBuilder();
                sb2.Append("{\"__type\":").Append(MiniJson.Quote(tn)).Append(",\"props\":{");
                int taken = 0;
                bool any = false;
                var members = new System.Collections.Generic.List<KeyValuePair<string, object>>();
                try
                {
                    foreach (var pi in t.GetProperties())
                    {
                        if (!pi.CanRead || pi.GetIndexParameters().Length > 0) continue;
                        if (pi.Name == "Il2CppType" || pi.Name == "Pointer" || pi.Name == "WasCollected") continue;
                        object v = null;
                        try { v = pi.GetValue(obj, null); } catch { continue; }
                        members.Add(new KeyValuePair<string, object>(pi.Name, v));
                    }
                }
                catch { }
                try
                {
                    foreach (var fi in t.GetFields())
                    {
                        if (fi.Name.StartsWith("Native")) continue;
                        object v = null;
                        try { v = fi.GetValue(obj); } catch { continue; }
                        members.Add(new KeyValuePair<string, object>(fi.Name, v));
                    }
                }
                catch { }
                foreach (var kv in members)
                {
                    if (taken >= 18) break;
                    taken++;
                    if (any) sb2.Append(',');
                    any = true;
                    sb2.Append(MiniJson.Quote(kv.Key)).Append(':');
                    sb2.Append(DescribeValue(kv.Value, depth + 1, seen));
                }
                sb2.Append('}');
                foreach (string mn in tn.Contains("Task") ? new string[] { "GetTitle", "GetDesc" } : new string[0])
                {
                    try
                    {
                        var mi = t.GetMethod(mn, Type.EmptyTypes);
                        if (mi != null && mi.ReturnType == typeof(string))
                        {
                            object v = mi.Invoke(obj, null);
                            string s = v != null ? v.ToString() : "";
                            if (s.Length > 0)
                            {
                                if (s.Length > 300) s = s.Substring(0, 300);
                                sb2.Append(",\"_").Append(mn).Append("\":").Append(MiniJson.Quote(s));
                            }
                        }
                    }
                    catch { }
                }
                try
                {
                    var mi2 = tn.Contains("Task") ? t.GetMethod("GetTargetUnits", Type.EmptyTypes) : null;
                    if (mi2 != null)
                    {
                        object v = mi2.Invoke(obj, null);
                        if (v != null) sb2.Append(",\"_targets\":").Append(DescribeValue(v, depth + 1, seen));
                    }
                }
                catch { }
                sb2.Append('}');
                return sb2.ToString();
            }
            catch (Exception ex)
            {
                return "{\"error\":" + MiniJson.Quote(ex.Message) + "}";
            }
        }

        private static bool ResolveUiTarget(Dictionary<string, object> args, out object target, out Type targetType, out string err)
        {
            err = null; target = null; targetType = null;
            string uiName = MiniJson.Str(args, "ui");
            if (string.IsNullOrEmpty(uiName)) uiName = MiniJson.Str(args, "uiType");
            string textHint = MiniJson.Str(args, "text");
            if (string.IsNullOrEmpty(uiName) && string.IsNullOrEmpty(textHint)) { err = "bad_ui"; return false; }
            StringBuilder activeNames = new StringBuilder();
            foreach (UIBase ui in AllUiBases())
            {
                if (ui == null) continue;
                GameObject go = null; try { go = ui.gameObject; } catch { }
                bool isActive = false; try { isActive = go != null && go.activeInHierarchy; } catch { }
                string tn = "?"; try { tn = ui.GetType().Name; } catch { }
                string un = ""; try { if (ui.uiType != null) un = ui.uiType.uiName ?? ""; } catch { }
                if (isActive)
                {
                    if (activeNames.Length > 0) activeNames.Append('|');
                    activeNames.Append(tn).Append(':').Append(un);
                }
                if (!isActive) continue;
                bool match = false;
                if (!string.IsNullOrEmpty(uiName))
                {
                    string want = uiName.EndsWith("*") ? uiName.Substring(0, uiName.Length - 1) : uiName;
                    string bare = want.StartsWith("UI") ? want.Substring(2) : want;
                    match = tn == uiName || un == uiName
                         || (want.Length > 0 && (tn.StartsWith(want) || un.StartsWith(want)))
                         || string.Equals(tn, "UI" + want, StringComparison.OrdinalIgnoreCase)
                         || string.Equals(un, "UI" + want, StringComparison.OrdinalIgnoreCase)
                         || string.Equals(tn, bare, StringComparison.OrdinalIgnoreCase)
                         || string.Equals(un, bare, StringComparison.OrdinalIgnoreCase);
                }
                if (!match && !string.IsNullOrEmpty(textHint))
                {
                    try { string texts = CollectTexts(go, 40); if (texts.Contains(textHint)) match = true; } catch { }
                }
                if (!match) continue;
                string[] cands = new string[] { uiName, un, "UI" + uiName, "UI" + un };
                foreach (string cn in cands)
                {
                    if (string.IsNullOrEmpty(cn)) continue;
                    Type rt = ResolveGameType(cn);
                    if (rt == null) continue;
                    object casted = TryCastTo(ui, rt);
                    if (casted != null) { target = casted; targetType = rt; return true; }
                }
                target = ui; targetType = ui.GetType();
                return true;
            }
            err = "ui_not_found:" + (uiName ?? "") + (textHint != null ? "/" + textHint : "") + " active=[" + activeNames + "]";
            return false;
        }

        private static object TryCastTo(object obj, Type target)
        {
            if (obj == null || target == null) return null;
            try { if (target.IsInstanceOfType(obj)) return obj; } catch { }
            try
            {
                foreach (MethodInfo mi in obj.GetType().GetMethods(BindingFlags.Public | BindingFlags.Instance))
                {
                    if (mi.Name != "TryCast" || !mi.IsGenericMethodDefinition) continue;
                    if (mi.GetParameters().Length != 0) continue;
                    try
                    {
                        MethodInfo g = mi.MakeGenericMethod(target);
                        return g.Invoke(obj, null);
                    }
                    catch { }
                }
            }
            catch { }
            return null;
        }

        private static bool ResolveRefArg(object raw, out object value, out string err)
        {
            value = raw; err = null;
            var d = raw as Dictionary<string, object>;
            if (d == null || !d.ContainsKey("__ref")) return true;
            var rd = d["__ref"] as Dictionary<string, object>;
            if (rd == null) { err = "bad_ref"; return false; }
            object t; Type tt;
            if (!ResolveTarget(rd, out t, out tt, out err)) return false;
            string path = MiniJson.Str(rd, "path");
            if (!string.IsNullOrEmpty(path))
            {
                List<PathOp> ops = ParsePath(path, out err);
                if (err != null) return false;
                if (!ApplyPathOps(t, tt, ops, out t, out tt, out err)) return false;
            }
            value = t;
            return true;
        }

        private static bool ResolveRefList(List<object> rawArgs, out List<object> resolved, out string err)
        {
            err = null;
            resolved = new List<object>();
            if (rawArgs == null) return true;
            foreach (object raw in rawArgs)
            {
                object v;
                if (!ResolveRefArg(raw, out v, out err)) { err = "arg_ref:" + err; return false; }
                resolved.Add(v);
            }
            return true;
        }

        private static string HandleUiGet(string id, Dictionary<string, object> args)
        {
            object target; Type targetType; string err;
            if (!ResolveUiTarget(args, out target, out targetType, out err))
                return ProbeResult(false, id, "rejected", err, null);
            string path = MiniJson.Str(args, "path");
            if (string.IsNullOrEmpty(path)) return ProbeResult(false, id, "rejected", "bad_request", null);
            List<PathOp> ops = ParsePath(path, out err);
            if (err != null) return ProbeResult(false, id, "rejected", err, null);
            object cur; Type curType;
            if (!ApplyPathOps(target, targetType, ops, out cur, out curType, out err))
                return ProbeResult(false, id, "rejected", err, null);
            string data = "{\"ui\":" + MiniJson.Quote(targetType.Name) + ",\"path\":" + MiniJson.Quote(path) + ",\"type\":" + MiniJson.Quote(curType != null ? curType.Name : "null") + ",\"value\":" + DescribeValue(cur, 0) + "}";
            return ProbeResult(true, id, "ok", null, data);
        }

        private static string HandleUiSet(string id, Dictionary<string, object> args)
        {
            object target; Type targetType; string err;
            if (!ResolveUiTarget(args, out target, out targetType, out err))
                return ProbeResult(false, id, "rejected", err, null);
            string path = MiniJson.Str(args, "path");
            object rawValue;
            bool hasValue = args.TryGetValue("value", out rawValue);
            if (string.IsNullOrEmpty(path) || !hasValue) return ProbeResult(false, id, "rejected", "bad_request", null);
            try
            {
                List<PathOp> ops = ParsePath(path, out err);
                if (err != null) return ProbeResult(false, id, "rejected", err, null);
                if (ops.Count == 0 || ops[ops.Count - 1].Kind != 0)
                    return ProbeResult(false, id, "rejected", "set_needs_member_leaf", null);
                string leaf = ops[ops.Count - 1].Name;
                ops.RemoveAt(ops.Count - 1);
                object cur; Type curType;
                if (!ApplyPathOps(target, targetType, ops, out cur, out curType, out err))
                    return ProbeResult(false, id, "rejected", err, null);
                if (cur == null || curType == null) return ProbeResult(false, id, "rejected", "null_in_path", null);
                PropertyInfo lp = curType.GetProperty(leaf);
                FieldInfo lf = lp == null ? curType.GetField(leaf) : null;
                if (lp == null && lf == null) return ProbeResult(false, id, "rejected", "member_not_found:" + leaf, null);
                Type memberType = lp != null ? lp.PropertyType : lf.FieldType;
                object conv;
                try { conv = ConvertArg(rawValue, memberType); }
                catch (Exception cex) { return ProbeResult(false, id, "rejected", "bad_value_type:" + memberType.Name + ":" + cex.Message, null); }
                try
                {
                    if (lp != null) { if (!lp.CanWrite) return ProbeResult(false, id, "rejected", "read_only:" + leaf, null); lp.SetValue(cur, conv, null); }
                    else { if (lf.IsInitOnly || lf.IsLiteral) return ProbeResult(false, id, "rejected", "read_only:" + leaf, null); lf.SetValue(cur, conv); }
                }
                catch (Exception sex)
                {
                    Exception inner = sex.InnerException != null ? sex.InnerException : sex;
                    return ProbeResult(false, id, "rejected", "set_failed:" + inner.Message, null);
                }
                string data = "{\"ui\":" + MiniJson.Quote(targetType.Name) + ",\"path\":" + MiniJson.Quote(path) + ",\"after\":" + DescribeValue(conv, 0) + "}";
                return ProbeResult(true, id, "ok", null, data);
            }
            catch (Exception ex) { Debug.LogError("[GGBH01] ui_set error: " + ex); return ProbeResult(false, id, "rejected", "internal_error", null); }
        }

        private static string HandleUiMembers(string id, Dictionary<string, object> args)
        {
            object target; Type targetType; string err;
            if (!ResolveUiTarget(args, out target, out targetType, out err))
                return ProbeResult(false, id, "rejected", err, null);
            string path = MiniJson.Str(args, "path");
            if (!string.IsNullOrEmpty(path))
            {
                List<PathOp> ops = ParsePath(path, out err);
                if (err != null) return ProbeResult(false, id, "rejected", err, null);
                if (!ApplyPathOps(target, targetType, ops, out target, out targetType, out err))
                    return ProbeResult(false, id, "rejected", err, null);
            }
            if (targetType == null) return ProbeResult(false, id, "rejected", "null_type", null);
            StringBuilder sb = new StringBuilder();
            sb.Append("{\"uiType\":").Append(MiniJson.Quote(targetType.Name)).Append(",\"properties\":[");
            bool first = true;
            foreach (PropertyInfo pi in targetType.GetProperties(BindingFlags.Public | BindingFlags.Instance | BindingFlags.Static))
            {
                if (!first) sb.Append(','); first = false;
                sb.Append("{\"name\":").Append(MiniJson.Quote(pi.Name)).Append(",\"type\":").Append(MiniJson.Quote(pi.PropertyType.Name))
                  .Append(",\"canRead\":").Append(pi.CanRead ? "true" : "false").Append(",\"canWrite\":").Append(pi.CanWrite ? "true" : "false").Append('}');
            }
            sb.Append("],\"fields\":[");
            first = true;
            foreach (FieldInfo fi in targetType.GetFields(BindingFlags.Public | BindingFlags.Instance | BindingFlags.Static))
            {
                if (!first) sb.Append(','); first = false;
                sb.Append("{\"name\":").Append(MiniJson.Quote(fi.Name)).Append(",\"type\":").Append(MiniJson.Quote(fi.FieldType.Name)).Append('}');
            }
            sb.Append("],\"methods\":[");
            first = true; int mc = 0;
            foreach (MethodInfo mi in targetType.GetMethods(BindingFlags.Public | BindingFlags.Instance | BindingFlags.Static))
            {
                if (mi.IsSpecialName) continue;
                if (!first) sb.Append(','); first = false;
                sb.Append("{\"name\":").Append(MiniJson.Quote(mi.Name)).Append(",\"static\":").Append(mi.IsStatic ? "true" : "false")
                  .Append(",\"ret\":").Append(MiniJson.Quote(mi.ReturnType.Name)).Append(",\"params\":").Append(MiniJson.Quote(ParamSig(mi.GetParameters()))).Append('}');
                mc++; if (mc >= 300) break;
            }
            sb.Append("]}");
            return ProbeResult(true, id, "ok", null, sb.ToString());
        }

        private static string HandleUiInvoke(string id, Dictionary<string, object> args)
        {
            object target; Type targetType; string err;
            if (!ResolveUiTarget(args, out target, out targetType, out err))
                return ProbeResult(false, id, "rejected", err, null);
            string path = MiniJson.Str(args, "path");
            if (!string.IsNullOrEmpty(path))
            {
                List<PathOp> ops = ParsePath(path, out err);
                if (err != null) return ProbeResult(false, id, "rejected", err, null);
                if (!ApplyPathOps(target, targetType, ops, out target, out targetType, out err))
                    return ProbeResult(false, id, "rejected", err, null);
            }
            string method = MiniJson.Str(args, "method");
            if (string.IsNullOrEmpty(method)) return ProbeResult(false, id, "rejected", "bad_request", null);
            var rawArgs = new List<object>();
            object rawObj;
            if (args.TryGetValue("args", out rawObj) && rawObj is List<object>) rawArgs = (List<object>)rawObj;
            List<object> resolved;
            if (!ResolveRefList(rawArgs, out resolved, out err))
                return ProbeResult(false, id, "rejected", err, null);
            object result; Type rt;
            if (!InvokeMethod(target, targetType, method, resolved, out result, out rt, out err))
                return ProbeResult(false, id, "rejected", "invoke_failed", "{\"error\":" + MiniJson.Quote(err ?? "method_not_found") + "}");
            string data = "{\"ui\":" + MiniJson.Quote(targetType.Name) + ",\"method\":" + MiniJson.Quote(method) + ",\"result\":" + DescribeValue(result, 0) + "}";
            return ProbeResult(true, id, "ok", null, data);
        }

        private static string HandleInvoke(string id, Dictionary<string, object> args)
        {
            string method = MiniJson.Str(args, "method");
            object target;
            Type targetType;
            string error;
            if (!ResolveTarget(args, out target, out targetType, out error))
                return ProbeResult(false, id, "rejected", error, null);
            string path = MiniJson.Str(args, "path");
            if (!string.IsNullOrEmpty(path))
            {
                string perr;
                List<PathOp> ops = ParsePath(path, out perr);
                if (perr != null) return ProbeResult(false, id, "rejected", perr, null);
                if (!ApplyPathOps(target, targetType, ops, out target, out targetType, out perr))
                    return ProbeResult(false, id, "rejected", perr, null);
            }
            if (string.IsNullOrEmpty(method)) return ProbeResult(false, id, "rejected", "bad_request", null);
            var rawArgs = new List<object>();
            object rawObj;
            if (args.TryGetValue("args", out rawObj) && rawObj is List<object>) rawArgs = (List<object>)rawObj;
            List<object> resolvedArgs; string rerr;
            if (!ResolveRefList(rawArgs, out resolvedArgs, out rerr))
                return ProbeResult(false, id, "rejected", rerr, null);
            object result; Type resultType; string ierr;
            if (!InvokeMethod(target, targetType, method, resolvedArgs, out result, out resultType, out ierr))
                return ProbeResult(false, id, "rejected", "invoke_failed", "{\"error\":" + MiniJson.Quote(ierr ?? "method_not_found") + "}");
            string data = "{\"method\":" + MiniJson.Quote(method) + ",\"result\":" + DescribeValue(result, 0) + "}";
            Debug.Log("[GGBH01] invoke " + (targetType != null ? targetType.Name : "?") + "." + method + " ok");
            return ProbeResult(true, id, "ok", null, data);
        }

        private static string HandleGet(string id, Dictionary<string, object> args)
        {
            string path = MiniJson.Str(args, "path");
            object target;
            Type targetType;
            string error;
            if (!ResolveTarget(args, out target, out targetType, out error))
                return ProbeResult(false, id, "rejected", error, null);
            if (string.IsNullOrEmpty(path)) return ProbeResult(false, id, "rejected", "bad_request", null);
            string perr;
            List<PathOp> ops = ParsePath(path, out perr);
            if (perr != null) return ProbeResult(false, id, "rejected", perr, null);
            object cur; Type curType;
            if (!ApplyPathOps(target, targetType, ops, out cur, out curType, out perr))
                return ProbeResult(false, id, "rejected", perr, null);
            string data = "{\"path\":" + MiniJson.Quote(path) + ",\"type\":" + MiniJson.Quote(curType != null ? curType.Name : "null") + ",\"value\":" + DescribeValue(cur, 0) + "}";
            return ProbeResult(true, id, "ok", null, data);
        }

        // ---------- v28：通用路径（支持 .成员 / [索引] / 方法(字面量参数)） ----------
        private sealed class PathOp
        {
            public int Kind;          // 0=成员, 1=索引, 2=方法调用
            public string Name;
            public List<object> Args;
        }

        private static List<object> ParseArgList(string s)
        {
            var list = new List<object>();
            s = (s ?? "").Trim();
            if (s.Length == 0) return list;
            var parts = new List<string>();
            var cur = new StringBuilder();
            bool inStr = false; char quote = '\0'; int depth = 0;
            for (int i = 0; i < s.Length; i++)
            {
                char c = s[i];
                if (inStr) { cur.Append(c); if (c == quote) inStr = false; continue; }
                if (c == '"' || c == '\'') { inStr = true; quote = c; cur.Append(c); continue; }
                if (c == '(' || c == '[' || c == '{') depth++;
                if (c == ')' || c == ']' || c == '}') depth--;
                if (c == ',' && depth == 0) { parts.Add(cur.ToString()); cur.Length = 0; continue; }
                cur.Append(c);
            }
            if (cur.Length > 0) parts.Add(cur.ToString());
            foreach (string raw in parts)
            {
                string t = raw.Trim();
                if (t.Length == 0) continue;
                if (t == "null") { list.Add(null); continue; }
                if (t == "true") { list.Add(true); continue; }
                if (t == "false") { list.Add(false); continue; }
                if ((t.StartsWith("\"") && t.EndsWith("\"")) || (t.StartsWith("'") && t.EndsWith("'")))
                {
                    list.Add(t.Substring(1, t.Length - 2));
                    continue;
                }
                long lv;
                if (long.TryParse(t, System.Globalization.NumberStyles.Integer, System.Globalization.CultureInfo.InvariantCulture, out lv)) { list.Add(lv); continue; }
                double dv;
                if (double.TryParse(t, System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out dv)) { list.Add(dv); continue; }
                list.Add(t);
            }
            return list;
        }

        private static int FindClose(string s, int start, char open, char close)
        {
            int depth = 0; bool inStr = false; char q = '\0';
            for (int i = start; i < s.Length; i++)
            {
                char c = s[i];
                if (inStr) { if (c == q) inStr = false; continue; }
                if (c == '"' || c == '\'') { inStr = true; q = c; continue; }
                if (c == open) depth++;
                else if (c == close) { depth--; if (depth == 0) return i; }
            }
            return -1;
        }

        private static List<PathOp> ParsePath(string path, out string err)
        {
            err = null;
            var ops = new List<PathOp>();
            if (string.IsNullOrEmpty(path)) { err = "empty_path"; return ops; }
            int i = 0, n = path.Length;
            while (i < n)
            {
                char c = path[i];
                if (c == '.') { i++; continue; }
                if (c == '[')
                {
                    int end = FindClose(path, i, '[', ']');
                    if (end < 0) { err = "bad_index"; return ops; }
                    PathOp op = new PathOp(); op.Kind = 1; op.Args = ParseArgList(path.Substring(i + 1, end - i - 1));
                    ops.Add(op); i = end + 1; continue;
                }
                if (c == '(')
                {
                    int end = FindClose(path, i, '(', ')');
                    if (end < 0) { err = "bad_call"; return ops; }
                    if (ops.Count == 0 || ops[ops.Count - 1].Kind != 0) { err = "bad_call"; return ops; }
                    PathOp call = new PathOp(); call.Kind = 2; call.Name = ops[ops.Count - 1].Name; call.Args = ParseArgList(path.Substring(i + 1, end - i - 1));
                    ops.RemoveAt(ops.Count - 1); ops.Add(call);
                    i = end + 1; continue;
                }
                int st = i;
                while (i < n && (char.IsLetterOrDigit(path[i]) || path[i] == '_')) i++;
                if (i == st) { err = "bad_path_at:" + i; return ops; }
                PathOp m = new PathOp(); m.Kind = 0; m.Name = path.Substring(st, i - st);
                ops.Add(m);
            }
            return ops;
        }

        private static bool TryConvertArgs(List<object> rawArgs, ParameterInfo[] ps, out object[] conv)
        {
            conv = new object[ps.Length];
            for (int i = 0; i < ps.Length; i++)
            {
                object v;
                if (i < rawArgs.Count) v = rawArgs[i];
                else
                {
                    try { v = ps[i].DefaultValue; } catch { conv = null; return false; }
                    if (v == null && !ps[i].ParameterType.IsValueType && !ps[i].HasDefaultValue) { conv = null; return false; }
                    if (v is DBNull || v is System.Reflection.Missing) { conv = null; return false; }
                    if (!ps[i].HasDefaultValue && v == null) { conv = null; return false; }
                }
                try { conv[i] = ConvertArg(v, ps[i].ParameterType); }
                catch { conv = null; return false; }
            }
            return true;
        }

        private static bool InvokeMethod(object target, Type targetType, string name, List<object> rawArgs, out object result, out Type resultType, out string err)
        {
            result = null; resultType = null; err = null;
            if (targetType == null) { err = "null_type"; return false; }
            if (rawArgs == null) rawArgs = new List<object>();
            string lastEx = null;
            try
            {
                MethodInfo[] methods = targetType.GetMethods(BindingFlags.Public | BindingFlags.Instance | BindingFlags.Static);
                foreach (MethodInfo mi in methods)
                {
                    if (mi.Name != name) continue;
                    if (target == null && !mi.IsStatic) continue;
                    if (target != null && mi.IsStatic) continue;
                    ParameterInfo[] ps = mi.GetParameters();
                    if (rawArgs.Count > ps.Length) continue;
                    object[] conv;
                    if (!TryConvertArgs(rawArgs, ps, out conv)) continue;
                    try
                    {
                        object r = mi.Invoke(target, conv);
                        result = r; resultType = r != null ? r.GetType() : mi.ReturnType;
                        return true;
                    }
                    catch (Exception ex) { lastEx = ex.InnerException != null ? ex.InnerException.Message : ex.Message; }
                }
            }
            catch (Exception ex) { lastEx = ex.Message; }
            err = lastEx != null ? "invoke_exception:" + lastEx : "method_not_found:" + name;
            return false;
        }

        private static object GetIndexed(object cur, Type curType, List<object> args, out Type outType)
        {
            outType = null;
            if (cur == null || curType == null) return null;
            if (args == null) args = new List<object>();
            try
            {
                foreach (PropertyInfo pi in curType.GetProperties(BindingFlags.Public | BindingFlags.Instance))
                {
                    if (!pi.CanRead) continue;
                    ParameterInfo[] ps = pi.GetIndexParameters();
                    if (ps.Length != args.Count || ps.Length == 0) continue;
                    object[] conv;
                    if (!TryConvertArgs(args, ps, out conv)) continue;
                    try
                    {
                        object v = pi.GetValue(cur, conv);
                        outType = v != null ? v.GetType() : ps[ps.Length - 1].ParameterType;
                        return v;
                    }
                    catch { }
                }
            }
            catch { }
            return null;
        }

        private static bool ApplyPathOps(object start, Type startType, List<PathOp> ops, out object result, out Type resultType, out string err)
        {
            result = start; resultType = startType; err = null;
            object cur = start; Type curType = startType;
            foreach (PathOp op in ops)
            {
                if (cur == null || curType == null) { err = "null_in_path"; return false; }
                try
                {
                    if (op.Kind == 0)
                    {
                        object next = null; bool found = false;
                        try
                        {
                            PropertyInfo pi = curType.GetProperty(op.Name);
                            if (pi != null && pi.CanRead && pi.GetIndexParameters().Length == 0) { next = pi.GetValue(cur, null); found = true; }
                        }
                        catch { }
                        if (!found)
                        {
                            try
                            {
                                FieldInfo fi = curType.GetField(op.Name);
                                if (fi != null) { next = fi.GetValue(cur); found = true; }
                            }
                            catch { }
                        }
                        if (!found) { err = "member_not_found:" + op.Name; return false; }
                        cur = next; curType = next != null ? next.GetType() : null;
                    }
                    else if (op.Kind == 1)
                    {
                        Type nt;
                        object v = GetIndexed(cur, curType, op.Args, out nt);
                        if (v == null && nt == null) { err = "index_failed"; return false; }
                        cur = v; curType = nt;
                    }
                    else
                    {
                        object r; Type rt; string me;
                        if (!InvokeMethod(cur, curType, op.Name, op.Args, out r, out rt, out me)) { err = me; return false; }
                        cur = r; curType = rt;
                    }
                }
                catch (Exception ex) { err = "path_error:" + (ex.InnerException != null ? ex.InnerException.Message : ex.Message); return false; }
            }
            result = cur; resultType = curType;
            return true;
        }

        private static void FindTrackedTasks(out TaskBase curTask, out TaskBase pathTask)
        {
            curTask = null;
            pathTask = null;
            try
            {
                foreach (UIBase ui in AllUiBases())
                {
                    if (ui == null) continue;
                    GameObject go = null;
                    try { go = ui.gameObject; } catch { }
                    if (go == null) continue;
                    UIMapMainTask mt = null;
                    try { mt = ui.TryCast<UIMapMainTask>(); } catch { }
                    if (mt == null)
                    {
                        try
                        {
                            var comps = go.GetComponentsInChildren<UIMapMainTask>(true);
                            if (comps != null && comps.Length > 0) mt = comps[0];
                        }
                        catch { }
                    }
                    if (mt == null) continue;
                    try { curTask = mt.taskCur; } catch { }
                    try { pathTask = mt.taskPath; } catch { }
                    break;
                }
            }
            catch { }
        }

        private static string HandleSceneSnapshot(string id, Dictionary<string, object> args)
        {
            int? rArg = MiniJson.Int(args, "radius");
            int radius = rArg.HasValue ? rArg.Value : 12;
            try
            {
                WorldUnitBase player = CheatOps.Player();
                SceneMap map = FindSceneMap();
                MapWorldMgr world = map != null ? map.world : null;
                if (player == null || world == null)
                    return ProbeResult(false, id, "rejected", "not_in_map", null);
                Vector2Int pp = new Vector2Int(0, 0);
                try { pp = world.playerPoint; } catch { }
                StringBuilder sb = new StringBuilder();
                sb.Append("{\"playerPoint\":{\"x\":").Append(pp.x).Append(",\"y\":").Append(pp.y).Append("},\"radius\":").Append(radius).Append(",\"builds\":[");
                bool first = true;
                int buildTypeCount = 0;
                try
                {
                    var builds = g.world != null && g.world.build != null ? g.world.build.GetBuilds() : null;
                    if (builds != null)
                    {
                        for (int i = 0; i < builds.Count; i++)
                        {
                            MapBuildBase b = builds[i];
                            if (b == null) continue;
                            Vector2Int pt = new Vector2Int(0, 0);
                            try { pt = b.GetOrigiPoint(); } catch { }
                            int dist = Math.Abs(pt.x - pp.x) + Math.Abs(pt.y - pp.y);
                            bool atPoint = false;
                            try
                            {
                                var pts = b.points;
                                if (pts != null)
                                {
                                    for (int j = 0; j < pts.Length; j++)
                                    {
                                        if (pts[j].x == pp.x && pts[j].y == pp.y) { atPoint = true; break; }
                                    }
                                }
                            }
                            catch { }
                            if (!atPoint && dist > radius) continue;
                            buildTypeCount++;
                            if (buildTypeCount > 25) break;
                            if (!first) sb.Append(',');
                            first = false;
                            string nm = "";
                            try { nm = b.name ?? ""; } catch { }
                            string btn = "?";
                            try { btn = b.GetType().Name; } catch { }
                            sb.Append("{\"name\":").Append(MiniJson.Quote(nm))
                              .Append(",\"type\":").Append(MiniJson.Quote(btn))
                              .Append(",\"x\":").Append(pt.x).Append(",\"y\":").Append(pt.y)
                              .Append(",\"dist\":").Append(dist)
                              .Append(",\"atPlayerPoint\":").Append(atPoint ? "true" : "false")
                              .Append(",\"openPoints\":[");
                            try
                            {
                                var ops = b.GetOpenBuildPoints();
                                if (ops != null)
                                {
                                    for (int j = 0; j < ops.Length && j < 8; j++)
                                    {
                                        if (j > 0) sb.Append(',');
                                        sb.Append("{\"x\":").Append(ops[j].x).Append(",\"y\":").Append(ops[j].y).Append('}');
                                    }
                                }
                            }
                            catch { }
                            sb.Append("],\"subs\":[");
                            try
                            {
                                var subs = b.allBuildSub;
                                if (subs != null)
                                {
                                    bool sFirst = true;
                                    foreach (var kv in subs)
                                    {
                                        if (!sFirst) sb.Append(',');
                                        sFirst = false;
                                        sb.Append(SubBrief(kv.Value));
                                    }
                                }
                            }
                            catch { }
                            sb.Append("]}");
                        }
                    }
                }
                catch (Exception ex) { Debug.LogError("[GGBH01] scene builds error: " + ex); }
                sb.Append("],\"buildAtPoint\":");
                try
                {
                    MapBuildBase at = g.world.build.GetBuild(pp);
                    if (at == null) sb.Append("null");
                    else
                    {
                        string nm2 = "";
                        try { nm2 = at.name ?? ""; } catch { }
                        string bt2 = "?";
                        try { bt2 = at.GetType().Name; } catch { }
                        sb.Append("{\"name\":").Append(MiniJson.Quote(nm2)).Append(",\"type\":").Append(MiniJson.Quote(bt2)).Append('}');
                    }
                }
                catch { sb.Append("null"); }
                sb.Append(",\"units\":[");
                bool uFirst = true;
                int uCount = 0;
                try
                {
                    var units = g.world.unit.GetUnit(pp, radius, false);
                    if (units != null)
                    {
                        for (int i = 0; i < units.Count && uCount < 30; i++)
                        {
                            WorldUnitBase u = units[i];
                            if (u == null || u == player) continue;
                            Vector2Int up = new Vector2Int(0, 0);
                            try { if (u.data != null && u.data.unitData != null) up = u.data.unitData.GetPoint(); } catch { }
                            int ud = Math.Abs(up.x - pp.x) + Math.Abs(up.y - pp.y);
                            if (ud > radius) continue;
                            uCount++;
                            if (!uFirst) sb.Append(',');
                            uFirst = false;
                            sb.Append(UnitJson(u, player));
                        }
                    }
                }
                catch { }
                sb.Append("],\"trackedTask\":");
                TaskBase curT, pathT;
                FindTrackedTasks(out curT, out pathT);
                if (curT == null && pathT == null) sb.Append("null");
                else sb.Append("{\"cur\":").Append(curT != null ? TaskJson(curT, curT, pathT) : "null").Append(",\"path\":").Append(pathT != null ? TaskJson(pathT, curT, pathT) : "null").Append('}');
                sb.Append('}');
                return ProbeResult(true, id, "ok", null, sb.ToString());
            }
            catch (Exception ex) { Debug.LogError("[GGBH01] scene_snapshot error: " + ex); return ProbeResult(false, id, "rejected", "internal_error", null); }
        }
    }
}
