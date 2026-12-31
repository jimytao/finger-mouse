"""手势识别的健壮性测试：用模拟的手，把每个手势在各种变化下重做一遍，看结果还对不对。

不碰摄像头，也不控制电脑，只是给 gestures.py 喂模拟的关节坐标。跑一遍约两分钟：
    .venv\\Scripts\\python.exe robustness.py                 # 全部
    .venv\\Scripts\\python.exe robustness.py 点击 结果.json   # 只跑名字里有“点击”的场景，并存下细节

每个场景在每种变化下做 6 次（左右手各 3 个随机种子），表里的数字是做对了几次。
“误”开头的是似是而非的动作，什么都不该触发。变化包括快慢、远近、角度、位置、关节抖动、像素抖动、
掉帧、低帧率、部分遮挡、左右手标签跳动，以及几种组合。
"""
import json
import sys
import time
from collections import defaultdict

import numpy as np

import gestures as g
import sim
from sim import KEYS, call, fist, hold, path, pinched, point, pose, two, views

IX = {k: i for i, k in enumerate(KEYS)}
O = pose()
BEGIN = hold(1)
QUIET = {g.SCROLL, g.MOVE, g.HOLD, g.ZOOM, g.PAN, g.DRAG_START, g.DRAG_END}   # 不算进“触发了什么”


# ---- 场景：build(k, left) 返回帧。k 把动作的时间拉长（k<1 更快），停住的时间不变 ----
def start(k, left):
    return path(pose(y=.15), (.4 * k, O), (2, O))


def stop(k, left):
    return BEGIN + path(O, (.3, O), (.2 * k, fist()), (.6, fist()))


def scroll(dy):
    def build(k, left):
        p, q = pinched(.35), pinched(.35, y=dy)
        return BEGIN + path(O, (.25, p), (.2, p), (.6 * k, q), (.3, q), (.2, pose(y=dy)), (.3, pose(y=dy)))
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


def thumb_up(k, left):
    p = sim.thumb_up(left)
    return BEGIN + path(O, (.4 * k, p), (1, p), (.4, O), (.3, O))


def phone(k, left):
    return BEGIN + path(O, (.3 * k, call()), (1.2, call()), (.3, O), (.3, O))


def thumb_side(way):
    def build(k, left):
        p = sim.thumb_side(way, left)
        return BEGIN + path(O, (.3 * k, p), (.9, p), (.3, O), (.3, O))
    return build


def back_fist(k, left):
    turned = pose(yaw=180)
    return BEGIN + path(O, (.4, turned), (.3, turned), (.3 * k, sim.back(.55)), (.8, sim.back(.55)))


def back_pinch(k, left):
    a, b = pinched(.1, yaw=180), pinched(.1, yaw=180, y=.12)
    return BEGIN + path(O, (.4, pose(yaw=180)), (.3, a), (.3, a), (.6 * k, b), (.3, b))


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


# ---- 似是而非的动作：除了开始识别，什么都不该触发 ----
def relaxed(**kw):
    return pose(index=.4, middle=.5, ring=.6, pinky=.6, **kw)


def drift(k, left):
    rng = np.random.default_rng(7)
    steps = [(.6 * k, relaxed(x=rng.uniform(-.06, .06), y=rng.uniform(-.05, .05))) for _ in range(6)]
    return BEGIN + path(O, (.4, relaxed()), *steps)


def still_pinch(k, left):
    return BEGIN + path(O, (.2, pinched()), (1.2, pinched()), (.2, O), (.4, O))


def slow_two(k, left):
    a, b = two(x=-.06), two(x=.06)
    return BEGIN + path(O, (.5, a), (.3, a), (1.6 * k, b), (.5, b), (.4, O))


def short_thumb(k, left):
    p = sim.thumb_up(left)
    return BEGIN + path(O, (.2, p), (.2, p), (.3, O), (.5, O))


