"""给安卓版的测试造数据：用模拟的手（sim.py）做各种手势，在各种变化下交给电脑版的 gestures.py，
把每一帧的关节坐标、认出的手形和触发的事件（全部手势）写进一个文本文件。安卓版的 Kotlin 测试读同一个文件，
检查它逐帧得出和电脑版一模一样的结果。

变化学的是 robustness 测试：快慢、远近、关节抖动、像素抖动、掉帧、低帧率、遮挡、左右手标签跳。

在仓库根目录运行：
    python android/tools/make_fixtures.py android/build/fixtures.txt
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import gestures as g  # noqa: E402
import sim  # noqa: E402
from sim import KEYS, call, fist, hold, path, pinched, point, pose, two, views  # noqa: E402

IX = {k: i for i, k in enumerate(KEYS)}
O = pose()
BEGIN = hold(1)


def relaxed(**kw):
    return pose(index=.4, middle=.5, ring=.6, pinky=.6, **kw)


def scroll(dy):
    def build(k, left):
        p, q = pinched(.35), pinched(.35, y=dy)
        return BEGIN + path(O, (.25, p), (.2, p), (.6 * k, q), (.3, q), (.2, pose(y=dy)), (.3, pose(y=dy)))
    return build


def sideways(dx):
    def build(k, left):
        p, q = pinched(.35), pinched(.35, x=dx)
        return BEGIN + path(O, (.25, p), (.2, p), (.6 * k, q), (.3, q), (.2, pose(x=dx)), (.3, pose(x=dx)))
    return build


def swipe(a, b):
    def build(k, left):
        return BEGIN + path(O, (.5, a), (.2, a), (.22 * k, b), (.5, b), (.4, O))
    return build


def click(n):
    def build(k, left):
        p, q = point(), point(press=1)
        tap = path(p, (.12 * k, q), (.08, q), (.12 * k, p), (.15, p))
        return BEGIN + path(O, (.3, p), (.6, p)) + tap * n + hold(.6, p)
    return build


def mirrored(x0, *steps):
    out = []
    for sign in (1, -1):
        o = pose(x=sign * x0)
        out.append(hold(1, o) + path(o, *[(sec, f(x=sign * x, **kw)) for sec, f, x, kw in steps]))
    return tuple(out)


def zoom(a, b):
    def build(k, left):
        return mirrored(a, (.3, pinched, a, {}), (.3, pinched, a, {}), (.8 * k, pinched, b, {}), (.3, pinched, b, {}),
                        (.3, pose, b, {}))
    return build


def thumb_side(way):
    def build(k, left):
        p = sim.thumb_side(way, left)
        return BEGIN + path(O, (.3 * k, p), (.9, p), (.3, O), (.3, O))
    return build


SCENARIOS = {        # 名字: 做法(k, 左手) -> 帧。k 把动作拉长（<1 更快）
    "开始识别": lambda k, left: path(pose(y=.15), (.4 * k, O), (2, O)),
    "握拳停止": lambda k, left: BEGIN + path(O, (.3, O), (.2 * k, fist()), (.6, fist())),
    "手背握拳停止": lambda k, left: BEGIN + path(O, (.4, pose(yaw=180)), (.3, pose(yaw=180)), (.3 * k, sim.back(.55)), (.8, sim.back(.55))),
    "往下滚": scroll(.1),
    "往上滚": scroll(-.1),
    "横着滚": sideways(.1),
    "手背朝镜头滚": lambda k, left: BEGIN + path(O, (.4, pose(yaw=180)), (.3, pinched(.1, yaw=180)), (.3, pinched(.1, yaw=180)),
                                              (.6 * k, pinched(.1, yaw=180, y=.12)), (.3, pinched(.1, yaw=180, y=.12))),
    "下一首（拇指指右）": thumb_side(1),
    "上一首（拇指指左）": thumb_side(-1),
    "播放暂停（竖拇指）": lambda k, left: BEGIN + path(O, (.4 * k, sim.thumb_up(left)), (1, sim.thumb_up(left)), (.4, O), (.3, O)),
    "打电话": lambda k, left: BEGIN + path(O, (.3 * k, call()), (1.2, call()), (.3, O), (.3, O)),
    "下一个窗口（两指往右挥）": swipe(two(x=-.07), two(x=.07)),
    "上一个窗口（两指往左挥）": swipe(two(x=.07), two(x=-.07)),
    "回桌面（两指往下挥）": swipe(two(y=-.05), two(y=.08)),
    "连续切换（挥到一边停住）": lambda k, left: BEGIN + path(O, (.5, two(x=-.07)), (.2, two(x=-.07)), (.22 * k, two(x=.07)), (2.0, two(x=.07)), (.4, O)),
    "食指移动": lambda k, left: BEGIN + path(O, (.3, point()), (.5, point()), (.8 * k, point(x=.08, y=-.05)), (.4, point(x=.08, y=-.05)),
                                         (.6 * k, point(x=-.04, y=.03)), (.4, point(x=-.04, y=.03))),
    "点击": click(1),
    "双击": click(2),
    "放大（双手拉开）": zoom(.07, .16),
    "缩小（双手靠近）": zoom(.16, .08),
    "误：双手捏住一起移动": lambda k, left: mirrored(.1, (.3, pinched, .1, {}), (.3, pinched, .1, {}), (.6 * k, pinched, .1, {"y": .08}),
                                                  (.4 * k, pinched, .1, {"y": -.05}), (.3, pose, .1, {})),
    "误：两指慢慢移动": lambda k, left: BEGIN + path(O, (.5, two(x=-.06)), (.3, two(x=-.06)), (1.6 * k, two(x=.06)), (.5, two(x=.06)), (.4, O)),
    "误：两指往上挥": lambda k, left: BEGIN + path(O, (.3, two(y=.07)), (.3, two(y=.07)), (.2 * k, two(y=-.06)), (.4, two(y=-.06))),
    "误：指着的食指弯下来": lambda k, left: BEGIN + path(O, (.3, point(press=1)), (.5, point(press=1)), (.2 * k, point(press=1, index=.55)),
                                                  (.3, point(press=1, index=.55)), (.5 * k, point(press=1, index=.55, y=.06)), (.3, point(press=1))),
    "误：放松的手随便动": lambda k, left: BEGIN + path(O, (.4, relaxed()), *[
        (.6 * k, relaxed(x=x, y=y)) for x, y in np.random.default_rng(7).uniform(-.06, .06, (6, 2))]),
    "误：捏住不动": lambda k, left: BEGIN + path(O, (.2, pinched()), (1.2, pinched()), (.2, O), (.4, O)),
    "误：拇指指旁边太短": lambda k, left: BEGIN + path(O, (.3, sim.thumb_side(-1, left)), (.1, sim.thumb_side(-1, left)), (.3, O), (.5, O)),
    "误：竖拇指太短": lambda k, left: BEGIN + path(O, (.2, sim.thumb_up(left)), (.2, sim.thumb_up(left)), (.3, O), (.5, O)),
    "误：张开手晃动": lambda k, left: BEGIN + path(O, (.2 * k, pose(x=-.08)), (.2 * k, pose(x=.08, y=.05)),
                                              (.2 * k, pose(x=-.08)), (.2 * k, pose(x=.08, y=.05)), (.3, O)),
    "误：张开的手翻过来": lambda k, left: BEGIN + path(O, (.5 * k, pose(yaw=180)), (.6, pose(yaw=180)), (.5 * k, O), (.5, O)),
    "误：半捏着移动": lambda k, left: BEGIN + path(O, (.3, pose(index=.35, middle=.5, ring=.5, pinky=.5, pinch=.7)),
                                              (.3, pose(index=.35, middle=.5, ring=.5, pinky=.5, pinch=.7)),
                                              (.6 * k, pose(index=.35, middle=.5, ring=.5, pinky=.5, pinch=.7, y=.1)), (.3, O)),
    "误：开始前捏住拖": lambda k, left: path(relaxed(y=.3), (.4, pinched()), (.3, pinched()), (.6 * k, pinched(y=.1)), (.3, pinched(y=.1))),
    "误：指着时拇指慢慢收": lambda k, left: BEGIN + path(O, (.3, point()), (.6, point()), (.45 * k, point(press=1, x=.09, y=.05)),
                                                  (.8, point(press=1, x=.09, y=.05))),
    "误：两指后把手放下": lambda k, left: BEGIN + path(O, (.3, two()), (.3, two()), (.4 * k, relaxed(y=.1)), (.8, relaxed(y=.1))),
}

BASE = dict(k=1.0, distance=.6, roll=0, pitch=0, yaw=0, noise=.0008, pix=0.0, drop=0.0, burst=0, fps=30, occl=0.0, flip=False)
VARIANTS = {
    "原样": {}, "很快": dict(k=.4), "很慢": dict(k=2.5), "近": dict(distance=.3), "远 2 米": dict(distance=2.0),
    "歪 20 度": dict(roll=20), "侧 30 度": dict(yaw=30), "关节抖动": dict(noise=.0048), "像素抖动": dict(pix=4.0),
    "掉 25% 帧": dict(drop=.25), "连续掉 5 帧": dict(burst=5), "15 帧每秒": dict(fps=15), "遮挡": dict(occl=.3),
    "左右标签跳": dict(flip=True),
}


def transform(frames, v):
    delta = np.zeros(len(KEYS))
    delta[IX["roll"]], delta[IX["yaw"]] = v["roll"], v["yaw"]
    return [f + delta for f in frames]


def damage(pts, world, v, rng):
    if v["pix"]:
        pts = pts + rng.normal(0, v["pix"], pts.shape)
    if v["occl"] and rng.random() < v["occl"]:
        pts, world = pts.copy(), world.copy()
        world[13:21] += rng.normal(0, .012, world[13:21].shape)
        pts[13:21] += rng.normal(0, 12, pts[13:21].shape)
    # 四舍五入后两边读到的是同一个数
    return np.round(pts, 3), np.round(world, 6)


def num(x):
    return repr(float(x))


def value(val):
    vals = list(val) if isinstance(val, tuple) else [val]
    return ":".join(num(x) for x in vals + [0.0] * (3 - len(vals)))


def run(out, name, hands, v, seed):
    """hands: [(帧, 是不是左手)]，一只或两只手。"""
    tracker, rng = g.Tracker(), np.random.default_rng(1000 + seed)
    step = 30 // v["fps"]
    burst = int(rng.integers(len(BEGIN) + 10, len(BEGIN) + 60)) if v["burst"] else None
    streams = [views(frames, v["distance"], left, noise=v["noise"], seed=seed + 9 * n) for n, (frames, left) in enumerate(hands)]
    out.write(f"run {name}\n")
    for i, frame in enumerate(zip(*streams)):
        if i % step:
            continue
        dets = []
        for (t, pts, world), (_, left) in zip(frame, hands):
            if rng.random() < v["drop"] or (burst is not None and burst <= i < burst + v["burst"]):
                continue
            pts, world = damage(pts, world, v, rng)
            side = "Left" if left != (v["flip"] and i % 3 == 0) else "Right"
            dets.append((side, .9, pts, world))
        if i % 2 == 0:
            dets = dets[::-1]
        t = frame[0][0]
        out.write(f"f {num(t)} {len(dets)}\n")
        for side, score, pts, world in dets:
            out.write(f"d {side} {score} " + " ".join(f"{x:.3f}" for x in pts.ravel()) + " "
                      + " ".join(f"{x:.6f}" for x in world.ravel()) + "\n")
        for _, hand, events in tracker.update(t, dets):
            kept = [f"{e}:{value(val)}" for e, val in events]
            out.write(f"r {hand.pose} {hand.raw} {' '.join(kept)}".rstrip() + "\n")
    out.write("end\n")


def main(target):
    Path(target).parent.mkdir(parents=True, exist_ok=True)
    runs = 0
    with open(target, "w", encoding="utf-8") as out:
        for sname, build in SCENARIOS.items():
            for vname, mods in VARIANTS.items():
                v = {**BASE, **mods}
                for left in (False, True):
                    seed = 3 * left + len(vname)
                    built = build(v["k"], left)
                    if isinstance(built, tuple):      # 双手
                        hands = [(transform(f, v), n == 1) for n, f in enumerate(built)]
                    else:
                        hands = [(transform(built, v), left)]
                    run(out, f"{sname}|{vname}|{'左手' if left else '右手'}", hands, v, seed)
                    runs += 1
    print(f"{runs} runs -> {target}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "android/build/fixtures.txt")
