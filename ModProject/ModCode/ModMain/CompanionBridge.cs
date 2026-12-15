using System;
using System.Collections.Generic;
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
                if (type == "chat") return HandleChat(id, args);
                if (type == "dialogue_state") return HandleDialogueState(id);
                if (type == "dialogue_next") return HandleDialogueNext(id);
                if (type == "dialogue_option") return HandleDialogueOption(id, args);
                if (type == "dialogue_close") return HandleDialogueClose(id);
                if (type == "use_item") return HandleUseItem(id, args);
                if (type == "give_item") return HandleGiveItem(id, args);
                if (type == "add_money") return HandleAddMoney(id, args);
                if (type == "path_check") return HandlePathCheck(id, args);
                if (type == "set_hp") return HandleSetHp(id, args);
                if (type == "god") return HandleGod(id);
                if (type == "enter_build") return HandleEnterBuild(id, args);
                if (type == "close_all_ui") return HandleCloseAllUI(id);
                if (type == "battle_start") return HandleBattleStart(id, args);
                if (type == "battle_exit") return HandleBattleExit(id);
                if (type == "battle_end") return HandleBattleEnd(id, args);
                if (type == "battle_skill") return HandleBattleSkill(id, args);
                if (type == "attack") return HandleAttack(id, args);
                if (type == "battle_diag") return HandleBattleDiag(id);
                if (type == "ui_list") return HandleUiList(id);
                if (type == "ui_click_text") return HandleUiClickText(id, args);
                if (type == "ui_snapshot") return HandleUiSnapshot(id);
                if (type == "ui_click") return HandleUiClick(id, args);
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
                UnitActionPropUse act;
                if (!string.IsNullOrEmpty(soleID))
                {
                    act = new UnitActionPropUse(soleID);
                }
                else if (propsID.HasValue)
                {
                    Il2CppSystem.Collections.Generic.List<DataProps.PropsData> list = player.data.unitData.propData.GetProps(propsID.Value);
                    if (list == null || list.Count == 0) return ProbeResult(false, id, "rejected", "item_not_found", null);
                    act = new UnitActionPropUse(list[0]);
                }
                else return ProbeResult(false, id, "rejected", "bad_request", null);
                act.Init(player);
                int pre = player.IsCreateAction(act, false);
                int rc = player.CreateAction(act, true);
                Debug.Log("[GGBH01] use_item propsID=" + propsID + " soleID=" + soleID + " IsCreate=" + pre + " CreateAction=" + rc);
                string data = "{\"isCreate\":" + pre + ",\"createAction\":" + rc + "}";
                return ProbeResult(rc == 0, id, rc == 0 ? "ok" : "rejected", rc == 0 ? null : "create_action_failed", data);
            }
            catch (Exception ex) { Debug.LogError("[GGBH01] use_item error: " + ex); return ProbeResult(false, id, "rejected", "internal_error", null); }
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
                    sb.Append("{\"type\":").Append(MiniJson.Quote(tn))
                      .Append(",\"uiType\":").Append(MiniJson.Quote(ut))
                      .Append(",\"active\":").Append(active ? "true" : "false")
                      .Append(",\"texts\":[").Append(CollectTexts(go, 8)).Append("]}");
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

        private static string ElementText(GameObject go)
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
                      .Append(",\"texts\":[").Append(CollectTexts(go, 12)).Append("]")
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
                    sb.Append("]}");
                    if (total >= 300) break;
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
                }
                return ProbeResult(false, id, "rejected", "element_not_found", null);
            }
            catch (Exception ex) { Debug.LogError("[GGBH01] ui_click error: " + ex); return ProbeResult(false, id, "rejected", "internal_error", null); }
        }
    }
}