def short_side(k, left):
    p = sim.thumb_side(-1, left)
    return BEGIN + path(O, (.3, p), (.1, p), (.3, O), (.5, O))


def short_call(k, left):
    return BEGIN + path(O, (.2, call()), (.2, call()), (.2, O), (.5, O))


def thumb_drift(k, left):
    end = point(press=1, x=.09, y=.05)
    return BEGIN + path(O, (.3, point()), (.6, point()), (.45 * k, end), (.8, end))


def hand_down(k, left):
    """两指手势之后，手放松、放下来"""
    low = relaxed(y=.1)
    return BEGIN + path(O, (.3, two()), (.3, two()), (.4 * k, low), (.8, low))


def wave(k, left):
    a, b = pose(x=-.08), pose(x=.08, y=.05)
    return BEGIN + path(O, (.2 * k, a), (.2 * k, b), (.2 * k, a), (.2 * k, b), (.3, O))


def palm_swipe(k, left):
    return BEGIN + path(O, (1.6, O), (.2 * k, pose(x=-.15)), (.4, pose(x=-.15)), (.2 * k, O), (.4, O))


def turn_over(k, left):
    turned = pose(yaw=180)
    return BEGIN + path(O, (.5 * k, turned), (.6, turned), (.5 * k, O), (.5, O))


def swipe_up(k, left):
    low, high = two(y=.07), two(y=-.06)
    return BEGIN + path(O, (.3, low), (.3, low), (.2 * k, high), (.4, high))


def loose_pinch(k, left):
    loose = pose(index=.35, middle=.5, ring=.5, pinky=.5, pinch=.7)
    return BEGIN + path(O, (.3, loose), (.3, loose), (.6 * k, pose(index=.35, middle=.5, ring=.5, pinky=.5, pinch=.7, y=.1)), (.3, O))


def pinch_before_start(k, left):
    return path(relaxed(y=.3), (.4, pinched()), (.3, pinched()), (.6 * k, pinched(y=.1)), (.3, pinched(y=.1)))


def curl_pointer(k, left):
    p, half = point(press=1), point(press=1, index=.55)
    return BEGIN + path(O, (.3, p), (.5, p), (.2 * k, half), (.3, half), (.5 * k, point(press=1, index=.55, y=.06)), (.3, p))


def together(k, left):
    a = .1
    return mirrored(a, (.3, pinched, a, {}), (.3, pinched, a, {}), (.6 * k, pinched, a, {"y": .08}),
                    (.4 * k, pinched, a, {"y": -.05}), (.3, pose, a, {}))


