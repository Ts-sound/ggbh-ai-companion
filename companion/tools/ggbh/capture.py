"""WGC（Windows Graphics Capture）按窗口截图。

直接用 Windows Graphics Capture API 抓取游戏窗口画面：不受前台/遮挡影响，
也不用把游戏窗口切到前台。依赖 windows-capture（uv pip install windows-capture）。
"""
from __future__ import annotations

import threading
from pathlib import Path

from .bridge import COMPANION_ROOT


def wgc_shot(name: str = "wgc_shot", window_name: str = "guigubahuang", timeout: float = 8.0):
    """抓取一帧游戏窗口画面保存到 debug_shots/<name>.png；失败返回 None。"""
    from windows_capture import WindowsCapture

    out = Path(COMPANION_ROOT) / "debug_shots" / f"{name}.png"
    done = threading.Event()
    err: list[str] = []
    meta: dict = {}
    cap = WindowsCapture(cursor_capture=False, draw_border=False, window_name=window_name)

    @cap.event
    def on_frame_arrived(frame, control):
        try:
            meta["w"] = frame.width
            meta["h"] = frame.height
            frame.save_as_image(str(out))
        except Exception as ex:  # noqa: BLE001
            err.append(str(ex))
        finally:
            try:
                control.stop()
            except Exception:  # noqa: BLE001
                pass
            done.set()

    @cap.event
    def on_closed():
        done.set()

    t = threading.Thread(target=cap.start, daemon=True)
    t.start()
    if not done.wait(timeout):
        err.append(f"timeout {timeout}s waiting for a frame")
    if err:
        print("wgc error:", "; ".join(err))
        return None
    print("wgc shot", out, f"{meta.get('w')}x{meta.get('h')}")
    return out


def _game_hwnd(window_name: str = "guigubahuang"):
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
        ok = kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(sz))
        kernel32.CloseHandle(h)
        if ok and window_name.lower() in buf.value.lower():
            found.append(hwnd)
        return True

    user32.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)(cb), 0)
    return found[0] if found else None


def wgc_click(fx: int, fy: int, frame_w: int = 0, frame_h: int = 0, window_name: str = "guigubahuang"):
    """按 WGC 帧坐标真实点击游戏窗口：先 WGC 抓一帧拿尺寸和窗口矩形，换算屏幕坐标，切前台后 pyautogui 点击，再还原前台。"""
    import ctypes

    if not frame_w or not frame_h:
        from PIL import Image
        out = wgc_shot("_wgc_probe", window_name=window_name)
        if not out:
            return False
        with Image.open(out) as im:
            frame_w, frame_h = im.size

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:  # noqa: BLE001
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:  # noqa: BLE001
            pass

    user32 = ctypes.windll.user32
    hwnd = _game_hwnd(window_name)
    if not hwnd:
        print("game window not found")
        return False

    class RECT(ctypes.Structure):
        _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long), ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

    r = RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    ww, wh = r.right - r.left, r.bottom - r.top
    sx = int(r.left + fx * ww / frame_w)
    sy = int(r.top + fy * wh / frame_h)
    print(f"wgc frame {frame_w}x{frame_h} -> window {ww}x{wh}@({r.left},{r.top}) -> screen ({sx},{sy})")

    prev_fg = user32.GetForegroundWindow()
    user32.ShowWindow(hwnd, 9)
    user32.keybd_event(0x12, 0, 0, 0)
    user32.keybd_event(0x12, 0, 2, 0)
    import time
    time.sleep(0.05)
    user32.SetForegroundWindow(hwnd)
    user32.BringWindowToTop(hwnd)
    time.sleep(0.5)
    import pyautogui
    pyautogui.click(sx, sy)
    time.sleep(0.4)
    if prev_fg:
        try:
            user32.SetForegroundWindow(prev_fg)
        except Exception:  # noqa: BLE001
            pass
    print("clicked", sx, sy)
    return True

