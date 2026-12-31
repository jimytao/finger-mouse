"""把手势变成真正的操作：移动鼠标和点击、滚轮、缩放（Ctrl+滚轮）、换窗口（Alt+Tab）、全部最小化和恢复（Win+D）、
语音输入（Win+H）、播放暂停（键盘上的媒体键）。只在 Windows 上能用。"""
import ctypes
from ctypes import wintypes

import gestures as g

# ---- 可以调的参数 ----
SCROLL_GAIN = 720        # 手移动一个手掌的长度，滚多少（滚轮一格是 120）。上下左右都用它。嫌慢就调大
ZOOM_STEP = 0.25         # 两手拉开几分之几个手掌，放大一格。嫌慢就调小。实测舒服地拉一次约 1.2 个手掌
AIM_SLOW = 0.16          # 手指慢慢动时，移动一个手掌的长度，鼠标走屏幕宽度的几分之几。嫌抖就调小
AIM_FAST = 0.90          # 手指快速动时走多少。嫌慢就调大
SWITCH_WAIT = 1.5        # 换窗口列表最多等多久没有下一次挥动就选定（秒）
SWITCH_MIN = 0.15        # 列表至少显示多久，太快松开系统会来不及反应（秒）

ALT, CTRL, SHIFT, TAB, WIN, D, H, MEDIA_PLAY = 0x12, 0x11, 0x10, 0x09, 0x5B, 0x44, 0x48, 0xB3
KEYS = {g.DESKTOP: (WIN, D), g.VOICE: (WIN, H), g.PLAY: (MEDIA_PLAY,)}
MARK = 0x464D            # 写在每个事件里的记号，表示是本程序发出的
user32 = ctypes.WinDLL("user32", use_last_error=True)
ULONG_PTR = ctypes.c_size_t


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class _UNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _UNION)]


def screen():
    """所有屏幕合起来的 (左, 上, 宽, 高)。"""
    return tuple(user32.GetSystemMetrics(i) for i in (76, 77, 78, 79))


def cursor():
    p = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


def aim_gain(speed):
    """手指越快，鼠标走得越远。speed 单位是手掌长度/秒。"""
    k = min(max((speed - 0.4) / 3.0, 0.0), 1.0)
    return AIM_SLOW + (AIM_FAST - AIM_SLOW) * k


class Trail:
    """最近一秒鼠标走过的位置，用来退回到大拇指动之前。"""

    def __init__(self):
        self.rows = []

    def add(self, t, pos):
        self.rows = [r for r in self.rows if t - r[0] < 1.0] + [(t, pos)]

    def at(self, t):
        """t 时刻的位置；没有记录就返回 None。"""
        if not self.rows:
            return None
        return next((pos for when, pos in reversed(self.rows) if when <= t), self.rows[0][1])


def send(*actions):
    """actions: ("wheel", 数量) / ("hwheel", 数量，正数往右) / ("move", (x, y)) / ("click", 0) / ("down", 键) / ("up", 键)。一次发完，中间不会插进别的按键。"""
    actions = [x for a in actions for x in ([("left", 0x2), ("left", 0x4)] if a[0] == "click" else [a])]
    items = (INPUT * len(actions))()
    for item, (kind, value) in zip(items, actions):
        if kind in ("wheel", "hwheel"):
            item.type = 0
            item.u.mi = MOUSEINPUT(0, 0, value & 0xFFFFFFFF, 0x0800 if kind == "wheel" else 0x1000, 0, MARK)
        elif kind == "left":
            item.type = 0
            item.u.mi = MOUSEINPUT(0, 0, 0, value, 0, MARK)
        elif kind == "move":             # 绝对位置：0~65535 对应所有屏幕合起来的范围
            left, top, width, height = screen()
            item.type = 0
            item.u.mi = MOUSEINPUT(round((value[0] - left) * 65535 / (width - 1)),
                                   round((value[1] - top) * 65535 / (height - 1)), 0, 0x1 | 0x8000 | 0x4000, 0, MARK)
        else:
            item.type = 1
            flags = (0x0002 if kind == "up" else 0) | (0x0001 if value in (WIN, MEDIA_PLAY) else 0)
            item.u.ki = KEYBDINPUT(value, user32.MapVirtualKeyW(value, 0), flags, 0, MARK)
    return user32.SendInput(len(items), items, ctypes.sizeof(INPUT)) == len(items)


