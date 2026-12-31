"""手势识别逻辑：输入手部关节坐标，输出手势事件。不碰摄像头，也不控制电脑。

手的形状决定做什么，移动方向决定往哪走。
所有长度都除以手掌大小，所以坐近坐远用同一套阈值。
"""
from collections import deque
import math

import numpy as np

WRIST, THUMB_MCP, THUMB_TIP, INDEX_MCP, INDEX_TIP, MIDDLE_MCP, MIDDLE_TIP, PINKY_MCP = 0, 2, 4, 5, 8, 9, 12, 17
MCPS = [5, 9, 13, 17]
TIPS = [8, 12, 16, 20]

# 手形
OPEN, FIST, PINCH, TWO, POINT = "open", "fist", "pinch", "two", "point"
CALL, THUMB, OTHER = "call", "thumb", "other"
THUMB_LEFT, THUMB_RIGHT = "thumb_left", "thumb_right"    # 画面里的左右，画面是镜像的，所以就是用户自己的左右

# 事件：每个事件是 (名字, 数值)，只有滚动、缩放、移动和停住鼠标用到数值
START, STOP = "start", "stop"
SCROLL = "scroll"            # 捏住拖动，数值 = (右移, 下移)：这一帧页面该跟着手走多少（手掌长度）。已按方向锁处理过
PAN = "pan"                  # 同一次拖动，不锁方向的移动，数值同上。在地图里用它拖地图
DRAG_START, DRAG_END = "drag_start", "drag_end"   # 捏住后真的开始拖了 / 拖过以后松开了
PAGE_NEXT, PAGE_PREV = "page_next", "page_prev"   # 大拇指往右指 = 下一个，往左指 = 上一个，和键盘的左右箭头一致
NEXT_WINDOW, PREV_WINDOW = "next_window", "prev_window"
DESKTOP = "desktop"          # 全部最小化，再来一次就恢复
ZOOM = "zoom"                # 双手缩放，数值 = 两手拉开了多少个手掌，靠近是负数
MOVE = "move"                # 食指移动鼠标，数值 = (右移, 下移, 速度)，单位是手掌长度
HOLD = "hold"                # 大拇指开始动了：鼠标停住，并退回到这个时刻的位置
CLICK = "click"              # 大拇指按一下
VOICE, PLAY = "voice", "play"                # 语音输入 / 播放暂停

# ---- 可以调的参数 ----
START_HOLD = 0.35        # 张开手掌多久开始识别（秒）
START_SLOW = 0.6         # 手掌歪着，或者刚握拳停止后的 RESTART_GAP 秒内，要张开这么久，免得误开始
START_UPRIGHT = 0.55     # 指根比手腕高出这么多（手掌长度）才算竖着
RESTART_GAP = 2.0
START_SPEED = 2.5        # 张开手掌时，手移动得比这快就算在晃手（手掌长度/秒）
START_WAVE = 0.5         # 晃手也算数，因为人会晃手示意“看这里”，但只按这个比例计时
START_JITTER = 4         # 先扣掉这么多像素的抖动。手离得远时，一两个像素看起来就像在动
FIST_HOLD = 0.15         # 握拳保持多久停止识别（秒）
FIST_BACK = 0.3          # 手背朝镜头的握拳要保持这么久：看得没那么准，手指合拢的途中也会有一瞬间像它（秒）
FIST_AFTER_THUMB = 0.4   # 刚伸过大拇指时要握这么久：转手腕、张开手的途中会有一瞬间像握拳（秒）
LOST_TIMEOUT = 1.0       # 手离开画面多久就停止识别（秒）
IDLE_TIMEOUT = 15.0      # 多久没做手势就停止识别（秒）

