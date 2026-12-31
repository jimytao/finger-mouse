"""检查手势变成了正确的操作。发出的真实按键会被拦下，不会动到桌面。
运行：.venv\\Scripts\\python.exe test_control.py"""
import ctypes
import threading
import time
import unittest
from ctypes import wintypes

import control as c
import gestures as g

TAP_TAB = [("down", c.TAB), ("up", c.TAB)]
BACK_TAB = [("down", c.SHIFT), *TAP_TAB, ("up", c.SHIFT)]


SHORTCUTS = [("down", c.WIN), ("down", c.D), ("up", c.D), ("up", c.WIN),
             ("down", c.WIN), ("down", c.H), ("up", c.H), ("up", c.WIN), ("down", c.MEDIA_PLAY), ("up", c.MEDIA_PLAY)]


class Mapping(unittest.TestCase):
    def setUp(self):
        self.sent = []
        self.ctl = c.Controller(lambda *a: self.sent.extend(a))
        self.ctl.turn(True)

    def test_off_by_default(self):
        ctl = c.Controller(lambda *a: self.sent.extend(a))
        ctl.handle(0, [(g.DESKTOP, 0.0), (g.SCROLL, (1.0, 1.0))], False)
        self.assertEqual(self.sent, [])

    def test_scroll_follows_hand_and_keeps_remainder(self):
        for i in range(100):
            self.ctl.handle(i / 30, [(g.SCROLL, (0.0, -0.0101))], False)
        self.assertTrue(all(kind == "wheel" and v < 0 for kind, v in self.sent))
        self.assertAlmostEqual(sum(v for _, v in self.sent), -1.01 * c.SCROLL_GAIN, delta=1.5)

    def test_sideways_scroll_follows_hand(self):
        """手往右，内容也往右，也就是视野往左：横向滚轮是负数。"""
        for i in range(100):
            self.ctl.handle(i / 30, [(g.SCROLL, (0.0101, 0.0))], False)
        self.assertTrue(all(kind == "hwheel" and v < 0 for kind, v in self.sent))
        self.assertAlmostEqual(sum(v for _, v in self.sent), -1.01 * c.SCROLL_GAIN, delta=1.5)

    def test_slanted_scroll_sends_both(self):
        self.ctl.handle(0, [(g.SCROLL, (-0.25, 0.5))], False)
        self.assertEqual(self.sent, [("wheel", 360), ("hwheel", 180)])

    def test_letting_go_picks_window(self):
        self.ctl.handle(0, [(g.NEXT_WINDOW, 0.0)], True)
        self.ctl.handle(.1, [], False)
        self.assertEqual(self.sent, [("down", c.ALT), *TAP_TAB])
        self.ctl.handle(.2, [], False)
        self.assertEqual(self.sent[-1], ("up", c.ALT))

    def test_several_swipes_then_timeout(self):
        self.ctl.handle(0, [(g.NEXT_WINDOW, 0.0)], True)
        self.ctl.handle(1, [(g.NEXT_WINDOW, 0.0)], True)
        self.ctl.handle(2, [(g.PREV_WINDOW, 0.0)], True)
        self.ctl.handle(3.4, [], True)
        self.assertEqual(self.sent, [("down", c.ALT), *TAP_TAB, *TAP_TAB, *BACK_TAB])
        self.ctl.handle(3.6, [], True)
        self.assertEqual(self.sent[-1], ("up", c.ALT))

    def test_alt_is_always_released(self):
        for finish in (lambda: self.ctl.turn(False), lambda: self.ctl.handle(.1, [(g.STOP, 0.0)], True)):
            self.setUp()
            self.ctl.handle(0, [(g.NEXT_WINDOW, 0.0)], True)
            finish()
            self.assertEqual(self.sent.count(("down", c.ALT)), self.sent.count(("up", c.ALT)))

    def test_zoom_is_ctrl_wheel_and_adds_up(self):
        for _ in range(10):
            self.ctl.handle(0, [(g.ZOOM, c.ZOOM_STEP / 4)], False)
        one = [("down", c.CTRL), ("wheel", 120), ("up", c.CTRL)]
        self.assertEqual(self.sent, one * 2)
        self.sent.clear()
        self.ctl.handle(1, [(g.ZOOM, -c.ZOOM_STEP * 2.6)], False)
        self.assertEqual(self.sent, [("down", c.CTRL), ("wheel", -120), ("wheel", -120), ("up", c.CTRL)])

    def test_shortcuts(self):
        self.ctl.handle(0, [(g.DESKTOP, 0.0), (g.VOICE, 0.0), (g.PLAY, 0.0)], True)
        self.assertEqual(self.sent, SHORTCUTS)


