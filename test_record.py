"""用一个会看提示的“模拟用户”走完整个录制流程。运行：.venv\\Scripts\\python.exe test_record.py"""
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

import gestures as g
import lang
import preview
import replay
from sim import FPS, KEYS, fist, path, pinched, point, pose, thumb_side, thumb_up, two, views

O = pose()
X = KEYS.index("x")


def show(p):
    return [(.3, p), (.9, p), (.3, O)]


def drag(d):
    return [(.3, pinched()), (.2, pinched()), (.6, pinched(x=d)), (.2, pinched(x=d)), (.2, pose(x=d)), (.4, O)]


def scroll(d):
    return [(.3, pinched(y=-d / 2)), (.2, pinched(y=-d / 2)), (.6, pinched(y=d / 2)), (.2, pinched(y=d / 2)), (.2, pose(y=d / 2)), (.4, O)]


def flick(a, b):
    return [(.4, a), (.2, a), (.22, b), (.4, b), (.3, O)]


AIM, PRESS = point(), point(press=1)
FAR = {
    "far_swipe_down_right": flick(two(y=-.05), two(y=.08)), "far_swipe_right_right": flick(two(x=-.07), two(x=.07)),
    "far_drag_up_right": scroll(-.12), "far_drag_down_right": scroll(.12),
    "far_click_right": [(.3, AIM), (.6, AIM), (.12, PRESS), (.08, PRESS), (.12, AIM), (.5, AIM), (.3, O)],
    "far_point_right": [(.3, AIM), (.6, AIM), (.8, point(x=.05, y=.03)), (.8, AIM), (.3, O)],
}
MOVES = {            # x 是离中间多远，两只手对称：右手往左是往里（负），左手往左是往外（正）
    "thumb_left_right": show(thumb_side(-1)), "thumb_right_right": show(thumb_side(1)), "thumb_up_right": show(thumb_up()),
    "thumb_left_left": show(thumb_side(-1, True)), "thumb_right_left": show(thumb_side(1, True)),
    "drag_left_right": drag(-.12), "drag_right_left": drag(-.12),
    **FAR,
    "zoom_in_both": [(.4, pinched()), (.3, pinched()), (1, pinched(x=.08)), (.2, pinched(x=.08)), (.4, O)],
    "zoom_out_both": [(.4, pose(x=.09)), (.3, pinched(x=.09)), (.3, pinched(x=.09)), (1, pinched()), (.2, pinched()), (.4, O)],
}


def shifted(p, sign):
    p = p.copy()
    p[X] = sign * (.08 + p[X])
    return p


def run(folder, reaction=0.6, forget_fist=False, blur=0, distance=.6):
    """模拟用户看到提示后过 reaction 秒才动。blur: 每次做动作时有这么多帧看不到手。返回走过的阶段。"""
    rec, tracker, stages = preview.Recorder(folder), g.Tracker(), []
    away = pose(index=.4, middle=.5, ring=.6, pinky=.6, y=.1)
    now, queue, t, last, forgot = away, [], 0.0, None, not forget_fist
    rec.begin(0.0)
    while rec.on and t < 600:
        if rec.stage != last:
            last = rec.stage
            stages.append(last)
            if last == "wait":
                start = away if now is None else now
                queue = path(start, (reaction, start), (.4, O))
            elif last == "do":
                queue = path(O, (reaction, O), *MOVES[preview.TAKES[rec.index][0]], (.4, O))
                queue += path(queue[-1], (.3, fist()))
                queue[4:4 + blur] = [None] * blur
                if not forgot:
                    forgot, queue = True, [None] * 60        # 有一次做到一半手就离开画面
            elif last == "free":                             # 张开手掌后慢慢晃，不该触发任何手势
                sway = pose(x=.06, y=-.03, yaw=15)
                queue = path(now, (.4, O), (1, O), *[(1.5, sway), (1.5, O)] * 6)
            elif last == "intro":
                queue = path(now, (.5, away))
        if queue:
            now = queue.pop(0)
        dets = []
        if now is not None:
            hand = preview.TAKES[rec.index][0].rsplit("_", 1)[-1]
            for left in {"left": (True,), "both": (False, True)}.get(hand, (False,)):
                _, pts, world = next(views([shifted(now, -1 if left else 1)], left=left, seed=int(t * FPS) + left, distance=distance))
                dets.append(("Left" if left else "Right", .9, pts, world))
        out = tracker.update(t, dets)
        rec.step(t, dets, [(s, h) for s, h, _ in out], [e for *_, ev in out for e in ev])
        t += 1 / FPS
    return stages, t


class Camera:
    """假摄像头：前几帧是黑的。"""

    def __init__(self, black):
        self.black = black

    def read(self):
        self.black -= 1
        frame = np.full((40, 40, 3), 0 if self.black >= 0 else 20, np.uint8)
        frame[18:21, 18:21] = 255                # 占位图中间有个小图标
        return True, frame