STRAIGHT = 0.65          # 手指伸直程度高于它算“伸直”（1 伸直，0 完全弯曲）
FOLDED = 0.45            # 低于它算“收起”
FIST_LEVEL = 0.30        # 四指平均低于它，而且食指也收紧，算“握拳”
# 手背朝镜头握拳：看不到手指怎么弯，模型会以为没收紧，但画面里指尖都贴着指根。
# 实测伸直程度平均 0.23~0.38，指尖离指根 0.08~0.35；真的捏住时其他手指是张开的，这样的样子最多闪过 0.1 秒
BACK_FINGERS = (0.18, 0.42)   # 四指平均伸直程度在这之间。更低的由上面的 FIST_LEVEL 管
BACK_FINGER = 0.55       # 没有一根比这直
BACK_CURL = 0.40         # 指尖离指根平均不超过这么远（手掌长度）
BACK_TURN = 0.3          # 手背要确实朝着镜头。实测手背 0.55~0.7，手心 -0.5 以下
BACK_GAP = 0.52          # 大拇指也收着：拇指尖离食指尖不超过这么远
PINCH_SAG = 0.35         # 捏住后其他手指比捏时弯了这么多，说明手已经放松，算“松开”
PINKY_UP = 0.40          # “打电话”：小指伸直高于它，而且比其他三指直 PINKY_LEAD 以上。
PINKY_LEAD = 0.30        # 实测真握拳时小指低于 0.14，最多只比其他指直 0.08
# 伸出大拇指（往上、左、右）。手背朝镜头时，收着的四指会显得没收紧，大拇指也是斜的，所以不能只按握拳的标准
THUMB_FINGERS = 0.42     # 四指平均伸直程度低于它，而且没有一根超过 THUMB_FINGER。实测手背朝镜头时约 0.24~0.38
THUMB_FINGER = 0.50
THUMB_CURL = 0.50        # 画面里四指的指尖离各自指根平均不超过这么远（手掌长度）。实测 0.1~0.45，张开手约 0.75
THUMB_GAP = 0.60         # 拇指尖离食指尖至少这么远。实测伸出时 0.66 以上，握拳时通常约 0.45
THUMB_REACH = 0.45       # 拇指尖比食指根高出、或往旁边伸出这么多，哪边多就算指哪边
THUMB_LEAN = 0.65        # 往旁边指时，拇指横着的长度至少是竖着的这么多倍。实测最斜 0.68，握拳时拇指翘起来约 0.45
SIGN_HOLD = 0.5          # 打电话、伸出大拇指，要停多久（秒）
LOOSE_INDEX = 0.48       # 拇指压着食指握拳时，食指最多翘到这么直。实测约 0.4
INDEX_FOLDED = 0.25      # 食指低于它算收紧；捏合时食指是半弯的，比这个高

# 拇指尖和食指尖在画面里的距离（手掌长度）。实测：捏住约 0.12，张开 0.5 以上。
# 不用三维距离，模型估的深度不准，左手捏紧时也会算出 0.5
PINCH_ON = 0.22          # 小于它算“捏住”
PINCH_BENT = 0.70        # 而且食指要弯到这个程度以下
PINCH_RELEASE = 0.15     # 比捏得最紧时分开这么多，就算“松开”
PINCH_OPEN = 0.45        # 两指张开到过这么大，再捏才算；手放松时两指本来就靠得近
POSE_HOLD = 0.06         # 手形保持多久才认（秒）
SCROLL_SLACK = 0.03      # 拖动时手抖在这个范围内页面不动（手掌长度）
SCROLL_DEADZONE = 0.12   # 捏住后移动超过多少才开始滚动（手掌长度）。走完这一段时的方向决定锁不锁
# 方向锁定，学的是 Chromium 触屏滚动的“轨道”：开头基本是直的，就只往这个方向滚，手歪一点也不会斜着走；
# 开头明显是斜的，就自由拖动，像看地图
SCROLL_LOCK = 1.25       # 一个方向走的比另一个方向多这么多倍，算直的（约 39 度以内）。Chromium 也用 1.25
SCROLL_UNLOCK = 0.30     # 锁住后，横着走了这么多、而主方向还没走这么多，就解锁变成自由拖动（手掌长度）。
                         # 主方向先走够了，两边都从零再算，所以顺着滚时手慢慢歪不会解锁

SWIPE_SPEED = 2.5        # 两指挥动的最低速度（手掌长度/秒）
SWIPE_SIDE = 0.40        # 左右挥的最小距离（手掌长度），越小越灵敏。实测误动最多 0.35
SWIPE_VERTICAL = 0.50    # 往下挥的最小距离（手掌长度）
REPEAT_AFTER = 0.8       # 挥到一边停住不动，多久后开始自动切下一个（秒）
REPEAT_EVERY = 0.5       # 之后每隔多久切一个（秒）
SWIPE_CONFIRM = 0.1      # 挥完后两指还要保持多久才算。握拳时指尖也会往下，但手形马上就变了（秒）
SWIPE_ROOT = 0.4         # 往下挥时指根也下移了这么多（手掌长度），就不会是握拳，手形放宽一点也算
SWIPE_DOWN_INDEX = 0.45  # 放宽后食指至少还要这么直。挥下来后两指朝着镜头，中指看起来像收着，实测食指约 0.5~0.6
SWIPE_DOWN_REST = 0.15   # 放宽时无名指和小指要收得这么紧。真挥下来时它们几乎完全收着；手放松垂下时约 0.2，不能算
SWIPE_LOW = 1.5          # 往下挥完后这么久内，食指不够直（SWIPE_LOW_INDEX）就不当成在用鼠标，免得误点（秒）
SWIPE_LOW_INDEX = 0.68
SWIPE_RETURN = 1.0       # 挥完后多久内忽略其他方向，那是手在收回来（秒）


