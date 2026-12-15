#!/usr/bin/env python
"""自动进《鬼谷八荒》调试脚本:启动游戏 -> 点进存档 -> 确认模组桥接 -> 发移动指令验证。

设计:点击坐标一律用相对坐标(0~1,相对游戏窗口),不写死屏幕像素;可在
--clicks 里覆盖,不用改代码。每一步都截图存到 debug_shots/<时间戳>/ 供复盘。

用法(在 companion 目录):
  uv run python debug_game.py probe                 # 只启动+周期截图,不点任何东西(拿菜单坐标用)
  uv run python debug_game.py run                   # 默认点击序列进存档 -> 发 move_to(f)
  uv run python debug_game.py run --dx 3 --dy 0     # 目标改为玩家坐标 + (dx,dy)
  uv run python debug_game.py enter                 # 只进档+确认桥接状态,不发移动
  uv run python debug_game.py move --dx -3 --dy 2   # 游戏已在世界里时跳过启动/点击直接发指令
  uv run python debug_game.py run --clicks 0.5,0.55:5,0.5,0.65:8   # 覆盖点击序列 "x,y:等待秒;..."

中途安全退出:F9(pynput 全局监听) 或把鼠标甩到屏幕左上角(pyautogui failsafe)。
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import httpx
import pyautogui
from pynput import keyboard, mouse

pyautogui.FAILSAFE = True
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

DEFAULT_EXE = Path(r"G:\game\Tale of Immortal 1.2.104.259\guigubahuang.exe")
BRIDGE = "http://127.0.0.1:18765"
PLAYER_LOG = Path.home() / "AppData" / "LocalLow" / "guigugame" / "guigubahuang" / "Player.log"
SHOTS_DIR = Path(__file__).resolve().parent.parent / "debug_shots"
TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"

# 全自动 flow(模板匹配):公告确定(可选) -> 模组 -> 制作模组 -> 编辑 -> 进入游戏调试 -> 是 -> 进入八荒 -> 第一个存档
FLOW_STEPS = [
    ("announcement_ok", True, 20),   # 冷启动公告;没有就跳过(optional, timeout)
    ("mod_menu", False, 30),
    ("make_mod", False, 30),
    ("edit_btn", False, 30),
    ("enter_debug", False, 30),
    ("yes_btn", False, 30),
    ("enter_game", False, 30),
    ("first_save", False, 30),
]

# 默认点击序列:(名称, 窗口相对x, 相对y, 点击后等待秒)。第一次跑先用 probe 看图再调这里。
DEFAULT_CLICKS = [
    # 启动后先弹【公告】，底部中央“确定”按钮(实测截图 2026-12-15)
    ("announcement_ok", 0.503, 0.883, 3),
    # 关闭公告后主菜单左侧“进入游戏”(need probe 截图复核)
    ("enter_game", 0.091, 0.589, 5),
    ("pick_save", 0.500, 0.500, 8),
]

abort_flag = {"on": False}


def _on_key(key):
    if key == keyboard.Key.f9:
        abort_flag["on"] = True


keyboard.Listener(on_press=_on_key, daemon=True).start()
pynput_mouse = mouse.Controller()


def log(msg: str) -> None:
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def check_abort(stage: str) -> None:
    if abort_flag["on"]:
        raise SystemExit(f"用户按 F9 中止于 {stage}")


class Session:
    def __init__(self, exe: Path, run_dir: Path):
        self.exe = exe
        self.dir = run_dir
        self.proc = None
        self.w, self.h = pyautogui.size()
        self.win = (0, 0, self.w, self.h)

    # ---- 截图 ----
    def shot(self, name: str) -> Path:
        p = self.dir / f"{name}.png"
        pyautogui.screenshot(str(p))
        log(f"截图 {p.name}")
        return p

    # ---- 窗口 ----
    def _windows_for_pid(self, pid: int):
        user32 = ctypes.windll.user32
        found = []

        def cb(hwnd, _):
            p = ctypes.c_ulong()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
            if p.value == pid and user32.IsWindowVisible(hwnd):
                found.append(hwnd)
            return True

        user32.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)(cb), 0)
        return found

    def refresh_win(self) -> bool:
        if not self.proc:
            return False
        hwnds = self._windows_for_pid(self.proc.pid)
        if not hwnds:
            return False
        rect = ctypes.wintypes.RECT()  # type: ignore[attr-defined]
        ctypes.windll.user32.GetWindowRect(hwnds[0], ctypes.byref(rect))
        self.win = (rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top)
        return True

    def find_existing(self) -> bool:
        """--no-launch 时按进程名 guigubahuang 找已运行游戏的窗口并记录其 pid/rect。"""
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        found = []

        def cb(hwnd, _):
            if not user32.IsWindowVisible(hwnd):
                return True
            pid = ctypes.c_ulong()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if not pid.value:
                return True
            handle = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
            if not handle:
                return True
            buf = ctypes.create_unicode_buffer(512)
            size = ctypes.c_ulong(512)
            ok = kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size))
            kernel32.CloseHandle(handle)
            if ok and "guigubahuang" in buf.value.lower():
                found.append((hwnd, pid.value))
            return True

        user32.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)(cb), 0)
        if not found:
            return False

        class _P:
            pid = found[0][1]

            def poll(self):
                return None

        self.proc = _P()  # type: ignore[assignment]
        return self.refresh_win()

    def activate(self) -> None:
        hwnds = self._windows_for_pid(self.proc.pid) if self.proc else []
        if hwnds:
            ctypes.windll.user32.SetForegroundWindow(hwnds[0])
        pynput_mouse.position = (self.win[0] + self.win[2] // 2, self.win[1] + self.win[3] // 2)

    # ---- 桥接 ----
    def state(self, since: int = 0):
        try:
            r = httpx.get(f"{BRIDGE}/state", params={"since": since}, timeout=3)
            return r.json()
        except Exception:
            return None

    def in_map(self) -> bool:
        s = self.state()
        st = (s or {}).get("state") or {}
        return bool(st.get("inWorld") and st.get("inMap"))

    # ---- 动作 ----
    def click_rel(self, rx: float, ry: float, name: str) -> None:
        x, y = self.win[0] + int(self.win[2] * rx), self.win[1] + int(self.win[3] * ry)
        log(f"点击 {name} 相对({rx:.2f},{ry:.2f}) -> 屏幕({x},{y}) [pynput]")
        pynput_mouse.position = (x, y)
        time.sleep(0.3)
        pynput_mouse.press(mouse.Button.left)
        time.sleep(0.12)
        pynput_mouse.release(mouse.Button.left)

    def find_template(self, name: str, timeout_s: int, threshold: float = 0.82):
        """轮询截图做模板匹配(cv2,gray),找到返回屏幕中心坐标,超时返回 None。"""
        import cv2
        import numpy as np

        tpl_path = TEMPLATES_DIR / f"{name}.png"
        if not tpl_path.exists():
            log(f"模板不存在: {tpl_path}")
            return None
        tpl = cv2.imread(str(tpl_path), cv2.IMREAD_GRAYSCALE)
        if tpl is None:
            log(f"模板读不到: {tpl_path}")
            return None
        deadline = time.time() + timeout_s
        best = 0.0
        while time.time() < deadline:
            check_abort(name)
            img = pyautogui.screenshot()
            arr = np.asarray(img.convert("L"))
            res = cv2.matchTemplate(arr, tpl, cv2.TM_CCOEFF_NORMED)
            _, mx, _, loc = cv2.minMaxLoc(res)
            best = max(best, float(mx))
            if mx >= threshold:
                cx, cy = loc[0] + tpl.shape[1] // 2, loc[1] + tpl.shape[0] // 2
                log(f"模板 {name}: score={mx:.3f} 中心=({cx},{cy})")
                return (cx, cy)
            time.sleep(1)
        log(f"模板 {name} 超时未出现(best={best:.3f})")
        return None

    def click_template(self, name: str, timeout_s: int) -> bool:
        pos = self.find_template(name, timeout_s)
        if pos is None:
            return False
        log(f"点击模板 {name} @ {pos} [pynput]")
        pynput_mouse.position = pos
        time.sleep(0.3)
        pynput_mouse.press(mouse.Button.left)
        time.sleep(0.12)
        pynput_mouse.release(mouse.Button.left)
        return True

    def launch(self, wait_s: int = 25) -> None:
        if self.proc and self.proc.poll() is None:
            log("游戏已在运行,复用现有进程")
            return
        log(f"启动 {self.exe} (cwd={self.exe.parent})")
        self.proc = subprocess.Popen([str(self.exe)], cwd=str(self.exe.parent))
        deadline = time.time() + wait_s
        while time.time() < deadline:
            check_abort("launch")
            if self.refresh_win():
                self.activate()
                break
            time.sleep(1)
        time.sleep(5)
        self.refresh_win()
        log(f"窗口 rect={self.win}")
        self.shot("01_launched")

    def probe(self, seconds: int) -> None:
        t0 = time.time()
        i = 0
        while time.time() - t0 < seconds:
            check_abort("probe")
            self.refresh_win()
            self.shot(f"probe_{i:02d}")
            i += 1
            time.sleep(5)
        log(f"probe 结束,截图在 {self.dir}")

    def enter_world(self, clicks) -> bool:
        """依次点击(每步后探桥接),一旦进地图立即停。"""
        for idx, (name, rx, ry, wait) in enumerate(clicks, 1):
            check_abort(name)
            if self.in_map():
                log("已在地图中,跳过剩余点击")
                return True
            self.refresh_win()
            self.shot(f"02_before_{idx}_{name}")
            self.click_rel(rx, ry, name)
            # 等待期间轮询桥接,进了地图就截图停
            for _ in range(max(1, int(wait))):
                time.sleep(1)
                if self.in_map():
                    self.shot(f"03_inmap_after_{name}")
                    log(f"点击 {name} 后进入地图")
                    return True
            self.shot(f"02_after_{idx}_{name}")
        # 点击完再探一段:读档可能慢
        for _ in range(30):
            check_abort("wait_load")
            if self.in_map():
                self.shot("03_inmap_final")
                return True
            time.sleep(1)
        return False

    def move_test(self, dx: int, dy: int, watch_s: int = 30) -> int:
        s = self.state()
        if not s:
            log("桥接无响应:模组没起来?看 Player.log 的 Mod v9 loaded 行")
            return 2
        st = s["state"]
        player = st.get("player") or {}
        mp = st.get("map") or {}
        log(f"状态 scene={st.get('scene')} player=({player.get('x')},{player.get('y')}) "
            f"map={mp} movement={st.get('movement')} blocking={st.get('uiBlocking')}")
        if not (st.get("inMap") and player):
            log("还没进地图,不能发移动")
            return 2
        # 刚读档时 IsCanMove 还有瞬态阻挡,先等界面阻挡解除(最多等 30 秒)
        wait_deadline = time.time() + 30
        while st.get("uiBlocking") and time.time() < wait_deadline:
            check_abort("wait_unblocked")
            time.sleep(1)
            s2 = self.state()
            if s2:
                s, st = s2, s2["state"]
                player = st.get("player") or {}
                mp = st.get("map") or {}
        log(f"阻挡解除确认: uiBlocking={st.get('uiBlocking')} player=({player.get('x')},{player.get('y')})")
        tx = max(0, min(int(player["x"]) + dx, int(mp.get("width", 10**9)) - 1))
        ty = max(0, min(int(player["y"]) + dy, int(mp.get("height", 10**9)) - 1))
        cmd_id = f"debug-{int(time.time())}"
        body = {"id": cmd_id, "type": "move_to", "args": {"x": tx, "y": ty}}
        log(f"发指令 {body} (来源坐标 {(player['x'], player['y'])})")
        r = httpx.post(f"{BRIDGE}/command", json=body, timeout=5)
        log(f"桥接回执 {r.status_code} {r.text[:200]}")
        if not r.json().get("ok"):
            self.shot("04_move_rejected")
            return 3
        since = int(s.get("seq") or 0)
        t0 = time.time()
        result = None
        while time.time() - t0 < watch_s:
            check_abort("watch_move")
            cur = self.state(since)
            if cur:
                since = int(cur.get("seq") or since)
                for ev in cur.get("events") or []:
                    log(f"事件 #{ev.get('seq')} {ev.get('type')} {ev.get('data')}")
                    if ev.get("type") in ("arrived", "move_failed"):
                        result = ev.get("type")
                st2 = cur["state"]
                mv = st2.get("movement") or {}
                pl = st2.get("player") or {}
                log(f"  位置=({pl.get('x')},{pl.get('y')}) movement.status={mv.get('status')}")
                if result:
                    break
            time.sleep(1)
        self.shot("05_move_done")
        tail_log()
        if result == "arrived":
            log("✅ 到达:v9 双击 SelectPosi 修复有效")
            return 0
        if result == "move_failed":
            log("❌ 移动失败(看上面事件 error)——下一步试 SelectPosi+MovePlayerPosi 组合")
            return 4
        log("                                   超时未收到到达/失败事件(玩家可能在走但状态机没报)")
        return 5


def tail_log(n: int = 25) -> None:
    if not PLAYER_LOG.exists():
        log(f"Player.log 不存在: {PLAYER_LOG}")
        return
    lines = [l for l in PLAYER_LOG.read_text(errors="replace").splitlines() if "[GGBH01]" in l]
    log("--- Player.log [GGBH01] 最近 ---")
    for l in lines[-n:]:
        log("  " + l.strip())


def parse_clicks(text: str):
    out = []
    for i, part in enumerate(text.split(";")):
        part = part.strip()
        if not part:
            continue
        coord, _, wait = part.partition(":")
        x, y = coord.split(",")
        out.append((f"click{i+1}", float(x), float(y), float(wait or 3)))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mode", choices=["probe", "enter", "move", "run", "click", "shot", "flow"], nargs="?", default="run")
    ap.add_argument("--exe", type=Path, default=DEFAULT_EXE)
    ap.add_argument("--dx", type=int, default=3, help="移动目标 = 玩家x + dx")
    ap.add_argument("--dy", type=int, default=0, help="移动目标 = 玩家y + dy")
    ap.add_argument("--probe-seconds", type=int, default=30)
    ap.add_argument("--watch", type=int, default=30, help="发指令后观察秒数")
    ap.add_argument("--clicks", help='覆盖点击序列,如 "0.5,0.55:5;0.5,0.65:8"(相对坐标:等待秒)')
    ap.add_argument("--no-launch", action="store_true", help="不启动游戏(游戏已开着时用,窗口按已有进程找)")
    args = ap.parse_args()

    run_dir = SHOTS_DIR / datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir.mkdir(parents=True, exist_ok=True)
    session = Session(args.exe, run_dir)
    log(f"屏幕={session.w}x{session.h} 截图目录={run_dir}")

    if args.mode == "move":
        # 找已运行游戏的窗口(按进程名枚举不到 pid 就用全屏相对坐标)
        rc = session.move_test(args.dx, args.dy, args.watch)
        print(f"RESULT rc={rc}")
        return rc

    if args.no_launch:
        if session.find_existing():
            log(f"--no-launch:接上已运行游戏 pid={session.proc.pid} 窗口rect={session.win}")
            session.activate()
        else:
            log("--no-launch 未找到游戏窗口,相对坐标退化为按全屏算")
    else:
        session.launch()

    if args.mode == "probe":
        session.probe(args.probe_seconds)
        return 0

    if args.mode == "shot":
        time.sleep(1)
        session.shot("shot_now")
        return 0

    if args.mode == "click":
        # 单步点击(相对坐标 --clicks 只取第一个),点击后截图即退。逐步走流程存模板用。
        clicks = parse_clicks(args.clicks) if args.clicks else DEFAULT_CLICKS
        name, rx, ry, wait = clicks[0]
        session.refresh_win()
        session.shot("click_before")
        session.click_rel(rx, ry, name)
        for _ in range(max(1, int(wait))):
            check_abort("click_wait")
            time.sleep(1)
            if session.in_map():
                log("点击后已进地图")
                break
        session.shot("click_after")
        return 0

    if args.mode == "flow":
        session.refresh_win()
        session.activate()
        for i, (tname, optional, timeout) in enumerate(FLOW_STEPS, 1):
            check_abort(tname)
            if session.in_map():
                log("已在地图中,跳过剩余 flow 步骤")
                break
            session.shot(f"flow_{i:02d}_before_{tname}")
            if not session.click_template(tname, timeout):
                if optional:
                    log(f"可选步骤 {tname} 未出现,跳过")
                    continue
                session.shot("99_flow_failed")
                tail_log()
                log(f"❌ flow 卡在 {tname}:看截图或重裁 templates/{tname}.png")
                return 7
            time.sleep(2)
            session.shot(f"flow_{i:02d}_after_{tname}")
        for _ in range(60):
            check_abort("flow_wait_load")
            if session.in_map():
                break
            time.sleep(1)
        if not session.in_map():
            session.shot("99_not_in_map")
            tail_log()
            log("❌ flow 走完仍未进地图")
            return 6
        session.shot("06_in_map")
        s = session.state()
        log(f"进地图后状态: {json.dumps((s or {}).get('state'), ensure_ascii=False)[:300]}")
        tail_log(10)
        return session.move_test(args.dx, args.dy, args.watch)

    clicks = parse_clicks(args.clicks) if args.clicks else DEFAULT_CLICKS
    log(f"点击序列: {clicks}")
    if not session.enter_world(clicks):
        session.shot("99_not_in_map")
        tail_log()
        log("❌ 未进地图:看截图调 --clicks(先用 probe 模式看菜单画面定坐标),或告诉我截图路径")
        return 6

    s = session.state()
    log(f"进地图后状态: {json.dumps((s or {}).get('state'), ensure_ascii=False)[:300]}")
    tail_log(10)
    if args.mode == "enter":
        print("RESULT rc=0 (已进地图+桥接正常)")
        return 0
    return session.move_test(args.dx, args.dy, args.watch)


if __name__ == "__main__":
    sys.exit(main())
