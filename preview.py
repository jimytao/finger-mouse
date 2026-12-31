"""打开摄像头，显示手部关节和识别到的手势。打开控制后，手势会真的操作电脑。

画面只在本机内存里处理，不保存。录制时只保存关节坐标。
"""
import argparse
import ctypes
import json
import sys
import threading
import time
import traceback
from collections import deque
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import BaseOptions, vision
from PIL import Image, ImageDraw, ImageFont

import control
import gestures as g
import overlay
import replay
from lang import T

HERE = Path(__file__).resolve().parent
MODEL = HERE / "models" / "hand_landmarker.task"
WINDOW = "Finger Mouse"
VIEW_W, VIEW_H = 960, 720
BUTTON = (VIEW_W - 176, VIEW_H - 56, VIEW_W - 14, VIEW_H - 12)      # “打开控制”按钮

NAMES = {
    g.START: T("开始识别", "Tracking on"), g.STOP: T("停止识别", "Tracking off"), g.DESKTOP: T("全部最小化 / 恢复", "Minimize all / restore"),
    g.CLICK: T("点击", "Click"), g.VOICE: T("语音输入", "Voice typing"), g.PLAY: T("播放 / 暂停", "Play / pause"),
    g.NEXT_WINDOW: T("下一个窗口", "Next window"), g.PREV_WINDOW: T("上一个窗口", "Previous window"),
    g.PAGE_NEXT: T("下一页 / 快进 / 下一首", "Next slide / forward / next track"),
    g.PAGE_PREV: T("上一页 / 快退 / 上一首", "Previous slide / back / previous track"),
}
POSES = {g.OPEN: T("张开手掌", "open palm"), g.FIST: T("握拳", "fist"), g.PINCH: T("捏住", "pinch"), g.TWO: T("两指并拢", "two fingers"), g.POINT: T("食指指着", "pointing"), g.CALL: T("打电话", "phone call"), g.THUMB: T("竖大拇指", "thumb up"), g.THUMB_LEFT: T("大拇指往左", "thumb left"), g.THUMB_RIGHT: T("大拇指往右", "thumb right"), g.OTHER: T("其他", "other")}
RESULTS = {replay.LEFT: T("向左拖", "scroll left"), replay.RIGHT: T("向右拖", "scroll right"), replay.UP: T("向上拖", "scroll up"), replay.DOWN: T("向下拖", "scroll down"), replay.IN: T("放大", "zoom in"), replay.OUT: T("缩小", "zoom out"), **NAMES}
# 录制：(文件名_哪只手, 做什么)。_both 表示双手，每个手势做 REPS 次；idle 是自由活动，用来查误触发；far_ 开头的要坐远了录
TAKES = [
    ("far_swipe_down_right", T("【坐远】两指并拢，往下挥", "Sit far away: two fingers together, swipe down")),
    ("far_swipe_right_right", T("【坐远】两指并拢，往右挥", "Sit far away: two fingers together, swipe right")),
    ("far_drag_up_right", T("【坐远】捏住，往上拖，再松开", "Sit far away: pinch, drag up, let go")),
    ("far_drag_down_right", T("【坐远】捏住，往下拖，再松开", "Sit far away: pinch, drag down, let go")),
    ("far_click_right", T("【坐远】伸出食指，停稳，大拇指按一下", "Sit far away: point, hold still, press your thumb once")),
    ("far_point_right", T("【坐远】只伸食指，慢慢画一个圈，不点击", "Sit far away: point and slowly draw a circle, no click")),
]
REPS = 3
INTRO, READY, REST, IDLE = 3.0, 2.0, 1.5, 20.0      # 各阶段停多少秒
BLINK = 0.3            # 准备时，手有这么短的时间没看清不算（秒）
GONE = 1.2             # 做动作时，手不见了这么久才让用户重来（秒）。动得快时画面会糊，有几帧看不到手是正常的
LOOP = T(["张开手掌", "准备", "做动作", "握拳结束"], ["Open palm", "Get ready", "Do it", "Fist to finish"])
BONES = [(c.start, c.end) for c in vision.HandLandmarksConnections.HAND_CONNECTIONS]
SIZE = (640, 480)      # 手的坐标统一换算到这么大的画面里，不管摄像头实际多清楚。录制里存的也是它
# 从清楚的开始试。实测手离 1.3 米时，同样 150 帧，640x480 找到手 91 次，1280x720 找到 136 次，1920x1080 没有更好
CAMERA_SIZES = ((1280, 720), SIZE)
FAST_ENOUGH = 20       # 每秒至少这么多帧才用
FOCAL = 457 / 640      # 假设摄像头视角约 70 度，用来粗估距离
PALM_M = 0.095         # 假设手腕到中指根约 9.5 厘米

