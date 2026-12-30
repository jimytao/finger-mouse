"""用一个会看提示的“模拟用户”走完整个录制流程。运行：.venv\\Scripts\\python.exe test_record.py"""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

import gestures as g
import lang
import preview
import replay
from sim import FPS, KEYS, fist, path, pinched, pose, views

O = pose()
X = KEYS.index("x")
MOVES = {            # 右手的动作，x 是离中间多远；左手对称
    "zoom_in": [(.4, pinched()), (.3, pinched()), (1, pinched(x=.08)), (.2, pinched(x=.08)), (.4, O)],
    "zoom_out": [(.4, pose(x=.09)), (.3, pinched(x=.09)), (.3, pinched(x=.09)), (1, pinched()), (.2, pinched()), (.4, O)],
}


def shifted(p, sign):
    p = p.copy()
    p[X] = sign * (.08 + p[X])
    return p


def run(folder, reaction=0.6, forget_fist=False):
    """模拟用户看到提示后过 reaction 秒才动。返回走过的阶段。"""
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
                name = preview.TAKES[rec.index][0].rsplit("_", 1)[0]
                queue = path(O, (reaction, O), *MOVES[name], (.4, O))
                queue += path(queue[-1], (.3, fist()))
                if not forgot:
                    forgot, queue = True, [None] * 60        # 有一次做到一半手就离开画面
            elif last == "intro":
                queue = path(now, (.5, away))
        if queue:
            now = queue.pop(0)
        dets = []
        if now is not None:
            for left in (False, True):
                _, pts, world = next(views([shifted(now, -1 if left else 1)], left=left, seed=int(t * FPS) + left))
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


class Startup(unittest.TestCase):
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


class Recording(unittest.TestCase):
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
        self.assertEqual(stages.count("do"), 6)
        print(f"快的用户 {t / 60:.1f} 分钟")

    def test_slow_user(self):
        stages, t = self.go(reaction=2.0)
        self.assertEqual(stages.count("do"), 6)
        print(f"慢的用户 {t / 60:.1f} 分钟")

    def test_leaving_midway_repeats(self):
        stages, _ = self.go(forget_fist=True)
        self.assertEqual(stages.count("again"), 1)
        self.assertEqual(stages.count("do"), 7)


if __name__ == "__main__":
    unittest.main()