class Pointer(unittest.TestCase):
    def setUp(self):
        self.sent, self.pos = [], (700, 400)
        self.ctl = c.Controller(self.take, lambda: self.pos)
        self.ctl.turn(True)

    def take(self, *actions):
        self.sent += actions
        for kind, value in actions:
            if kind == "move":
                self.pos = tuple(round(v) for v in value)

    def test_slow_moves_add_up(self):
        for i in range(100):
            self.ctl.handle(i / 30, [(g.MOVE, (.001, -.0005, .1))], False)
        want = .1 * c.AIM_SLOW * c.user32.GetSystemMetrics(0)
        self.assertAlmostEqual(self.pos[0] - 700, want, delta=1.5)
        self.assertAlmostEqual(self.pos[1] - 400, -want / 2, delta=1.5)

    def test_faster_goes_further_and_stays_on_screen(self):
        self.assertGreater(c.aim_gain(4), 4 * c.aim_gain(.2))
        self.ctl.handle(0, [(g.MOVE, (50, 50, 9))], False)
        left, top, w, h = c.screen()
        self.assertEqual(self.pos, (left + w - 1, top + h - 1))

    def test_continues_from_real_mouse(self):
        self.ctl.handle(0, [(g.MOVE, (.1, 0, .1))], False)
        self.pos = (200, 200)
        self.ctl.handle(1, [(g.MOVE, (.001, 0, .1))], False)
        self.assertLess(self.pos[0], 205)

    def test_goes_back_to_before_the_thumb_moved(self):
        for i in range(10):
            self.ctl.handle(i / 30, [(g.MOVE, (.02, 0, .1))], False)
            if i == 5:
                aimed = self.pos
        self.ctl.handle(.34, [(g.HOLD, 5.5 / 30)], False)
        self.assertEqual(self.pos, aimed)
        self.pos = (100, 100)                # 用户自己动了真鼠标，就不要拉回去
        self.ctl.handle(.5, [(g.HOLD, .2)], False)
        self.assertEqual(self.pos, (100, 100))

    def test_click(self):
        self.ctl.handle(0, [(g.CLICK, 0.0)], False)
        self.assertEqual(self.sent, [("click", 0)])


class MouseHook(ctypes.Structure):
    _fields_ = [("pt", wintypes.POINT), ("mouseData", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", c.ULONG_PTR)]


class KeyHook(ctypes.Structure):
    _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", c.ULONG_PTR)]


class RealInput(unittest.TestCase):
    """真的发给 Windows，但在到达任何程序之前，只拦下带本程序记号的事件。"""

    def test_windows_receives_the_right_input(self):
        u = ctypes.WinDLL("user32", use_last_error=True)
        proc = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
        u.SetWindowsHookExW.argtypes = [ctypes.c_int, proc, wintypes.HINSTANCE, wintypes.DWORD]
        u.SetWindowsHookExW.restype = wintypes.HHOOK
        u.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
        u.CallNextHookEx.restype = ctypes.c_ssize_t
        u.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
        got, ready, hooks = [], threading.Event(), []

        @proc
        def mouse(code, msg, lparam):
            e = ctypes.cast(lparam, ctypes.POINTER(MouseHook)).contents
            if code >= 0 and e.dwExtraInfo == c.MARK:
                wheel = {0x20A: "wheel", 0x20E: "hwheel"}.get(msg)
                got.append((wheel, ctypes.c_short(e.mouseData >> 16).value) if wheel else ("mouse", msg))
                return 1
            return u.CallNextHookEx(None, code, msg, lparam)

        @proc
        def keys(code, msg, lparam):
            e = ctypes.cast(lparam, ctypes.POINTER(KeyHook)).contents
            if code >= 0 and e.dwExtraInfo == c.MARK:
                vk = {0xA0: c.SHIFT, 0xA2: c.CTRL, 0xA4: c.ALT}.get(e.vkCode, e.vkCode)
                got.append(("up" if e.flags & 0x80 else "down", vk))
                return 1
            return u.CallNextHookEx(None, code, msg, lparam)

        def pump():
            hooks.extend([u.SetWindowsHookExW(14, mouse, None, 0), u.SetWindowsHookExW(13, keys, None, 0)])
            ready.tid = ctypes.WinDLL("kernel32").GetCurrentThreadId()
            ready.set()
            msg = wintypes.MSG()
            while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                pass

        th = threading.Thread(target=pump, daemon=True)
        th.start()
        ready.wait(3)
        try:
            self.assertTrue(all(hooks) and len(hooks) == 2, "拦截没装上，不发送任何按键")
            ctl = c.Controller()
            ctl.turn(True)
            ctl.handle(0, [(g.SCROLL, (0.0, 0.5)), (g.SCROLL, (0.25, -0.25))], False)
            ctl.handle(1, [(g.NEXT_WINDOW, 0.0)], True)
            ctl.handle(2, [(g.PREV_WINDOW, 0.0)], False)
            ctl.handle(3, [(g.DESKTOP, 0.0), (g.VOICE, 0.0), (g.PLAY, 0.0)], False)
            ctl.handle(3.5, [(g.ZOOM, c.ZOOM_STEP)], False)
            here = c.cursor()
            ctl.handle(4, [(g.MOVE, (.1, .1, .1)), (g.CLICK, 0.0)], False)
            time.sleep(0.4)
            self.assertLess(max(abs(a - b) for a, b in zip(c.cursor(), here)), 200)
        finally:
            for h in hooks:
                u.UnhookWindowsHookEx(h)
            u.PostThreadMessageW(ready.tid, 0x12, 0, 0)
        self.assertEqual(got, [("wheel", 360), ("wheel", -180), ("hwheel", -180), ("down", c.ALT), *TAP_TAB, *BACK_TAB, ("up", c.ALT),
                               *SHORTCUTS, ("down", c.CTRL), ("wheel", 120), ("up", c.CTRL), ("mouse", 0x200), ("mouse", 0x201), ("mouse", 0x202)])


if __name__ == "__main__":
    unittest.main()