S = [g.START]
SCENARIOS = {        # 名字: (做法, 应该触发的事件, 滚动/缩放的方向)
    "开始识别（张开手掌）": (start, S, 0),
    "停止（握拳）": (stop, S + [g.STOP], 0),
    "停止（手背朝镜头握拳）": (back_fist, S + [g.STOP], 0),
    "往下滚（捏住拖）": (scroll(.1), S, 1),
    "往上滚（捏住拖）": (scroll(-.1), S, -1),
    "滚动（手背朝镜头）": (back_pinch, S, 1),
    "下一个窗口（两指往右挥）": (swipe(two(x=-.07), two(x=.07)), S + [g.NEXT_WINDOW], 0),
    "上一个窗口（两指往左挥）": (swipe(two(x=.07), two(x=-.07)), S + [g.PREV_WINDOW], 0),
    "全部最小化（两指往下挥）": (swipe(two(y=-.05), two(y=.08)), S + [g.DESKTOP], 0),
    "点击（大拇指按）": (click(1), S + [g.CLICK], 0),
    "双击": (click(2), S + [g.CLICK, g.CLICK], 0),
    "播放暂停（竖大拇指）": (thumb_up, S + [g.PLAY], 0),
    "语音输入（打电话）": (phone, S + [g.VOICE], 0),
    "下一个（大拇指指右）": (thumb_side(1), S + [g.PAGE_NEXT], 0),
    "上一个（大拇指指左）": (thumb_side(-1), S + [g.PAGE_PREV], 0),
    "放大（双手拉开）": (zoom(.07, .16), S * 2, "zoom+"),
    "缩小（双手靠近）": (zoom(.16, .08), S * 2, "zoom-"),
    "误：放松的手随便动": (drift, S, 0),
    "误：捏住不动": (still_pinch, S, 0),
    "误：两指慢慢移动": (slow_two, S, 0),
    "误：竖大拇指太短": (short_thumb, S, 0),
    "误：大拇指指旁边太短": (short_side, S, 0),
    "误：打电话太短": (short_call, S, 0),
    "误：指着移动时大拇指慢慢收": (thumb_drift, S, 0),
    "误：两指手势后把手放下": (hand_down, S, 0),
    "误：张开手晃动": (wave, S, 0),
    "误：张开手掌左右挥": (palm_swipe, S, 0),
    "误：张开的手翻过来再翻回": (turn_over, S, 0),
    "误：两指往上挥": (swipe_up, S, 0),
    "误：半捏着移动": (loose_pinch, S, 0),
    "误：开始识别前捏住拖": (pinch_before_start, [], 0),
    "误：指着的食指弯下来": (curl_pointer, S, 0),
    "误：双手捏住一起移动": (together, S * 2, "zoom0"),
}

# ---- 变化 ----
BASE = dict(k=1.0, distance=.6, roll=0, pitch=0, yaw=0, dx=0, dy=0, noise=.0008, pix=0.0,
            drop=0.0, burst=0, fps=30, occl=0.0, flip=False)
VARIANTS = {
    "原样": {},
    "快 0.6 倍时间": dict(k=.6), "很快 0.4": dict(k=.4), "慢 1.6": dict(k=1.6), "很慢 2.5": dict(k=2.5),
    "近 0.3 米": dict(distance=.3), "远 1.2 米": dict(distance=1.2), "很远 2 米": dict(distance=2.0),
    "顺时针歪 20°": dict(roll=20), "逆时针歪 20°": dict(roll=-20), "手指朝镜头倒 25°": dict(pitch=25),
    "手指往后仰 20°": dict(pitch=-20), "侧过来 30°": dict(yaw=30), "反向侧 30°": dict(yaw=-30),
    "画面左上": dict(dx=-.12, dy=-.08), "画面右下": dict(dx=.12, dy=.08),
    "关节抖动 ×3": dict(noise=.0024), "关节抖动 ×6": dict(noise=.0048),
    "像素抖动 2px": dict(pix=2.0), "像素抖动 4px": dict(pix=4.0),
    "掉 10% 帧": dict(drop=.1), "掉 25% 帧": dict(drop=.25), "连续掉 5 帧": dict(burst=5),
    "15 帧/秒": dict(fps=15), "无名指小指被挡 30%": dict(occl=.3),
    "左右手标签跳": dict(flip=True), "光线暗（抖动×3＋掉 15%）": dict(noise=.0024, drop=.15),
    "远 1.2 米＋1.5px": dict(distance=1.2, pix=1.5), "远 2 米＋1.5px": dict(distance=2.0, pix=1.5),
    "侧 30°＋1.5px": dict(yaw=30, pix=1.5), "近 0.3 米＋快": dict(distance=.3, k=.6),
}
# 这些变化改变了动作本身的意思，不算：两指慢慢移动，变快了就是真的挥动
SKIP = {"误：两指慢慢移动": {"快 0.6 倍时间", "很快 0.4", "近 0.3 米＋快"}}


def transform(frames, v):
    delta = np.zeros(len(KEYS))
    delta[IX["roll"]], delta[IX["pitch"]], delta[IX["yaw"]] = v["roll"], v["pitch"], v["yaw"]
    delta[IX["x"]], delta[IX["y"]] = v["dx"] * v["distance"] / .6, v["dy"] * v["distance"] / .6
    return [f + delta for f in frames]