PINCH_OTHERS = 0.35      # 刚用食指指过，要其他手指至少有一根比这直，才算捏住滚动。实测真捏约 0.92，指着时不超过 0.11
# 点击看大拇指尖到中指根的距离（手掌长度）。实测：平时收着约 0.2，点击时先张开到 0.5~1.0，再快速按回去
POINT_SETTLE = 0.25      # 食指伸出多久后鼠标才开始动（秒）
PRESS_SETTLE = 0.4       # 多久后才开始判断点击：刚伸出食指时，大拇指常会顺势快速收进来（秒）
INDEX_DROP = 0.06        # 食指 0.12 秒内弯了这么多，是在收手指，不是在移动：鼠标停住，免得握拳时甩出去
PRESS_DEPTH = 0.22       # 大拇指收进来这么多，算按下
PRESS_SPEED = 4.5        # 而且要够快（手掌长度/秒）。实测真按最慢 5.7，手移动时拇指自己收拢最快 3.6
PRESS_AGAIN = 2.7        # 刚点完半秒内的第二下常常按得浅，要求放低
PRESS_TIME = 0.35        # 按下的动作最长多久（秒）
SLOW_TIME = 0.6          # 手停着时，慢慢收回来也算按下，最长多久（秒）
SLOW_OPEN = 0.45         # 慢按之前，大拇指要张开到这么多。实测收着时不超过 0.40
SLOW_AFTER = 0.8         # 刚伸出食指的这段时间，大拇指常会顺势慢慢收起来，不算（秒）
SLOW_STILL = 0.12        # 慢按时食指根移动不能超过这么多（手掌长度）
PRESS_CONFIRM = 0.07     # 按下后食指还要伸直多久才算。握拳时拇指也会收，但食指马上就弯了（秒）
THUMB_QUICK = 0.15       # 大拇指 0.1 秒内动了这么多，就先停住鼠标，免得点偏
THUMB_STILL = 0.5        # 大拇指不动之后，鼠标再停多久（秒）
AIM_SLACK = 0.012        # 指尖抖动在这个范围内鼠标不动（手掌长度）
ZOOM_DEADZONE = 0.20     # 双手捏住后，距离变化超过这么多才开始缩放（手掌长度）
ZOOM_SLACK = 0.05        # 缩放时距离在这个范围内晃动不算


def palm_size(pts):
    """手掌大小。取两个方向的较大值，手倾斜时也比较稳。像素和三维坐标都能用。"""
    return max(np.linalg.norm(pts[MIDDLE_MCP] - pts[WRIST]),
               1.3 * np.linalg.norm(pts[PINKY_MCP] - pts[INDEX_MCP]), 1e-6)


def straightness(world):
    """食指到小指各自的伸直程度：1 伸直，0 完全弯曲。

    把每个关节弯的角度加起来。用三维坐标，所以手指朝向镜头时也能算。
    """
    out = []
    for mcp in MCPS:
        seg = np.diff(world[[WRIST, mcp, mcp + 1, mcp + 2, mcp + 3]], axis=0)
        seg /= np.maximum(np.linalg.norm(seg, axis=1, keepdims=True), 1e-6)
        cos = np.clip((seg[:-1] * seg[1:]).sum(axis=1), -1, 1)
        bend = float(np.degrees(np.arccos(cos)).sum())
        out.append(min(max(1.0 - (bend - 25.0) / 185.0, 0.0), 1.0))
    return np.array(out)


class Smooth:
    """One Euro 滤波：慢的时候多平滑来压住手抖，快的时候少平滑来跟上手。"""

    def __init__(self, still=1.2, follow=1.0):
        self.still, self.follow = still, follow
        self.t = None

    def __call__(self, t, x):
        if self.t is None or t - self.t > 0.2:
            self.t, self.x, self.v = t, x, np.zeros_like(x)
            return x
        dt, self.t = max(t - self.t, 1e-3), t
        mix = lambda hz: 1 / (1 + 1 / (2 * math.pi * hz * dt))
        self.v = self.v + mix(1.0) * ((x - self.x) / dt - self.v)
        self.x = self.x + mix(self.still + self.follow * float(np.linalg.norm(self.v))) * (x - self.x)
        return self.x