class FakeCamera(Camera):
    """按 rate 帧/秒给画面。"""

    def __init__(self, rate):
        super().__init__(0)
        self.rate = rate

    def isOpened(self):
        return self.rate > 0

    def read(self):
        time.sleep(1 / self.rate)
        return super().read()

    def release(self):
        pass


class Startup(unittest.TestCase):
    def test_picks_the_sharpest_picture_that_is_fast_enough(self):
        hd, small = preview.CAMERA_SIZES
        for rates, want in (((30, 30), hd), ((5, 30), small), ((0, 30), small), ((9, 9), hd), ((8, 18), small)):
            opened = []
            preview.open_camera(0, lambda _, size: opened.append(size) or FakeCamera(dict(zip(preview.CAMERA_SIZES, rates))[size]))
            self.assertEqual(opened[-1], want)

    def test_slow_program_gets_the_newest_picture(self):
        class Counting(FakeCamera):
            n = 0

            def read(self):
                time.sleep(.01)
                self.n += 1
                return True, self.n

        cam = preview.Latest(Counting(100))
        first = cam.read()[1]
        time.sleep(.2)
        later = cam.read()[1]
        self.assertGreater(later, first + 5)             # 中间的旧画面跳过了
        self.assertGreater(cam.read()[1], later)         # 同一张不会给两次
        cam.release()
        self.assertFalse(cam.thread.is_alive())

    def test_wide_picture_keeps_the_middle(self):
        for w, h, want in ((1920, 1080, (1080, 1440)), (1280, 720, (720, 960)), (640, 480, (480, 640))):
            self.assertEqual(preview.middle(np.zeros((h, w, 3), np.uint8)).shape[:2], want)

    def test_problems_pop_up_without_a_console(self):
        def fail(error):
            raise error

        for error, text in ((SystemExit("no camera"), "no camera"), (ValueError("boom"), "boom")):
            for console in (False, True):
                shown = []
                with mock.patch.object(preview, "main", lambda: fail(error)), \
                        mock.patch.object(sys, "stderr", sys.stderr if console else None):
                    self.assertRaises(type(error), preview.run, shown.append)
                self.assertEqual([text in s for s in shown], [] if console else [True])

    def test_language_order(self):
        zh, en = 0x0804, 0x0409
        self.assertEqual(lang.pick([], {}, zh), "zh")
        self.assertEqual(lang.pick([], {}, en), "en")
        self.assertEqual(lang.pick([], {"lang": "zh"}, en), "zh")
        self.assertEqual(lang.pick(["x", "--lang", "en"], {"lang": "zh"}, zh), "en")
        self.assertEqual(lang.pick(["x", "--lang"], {"lang": "??"}, en), "en")

    def test_black_picture_is_noticed(self):
        self.assertTrue(preview.has_picture(Camera(5)))
        self.assertFalse(preview.has_picture(Camera(10 ** 9), wait=.1))


GESTURES = sum(name != "idle" for name, _ in preview.TAKES) * preview.REPS


class Recording(unittest.TestCase):
    def test_earlier_takes_still_work(self):
        """以前录过的手势不在默认的录制里，但随时可以换回来。"""
        old = [name for name in MOVES if name not in FAR] + ["idle"]
        with mock.patch.object(preview, "TAKES", [(name, "") for name in old]):
            stages, _ = self.go(reaction=.3)
        self.assertEqual(stages.count("do"), 3 * (len(old) - 1))

    def test_far_away(self):
        self.go(distance=1.1)

    def go(self, **kw):
        with tempfile.TemporaryDirectory() as tmp:
            stages, t = run(Path(tmp), **kw)
            lines = [replay.check(f) for f in sorted(Path(tmp).glob("*.json"))]
        self.assertEqual(len(lines), len(preview.TAKES))
        for line in lines:
            self.assertRegex(line, r"(做对 3/3|不该触发|correct 3/3|expect none) +(多触发 无|extra none)")
        return stages, t

    def test_quick_user(self):
        stages, t = self.go(reaction=.3)
        self.assertEqual(stages.count("do"), GESTURES)
        print(f"快的用户 {t / 60:.1f} 分钟")

    def test_slow_user(self):
        stages, t = self.go(reaction=2.0)
        self.assertEqual(stages.count("do"), GESTURES)
        print(f"慢的用户 {t / 60:.1f} 分钟")

    def test_blurred_frames_do_not_restart(self):
        """真实录制里出现过：手动得快，几帧看不到手，就被当成没握拳，从头再来。"""
        stages, _ = self.go(blur=6)
        self.assertNotIn("again", stages)

    def test_leaving_midway_repeats(self):
        stages, _ = self.go(forget_fist=True)
        self.assertEqual(stages.count("again"), 1)
        self.assertEqual(stages.count("do"), GESTURES + 1)


if __name__ == "__main__":
    unittest.main()
