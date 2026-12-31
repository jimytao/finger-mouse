"""模拟的三维手，用来测试手势逻辑。"""
import math

import numpy as np

FPS = 30
FRAME = (640, 480)
# 一个姿势：index middle ring pinky 各指弯曲程度，0 伸直 1 收起；pinch 拇指贴近食指尖的程度；
#           roll 顺时针；pitch 手指向镜头倾倒；yaw 左右侧转；x, y, z 位移（米，右、下、远为正）；thumb 拇指往外伸直；
#           press 拇指按向掌心
KEYS = ("index", "middle", "ring", "pinky", "pinch", "roll", "pitch", "yaw", "x", "y", "z", "thumb", "press")


def pose(**kw):
    return np.array([float(kw.get(k, 0.0)) for k in KEYS])


def fist(**kw):
    return pose(**{**dict(index=1, middle=1, ring=1, pinky=1), **kw})


def pinched(rest=0.35, **kw):
    return pose(**{**dict(index=.35, middle=rest, ring=rest, pinky=rest, pinch=1), **kw})


def two(**kw):
    return pose(**{**dict(ring=.9, pinky=.9), **kw})


def call(**kw):
    return pose(**{**dict(index=1, middle=1, ring=.9, thumb=1), **kw})


def point(**kw):
    return pose(**{**dict(middle=.95, ring=.95, pinky=.9), **kw})


def thumb_up(left=False, **kw):
    return fist(thumb=1, roll=-90 if left else 90, **kw)


def thumb_side(way, left=False, **kw):
    """大拇指往旁边指，way: -1 左，1 右。小臂竖着，手心朝前或朝自己，拇指就指向两边。"""
    return fist(thumb=1, yaw=0 if (way < 0) != left else 180, **kw)


def back(curl=.55, **kw):
    """手背朝镜头，四指收着，但像真实录制里那样显得没收紧。"""
    return pose(**{**dict(index=curl, middle=curl, ring=curl, pinky=curl, yaw=180), **kw})


def _rot(axis, deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return np.array({"x": [[1, 0, 0], [0, c, s], [0, -s, c]],
                     "y": [[c, 0, s], [0, 1, 0], [-s, 0, c]],
                     "z": [[c, -s, 0], [s, c, 0], [0, 0, 1]]}[axis])


def hand(p, left=False):
    """21 个关节点（米），手腕在原点。"""
    curls, pinch, (roll, pitch, yaw) = p[:4], p[4], p[5:8]
    pts = np.zeros((21, 3))
    fingers = [(-.025, -.09, (.04, .025, .02)), (0, -.095, (.045, .028, .02)),
               (.02, -.09, (.04, .026, .02)), (.04, -.08, (.032, .02, .018))]
    for k, (x, y, seg) in enumerate(fingers):
        q, a = np.array([x, y, 0.0]), 0.0
        pts[5 + 4 * k] = q
        for j, (length, bend) in enumerate(zip(seg, (80, 100, 60))):
            a += math.radians(8 + bend * curls[k])
            q = q + length * np.array([0, -math.cos(a), -math.sin(a)])
            pts[6 + 4 * k + j] = q
    # 拇指：张开时在旁边，收拳时压在手指上，捏合时贴到食指尖
    thumb = np.array([[-.03, -.02, 0], [-.05, -.045, 0], [-.065, -.065, 0], [-.08, -.08, 0]])
    tucked = np.array([[-.03, -.02, -.01], [-.04, -.045, -.025], [-.03, -.065, -.04], [-.01, -.07, -.045]])
    thumb = thumb + (tucked - thumb) * curls.min()
    target = pts[8] + [-.01, .004, 0]
    thumb = thumb + (target - thumb[3]) * pinch * np.array([[0], [.3], [.7], [1]])
    out = np.array([[-.03, -.02, 0], [-.06, -.045, 0], [-.09, -.055, 0], [-.115, -.06, 0]])
    pts[1:5] = thumb + (out - thumb) * p[11]
    pressed = np.array([[-.03, -.02, -.01], [-.04, -.045, -.02], [-.035, -.065, -.03], [-.015, -.075, -.035]])
    pts[1:5] += (pressed - pts[1:5]) * p[12]
    if left:
        pts[:, 0] *= -1
    return pts @ (_rot("z", roll) @ _rot("y", yaw) @ _rot("x", pitch)).T


def hold(sec, p=None):
    return [pose() if p is None else p] * round(sec * FPS)


def move(sec, a, b):
    n = max(round(sec * FPS), 1)
    return [a + (b - a) * (1 - math.cos(math.pi * (i + 1) / n)) / 2 for i in range(n)]


def path(*steps):
    """path(起点, (秒, 姿势), (秒, 姿势)...)：依次移动过去；姿势不变就是停住。"""
    out, now = [], steps[0]
    for sec, p in steps[1:]:
        out += move(sec, now, p)
        now = p
    return out


def views(frames, distance=0.6, left=False, noise=0.0008, seed=0):
    """逐帧给出 (时间, 像素坐标, 三维坐标)。"""
    rng = np.random.default_rng(seed)
    for i, p in enumerate(frames):
        world = hand(p, left) + rng.normal(0, noise, (21, 3))
        cam = world + [p[8], p[9] + .05, distance + p[10]]
        yield i / FPS, 457 * cam[:, :2] / cam[:, 2:] + [320, 240], world
