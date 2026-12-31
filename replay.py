"""用录下的数据检查识别效果。运行：.venv\\Scripts\\python.exe replay.py"""
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

import gestures as g
from lang import T

UP, DOWN, IN, OUT = "scroll_up", "scroll_down", "zoom_in", "zoom_out"
LEFT, RIGHT = "scroll_left", "scroll_right"
WANT = {"drag_up": UP, "drag_down": DOWN, "drag_left": LEFT, "drag_right": RIGHT,
        "thumb_left": g.PAGE_PREV, "thumb_right": g.PAGE_NEXT, "thumb_up": g.PLAY,
        "palm_left": None, "palm_right": None,      # 张开手掌左右挥，以前是翻页，现在不该触发任何手势
        "swipe_right": g.NEXT_WINDOW,
        "swipe_left": g.PREV_WINDOW, "swipe_down": g.DESKTOP,
        "hold_right": g.NEXT_WINDOW, "call": g.VOICE, "thumb": g.PLAY,
        "click": g.CLICK, "click2": g.CLICK, "point": None, "zoom_in": IN, "zoom_out": OUT, "idle": None}
TIMES = {"click": 1, "click2": 2}        # 点击要次数刚好才算对


def labels(events):
    """把一段时间里的 [(事件, 数值)] 归纳成做了哪些动作。滚动和缩放至少 0.2 个手掌才算。"""
    out, moved = Counter(), Counter()
    for name, value in events:
        if name == g.SCROLL:
            moved[RIGHT if value[0] > 0 else LEFT] += abs(value[0])
            moved[DOWN if value[1] > 0 else UP] += abs(value[1])
        elif name == g.ZOOM:
            moved[IN if value > 0 else OUT] += abs(value)
        elif name not in (g.START, g.STOP, g.MOVE, g.HOLD, g.PAN, g.DRAG_START, g.DRAG_END):
            out[name] += 1
    out.update(k for k, v in moved.items() if v > 0.2)
    return out


def check(path):
    """返回一行结果：做对几次，多触发了什么。"""
    take = json.loads(path.read_text(encoding="utf-8"))
    name = take["name"]                  # 例如 drag_down_left，最后一段是哪只手
    kind = name if name == "idle" else name.removeprefix("far_").rsplit("_", 1)[0]      # far_ 是坐远了录的
    want, times = WANT[kind], TIMES.get(kind)
    tracker, events = g.Tracker(), []
    for row in take["rows"]:
        dets = [(s, c, np.array(p), np.array(w)) for s, c, p, w in row["hands"]]
        for _, _, found in tracker.update(row["t"], dets):
            events += [(row["t"], e) for e in found]
    good, extra, last = 0, Counter(), 0.0
    for rep in take["reps"]:             # 每次从“准备”到握拳：有人会在准备时就先动
        rep["go"] -= 2.0 if want else 0.0
        inside = labels(e for t, e in events if rep["go"] <= t <= rep["end"])
        done = inside.pop(want, 0)
        good += done == times if times else done > 0
        if times and done > times:
            extra[want] += done - times
        extra += inside + labels(e for t, e in events if last < t < rep["go"])
        last = rep["end"]
    extra += labels(e for t, e in events if t > last)
    score = T("做对", "correct") + f" {good}/{len(take['reps'])}" if want else T("不该触发", "expect none")
    return f"{name:22} {score:12} {T('多触发', 'extra')} {dict(extra) or T('无', 'none')}"


if __name__ == "__main__":
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / "data"
    files = sorted(folder.glob("*.json"))
    print("\n".join(map(check, files)) if files else T("data 文件夹里还没有录制", "No recordings in the data folder yet"))