class Controller:
    """默认关闭。打开后，每帧把手势事件交给 handle()。"""

    def __init__(self, sender=send, where=cursor):
        self.send, self.where, self.on = sender, where, False
        self.at = None               # 鼠标应该在的位置，带小数，这样慢慢移动也不会丢
        self.trail = Trail()
        self.rest = 0.0              # 不足一个滚轮单位的零头，留到下一帧
        self.side_rest = 0.0         # 横向滚轮的零头
        self.zoom_rest = 0.0         # 不足一格的缩放
        self.switching = False       # 换窗口列表正开着，Alt 按住没放
        self.since = self.until = 0.0

    def turn(self, on):
        self.commit()
        self.on, self.rest, self.side_rest, self.zoom_rest = on, 0.0, 0.0, 0.0

    def commit(self):
        """放开 Alt，切到选中的窗口。"""
        if self.switching:
            self.switching = False
            self.send(("up", ALT))

    def _moved_by_hand(self):
        real = self.where()
        return self.at is None or max(abs(real[0] - self.at[0]), abs(real[1] - self.at[1])) > 3

    def _go_back(self, t, when):
        back = self.trail.at(when)
        if back and not self._moved_by_hand():
            self.at = back
            self.trail.add(t, back)
            self.send(("move", back))

    def _move(self, t, dx, dy, speed):
        if self._moved_by_hand():
            self.at = self.where()       # 真鼠标动过了，从它现在的位置接着走
            self.trail = Trail()
            self.trail.add(t, self.at)
        left, top, width, height = screen()
        gain = aim_gain(speed) * user32.GetSystemMetrics(0)
        self.at = (min(max(self.at[0] + dx * gain, left), left + width - 1),
                   min(max(self.at[1] + dy * gain, top), top + height - 1))
        self.trail.add(t, self.at)
        self.send(("move", self.at))

    def handle(self, t, events, two_fingers):
        """two_fingers: 两指手形还在不在。放下手形就等于选定窗口。"""
        if not self.on:
            return
        for name, value in events:
            if name == g.SCROLL:         # 页面跟着手走：手往上，内容也往上；手往右，内容也往右（视野往左）
                right, down = value
                self.rest += down * SCROLL_GAIN
                self.side_rest -= right * SCROLL_GAIN
                whole, side = int(self.rest), int(self.side_rest)
                self.rest -= whole
                self.side_rest -= side
                wheels = [a for a in (("wheel", whole), ("hwheel", side)) if a[1]]
                if wheels:
                    self.send(*wheels)
            elif name == g.ZOOM:
                self.commit()
                self.zoom_rest += value / ZOOM_STEP
                steps = int(self.zoom_rest)
                if steps:
                    self.zoom_rest -= steps
                    notch = ("wheel", 120 if steps > 0 else -120)
                    self.send(("down", CTRL), *[notch] * abs(steps), ("up", CTRL))
            elif name == g.MOVE:
                self._move(t, *value)
            elif name == g.HOLD:
                self._go_back(t, value)
            elif name == g.CLICK:
                self.send(("click", 0))
            elif name in (g.NEXT_WINDOW, g.PREV_WINDOW):
                if not self.switching:
                    self.switching, self.since = True, t
                    self.send(("down", ALT))
                tab = (("down", TAB), ("up", TAB))
                if name == g.PREV_WINDOW:
                    tab = (("down", SHIFT), *tab, ("up", SHIFT))
                self.send(*tab)
                self.until = t + SWITCH_WAIT
            elif name in KEYS:
                self.commit()
                keys = KEYS[name]
                self.send(*[("down", k) for k in keys], *[("up", k) for k in reversed(keys)])
            elif name == g.STOP:
                self.commit()
        if self.switching and t - self.since >= SWITCH_MIN and (not two_fingers or t >= self.until):
            self.commit()
