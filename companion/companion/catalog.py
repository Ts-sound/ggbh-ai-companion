# -*- coding: utf-8 -*-
"""封闭动作目录：每个动作 = afford(何时可用) + validate + run(确定性桥接序列)。

铁律：run 内部一律先读屏再操作（ui_snapshot/dialogue_state 现读），绝不盲点；
只组合 v31 冻结的既有桥接命令，不改 mod。
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field

from . import memory

E_INVALID_ARG = "E_INVALID_ARG"
E_PRECONDITION = "E_PRECONDITION"
E_NOT_FOUND = "E_NOT_FOUND"
E_BLOCKED_UI = "E_BLOCKED_UI"
E_DIALOGUE_ACTIVE = "E_DIALOGUE_ACTIVE"
E_BATTLE_ACTIVE = "E_BATTLE_ACTIVE"
E_TIMEOUT_MAIN = "E_TIMEOUT_MAIN"
E_BRIDGE_DOWN = "E_BRIDGE_DOWN"
E_STEP_FAILED = "E_STEP_FAILED"
E_RATE_LIMIT = "E_RATE_LIMIT"
E_FORBIDDEN = "E_FORBIDDEN"


@dataclass
class ActionResult:
    ok: bool
    code: str = ""
    msg: str = ""
    data: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        d = {"ok": self.ok, "code": self.code, "msg": self.msg}
        d.update(self.data)
        return d


def ok(**data) -> ActionResult:
    return ActionResult(True, data=data)


def err(code: str, msg: str, **data) -> ActionResult:
    return ActionResult(False, code=code, msg=msg, data=data)


def is_cmd_ok(r) -> bool:
    if not isinstance(r, dict):
        return False
    if r.get("error") == "bridge_down":
        return False
    return bool(r.get("ok")) or r.get("status") in ("ok", "accepted", "clicked")


def _down(r) -> bool:
    return isinstance(r, dict) and r.get("error") == "bridge_down"


class Ctx:
    def __init__(self, bridge, ob: dict, pb: dict):
        self.bridge = bridge
        self.ob = ob
        self.pb = pb
        self.view = ob.get("view") or {}


# ---------------- 读屏助手 ----------------
def snap_uis(bridge) -> list:
    return (bridge.cmd("ui_snapshot").get("data") or {}).get("uis") or []


def dialogue(bridge) -> dict:
    return bridge.cmd("dialogue_state").get("data") or {}


def active_names_from(uil: list) -> list:
    return [(u.get("uiName") or u.get("type") or "") for u in uil if u.get("active")]


def ui_key(n) -> str:
    """归一化 UI 名（UIPropSelect / PropSelect 同义）。"""
    return (n or "").removeprefix("UI")


def active_ui_names(bridge) -> list:
    ul = (bridge.cmd("ui_list").get("data") or {}).get("uis") or []
    return active_names_from(ul)


def _match(e: dict, text_exact=None, text_has=None, path_has=None, kind=None) -> bool:
    t = (e.get("text") or "").replace(" ", "")
    if text_exact is not None and t != text_exact:
        return False
    if text_has is not None and text_has not in t:
        return False
    if path_has is not None and path_has not in (e.get("path") or ""):
        return False
    if kind is not None and e.get("kind") != kind:
        return False
    return True


def find_in(uis: list, require_active: bool = True, **kw):
    for u in uis:
        for e in u.get("elements") or []:
            if require_active and not (e.get("active") and e.get("interactable")):
                continue
            if _match(e, **kw):
                return u, e
    return None, None


def find_now(bridge, **kw):
    return find_in(snap_uis(bridge), **kw)


def click(bridge, u: dict, e: dict, wait: float = 1.2) -> dict:
    r = bridge.cmd("ui_click", {"uiType": u.get("type"), "path": e.get("path"),
                                "text": e.get("text"), "kind": e.get("kind")})
    time.sleep(wait)
    return r


def click_btn(bridge, wait: float = 1.2, **kw):
    u, e = find_now(bridge, **kw)
    if not e:
        return None
    return click(bridge, u, e, wait)


def close_reward(bridge) -> bool:
    u, e = find_now(bridge, text_exact="确定", kind="button")
    if e:
        click(bridge, u, e, 0.9)
        return True
    return False


def upgrade_ui_active(uil: list) -> bool:
    return any(ui_key(n).startswith("UpGrade") for n in active_names_from(uil))


def focus_game() -> bool:
    """把游戏窗口切到前台（键盘 J/ESC 必须前台才生效；失焦时游戏会自动开暂停菜单）。"""
    try:
        import ctypes
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        found = []

        def cb(hwnd, _):
            if not user32.IsWindowVisible(hwnd):
                return True
            pid = ctypes.c_ulong()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            h = kernel32.OpenProcess(0x1000, False, pid.value)
            if not h:
                return True
            buf = ctypes.create_unicode_buffer(512)
            sz = ctypes.c_ulong(512)
            ok2 = kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(sz))
            kernel32.CloseHandle(h)
            if ok2 and "guigubahuang" in buf.value.lower():
                found.append(hwnd)
            return True

        user32.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)(cb), 0)
        if found:
            user32.ShowWindow(found[0], 9)
            user32.keybd_event(0x12, 0, 0, 0)
            user32.keybd_event(0x12, 0, 2, 0)
            time.sleep(0.05)
            user32.SetForegroundWindow(found[0])
            time.sleep(0.3)
            return True
    except Exception:
        return False
    return False


def game_menu_open(bridge) -> bool:
    return any("GameMemu" in (n or "") for n in active_ui_names(bridge))


# ---------------- 动作基类 ----------------
class Action:
    name = ""
    desc = ""

    def afford(self, ctx: Ctx):
        return None

    def validate(self, args: dict):
        return None

    def run(self, ctx: Ctx, args: dict) -> ActionResult:
        raise NotImplementedError


class AddExp(Action):
    name = "add_exp"
    desc = "加修为：exp=要加的修为总量（1000 的倍数，1000~10000；每 1000 调一次 CheatOps.AddExp 加值法），自动关奖励弹窗"

    @staticmethod
    def _times(args) -> int | None:
        """兼容两种直觉：exp/n=总量(1000 倍数) 或 次数(1..10)。"""
        v = args.get("exp", args.get("n", 1))
        if isinstance(v, bool) or not isinstance(v, int) or v <= 0:
            return None
        if v >= 1000:
            return v // 1000 if v % 1000 == 0 and v // 1000 <= 10 else None
        if 1 <= v <= 10:
            return v
        return None

    def afford(self, ctx):
        b = ctx.ob["raw"].get("battle") or {}
        d = ctx.ob["raw"].get("dialogue") or {}
        if b.get("isBattle") or d.get("active"):
            return None
        xw = ctx.view.get("xiuwei")
        if not xw:
            return None  # 修为读不到：先 open_upgrade（按 J）读出 a/b
        if xw[0] >= xw[1]:
            return None
        n = max(1, math.ceil((xw[1] - xw[0]) / 1000))
        return {"action": self.name, "args": {"exp": min(n, 10) * 1000},
                "why": f"修为未满 {xw[0]}/{xw[1]}，差 {xw[1] - xw[0]}"}

    def validate(self, args):
        if self._times(args) is None:
            return "exp 需为修为总量（1000 的倍数，1000~10000；也可填次数 1..10）"
        return None

    def run(self, ctx, args):
        n = self._times(args)
        if n is None:
            return err(E_INVALID_ARG, "exp 参数无效")
        for _ in range(n):
            r = ctx.bridge.cmd("invoke", {"targetKind": "static", "typeName": "CheatOps",
                                           "method": "AddExp", "args": [1000]})
            if not is_cmd_ok(r):
                return err(E_BRIDGE_DOWN if _down(r) else E_STEP_FAILED,
                           f"AddExp 失败: {r.get('error') or r.get('message')}")
            time.sleep(1.0)
            for _ in range(2):
                if not close_reward(ctx.bridge):
                    break
        return ok(added=n * 1000)


class Go(Action):
    name = "go"
    desc = "走到地图格子并等待到达"

    def afford(self, ctx):
        st = ctx.ob["raw"].get("state") or {}
        b = ctx.ob["raw"].get("battle") or {}
        d = ctx.ob["raw"].get("dialogue") or {}
        if not st.get("inMap") or st.get("uiBlocking") or b.get("isBattle") or d.get("active"):
            return None
        q = ctx.view.get("quest") or {}
        pl = st.get("player") or {}
        dest = q.get("dest")
        if dest and (dest[0] != pl.get("x") or dest[1] != pl.get("y")):
            return {"action": self.name, "args": {"x": dest[0], "y": dest[1]},
                    "why": f"任务「{q.get('title')}」目的地 ({dest[0]},{dest[1]})"}
        return None

    def validate(self, args):
        x, y = args.get("x"), args.get("y")
        if isinstance(x, bool) or isinstance(y, bool) or not isinstance(x, int) or not isinstance(y, int):
            return "x/y 需整数"
        return None

    def run(self, ctx, args):
        x, y = int(args["x"]), int(args["y"])
        st = ctx.ob["raw"].get("state") or {}
        mp = st.get("map") or {}
        if mp.get("width") and not (0 <= x < mp["width"] and 0 <= y < mp["height"]):
            return err(E_INVALID_ARG, f"坐标越界 {mp.get('width')}x{mp.get('height')}")
        ctx.bridge.cmd("path_check", {"x": x, "y": y})
        time.sleep(1.0)
        mv = ctx.bridge.cmd("move_to", {"x": x, "y": y})
        if _down(mv):
            return err(E_BRIDGE_DOWN, "桥接断开")
        if not is_cmd_ok(mv):
            return err(E_STEP_FAILED, f"move_to 拒绝: {mv.get('error') or mv.get('message')}")
        for _ in range(60):
            time.sleep(1)
            s = ctx.bridge.state()
            m = s.get("movement") or {}
            if m.get("status") == "arrived":
                return ok(status="arrived")
            if m.get("status") == "failed":
                return err(E_STEP_FAILED, "移动失败")
        return err(E_TIMEOUT_MAIN, "60s 未到达")


class Advance(Action):
    name = "advance"
    desc = "推进对话/剧情：按偏好点选项或确定/继续/离开按钮（内部最多 6 轮）"
    KEYWORDS = ("确定", "继续", "前往", "调查", "进入")

    def afford(self, ctx):
        d = ctx.ob["raw"].get("dialogue") or {}
        if d.get("active"):
            return {"action": self.name, "args": {}, "why": "对话进行中"}
        for kw in ("确定", "继续", "离开"):
            _, e = find_in(ctx.ob["raw"].get("uis") or [], text_exact=kw, kind="button")
            if e:
                return {"action": self.name, "args": {}, "why": f"有「{kw}」按钮"}
        return None

    def run(self, ctx, args):
        rounds = 0
        for _ in range(6):
            d = dialogue(ctx.bridge)
            if d.get("active"):
                vis = d.get("visibleTexts") or []
                if vis:
                    hit = None
                    for kw in self.KEYWORDS:
                        for j, t in enumerate(vis):
                            if kw in t:
                                hit = (j, t)
                                break
                        if hit:
                            break
                    if not hit:
                        return ok(rounds=rounds, note="有选项待选择，用 pick_option")
                    ctx.bridge.cmd("dialogue_option", {"index": hit[0]})
                    rounds += 1
                    time.sleep(1.6)
                    continue
                u, e = find_now(ctx.bridge, path_has="G:btnNext")
                if not e:
                    return ok(rounds=rounds, note="对话无选项无 btnNext")
                click(ctx.bridge, u, e, 1.4)
                rounds += 1
                continue
            clicked = False
            for kw in ("确定", "继续", "离开"):
                u, e = find_now(ctx.bridge, text_exact=kw, kind="button")
                if e:
                    click(ctx.bridge, u, e, 1.4)
                    rounds += 1
                    clicked = True
                    break
            if not clicked:
                break
        return ok(rounds=rounds)


class PickOption(Action):
    name = "pick_option"
    desc = "选择对话选项（index 从 0 开始）"

    def afford(self, ctx):
        d = ctx.ob["raw"].get("dialogue") or {}
        vis = d.get("visibleTexts") or []
        if d.get("active") and vis:
            return {"action": self.name, "args": {"index": 0}, "why": f"选项: {vis[:6]}"}
        return None

    def validate(self, args):
        i = args.get("index", 0)
        if isinstance(i, bool) or not isinstance(i, int) or i < 0:
            return "index 需非负整数"
        return None

    def run(self, ctx, args):
        d = dialogue(ctx.bridge)
        vis = d.get("visibleTexts") or []
        i = int(args.get("index", 0))
        if not d.get("active") or i >= len(vis):
            return err(E_PRECONDITION, "对话未激活或 index 越界")
        r = ctx.bridge.cmd("dialogue_option", {"index": i})
        time.sleep(1.5)
        if not is_cmd_ok(r):
            return err(E_STEP_FAILED, str(r.get("error")))
        return ok(chosen=vis[i])


class ConfirmPopup(Action):
    name = "confirm_popup"
    desc = "处理弹窗：「本月时间不足」点是；奖励面板点确定"

    def afford(self, ctx):
        uis = ctx.ob["raw"].get("uis") or []
        _, e = find_in(uis, text_exact="是", path_has="G:imgBg/G:btn1")
        if e:
            return {"action": self.name, "args": {}, "why": "「本月时间不足」弹窗"}
        names = active_names_from(ctx.ob["raw"].get("ui_list") or [])
        if any(ui_key(n).startswith("GetReward") for n in names):
            return {"action": self.name, "args": {}, "why": "奖励面板待确认"}
        return None

    def run(self, ctx, args):
        u, e = find_now(ctx.bridge, text_exact="是", path_has="G:imgBg/G:btn1")
        if e:
            click(ctx.bridge, u, e, 1.5)
            return ok(clicked="是")
        if close_reward(ctx.bridge):
            return ok(clicked="确定")
        return err(E_NOT_FOUND, "没有可确认弹窗")


class CompleteStuckQuest(Action):
    name = "complete_stuck_quest"
    desc = "调试存档死档修复：对 allTask[0] 调 TaskComplete（仅限「击杀树妖」卡死任务）"

    def afford(self, ctx):
        q = ctx.view.get("quest") or {}
        if "树妖" in str(q.get("title") or ""):
            return {"action": self.name, "args": {}, "why": "「击杀树妖」是调试死档任务，需推进"}
        return None

    def run(self, ctx, args):
        r = ctx.bridge.cmd("invoke", {"targetKind": "player", "path": "allTask[0]",
                                      "method": "TaskComplete"})
        if not is_cmd_ok(r):
            return err(E_BRIDGE_DOWN if _down(r) else E_STEP_FAILED,
                       f"TaskComplete 失败: {r.get('error') or r.get('message')}")
        time.sleep(2.0)
        qs = (ctx.bridge.cmd("probe_quests").get("data") or {}).get("quests") or []
        return ok(quests=[q.get("confName") for q in qs])


class SubmitQuestItem(Action):
    name = "submit_quest_item"
    desc = "交付任务物品：点「给予材料」→UIPropSelect 结构化选择(soleID)→确认"

    def afford(self, ctx):
        _, e = find_in(ctx.ob["raw"].get("uis") or [], text_exact="给予材料", kind="button")
        if e:
            return {"action": self.name, "args": {}, "why": "有「给予材料」面板"}
        names = active_names_from(ctx.ob["raw"].get("ui_list") or [])
        if any(ui_key(n).startswith("PropSelect") for n in names):
            return {"action": self.name, "args": {}, "why": "选择道具界面待交付"}
        return None

    def validate(self, args):
        pid = args.get("propsID")
        if pid is not None and (isinstance(pid, bool) or not isinstance(pid, int) or pid <= 0):
            return "propsID 需正整数"
        return None

    def run(self, ctx, args):
        names = active_ui_names(ctx.bridge)
        if not any(ui_key(n).startswith("PropSelect") for n in names):
            r = click_btn(ctx.bridge, text_exact="给予材料", kind="button", wait=1.6)
            if r is None:
                return err(E_NOT_FOUND, "没有「给予材料」面板")
            if not is_cmd_ok(r):
                return err(E_STEP_FAILED, "点击给予材料失败")
        props_id = int(args.get("propsID") or 5041015)
        bag = ctx.bridge.cmd("probe_bag").get("data") or {}
        sole = None
        for p in (bag.get("allProps") or []):
            if p.get("propsID") == props_id:
                sole = p.get("soleID")
                break
        if not sole:
            return err(E_NOT_FOUND, f"背包没有 propsID={props_id} 的任务物品")
        ref = {"__ref": {"targetKind": "player",
                         "path": f'data.unitData.propData.GetProps("{sole}")'}}
        r = ctx.bridge.cmd("ui_invoke", {"ui": "UIPropSelect", "method": "AddSelectProps", "args": [ref]})
        if not is_cmd_ok(r):
            return err(E_STEP_FAILED, "AddSelectProps 失败")
        ctx.bridge.cmd("ui_invoke", {"ui": "UIPropSelect", "method": "UpdateUI"})
        time.sleep(0.8)
        g = ctx.bridge.cmd("ui_get", {"ui": "UIPropSelect", "path": "isSelectOK"})
        gd = g.get("data")
        if not (gd if isinstance(gd, bool) else g.get("ok")):
            return err(E_PRECONDITION, "isSelectOK=false，选择未生效")
        r = ctx.bridge.cmd("ui_invoke", {"ui": "UIPropSelect", "method": "OnOKClick"})
        if not is_cmd_ok(r):
            return err(E_STEP_FAILED, "OnOKClick 失败")
        time.sleep(2.0)
        closed = 0
        for _ in range(5):
            d = dialogue(ctx.bridge)
            if d.get("active"):
                vis = d.get("visibleTexts") or []
                if vis:
                    break
                u, e = find_now(ctx.bridge, path_has="G:btnNext")
                if e:
                    click(ctx.bridge, u, e, 1.2)
                    closed += 1
                    continue
                break
            u, e = find_now(ctx.bridge, text_exact="确定", kind="button")
            if e:
                click(ctx.bridge, u, e, 1.4)
                closed += 1
                continue
            break
        return ok(soleID=sole, closed=closed)


class AddMaterials(Action):
    name = "add_materials"
    desc = "把材料/丹药加入背包（ids 数组，各 1 个）"

    def afford(self, ctx):
        b = ctx.ob["raw"].get("battle") or {}
        if b.get("isBattle"):
            return None
        return {"action": self.name, "args": {"ids": []}, "why": "加入任务/突破所需材料（按提示）"}

    def validate(self, args):
        ids = args.get("ids")
        if not isinstance(ids, list) or not ids:
            return "ids 需非空数组"
        for i in ids:
            if isinstance(i, bool) or not isinstance(i, int):
                return "ids 元素需整数"
        return None

    def run(self, ctx, args):
        added = []
        for pid in args["ids"]:
            r = ctx.bridge.cmd("add_item", {"propsID": int(pid), "count": 1})
            if _down(r):
                return err(E_BRIDGE_DOWN, "桥接断开")
            if is_cmd_ok(r):
                added.append(pid)
            time.sleep(0.3)
        if not added:
            return err(E_STEP_FAILED, "没有物品加入成功")
        return ok(added=added)


class UsePill(Action):
    name = "use_pill"
    desc = "服用丹药：背包没有就先加，再 use_item（丹药不走选择界面）"

    def afford(self, ctx):
        b = ctx.ob["raw"].get("battle") or {}
        if b.get("isBattle"):
            return None
        return {"action": self.name, "args": {"propsID": 0}, "why": "按提示服用丹药（突破小境界）"}

    def validate(self, args):
        pid = args.get("propsID")
        if isinstance(pid, bool) or not isinstance(pid, int) or pid <= 0:
            return "propsID 需正整数"
        return None

    def run(self, ctx, args):
        pid = int(args["propsID"])
        bag = ctx.bridge.cmd("probe_bag").get("data") or {}
        have = any((p.get("propsID") == pid) for p in (bag.get("allProps") or []))
        if not have:
            r = ctx.bridge.cmd("add_item", {"propsID": pid, "count": 1})
            if not is_cmd_ok(r):
                return err(E_STEP_FAILED, "add_item 失败")
            time.sleep(0.5)
        r = ctx.bridge.cmd("use_item", {"propsID": pid})
        if not is_cmd_ok(r):
            return err(E_STEP_FAILED, f"use_item 失败 {r.get('error')}")
        time.sleep(1.6)
        close_reward(ctx.bridge)
        return ok(used=pid)


class SearchItem(Action):
    name = "search_item"
    desc = "按名字搜物品，返回 propsID 列表"

    def afford(self, ctx):
        return {"action": self.name, "args": {"name": ""}, "why": "查物品 ID（材料/丹药）"}

    def validate(self, args):
        n = args.get("name")
        if not isinstance(n, str) or not n.strip():
            return "name 需非空字符串"
        return None

    def run(self, ctx, args):
        r = ctx.bridge.cmd("find_item", {"name": str(args["name"]).strip()})
        d = r.get("data")
        if isinstance(d, list):
            items = d
        else:
            items = (d or {}).get("props") or (d or {}).get("items") or (d or {}).get("allProps") or []
        out = [{"propsID": p.get("propsID"), "name": p.get("name")} for p in items][:8]
        if not out:
            return err(E_NOT_FOUND, "没有匹配物品", items=[])
        return ok(items=out)


class OpenUpgrade(Action):
    name = "open_upgrade"
    desc = "读修为+开突破：聚焦游戏→关暂停菜单→按 J 开面板读修为 a/b；满则点修为按钮，未满只报数值"

    def afford(self, ctx):
        st = ctx.ob["raw"].get("state") or {}
        b = ctx.ob["raw"].get("battle") or {}
        d = ctx.ob["raw"].get("dialogue") or {}
        if b.get("isBattle") or d.get("active"):
            return None
        if not (st.get("inMap") or st.get("inWorld")):
            return None
        return {"action": self.name, "args": {}, "why": "打开突破界面"}

    def _xiuwei_btn(self, bridge):
        for u in snap_uis(bridge):
            for e in u.get("elements") or []:
                t = (e.get("text") or "").replace(" ", "")
                if t.startswith("修为：") or t.startswith("修为:"):
                    if e.get("active") and e.get("interactable"):
                        return u, e
        return None, None

    def run(self, ctx, args):
        focus_game()
        if game_menu_open(ctx.bridge):
            try:
                import pyautogui
                pyautogui.press("esc")
                time.sleep(1.2)
            except Exception as exc:  # noqa: BLE001
                return err(E_STEP_FAILED, f"关暂停菜单失败: {exc}")
        u, e = self._xiuwei_btn(ctx.bridge)
        if not e:
            try:
                import pyautogui
                pyautogui.press("j")
                time.sleep(1.8)
            except Exception as exc:  # noqa: BLE001
                return err(E_STEP_FAILED, f"按 J 失败: {exc}")
            u, e = self._xiuwei_btn(ctx.bridge)
        if not e:
            return err(E_NOT_FOUND, "按 J 后仍找不到修为按钮（面板没开？）")
        t = (e.get("text") or "").replace(" ", "")
        try:
            ab = t.replace("修为：", "").replace("修为:", "").split("/")
            a, b = int(ab[0]), int(ab[1])
        except Exception:
            return err(E_STEP_FAILED, f"修为文本解析失败: {t!r}")
        if a < b:
            return ok(xiuwei=[a, b], opened=False, note=f"修为 {a}/{b} 未满，先 add_exp")
        r = click(ctx.bridge, u, e, 2.0)
        if not is_cmd_ok(r):
            return err(E_STEP_FAILED, "点击修为按钮失败")
        return ok(xiuwei=[a, b], opened=True, opened_uis=active_ui_names(ctx.bridge))


class SelectMethod(Action):
    name = "select_method"
    desc = "在突破界面选择突破方式（如 天道筑基/结晶/金丹）"

    def afford(self, ctx):
        if upgrade_ui_active(ctx.ob["raw"].get("ui_list") or []):
            return {"action": self.name, "args": {"method": ""}, "why": "选择突破方式（用界面文本）"}
        return None

    def validate(self, args):
        m = args.get("method")
        if not isinstance(m, str) or not m.strip():
            return "method 需非空字符串"
        return None

    def run(self, ctx, args):
        u, e = find_now(ctx.bridge, text_has=str(args["method"]).strip(), kind="toggle")
        if not e:
            return err(E_NOT_FOUND, f"没有方式 toggle: {args['method']}")
        r = click(ctx.bridge, u, e, 1.2)
        if not is_cmd_ok(r):
            return err(E_STEP_FAILED, "点击方式失败")
        return ok(chosen=args["method"])


class QuickFill(Action):
    name = "quick_fill"
    desc = "突破界面「快速放入」突破材料与天材地宝"

    def afford(self, ctx):
        if upgrade_ui_active(ctx.ob["raw"].get("ui_list") or []):
            return {"action": self.name, "args": {}, "why": "快速放入材料"}
        return None

    def run(self, ctx, args):
        clicked = []
        for ph in ("G:btnAddRequire", "G:btnAddRarity"):
            u, e = find_now(ctx.bridge, path_has=ph, kind="button")
            if e:
                r = click(ctx.bridge, u, e, 0.9)
                if is_cmd_ok(r):
                    clicked.append(ph)
        if not clicked:
            return err(E_NOT_FOUND, "没有快速放入按钮")
        return ok(clicked=clicked)


class DoBreakthrough(Action):
    name = "do_breakthrough"
    desc = "点突破界面的 ButtonUpGrade 开始突破"

    def afford(self, ctx):
        _, e = find_in(ctx.ob["raw"].get("uis") or [], path_has="ButtonUpGrade", kind="button")
        if e:
            return {"action": self.name, "args": {}, "why": "突破按钮可用"}
        return None

    def run(self, ctx, args):
        u, e = find_now(ctx.bridge, path_has="ButtonUpGrade", kind="button")
        if not e:
            return err(E_NOT_FOUND, "ButtonUpGrade 不可用")
        r = click(ctx.bridge, u, e, 2.5)
        if not is_cmd_ok(r):
            return err(E_STEP_FAILED, "点击突破失败")
        return ok(opened=active_ui_names(ctx.bridge))


class BattleSurvive(Action):
    name = "battle_survive"
    desc = "天劫/战斗：点「与天劫殊死一搏」与「开始战斗」，技能轮换撑倒计时，战斗后点概况确定"

    def afford(self, ctx):
        b = ctx.ob["raw"].get("battle") or {}
        if b.get("isBattle"):
            return {"action": self.name, "args": {}, "why": "战斗进行中，撑倒计时"}
        _, e = find_in(ctx.ob["raw"].get("uis") or [], text_has="殊死一搏")
        if e:
            return {"action": self.name, "args": {}, "why": "天劫剧情：与天劫殊死一搏"}
        return None

    def run(self, ctx, args):
        click_btn(ctx.bridge, text_has="殊死一搏", wait=2.5)
        click_btn(ctx.bridge, text_exact="开始战斗", wait=1.5)
        rounds = 0
        ended = False
        for i in range(110):
            ctx.bridge.cmd("battle_skill", {"type": 1 if i % 2 == 0 else 2})
            rounds += 1
            time.sleep(0.45)
            if i % 4 == 3:
                d = ctx.bridge.cmd("battle_diag").get("data") or {}
                if not d.get("isBattle"):
                    ended = True
                    break
        if not ended:
            return err(E_TIMEOUT_MAIN, "战斗 50s 未结束")
        time.sleep(1.5)
        closed = 0
        for _ in range(8):
            names = active_ui_names(ctx.bridge)
            if any(ui_key(n).startswith("UpGradeAttr") for n in names):
                break
            clicked = False
            for kw in ("确定", "离开"):
                u, e = find_now(ctx.bridge, text_exact=kw, kind="button")
                if e:
                    click(ctx.bridge, u, e, 1.4)
                    closed += 1
                    clicked = True
                    break
            if not clicked:
                break
        return ok(rounds=rounds, closed=closed)


class SelectFate(Action):
    name = "select_fate"
    desc = "选择逆天改命气运并确认（choice 用界面文本，如 血祭入门）"

    def afford(self, ctx):
        names = active_names_from(ctx.ob["raw"].get("ui_list") or [])
        if any(ui_key(n).startswith("UpGradeAttr") for n in names):
            toggles = []
            for u in ctx.ob["raw"].get("uis") or []:
                for e in u.get("elements") or []:
                    if e.get("active") and e.get("interactable") and e.get("kind") == "toggle" and e.get("text"):
                        toggles.append(str(e["text"])[:12])
            return {"action": self.name, "args": {"choice": ""},
                    "why": "选择气运：" + "/".join(toggles[:8])}
        return None

    def validate(self, args):
        c = args.get("choice")
        if not isinstance(c, str) or not c.strip():
            return "choice 需气运名"
        return None

    def run(self, ctx, args):
        choice = str(args["choice"]).strip()
        u, e = find_now(ctx.bridge, text_has=choice, kind="toggle")
        if not e:
            return err(E_NOT_FOUND, f"没有气运 toggle: {choice}")
        click(ctx.bridge, u, e, 1.2)
        u2, e2 = find_now(ctx.bridge, path_has="G:goOK/G:btnOK", kind="button")
        if e2:
            click(ctx.bridge, u2, e2, 1.6)
        return ok(chosen=choice)


class CloseTip(Action):
    name = "close_tip"
    desc = "关闭说明/奖励面板（FateFeatureTip、GetReward：点确定）"

    def afford(self, ctx):
        names = active_names_from(ctx.ob["raw"].get("ui_list") or [])
        if any(ui_key(n).startswith(("FateFeatureTip", "GetReward")) for n in names):
            return {"action": self.name, "args": {}, "why": "有说明/奖励面板待关闭"}
        return None

    def run(self, ctx, args):
        closed = 0
        for _ in range(5):
            names = active_ui_names(ctx.bridge)
            if not any(ui_key(n).startswith(("FateFeatureTip", "GetReward")) for n in names):
                break
            u, e = find_now(ctx.bridge, text_exact="确定", kind="button")
            if not e:
                break
            click(ctx.bridge, u, e, 1.2)
            closed += 1
        return ok(closed=closed)


class CloseUI(Action):
    name = "close_ui"
    desc = "关闭全部阻挡 UI（close_all_ui）"

    def afford(self, ctx):
        st = ctx.ob["raw"].get("state") or {}
        if st.get("uiBlocking"):
            return {"action": self.name, "args": {}, "why": "有 UI 阻挡"}
        return None

    def run(self, ctx, args):
        r = ctx.bridge.cmd("close_all_ui")
        time.sleep(1.0)
        if game_menu_open(ctx.bridge):
            focus_game()
            try:
                import pyautogui
                pyautogui.press("esc")
                time.sleep(1.0)
            except Exception:
                pass
            return ok(via="esc")
        return ok() if is_cmd_ok(r) else err(E_STEP_FAILED, "close_all_ui 失败")


class SaveGame(Action):
    name = "save_game"
    desc = "ESC 菜单保存游戏"

    def afford(self, ctx):
        st = ctx.ob["raw"].get("state") or {}
        if st.get("inMap") and not st.get("uiBlocking"):
            return {"action": self.name, "args": {}, "why": "保存游戏"}
        return None

    def run(self, ctx, args):
        focus_game()
        try:
            import pyautogui
            pyautogui.press("esc")
            time.sleep(2.0)
        except Exception as exc:  # noqa: BLE001
            return err(E_STEP_FAILED, f"按 ESC 失败: {exc}")
        u, e = find_now(ctx.bridge, path_has="G:btnSave")
        if not e:
            return err(E_NOT_FOUND, "没找到保存按钮")
        r = click(ctx.bridge, u, e, 1.5)
        try:
            import pyautogui
            pyautogui.press("esc")
            time.sleep(1.0)
        except Exception:
            pass
        return ok() if is_cmd_ok(r) else err(E_STEP_FAILED, "保存点击失败")


class StopMove(Action):
    name = "stop_move"
    desc = "停止当前移动"

    def afford(self, ctx):
        m = (ctx.ob["raw"].get("state") or {}).get("movement") or {}
        if m.get("active"):
            return {"action": self.name, "args": {}, "why": "停止移动"}
        return None

    def run(self, ctx, args):
        r = ctx.bridge.cmd("stop")
        return ok() if is_cmd_ok(r) else err(E_STEP_FAILED, "stop 失败")


class Wait(Action):
    name = "wait"
    desc = "等待若干秒（1..30）"

    def afford(self, ctx):
        return {"action": self.name, "args": {"sec": 2}, "why": "等待游戏状态变化"}

    def validate(self, args):
        s = args.get("sec", 2)
        if isinstance(s, bool) or not isinstance(s, int) or not (1 <= s <= 30):
            return "sec 需 1..30 整数"
        return None

    def run(self, ctx, args):
        time.sleep(int(args.get("sec", 2)))
        return ok(sec=int(args.get("sec", 2)))


class Lookup(Action):
    name = "lookup"
    desc = "查 playbook 知识（丹药ID/材料/坑/任务链）"

    def afford(self, ctx):
        return {"action": self.name, "args": {"q": ""}, "why": "查知识库"}

    def validate(self, args):
        q = args.get("q")
        if not isinstance(q, str) or not q.strip():
            return "q 需非空字符串"
        return None

    def run(self, ctx, args):
        q = str(args["q"]).strip()
        hits = []

        def walk(node, path):
            if len(hits) >= 6:
                return
            if isinstance(node, dict):
                for k, v in node.items():
                    if q in str(k):
                        hits.append(f"{path}{k}: {str(v)[:120]}")
                    walk(v, f"{path}{k}.")
            elif isinstance(node, list):
                for i, v in enumerate(node):
                    if q in str(v):
                        hits.append(f"{path}{i}: {v}")
                    walk(v, f"{path}{i}.")

        walk(ctx.pb, "")
        hits.extend(f"[记忆] {h}" for h in memory.recall(q))
        if not hits:
            return err(E_NOT_FOUND, f"知识库没有 {q!r}")
        return ok(hits=hits[:8])


class Remember(Action):
    name = "remember"
    desc = "把发现的知识记进本地备忘录（材料ID/丹药品级/气运选择/经验），跨会话保留"

    def afford(self, ctx):
        return {"action": self.name, "args": {"key": "", "value": ""},
                "why": "记录探索发现（下次直接复用）"}

    def validate(self, args):
        k, v = args.get("key"), args.get("value")
        if not isinstance(k, str) or not k.strip() or not isinstance(v, str) or not v.strip():
            return "key/value 需非空字符串"
        return None

    def run(self, ctx, args):
        memory.remember(args["key"].strip(), args["value"].strip(), source="model")
        return ok(key=args["key"], value=args["value"])


ORDER = ["complete_stuck_quest", "go", "advance", "pick_option", "submit_quest_item",
         "confirm_popup", "add_exp", "use_pill", "add_materials", "open_upgrade",
         "select_method", "quick_fill", "do_breakthrough", "battle_survive", "select_fate",
         "close_tip", "close_ui", "save_game", "stop_move", "search_item", "lookup",
         "remember", "wait"]


def build_catalog() -> dict:
    acts = [AddExp(), Go(), Advance(), PickOption(), ConfirmPopup(), CompleteStuckQuest(),
            SubmitQuestItem(), AddMaterials(), UsePill(), SearchItem(), OpenUpgrade(),
            SelectMethod(), QuickFill(), DoBreakthrough(), BattleSurvive(), SelectFate(),
            CloseTip(), CloseUI(), SaveGame(), StopMove(), Wait(), Lookup()]
    acts.append(Remember())
    return {a.name: a for a in acts}


CATALOG = build_catalog()


def affordances(ctx: Ctx) -> list:
    out = []
    for name in ORDER:
        a = CATALOG.get(name)
        if not a:
            continue
        try:
            r = a.afford(ctx)
        except Exception:
            r = None
        if r:
            out.append(r)
    return out


def execute(ctx: Ctx, name: str, args: dict) -> ActionResult:
    a = CATALOG.get(name)
    if not a:
        return err(E_INVALID_ARG, f"未知动作 {name}")
    if not isinstance(args, dict):
        return err(E_INVALID_ARG, "args 需对象")
    msg = a.validate(args)
    if msg:
        return err(E_INVALID_ARG, msg)
    try:
        return a.run(ctx, args)
    except Exception as exc:  # noqa: BLE001
        return err(E_STEP_FAILED, f"{type(exc).__name__}: {exc}")