def damage(pts, world, v, rng):
    if v["pix"]:
        pts = pts + rng.normal(0, v["pix"], pts.shape)
    if v["occl"] and rng.random() < v["occl"]:       # 被挡住的手指，模型只能乱猜
        pts, world = pts.copy(), world.copy()
        world[13:21] += rng.normal(0, .012, world[13:21].shape)
        pts[13:21] += rng.normal(0, 12, pts[13:21].shape)
    return pts, world


def run(hands, v, seed):
    """hands: [(帧, 是不是左手)]。返回 (事件, 上下滚动量, 滚动总量, 缩放量)。"""
    tracker, rng = g.Tracker(), np.random.default_rng(1000 + seed)
    names, scroll_y, scroll_all, zoomed = [], 0.0, 0.0, 0.0
    step = 30 // v["fps"]
    streams = [views(frames, v["distance"], left, noise=v["noise"], seed=seed + 9 * n) for n, (frames, left) in enumerate(hands)]
    burst = int(rng.integers(len(BEGIN) + 10, len(BEGIN) + 60)) if v["burst"] else None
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
        for _, _, events in tracker.update(frame[0][0], dets if i % 2 else dets[::-1]):
            for name, value in events:
                if name == g.SCROLL:
                    scroll_y += value[1]
                    scroll_all += abs(value[0]) + abs(value[1])
                elif name == g.ZOOM:
                    zoomed += value
                elif name not in QUIET:
                    names.append(name)
    return names, scroll_y, scroll_all, zoomed


def judge(names, scroll_y, scroll_all, zoomed, expected, want):
    if isinstance(want, str):         # 双手
        way = {"zoom+": 1, "zoom-": -1, "zoom0": 0}[want]
        missed = names.count(g.START) < 2 or (way and zoomed * way <= .5)
        extra = len(names) > len(expected) or scroll_all >= .05 or (abs(zoomed) >= .05 if not way else zoomed * way < 0)
    else:
        missed = any(names.count(e) < expected.count(e) for e in set(expected)) or (want and scroll_y * want <= .5)
        extra = any(names.count(e) > expected.count(e) for e in set(names)) or (abs(scroll_all) >= .05 if not want else scroll_y * want < 0)
    return "对" if not missed and not extra else "漏+多" if missed and extra else "漏" if missed else "多"


def main(only="", save=None):
    out, began = {}, time.time()
    for name, (build, expected, want) in SCENARIOS.items():
        if only and only not in name:
            continue
        out[name] = {}
        for vname, mods in VARIANTS.items():
            if vname in SKIP.get(name, ()):
                continue
            v = {**BASE, **mods}
            tally, examples = defaultdict(int), []
            for left in (False, True):
                built = build(v["k"], left)
                hands = [(transform(f, v), n == 1) for n, f in enumerate(built)] if isinstance(built, tuple) else [(transform(built, v), left)]
                for seed in range(3):
                    result = run(hands, v, seed + 3 * left)
                    verdict = judge(*result, expected, want)
                    tally[verdict] += 1
                    if verdict != "对" and len(examples) < 2:
                        examples.append({"左手": left, "种子": seed, "事件": result[0], "滚动": round(result[1], 2)})
            out[name][vname] = {"结果": dict(tally), "例子": examples}
        print(f"{name}  {time.time() - began:.0f} 秒", flush=True)
    if save:
        with open(save, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=1)
    names = list(VARIANTS)
    print("\n" + " " * 30 + " ".join(f"{i:>2}" for i in range(len(names))))
    for name, row in out.items():
        print(f"{name[:14]:　<15}" + " ".join(f"{row[v]['结果'].get('对', 0):>2}" if v in row else " -" for v in names))
    print()
    for i, v in enumerate(names):
        print(f"{i:>2} {v}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