_fonts = {}


def font(size):
    if size not in _fonts:
        _fonts[size] = ImageFont.truetype("msyh.ttc", size)
    return _fonts[size]


def open_at(index, size):
    # DirectShow 不到 1 秒打开；默认的 MSMF 在这台电脑上曾要 27 秒。
    # 清楚的画面必须用 MJPG 压缩格式，不然只有 5~10 帧/秒，而且要在打开时就指定，之后再设常常不生效
    mjpg = [] if size == SIZE else [cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG")]
    cam = cv2.VideoCapture(index, cv2.CAP_DSHOW, mjpg + [cv2.CAP_PROP_FRAME_WIDTH, size[0], cv2.CAP_PROP_FRAME_HEIGHT, size[1],
                                                         cv2.CAP_PROP_FPS, 30])
    cam.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    return cam


def frame_rate(cam, seconds=0.6):
    """实际每秒能拿到几帧。打不开就是 0。"""
    if not cam.isOpened() or not cam.read()[0]:
        return 0.0
    start = now = time.perf_counter()
    n = 0
    while now - start < seconds:
        n += bool(cam.read()[0])
        now = time.perf_counter()
    return n / (now - start)


def open_camera(index, opener=open_at):
    """用够快的画面里最清楚的那种。都不够快（多半是光线暗），就用没比最快的慢多少的里面最清楚的。"""
    rates = []
    for size in CAMERA_SIZES:
        cam = opener(index, size)
        rates.append(frame_rate(cam))
        if rates[-1] >= FAST_ENOUGH:
            return cam
        cam.release()
    best = next(size for size, rate in zip(CAMERA_SIZES, rates) if rate >= 0.8 * max(rates))
    return opener(index, best)


class Latest:
    """在单独的线程里一直读摄像头，read() 等到下一张新画面就给出最新的那张。这样解压画面不占识别的时间，也不会越积越慢。"""

    def __init__(self, cam):
        self.cam, self.news, self.shot, self.on = cam, threading.Condition(), None, True
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        while self.on:
            ok, frame = self.cam.read()
            with self.news:
                self.shot = (ok, frame)
                self.news.notify()
            if not ok:
                time.sleep(0.03)         # 摄像头断开时会立刻返回，别空转

    def read(self, wait=2.0):
        with self.news:
            self.news.wait_for(lambda: self.shot, wait)
            shot, self.shot = self.shot, None
        return shot or (False, None)

    def release(self):
        self.on = False
        self.thread.join(3)
        self.cam.release()


def middle(frame):
    """镜像，并只留中间 4:3 的部分：宽画面两边多出来的地方，会让模型找手时手显得更小。"""
    h, w = frame.shape[:2]
    cut = max(w - h * SIZE[0] // SIZE[1], 0) // 2
    return cv2.flip(frame[:, cut:w - cut], 1)


def has_picture(cam, wait=3.5):
    """摄像头被别的程序占着时，Windows 只给一张黑底、闪着小图标的图，每秒一帧。等一会儿看有没有真的画面。"""
    start = time.perf_counter()
    while time.perf_counter() - start < wait:
        ok, frame = cam.read()
        if ok and np.median(frame) > 0:
            return True
    return False


def make_detector():
    # 用内存加载，避免路径里有空格或中文时出错
    return vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
        base_options=BaseOptions(model_asset_buffer=MODEL.read_bytes()),
        running_mode=vision.RunningMode.VIDEO, num_hands=2))