class HandGestures:
    """跟踪一只手。每帧调用 update()，返回这一帧触发的 [(事件, 数值)]。"""

    def __init__(self):
        self.last_seen = None
        self.pts = None
        self.sizes = deque(maxlen=12)
        self.hist = deque()          # (t, 指根x, y, 两指尖x, y)，像素
        self.size = 1.0              # 平滑后的手掌大小（像素）
        self.fingers = None          # 四指伸直程度（平滑后）
        self.right = True            # 是不是右手，由 Tracker 告诉它
        self.back = 0.0              # 手背朝镜头的程度，负数是手心朝镜头
        self.back_fist = False       # 这一帧像不像手背朝镜头的握拳
        self.curl = 1.0              # 画面里四指指尖离指根平均多远（手掌长度）
        self.side = self.lie = np.zeros(2)   # 拇指尖离食指根、离拇指根的位移（手掌长度，右下为正）
        self.gap = 1.0               # 拇指和食指指尖的距离（手掌长度）
        self.rest_top = 0.0          # 捏住期间其他三指最直的时候
        self.pointed_at = -1e9       # 上次食指指着是什么时候
        self.wide_at = -1e9          # 两指上次明显张开是什么时候
        self.thumb_at = -1e9         # 上次伸出大拇指（往上、左、右）是什么时候
        self.tight = 1.0             # 这次捏住期间，两指最近时的距离
        self.pose, self.pose_since = OTHER, 0.0    # 已经稳定下来的手形
        self._candidate = (OTHER, 0.0)
        self.open_at = self.stopped_at = -1e9      # 上次看张开手掌、上次握拳停止的时间
        self._sleep()

    def _sleep(self):
        self.active = False
        self.last_action = None
        self.open_for = 0.0          # 手掌已经张开了多久
        self.drag = None             # 捏住拖动的状态
        self.swipe = None            # 正在挥动的状态
        self.pending = None          # 挥完了，等手形确认：(时间, 方向, 起点x, 幅度)
        self.repeat = None           # 挥到一边停住，正在连续切换
        self.low = -1e9              # 上次往下挥完是什么时候
        self.locked = False          # 往下挥过一次后，要放下两指才能再挥
        self.aim = None              # 食指指着时的状态
        self.signed = None           # 这次的打电话/大拇指手势已经触发过的是哪个手形
        self.last_swipe = (None, -1e9)

    def update(self, t, pts, world):
        self.pts = pts = np.asarray(pts, float)[:, :2]
        world = np.asarray(world, float)
        if self.last_seen is not None and t - self.last_seen > 0.25:
            self.hist.clear()        # 中间断过，不能拿断开前后的位置算速度
            self.drag = self.swipe = self.pending = self.repeat = self.aim = None
            self.open_for = 0.0
        self.last_seen = t

        self.sizes.append(palm_size(pts))
        self.size = size = float(np.median(self.sizes))
        fingers = straightness(world)
        self.gap = float(np.linalg.norm(pts[THUMB_TIP] - pts[INDEX_TIP]) / palm_size(pts))
        self.curl = float(np.linalg.norm(pts[TIPS] - pts[MCPS], axis=1).mean() / palm_size(pts))
        a, b = (pts[INDEX_MCP] - pts[WRIST]) / palm_size(pts), (pts[PINKY_MCP] - pts[WRIST]) / palm_size(pts)
        self.back = float(a[1] * b[0] - a[0] * b[1]) * (1 if self.right else -1)
        self.side = (pts[THUMB_TIP] - pts[INDEX_MCP]) / palm_size(pts)
        self.lie = (pts[THUMB_TIP] - pts[THUMB_MCP]) / palm_size(pts)
        if self.fingers is None:
            self.fingers = fingers
        self.fingers = self.fingers + 0.6 * (fingers - self.fingers)
        if self.gap > PINCH_OPEN:
            self.wide_at = t
        # 拖动看指根，不看指尖：捏住和松开时指尖自己会动，指根不会
        grip = (pts[INDEX_MCP] + pts[MIDDLE_MCP]) / 2
        tips = (pts[INDEX_TIP] + pts[MIDDLE_TIP]) / 2
        self.hist.append((t, *grip, *tips))
        while t - self.hist[0][0] > 1.0:
            self.hist.popleft()
        self._settle_pose(t)

        if not self.active:
            return self._try_start(t, pts, size)

        if self.pose in (THUMB, THUMB_LEFT, THUMB_RIGHT):
            self.thumb_at = t
        after_thumb = self.pose_since - self.thumb_at < 0.3
        need = FIST_AFTER_THUMB if after_thumb else FIST_BACK if self.back_fist else FIST_HOLD
        if self.pose == FIST and self.raw == FIST and t - self.pose_since >= need:
            self._sleep()
            self.stopped_at = t
            return [(STOP, 0.0)]
        events = self._drag(t) + self._swipe(t) + self._sign(t) + self._point(t)
        if events or self.pose in (PINCH, TWO, POINT):
            self.last_action = t
        elif t - self.last_action > IDLE_TIMEOUT:
            self._sleep()
            return [(STOP, 0.0)]
        return events

    # ---- 手形 ----
    def _raw_pose(self):
        index, middle, ring, pinky = self.fingers
        rest = (middle + ring + pinky) / 3
        self.rest_top = max(self.rest_top, rest) if self.pose == PINCH else rest
        if self.pose == POINT:
            self.pointed_at = self.last_seen
        self.back_fist = (self.back > BACK_TURN and self.last_seen - self.pointed_at > 1.0 and BACK_FINGERS[0] < self.fingers.mean() < BACK_FINGERS[1]
                          and self.fingers.max() < BACK_FINGER and self.curl < BACK_CURL and self.gap < BACK_GAP)
        if self.back_fist:
            return FIST
        curling = self.last_seen - self.pointed_at < 0.5 and max(middle, ring, pinky) < PINCH_OTHERS
        # 拇指压着食指握拳时，食指会翘一点，但其他三指是完全收紧的。
        # 刚用食指指过不算，免得用鼠标时手指弯一下就停了
        if self.last_seen - self.pointed_at > 1.0 and max(middle, ring, pinky) < 0.12 and index < LOOSE_INDEX and self.gap < PINCH_ON:
            return FIST
        if self.pose == PINCH:
            self.tight = min(self.tight, self.gap)
            if not self._released():
                return PINCH
        elif self.gap < PINCH_ON and not curling and INDEX_FOLDED < index < PINCH_BENT and (
                rest > 0.6 or self.last_seen - self.wide_at < 0.5):
            self.tight = self.gap
            return PINCH
        others = (index + middle + ring) / 3
        if pinky > PINKY_UP and pinky - others > PINKY_LEAD and max(index, middle) < 0.5:
            return CALL
        thumb = self._thumb_out()
        if thumb:
            return thumb
        if self.fingers.mean() < FIST_LEVEL and pinky < PINKY_UP - 0.1 and index < INDEX_FOLDED and middle < FOLDED:
            return FIST
        slack = 0.1 if self.pose == TWO else 0.0     # 已经是这个手形时放宽一点，避免来回跳
        if (min(index, middle) > STRAIGHT - slack and max(ring, pinky) < FOLDED + slack):
            return TWO
        slack = 0.15 if self.pose == POINT else 0.0
        if index > STRAIGHT - slack and max(middle, ring, pinky) < FOLDED + slack / 2:
            return POINT
        if self.fingers.min() > STRAIGHT - 0.1 and self.fingers.mean() > STRAIGHT:
            return OPEN
        return OTHER

    def _thumb_out(self):
        """四指收着、大拇指伸出来：返回指向哪边，不是就返回 None。"""
        slack = 0.08 if self.pose in (THUMB, THUMB_LEFT, THUMB_RIGHT) else 0.0     # 已经是这类手形时放宽一点
        if (self.fingers.mean() > THUMB_FINGERS + slack or self.fingers.max() > THUMB_FINGER + slack
                or self.curl > THUMB_CURL + slack or self.gap < THUMB_GAP - slack):
            return None
        (right, down), (flat, tall) = self.side, self.lie
        if max(abs(right), -down) < THUMB_REACH - slack:
            return None
        if -down > abs(right):
            return THUMB
        if abs(right) > abs(down) and flat * right > 0 and abs(flat) > (THUMB_LEAN - slack) * abs(tall):
            return THUMB_LEFT if right < 0 else THUMB_RIGHT
        return None

    def _released(self):
        """捏住以后：两指比最紧时明显分开，或者整只手松弛下来，就算松开。"""
        limit = min(max(self.tight + PINCH_RELEASE, 0.24), 0.34)
        sagged = self.rest_top - self.fingers[1:].mean() > PINCH_SAG
        return self.gap > limit or sagged or self.fingers[0] < INDEX_FOLDED

    def _settle_pose(self, t):
        raw = self.raw = self._raw_pose()
        if raw != self._candidate[0]:
            self._candidate = (raw, t)
        if raw != self.pose and t - self._candidate[1] >= POSE_HOLD:
            self.pose, self.pose_since = raw, self._candidate[1]

    def _at(self, ago):
        """大约 ago 秒前的那条记录。"""
        target = self.hist[-1][0] - ago + 0.017
        for h in reversed(self.hist):
            if h[0] <= target:
                return h
        return self.hist[0]

    # ---- 张开手掌停半秒：开始识别 ----
    def _try_start(self, t, pts, size):
        old, new = self._at(0.1), self.hist[-1]
        dt = new[0] - old[0]
        moved = max(math.hypot(new[3] - old[3], new[4] - old[4]) - START_JITTER, 0.0)
        facing = np.linalg.norm(pts[PINKY_MCP] - pts[INDEX_MCP]) > 0.4 * size
        frame, self.open_at = t - self.open_at, t
        if frame > 0.25:
            frame = 0.0
        if self.raw != OPEN or not facing:
            self.open_for = max(self.open_for - 2 * frame, 0.0)     # 偶尔一帧认错不用从头来
            return []
        waving = dt <= 0 or moved / size / dt > START_SPEED
        self.open_for += frame * (START_WAVE if waving else 1.0)
        upright = pts[WRIST][1] - pts[MIDDLE_MCP][1] > START_UPRIGHT * size
        quick = upright and t - self.stopped_at >= RESTART_GAP
        if self.open_for < (START_HOLD if quick else START_SLOW):
            return []
        self._sleep()
        self.active, self.last_action = True, t
        return [(START, 0.0)]

    # ---- 捏住拖动：滚动，任意方向 ----
    def _drag(self, t):
        here = np.array(self.hist[-1][1:3])
        if self.pose != PINCH:
            ended = self.drag and self.drag["moved"]
            self.drag = None
            return [(DRAG_END, 0.0)] if ended else []
        if self.drag is None:
            self.drag = {"from": here, "moved": False, "last": here, "zoomed": False,
                         "axis": None, "along": 0.0, "off": 0.0}
            return []
        if self.drag["zoomed"]:
            return []        # 刚用双手缩放过，另一只手先松开了，这只松开前不滚动
        if self.raw != PINCH:
            return []        # 看起来刚松开，页面立刻停住；万一只是一帧抖动，下一帧会补上
        d = self.drag
        if not d["moved"]:
            dx, dy = np.abs(here - d["from"]) / self.size
            if math.hypot(dx, dy) < SCROLL_DEADZONE:
                return []
            # 0 = 只左右，1 = 只上下，None = 自由
            d["axis"] = 1 if dy >= SCROLL_LOCK * dx else 0 if dx >= SCROLL_LOCK * dy else None
            d["moved"], d["last"] = True, here
            return [(DRAG_START, 0.0)]
        # 页面像被一根很短的绳子牵着：手抖或停住时不动，真的移动才跟
        step = (here - d["last"]) / self.size
        far = float(np.linalg.norm(step))
        if far <= SCROLL_SLACK:
            return []
        step = step * (1 - SCROLL_SLACK / far)
        d["last"] = d["last"] + step * self.size
        free = (float(step[0]), float(step[1]))
        if d["axis"] is not None:
            main = d["axis"]
            d["along"] += abs(step[main])
            d["off"] += abs(step[1 - main])
            if d["off"] > SCROLL_UNLOCK:
                d["axis"] = None             # 明显横着走了：解锁
            else:
                if d["along"] > SCROLL_UNLOCK:
                    d["along"] = d["off"] = 0.0
                step[1 - main] = 0.0
        return [(SCROLL, (float(step[0]), float(step[1]))), (PAN, free)]

    # ---- 只伸食指：移动鼠标；大拇指按一下：点击 ----
    def _point(self, t):
        if self._just_swiped_down(t):
            self.aim = None
            return []
        if self.pose != POINT:
            self.aim = None
            return []
        thumb = float(np.linalg.norm(self.pts[THUMB_TIP] - self.pts[MIDDLE_MCP]) / palm_size(self.pts))
        if self.aim is None:
            self.aim = {"smooth": Smooth(), "pos": np.zeros(2), "px": self.pts[INDEX_TIP], "at": None, "t": t, "still": 0.0, "log": deque(),
                        "armed": self.pose_since + PRESS_SETTLE, "bend": deque(), "since": None, "last": -9.0}
        a = self.aim
        dt, a["t"] = t - a["t"], t
        log = a["log"]
        log.append((t, thumb, self.pts[INDEX_MCP]))
        while t - log[0][0] > 0.8:
            log.popleft()
        events = []
        near = [v for when, v, _ in log if t - when < 0.12]
        if max(near) - min(near) > THUMB_QUICK:
            if t >= a["still"]:
                events.append((HOLD, self._thumb_onset(log)))
            a["still"] = t + THUMB_STILL
        events += self._press(t, thumb, a)

        # 只累加每帧移动了多少。不能用 坐标/手掌大小：伸出食指时手掌看起来会变小，位置就会整个往右下跑
        a["pos"] = a["pos"] + (self.pts[INDEX_TIP] - a["px"]) / self.size
        a["px"] = self.pts[INDEX_TIP]
        tip = a["smooth"](t, a["pos"])
        bend = a["bend"]
        bend.append((t, self.fingers[0]))
        while t - bend[0][0] > 0.12:
            bend.popleft()
        folding = max(v for _, v in bend) - self.fingers[0] > INDEX_DROP
        # 刚伸出食指，正在收食指，或者大拇指正在动：记住位置但不动鼠标，之后从这里接着走
        if a["at"] is None or folding or self.raw != POINT or t < max(a["still"], self.pose_since + POINT_SETTLE):
            a["at"] = tip
            return events
        step = tip - a["at"]
        far = float(np.linalg.norm(step))
        if far > AIM_SLACK and dt > 0:
            step = step * (1 - AIM_SLACK / far)
            a["at"] = a["at"] + step
            events.append((MOVE, (float(step[0]), float(step[1]), float(np.linalg.norm(a["smooth"].v)))))
        return events

    @staticmethod
    def _thumb_onset(log):
        """大拇指这次是从什么时候开始动的，再往前留一点，因为手会先跟着晃。"""
        rows = list(log)
        way = 1 if rows[-1][1] > min(v for when, v, _ in rows if rows[-1][0] - when < 0.12) + THUMB_QUICK / 2 else -1
        i = len(rows) - 1
        while i > 0 and (rows[i][1] - rows[i - 1][1]) * way > 0.015:
            i -= 1
        return rows[i][0] - 0.1

    def _press(self, t, thumb, a):
        if t < a["armed"]:
            return []
        if a["since"] is None:                    # 没按着：看有没有快速收进来
            rows = [r for r in a["log"] if r[0] >= max(a["armed"], t - PRESS_TIME)]
            fast = max(((p[1] - q[1]) / max(q[0] - p[0], 1e-3) for p, q in zip(rows, rows[1:])), default=0.0)
            need = PRESS_AGAIN if t - a["last"] < 0.5 else PRESS_SPEED
            if self.raw == POINT and fast > need and max(r[1] for r in rows) - thumb > PRESS_DEPTH:
                a["since"], a["low"], a["clicked"], a["index"] = t, thumb, False, self.fingers[0]
                return []
            opened = self._slow_press(t, thumb, a)
            if opened is None:
                return []
            a["since"], a["low"], a["clicked"], a["index"] = t, thumb, False, self.fingers[0]
            frozen, a["still"] = t < a["still"], t + THUMB_STILL
            return [] if frozen else [(HOLD, opened)]
        a["low"] = min(a["low"], thumb)
        if thumb > a["low"] + 0.5 * PRESS_DEPTH:  # 抬起一半就算松开，好接着按第二下
            quick = not a["clicked"] and self.raw == POINT
            a["since"], a["armed"] = None, t
            if quick:
                a["last"] = t
            return [(CLICK, 0.0)] if quick else []
        if a["clicked"] or t - a["since"] < PRESS_CONFIRM:
            return []
        a["clicked"] = True
        steady = self.raw == POINT and self.fingers[0] > a["index"] - 0.12
        if steady:
            a["last"] = t
        return [(CLICK, 0.0)] if steady else []

    def _slow_press(self, t, thumb, a):
        """手停着、大拇指张开过、再慢慢收回来。返回开始收的时刻，不是就返回 None。"""
        rows = [r for r in a["log"] if r[0] >= max(a["armed"], t - SLOW_TIME)]
        if self.raw != POINT or not rows:
            return None
        top = max(r[1] for r in rows)
        opened = max(r[0] for r in rows if r[1] > top - 0.03)
        if top < SLOW_OPEN or top - thumb < PRESS_DEPTH or opened < max(self.pose_since + SLOW_AFTER, a["armed"] + 0.1):
            return None                  # 刚伸出食指时大拇指顺势收起来，不算
        roots = np.array([r[2] for r in rows if r[0] >= opened])
        if np.ptp(roots, axis=0).max() / self.size > SLOW_STILL:
            return None
        return opened

    # ---- 打电话、大拇指往上/左/右指：停半秒触发一次 ----
    _SIGNS = {CALL: VOICE, THUMB: PLAY, THUMB_LEFT: PAGE_PREV, THUMB_RIGHT: PAGE_NEXT}

    def _sign(self, t):
        if self.pose not in self._SIGNS:
            self.signed = None
            return []
        if self.signed == self.pose or t - self.pose_since < SIGN_HOLD or self.raw != self.pose:
            return []
        self.signed = self.pose
        return [(self._SIGNS[self.pose], 0.0)]

    # ---- 两指并拢挥动：左右换窗口，往下全部最小化 ----
    def _swipe(self, t):
        # 挥得快时画面会糊，手形可能有几帧认不出来，所以挥到一半允许 OTHER
        busy = self.swipe or self.pending
        if self.pose not in (TWO, OTHER) and not self._just_swiped_down(t):
            self.locked = False
        if self.pose != TWO and not (self.pose in (OTHER, POINT) and busy):
            self.swipe = self.pending = self.repeat = None
            return []
        if self.locked:
            return []
        if self.pending:
            since, way, start, reach, sunk = self.pending
            if t - since > 0.4:
                self.pending = None
            elif t - since >= SWIPE_CONFIRM and (self.raw == TWO or sunk and self._still_two()):
                self.pending, self.last_swipe = None, (way, t)
                if way[0]:
                    self.repeat = {"dir": way[0], "start": start, "reach": reach, "next": t + REPEAT_AFTER}
                else:
                    self.locked, self.repeat, self.low = True, None, t
                return [(self._EVENTS[way], 0.0)]
            return []                # 等确认时手常会弹一下，不当成新的一挥
        again = self._keep_switching(t)
        if again:
            return again
        old, new = self._at(0.07), self.hist[-1]
        dt = new[0] - old[0]
        if dt < 0.01 or (self.swipe is None and old[0] < self.pose_since):
            return []
        speed = math.hypot(new[3] - old[3], new[4] - old[4]) / self.size / dt
        if self.swipe is None:
            if speed > SWIPE_SPEED:
                self.swipe = {"from": old[3:5], "root": old[2], "peak": speed, "t": t}
            return []
        s = self.swipe
        s["peak"] = max(s["peak"], speed)
        if speed > 0.4 * s["peak"] and t - s["t"] < 0.7:
            return []
        # 挥完了才看方向，用起点到终点。往下挥时手常常划一道弧线，刚起步的方向不准
        self.swipe = None
        dx, dy = (new[3] - s["from"][0]) / self.size, (new[4] - s["from"][1]) / self.size
        way = (0, 1 if dy > 0 else -1) if abs(dy) > abs(dx) else (1 if dx > 0 else -1, 0)
        if way not in self._EVENTS or max(abs(dx), abs(dy)) < (SWIPE_SIDE if way[0] else SWIPE_VERTICAL):
            return []                # 往上挥没有用处
        last_way, last_t = self.last_swipe
        if last_way not in (None, way) and t - last_t < SWIPE_RETURN:
            return []                # 挥完把手收回来
        sunk = way == (0, 1) and (new[2] - s["root"]) / self.size > SWIPE_ROOT
        self.pending = (t, way, s["from"][0], abs(dx), sunk)
        return []

    def _still_two(self):
        """往下挥完，两指朝着镜头时的样子：食指没收起来，无名指和小指收着。"""
        return self.raw in (POINT, OTHER) and self.fingers[0] > SWIPE_DOWN_INDEX and self.fingers[2:].max() < SWIPE_DOWN_REST

    def _just_swiped_down(self, t):
        """正在往下挥，或者刚挥完手还没变样子：看起来像只伸食指，其实不是。"""
        if self.pose != POINT:
            return False
        if self.swipe or self.pending:
            return True
        if self.fingers[0] > SWIPE_LOW_INDEX:
            self.low = -1e9          # 食指真的伸直了，是在用鼠标
        return t - self.low < SWIPE_LOW

    _EVENTS = {(1, 0): NEXT_WINDOW, (-1, 0): PREV_WINDOW, (0, 1): DESKTOP}

    def _keep_switching(self, t):
        """手停在一边不动就接着切；手往回收一半就停。这样手不用一直往外挥，挥出画面。"""
        r = self.repeat
        if not r or self.raw != TWO:
            return []
        if (self.hist[-1][3] - r["start"]) / self.size * r["dir"] < 0.5 * r["reach"]:
            self.repeat = None
            return []
        if t < r["next"]:
            return []
        r["next"] = t + REPEAT_EVERY
        way = (r["dir"], 0)
        self.last_swipe = (way, t)
        return [(self._EVENTS[way], 0.0)]


