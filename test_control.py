"""检查手势变成了正确的操作。发出的真实按键会被拦下，不会动到桌面。
运行：.venv\\Scripts\\python.exe test_control.py"""
import ctypes
import threading
import time
import unittest
from ctypes import wintypes

import context
import control as c
import gestures as g
import media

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


class Scenes(unittest.TestCase):
    """同一个手势看前台场景做不同的事。场景是假的，不看真窗口；也不会真的切歌。"""

    def make(self, scene):
        self.sent, self.skips = [], []
        left, top, w, h = c.screen()
        self.area = (left - 8, top - 8, left + w + 8, top + h - 30)       # 最大化的窗口会超出屏幕一点
        ctl = c.Controller(lambda *a: self.sent.extend(a), lambda: (500, 400), lambda: scene, self.skips.append,
                           lambda: (scene, self.area))
        ctl.turn(True)
        return ctl

    def test_pinch_drags_the_map_with_the_left_button(self):
        ctl = self.make(context.MAP)
        ctl.handle(0, [(g.DRAG_START, 0.0)], False, True)
        ctl.handle(.03, [(g.SCROLL, (0.0, 0.1)), (g.PAN, (0.05, 0.1))], False, True)
        ctl.handle(.06, [(g.DRAG_END, 0.0)], False, False)
        self.assertEqual([kind for kind, _ in self.sent], ["move", "left", "move", "left", "move"])
        (_, start), down, (_, end), up, (_, home) = self.sent
        self.assertEqual((down, up), (("left", 0x2), ("left", 0x4)))
        self.assertGreater(end[0], start[0])
        self.assertGreater(end[1], start[1])
        self.assert_middle(start)
        self.assert_middle(home)

    def assert_middle(self, at):
        left, top, w, h = c.screen()
        self.assertAlmostEqual(at[0], max(left + w / 2, left + c.MAP_PANEL), delta=.03 * w)
        self.assertAlmostEqual(at[1], top + .54 * h, delta=.03 * h)

    def test_map_can_be_dragged_the_same_way_forever(self):
        """真实使用时遇到过：一直往右下拖，鼠标到了屏幕角落就卡住。"""
        for way in ((.05, .05), (-.05, -.05), (0, .05), (-.05, 0)):
            ctl, t = self.make(context.MAP), 0
            for _ in range(3):                   # 捏三次，每次手移动 2 个手掌
                ctl.handle(t, [(g.DRAG_START, 0.0)], False, True)
                for _ in range(40):
                    t += .03
                    ctl.handle(t, [(g.SCROLL, way), (g.PAN, way)], False, True)
                ctl.handle(t, [(g.DRAG_END, 0.0)], False, False)
            held, at, travelled, starts = False, None, 0.0, []
            for kind, value in self.sent:
                if kind == "left":
                    self.assertNotEqual(held, value == 0x2)          # 按下和松开交替
                    held = value == 0x2
                    starts += [at] if held else []
                else:
                    self.assertEqual(kind, "move")
                    if held:
                        travelled += abs(value[0] - at[0]) + abs(value[1] - at[1])
                    at = value
            self.assertFalse(held)
            want = 3 * 40 * (abs(way[0]) + abs(way[1])) * c.DRAG_GAIN * c.user32.GetSystemMetrics(0)
            self.assertAlmostEqual(travelled, want, delta=.02 * want)
            for a, b in zip(starts, starts[1:]):                     # 不会被当成双击
                self.assertGreater(abs(a[0] - b[0]), 2 * c.user32.GetSystemMetrics(36))
            self.assert_middle(at)

    def test_window_under_the_pointer_decides_not_the_front_one(self):
        """鼠标在地图上、前台是别的窗口：以前会发滚轮，Google 地图就缩放了。"""
        ctl = self.make(context.OTHER)
        ctl.below = lambda: (context.MAP, self.area)
        ctl.handle(0, [(g.DRAG_START, 0.0), (g.SCROLL, (0, .5)), (g.PAN, (0, .5))], False, True)
        self.assertNotIn("wheel", [kind for kind, _ in self.sent])
        self.assertIn(("left", 0x2), self.sent)

    def test_narrow_map_avoids_the_side_panel(self):
        ctl = self.make(context.MAP)
        ctl.area = (0, 0, 800, 800)
        self.assertGreater(ctl._middle()[0], 500)
        self.assertLess(ctl._middle()[0], 700)

    def test_reading_the_real_window_works(self):
        kind, area = context.under_pointer()
        self.assertIn(kind, (context.MAP, context.SLIDES, context.VIDEO, context.OTHER))
        self.assertTrue(area is None or area[0] < area[2] and area[1] < area[3])

    def test_pinch_scrolls_elsewhere(self):
        ctl = self.make(context.OTHER)
        ctl.handle(0, [(g.DRAG_START, 0.0)], False, True)
        ctl.handle(.03, [(g.SCROLL, (0.0, 0.5)), (g.PAN, (0.1, 0.5))], False, True)
        ctl.handle(.06, [(g.DRAG_END, 0.0)], False, False)
        self.assertEqual(self.sent, [("wheel", 360)])

    def test_left_button_is_let_go_when_the_hand_is_gone(self):
        ctl = self.make(context.MAP)
        ctl.handle(0, [(g.DRAG_START, 0.0), (g.PAN, (0.1, 0.0))], False, True)
        ctl.handle(.1, [], False, True)
        ctl.handle(.2, [], False, False)
        self.assertNotIn(("left", 0x4), self.sent)          # 一两帧没看到手，先不松
        ctl.handle(.1 + c.GRAB_LOST + .05, [], False, False)
        self.assertEqual(self.sent[-2], ("left", 0x4))
        n = len(self.sent)
        ctl.handle(2, [(g.PAN, (0.1, 0.0))], False, False)
        self.assertEqual(len(self.sent), n)                  # 松开后不会再拖

    def test_left_button_is_let_go_on_stop_and_off(self):
        for last in ([(g.STOP, 0.0)], [(g.ZOOM, 0.01)], None):
            ctl = self.make(context.MAP)
            ctl.handle(0, [(g.DRAG_START, 0.0), (g.PAN, (0.1, 0.0))], False, True)
            if last:
                ctl.handle(.03, last, False, True)
            else:
                ctl.turn(False)
            self.assertEqual(self.sent.count(("left", 0x4)), 1)

    def test_thumb_sideways_turns_slides_and_seeks_video(self):
        for scene in (context.SLIDES, context.VIDEO):
            ctl = self.make(scene)
            ctl.handle(0, [(g.PAGE_NEXT, 0.0), (g.PAGE_PREV, 0.0)], False)
            self.assertEqual(self.sent, [("down", c.RIGHT), ("up", c.RIGHT), ("down", c.LEFT), ("up", c.LEFT)])
            self.assertEqual(self.skips, [])

    def test_thumb_points_the_same_way_as_the_arrow_key(self):
        for pose, key in ((g.THUMB_RIGHT, c.RIGHT), (g.THUMB_LEFT, c.LEFT)):
            ctl = self.make(context.VIDEO)
            ctl.handle(0, [(g.HandGestures._SIGNS[pose], 0.0)], False)
            self.assertEqual(self.sent, [("down", key), ("up", key)])
            ctl = self.make(context.OTHER)
            ctl.handle(0, [(g.HandGestures._SIGNS[pose], 0.0)], False)
            self.assertEqual(self.skips, [key == c.RIGHT])           # True = 下一首

    def test_thumb_sideways_skips_tracks_elsewhere(self):
        ctl = self.make(context.OTHER)
        ctl.handle(0, [(g.PAGE_NEXT, 0.0), (g.PAGE_PREV, 0.0)], False)
        self.assertEqual((self.sent, self.skips), ([], [True, False]))

    def test_without_the_media_package_it_presses_media_keys(self):
        sent = []
        ctl = c.Controller(lambda *a: sent.extend(a), scene=lambda: context.OTHER,
                           skipper=None)
        ctl.skip = media.Skipper(ctl._media_key, available=False)
        ctl.turn(True)
        ctl.handle(0, [(g.PAGE_NEXT, 0.0)], False)
        self.assertEqual(sent, [("down", c.MEDIA_NEXT), ("up", c.MEDIA_NEXT)])

    def test_the_playing_session_is_picked(self):
        sessions = ["paused video", "music", "other music"]
        status = {"paused video": "other", "music": "playing", "other music": "playing"}
        self.assertEqual(media.playing(sessions, status.get), "music")
        self.assertIsNone(media.playing(sessions[:1], status.get))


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