def detect(detector, frame, ms):
    """返回 [(左右, 把握, 坐标, 三维坐标)]，坐标按 SIZE 大小的画面算。frame 必须已经镜像。"""
    w, h = SIZE
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    r = detector.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), ms)
    # 模型按未镜像的画面判断左右，这里的画面镜像过，所以对调
    return [("Left" if side[0].category_name == "Right" else "Right", side[0].score,
             np.array([[p.x * w, p.y * h] for p in lm]),
             np.array([[p.x, p.y, p.z] for p in world]))
            for lm, world, side in zip(r.hand_landmarks, r.hand_world_landmarks, r.handedness)]


class DemoPage:
    """画面右边的示例页面，跟着捏住拖动一起滚，跟着双手缩放，用来感受手感。"""
    SPEED = 220              # 手移动一个手掌的长度，页面移动多少像素

    def __init__(self):
        self.pos, self.side, self.ring, self.zoom = 0.0, 0.0, 0, 1.0
        self.dot, self.trail = np.array([VIEW_W / 2, VIEW_H / 2]), control.Trail()

    def feed(self, t, events):
        self.ring = max(self.ring - 1, 0)
        for name, value in events:
            if name == g.SCROLL:
                self.side += value[0] * self.SPEED
                self.pos += value[1] * self.SPEED
            elif name == g.ZOOM:
                self.zoom = min(max(self.zoom * 1.1 ** (value / control.ZOOM_STEP), 0.5), 2.0)
            elif name == g.MOVE:
                step = np.array(value[:2]) * control.aim_gain(value[2]) * VIEW_W
                self.dot = np.clip(self.dot + step, 0, [VIEW_W, VIEW_H])
                self.trail.add(t, self.dot)
            elif name == g.HOLD and self.trail.rows:
                self.dot = self.trail.at(value)
            elif name == g.CLICK:
                self.ring = 10

    def draw_dot(self, d):
        """示例鼠标：黄点跟着食指走，点击时出现一个圈。"""
        x, y = self.dot
        d.ellipse((x - 7, y - 7, x + 7, y + 7), fill=(255, 210, 60), outline="black")
        if self.ring:
            r = 34 - 2 * self.ring
            d.ellipse((x - r, y - r, x + r, y + r), outline=(255, 210, 60), width=4)

    def draw(self, d):
        left, top, right, bottom = VIEW_W - 250, 240, VIEW_W - 14, VIEW_H - 80
        d.rectangle((left, top, right, bottom), fill=(250, 250, 250, 215))
        gap, size = int(46 * self.zoom), int(18 * self.zoom)
        step = int(60 * self.zoom)          # 竖着的格线跟着左右拖动走，看得出横向移动
        for x in range(left + int(self.side % step), right, step):
            d.line((x, top, x, bottom), fill=(200, 210, 230, 255), width=1)
        first = int((-self.pos) // gap)
        for i in range(first, first + (bottom - top) // gap + 2):
            y = top + i * gap + self.pos
            if top <= y <= bottom - 1.5 * size:
                d.text((left + 14, y), T(f"示例页面　第 {i + 1} 行", f"Sample page, line {i + 1}"), font=font(size), fill=(40, 40, 40))


def distance_cm(hand):
    """手离镜头大约多远（厘米）。"""
    return 100 * PALM_M * FOCAL * SIZE[0] / hand.size


def draw(frame, seen, last, stats, guide=None, page=None):
    """seen: [(左右, HandGestures)]。guide: 录制时的 (大字, 小字, 走到第几步)。"""
    view = cv2.resize(frame, (VIEW_W, VIEW_H))
    scale = VIEW_W / SIZE[0]
    for _, hand in seen:
        color = (90, 220, 90) if hand.active else (170, 170, 170)
        p = (hand.pts * scale).astype(int)
        for a, b in BONES:
            cv2.line(view, tuple(map(int, p[a])), tuple(map(int, p[b])), color, 2, cv2.LINE_AA)
        for q in p:
            cv2.circle(view, tuple(map(int, q)), 4, (255, 255, 255), -1, cv2.LINE_AA)

    img = Image.fromarray(cv2.cvtColor(view, cv2.COLOR_BGR2RGB))
    d = ImageDraw.Draw(img, "RGBA")
    d.rectangle((0, 0, VIEW_W, 40), fill=(0, 0, 0, 150))
    d.text((14, 8), stats, font=font(18), fill="white")
    foot = T("食指 移动鼠标，拇指按 点击　打电话 语音输入　大拇指 往上 播放/暂停，往左 上一个，往右 下一个　　R 录制　Q 退出", "Point: mouse   Press thumb: click   Phone call: voice typing   Thumb up: play/pause, left: previous, right: next   R: record   Q: quit")
    low = [s for s, h in seen if h.pts[:, 1].max() > 0.97 * SIZE[1] or h.pts[:, 1].min() < 0.03 * SIZE[1]
           or h.pts[:, 0].max() > 0.98 * SIZE[0] or h.pts[:, 0].min() < 0.02 * SIZE[0]]
    if low:
        d.text((VIEW_W / 2, VIEW_H - 90), T("手快出画面了，往中间放一点", "Hand is leaving the picture, move it to the middle"), font=font(26), fill=(255, 120, 100),
               anchor="mm", stroke_width=2, stroke_fill="black")
    if guide:
        d.rectangle((0, 52, VIEW_W, 240), fill=(0, 0, 0, 170))
        for i, word in enumerate(LOOP if guide[2] is not None else []):
            now = i == guide[2]
            d.text((VIEW_W * (i + 0.5) / 4, 210), f"{i + 1} {word}", font=font(24 if now else 19), anchor="mm",
                   fill=(120, 240, 120) if now else (150, 150, 150))
        d.text((VIEW_W / 2, 95), guide[0], font=font(40), fill=(255, 210, 90), anchor="mm")
        d.text((VIEW_W / 2, 150), guide[1], font=font(24), fill="white", anchor="mm")
        if seen:
            cm = distance_cm(seen[0][1])
            d.text((VIEW_W / 2, 180), T(f"离镜头约 {cm:.0f} 厘米", f"About {cm:.0f} cm from the camera"), font=font(19), fill=(150, 210, 255), anchor="mm")
        foot = T("空格 暂停/继续      B 重录      N 跳过这个手势      Q 退出（录完的都已保存）", "Space: pause     B: redo     N: skip this gesture     Q: quit (finished takes are saved)")
    else:
        for side, hand in seen:
            left = side == "Left"
            x = 14 if left else VIEW_W - 274
            cm = distance_cm(hand)
            d.rectangle((x, 52, x + 260, 172), fill=(0, 0, 0, 150))
            d.text((x + 10, 58), f"{T('左手', 'Left') if left else T('右手', 'Right')}  {T('识别中', 'tracking') if hand.active else T('未开始', 'waiting')}",
                   font=font(20), fill=(120, 240, 120) if hand.active else (220, 220, 220))
            for j, line in enumerate((T("手形：", "Shape: ") + POSES[hand.pose],
                                      T("手指伸直 ", "Fingers straight ") + " ".join(f"{f * 100:.0f}" for f in hand.fingers),
                                      T(f"捏合距离 {hand.gap:.2f}　约 {cm:.0f} 厘米", f"Pinch gap {hand.gap:.2f}   about {cm:.0f} cm"))):
                d.text((x + 10, 88 + 26 * j), line, font=font(17), fill="white")
        if page:
            page.draw(d)
        if last:
            d.text((VIEW_W / 2, VIEW_H - 120), last, font=font(54), fill="white", anchor="mm",
                   stroke_width=3, stroke_fill="black")
    if page and any(h.active and h.pose == g.POINT for _, h in seen) or page and page.ring:
        page.draw_dot(d)
    d.rectangle((0, VIEW_H - 66, VIEW_W, VIEW_H), fill=(0, 0, 0, 150))
    d.text((14, VIEW_H - 62), T("张开手掌 开始　握拳 停止　捏住拖 滚动，双手捏住 缩放　两指挥 换窗口，往下 最小化", "Open palm: start   Fist: stop   Pinch, drag: scroll   Both pinch: zoom   Two fingers: windows"), font=font(T(19, 17)), fill="white")
    d.text((14, VIEW_H - 33), foot, font=font(T(17, 15)), fill=(210, 210, 210))
    if not guide:
        d.rounded_rectangle(BUTTON, 8, fill=(40, 150, 80))
        d.text(((BUTTON[0] + BUTTON[2]) / 2, (BUTTON[1] + BUTTON[3]) / 2), T("打开控制 (C)", "Start control (C)"), font=font(19), fill="white", anchor="mm")
    return cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR)


class Recorder:
    """带着用户录手势，把关节坐标写进 data/，不含画面。

    每一次都是一个闭环：张开手掌 -> 准备 -> 做动作 -> 握拳结束。
    每一步都等用户做到了才往下走，不按固定节拍。
    """

    def __init__(self, folder=HERE / "data"):
        self.folder, self.index, self.on, self.paused = folder, 0, False, False
        self.camera = None                   # 摄像头实际的宽和高，一起存下来，好比较清楚和不清楚的录制

    def begin(self, t, index=0):
        self.on, self.paused, self.index = True, False, index
        self.origin, self.rows, self.reps = t, [], []
        self.go("intro", t)

    def go(self, stage, t):
        self.stage, self.since = stage, t
        self.good_at = t                     # 上次看清手、而且在识别中的时间
        if stage == "do":
            self.did, self.go_at = [], t

    def key(self, key, t):
        if key in (ord("r"), ord("R")) and not self.on:
            self.begin(t)
        elif self.on and key == ord(" "):
            self.paused = not self.paused
            if not self.paused:
                self.begin(t, self.index)       # 暂停后这个手势从头录
        elif self.on and key in (ord("b"), ord("B")):
            back = 0 if self.reps else 1        # 已经做过几次就重录这个，否则回到上一个
            self.begin(t, max(self.index - back, 0))
        elif self.on and key in (ord("n"), ord("N")):
            self.finish(t)

    def finish(self, t):
        """存下这个手势（做过至少一次的话），进入下一个。"""
        self.save()
        if self.index + 1 < len(TAKES):
            self.begin(t, self.index + 1)
        else:
            self.on = False
            print(T("全部录完", "All takes recorded"))

    def step(self, t, detections, seen, events):
        """推进一帧，返回要显示的 (大字, 小字, 走到第几步)。"""
        if not self.on:
            return None
        name, hint = TAKES[self.index]
        title = f"{hint}　（{self.index + 1}/{len(TAKES)}）"
        if self.paused:
            return T("已暂停", "Paused"), title, None
        self.rows.append({"t": round(t - self.origin, 4), "hands": [
            [side, round(float(score), 3), p.round(2).tolist(), w.round(5).tolist()]
            for side, score, p, w in detections]})
        passed, count = t - self.since, T(f"第 {len(self.reps) + 1}/{REPS} 次", f"Try {len(self.reps) + 1} of {REPS}")
        both = name.endswith("_both")
        active = any(h.active for _, h in seen)
        ready = sum(h.active for _, h in seen) >= (2 if both else 1)

        if self.stage == "intro":
            if passed >= INTRO:
                self.go("free" if name == "idle" else "wait", t)
            return T("下一个手势", "Next gesture"), title, None
        if self.stage == "free":
            if passed >= IDLE:
                self.add_rep(t)
                self.finish(t)
            return T("自由活动", "Move freely"), T(f"{title}　还剩 {max(IDLE - passed, 0):.0f} 秒", f"{title}   {max(IDLE - passed, 0):.0f} s left"), None
        if self.stage == "wait":                 # 一直等到手掌张开、开始识别
            if ready:
                self.go("ready", t)
            return T("两只手都张开，停一下", "Open both palms and hold") if both else T("张开手掌，停一下", "Open your palm and hold"), f"{title}　{count}", 0
        if self.stage == "ready":
            if ready:
                self.good_at = t
            if t - self.good_at > BLINK:
                self.go("wait", t)
            elif ready and passed >= READY:
                self.go("do", t)
            return T(f"准备… {max(READY - passed, 0) + 0.5:.0f}", f"Get ready… {max(READY - passed, 0) + 0.5:.0f}"), f"{title}　{count}", 1
        if self.stage == "do":
            self.did += events
            if active:
                self.good_at = t
            elif any(h.pose == g.FIST for _, h in seen):
                self.add_rep(t)
                self.go("rest", t)
            elif t - self.good_at > GONE:        # 手离开画面或太久没动，这次不算
                self.go("again", t)
            busy = passed > 1.5
            done = T("做完了两只手都握拳", "When done, make fists with both hands") if both else T("做完了就握拳", "When done, make a fist")
            return (done if busy else T("做！", "Go!")), f"{title}　{count}", 3 if busy else 2
        if self.stage == "again":
            if passed >= REST:
                self.go("wait", t)
            return T("手不见了，这次重来", "Lost sight of your hand, let's redo this one"), title, None
        # rest：告诉用户刚才认成了什么，再进入下一次
        if passed >= REST:
            if len(self.reps) >= REPS:
                self.finish(t)
            else:
                self.go("wait", t)
        got = T("、", ", ").join(RESULTS[k] for k in replay.labels(self.did)) or T("没认出来，已记下", "nothing (saved anyway)")
        return T(f"好，第 {len(self.reps)} 次完成", f"Done, {len(self.reps)} of {REPS}"), T(f"识别到：{got}", f"Recognized: {got}"), None

    def add_rep(self, t):
        start = self.since if self.stage == "free" else self.go_at
        self.reps.append({"go": round(start - self.origin, 4), "end": round(t - self.origin, 4)})

    def save(self):
        if not self.reps:
            return
        self.folder.mkdir(exist_ok=True)
        name = TAKES[self.index][0]
        path = self.folder / f"{name}_{time.strftime('%Y%m%d_%H%M%S')}.json"
        path.write_text(json.dumps({"name": name, "camera": self.camera, "reps": self.reps, "rows": self.rows}), encoding="utf-8")
        print(T("已保存", "Saved"), path.name, "x", len(self.reps))
        self.reps = []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--camera", type=int, default=0)
    ap.add_argument("--record", action="store_true", help=T("直接开始录制", "start recording right away"))
    ap.add_argument("--control", action="store_true", help=T("一启动就打开控制", "start controlling right away"))
    ap.add_argument("--seconds", type=float, help=T("运行几秒后自动退出（测试用）", "quit after this many seconds (for tests)"))
    ap.add_argument("--headless", action="store_true", help=T("不显示窗口（测试用）", "show no window (for tests)"))
    ap.add_argument("--lang", choices=("zh", "en"), help=T("界面语言", "interface language"))
    args = ap.parse_args()

    print(T("正在打开摄像头……", "Opening the camera..."))
    cam = open_camera(args.camera)
    if not cam.isOpened() or not cam.read()[0]:
        cam.release()
        sys.exit(T("打不开摄像头。请关掉正在使用摄像头的程序（会议、相机等），"
                   "再检查 Windows 设置里的摄像头权限。",
                   "Can't open the camera. Close other programs that use it (meetings, Camera app), "
                   "then check the camera permission in Windows Settings."))
    if not has_picture(cam):
        cam.release()
        sys.exit(T("摄像头画面全黑，多半是另一个程序正在用它。\n"
                   "如果 control.bat 还开着，先右键小窗退出，再重新打开。也看一下镜头盖有没有合上。",
                   "The camera picture is black, most likely because another program is using it.\n"
                   "If control.bat is still running, right-click its small window to quit, then try again. "
                   "Also check the lens cover."))
    cam = Latest(cam)
    detector = make_detector()
    tracker, page, why = g.Tracker(), DemoPage(), ""
    rec, last, last_t = Recorder(), "", -1e9
    times, costs = deque(maxlen=60), deque(maxlen=60)
    ctl, mini, hwnd, clicked = control.Controller(), None, None, []

    def on_mouse(event, x, y, *_):
        if event == cv2.EVENT_LBUTTONUP and BUTTON[0] <= x <= BUTTON[2] and BUTTON[1] <= y <= BUTTON[3]:
            clicked.append(1)

    def start_control():
        """收起大窗口，换成迷你小窗，手势开始真的操作电脑。"""
        nonlocal mini
        cv2.destroyAllWindows()
        mini = overlay.Mini(BONES)
        print(T("控制已打开。小窗：", "Control is on. Small window: ") + overlay.HELP.replace("\n", "　"))

    if not args.headless and not args.control:
        cv2.namedWindow(WINDOW)
        cv2.setMouseCallback(WINDOW, on_mouse)
        hwnd = overlay.find(WINDOW)
    start, ms, misses = time.perf_counter(), -1, 0
    if args.record:
        rec.begin(0.0)
    elif args.control:
        start_control()
    try:
        while True:
            ok, frame = cam.read()
            if not ok:
                misses += 1
                if misses > 30:
                    sys.exit(T("摄像头断开了。", "The camera was disconnected."))
                continue
            misses = 0
            t = time.perf_counter() - start
            rec.camera = frame.shape[1::-1]
            frame = middle(frame)
            ms = max(ms + 1, int(t * 1000))
            found = detect(detector, frame, ms)
            costs.append((time.perf_counter() - start - t) * 1000)
            times.append(t)
            seen, all_events = [], []
            for side, hand, events in tracker.update(t, found):
                seen.append((side, hand))
                all_events += events
                for name, value in events:
                    if name == g.ZOOM:
                        last, last_t = RESULTS[replay.IN if value > 0 else replay.OUT], t
                    if name in NAMES:
                        last, last_t = NAMES[name], t
                        if not rec.on:
                            print(f"{t:7.2f}s  {T('左手', 'Left ') if side == 'Left' else T('右手', 'Right')}  {last}")
            page.feed(t, all_events)
            if mini and ctl.on == mini.paused:       # 单击小窗：暂停或继续
                ctl.turn(not mini.paused)
                print(T("控制已暂停", "Control paused") if mini.paused else T("控制中", "Control on"))
            ctl.handle(t, all_events, any(h.active and h.pose in (g.TWO, g.OTHER) for _, h in seen),
                       any(h.active and h.pose == g.PINCH for _, h in seen))
            fps = (len(times) - 1) / (times[-1] - times[0]) if len(times) > 1 else 0
            stats = T(f"{fps:.0f} 帧/秒    识别 {np.median(costs):.0f} 毫秒    看到 {len(found)} 只手", f"{fps:.0f} fps    {np.median(costs):.0f} ms per frame    hands seen: {len(found)}")
            if mini:
                alive = mini.show(t, seen, SIZE, all_events)
            else:
                view = draw(frame, seen, last if t - last_t < 1.2 else "", stats,
                            rec.step(t, found, seen, all_events), page)
            if args.seconds and t > args.seconds:
                why = T("测试时间到", "time limit reached")
                break
            if args.headless:
                continue
            if mini:
                if not alive:
                    why = T("在小窗上点了右键", "right-clicked the small window")
                    break
                continue
            cv2.imshow(WINDOW, view)
            key = cv2.waitKey(1) & 0xFF
            if not overlay.alive(hwnd):
                why = T("窗口被关掉", "window closed")
                break
            if key in (ord("q"), ord("Q"), 27):
                why = T("按了 Q 或 Esc", "Q or Esc pressed")
                break
            if not rec.on and (clicked or key in (ord("c"), ord("C"))):
                start_control()
                continue
            clicked.clear()
            rec.key(key, t)
    finally:
        ctl.turn(False)          # 万一 Alt 还按着，一定要放开
        if rec.on:
            rec.save()           # 中途退出也留下已经做完的几次
        cam.release()
        detector.close()
        if mini:
            mini.destroy()
        cv2.destroyAllWindows()
    print(T(f"已退出：{why}。{stats}", f"Exited: {why}. {stats}"))


def popup(text):
    ctypes.windll.user32.MessageBoxW(None, text, WINDOW, 0x30 | 0x10000)      # 警告图标 | 放到最前


def run(show=popup):
    """没有命令窗口时（用 pythonw 打开），出错改用弹窗告诉用户，不然会毫无反应。"""
    if sys.stderr is not None:
        return main()
    try:
        main()
    except SystemExit as e:
        if isinstance(e.code, str):
            show(e.code)
        raise
    except Exception:
        show(T("程序出错了：", "Something went wrong:") + "\n\n" + traceback.format_exc()[-1500:])
        raise


if __name__ == "__main__":
    run()