class Tracker:
    """把每帧看到的手对应到同一只手上。

    按位置来跟，不靠模型给的左右标签：手倾斜时标签可能来回跳，一跳就会丢掉状态。
    """

    def __init__(self):
        self.zoom = None             # 双手缩放时的状态
        self.tracks = []             # [{"hand": HandGestures, "votes": 正数偏右手}]

    def update(self, t, detections):
        """detections: [(左右, 把握, 像素坐标, 三维坐标)]。返回 [(左右, 手, 事件列表)]。"""
        self.tracks = [k for k in self.tracks if t - k["hand"].last_seen <= LOST_TIMEOUT]
        pairs = []
        for i, det in enumerate(detections):
            for j, k in enumerate(self.tracks):
                gap = np.linalg.norm(det[2][MCPS].mean(axis=0) - k["hand"].pts[MCPS].mean(axis=0))
                gap /= max(palm_size(det[2]), palm_size(k["hand"].pts))
                pairs.append((gap, i, j))
        match, used = {}, set()
        for gap, i, j in sorted(pairs):
            if gap < 2.0 and i not in match and j not in used:
                match[i] = self.tracks[j]
                used.add(j)
        out = []
        for i, (side, score, pts, world) in enumerate(detections):
            if i not in match:
                match[i] = {"hand": HandGestures(), "votes": 0.0}
                self.tracks.append(match[i])
            k = match[i]
            k["votes"] = 0.95 * k["votes"] + (score if side == "Right" else -score)
            k["hand"].right = k["votes"] >= 0
            events = k["hand"].update(t, pts, world)
            out.append(("Right" if k["votes"] >= 0 else "Left", k["hand"], events))
        both = [k["hand"] for k in self.tracks if k["hand"].active and k["hand"].pose == PINCH]
        if len(both) != 2:
            self.zoom = None
            return out
        # 两只手都捏住：放大缩小，不滚动
        step = self._zoom(t, *both)
        out = [(s, h, [e for e in ev if e[0] not in (SCROLL, PAN, DRAG_START)]) for s, h, ev in out]
        if step and out:
            out[0][2].append((ZOOM, step))
        return out

    def _zoom(self, t, a, b):
        """两只手之间的距离变了多少（手掌长度）。"""
        for h in (a, b):
            if h.drag:
                h.drag["zoomed"] = True
        apart = math.dist(a.hist[-1][1:3], b.hist[-1][1:3])
        if self.zoom is None:
            self.zoom = {"last": apart, "moved": False}
            return 0.0
        # 有一只手这一帧没看到，或看起来刚松开：先停住，等看清了再接着算
        if any(h.last_seen != t or h.raw != PINCH for h in (a, b)):
            return 0.0
        z, size = self.zoom, (a.size + b.size) / 2
        step = (apart - z["last"]) / size
        if not z["moved"]:
            if abs(step) >= ZOOM_DEADZONE:
                z["moved"], z["last"] = True, apart
            return 0.0
        if abs(step) <= ZOOM_SLACK:
            return 0.0
        step -= math.copysign(ZOOM_SLACK, step)
        z["last"] += step * size
        return step
