"""把手势变成真正的操作：移动鼠标和点击、滚轮、缩放（Ctrl+滚轮）、换窗口（Alt+Tab）、全部最小化和恢复（Win+D）、
语音输入（Win+H）、播放暂停（键盘上的媒体键）。只在 Windows 上能用。

有的手势看前台是什么窗口再决定做什么（见 context.py）：
- 捏住拖动：鼠标下面是地图，就按住左键拖地图，往哪都行，松手后鼠标回到地图中间；别处是滚动，开头直的会锁住方向
- 大拇指往右指（下一个）、往左指（上一个），和左右箭头一致：幻灯片放映里翻页、视频里快进快退（左右方向键），别的时候切歌（上一首/下一首键）
"""
import ctypes
from ctypes import wintypes

import context
import gestures as g
import media

# ---- 可以调的参数 ----
SCROLL_GAIN = 720        # 手移动一个手掌的长度，滚多少（滚轮一格是 120）。上下左右都用它。嫌慢就调大
ZOOM_STEP = 0.25         # 两手拉开几分之几个手掌，放大一格。嫌慢就调小。实测舒服地拉一次约 1.2 个手掌
AIM_SLOW = 0.16          # 手指慢慢动时，移动一个手掌的长度，鼠标走屏幕宽度的几分之几。嫌抖就调小
AIM_FAST = 0.90          # 手指快速动时走多少。嫌慢就调大
DRAG_GAIN = 0.35         # 地图里捏住拖，手移动一个手掌的长度，地图走屏幕宽度的几分之几
GRAB_EDGE = 0.04         # 拖到离窗口边这么近（窗口宽高的几分之几），就松开、回到中间、重新抓住，接着拖
GRAB_NUDGE = 12          # 每次抓的位置错开这么多像素。两次都按在同一点会被当成双击，地图就放大了
MAP_PANEL = 560          # 鼠标放在窗口左边这么多像素以外：Google 地图左边会有一条搜索结果，按在上面拖不动
GRAB_LOST = 0.25         # 拖地图时看不到捏住的手这么久，就松开左键（秒）
SWITCH_WAIT = 1.5        # 换窗口列表最多等多久没有下一次挥动就选定（秒）
SWITCH_MIN = 0.15        # 列表至少显示多久，太快松开系统会来不及反应（秒）

ALT, CTRL, SHIFT, TAB, WIN, D, H, MEDIA_PLAY = 0x12, 0x11, 0x10, 0x09, 0x5B, 0x44, 0x48, 0xB3
LEFT, RIGHT, MEDIA_NEXT, MEDIA_PREV = 0x25, 0x27, 0xB0, 0xB1
EXTENDED = {WIN, MEDIA_PLAY, LEFT, RIGHT, MEDIA_NEXT, MEDIA_PREV}   # 这些键要带“扩展键”标记，否则会被当成小键盘
KEYS = {g.DESKTOP: (WIN, D), g.VOICE: (WIN, H), g.PLAY: (MEDIA_PLAY,)}
PAGE_KEYS = {context.SLIDES: (RIGHT, LEFT), context.VIDEO: (RIGHT, LEFT)}   # (下一页, 上一页)；别的场景切歌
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
            flags = (0x0002 if kind == "up" else 0) | (0x0001 if value in EXTENDED else 0)
            item.u.ki = KEYBDINPUT(value, user32.MapVirtualKeyW(value, 0), flags, 0, MARK)
    return user32.SendInput(len(items), items, ctypes.sizeof(INPUT)) == len(items)


class Controller:
    """默认关闭。打开后，每帧把手势事件交给 handle()。"""

    def __init__(self, sender=send, where=cursor, scene=context.current, skipper=None, below=context.under_pointer):
        self.send, self.where, self.scene, self.below, self.on = sender, where, scene, below, False
        self.skip = skipper or media.Skipper(self._media_key)     # 切歌，先找正在播放的那个
        self.at = None               # 鼠标应该在的位置，带小数，这样慢慢移动也不会丢
        self.trail = Trail()
        self.rest = 0.0              # 不足一个滚轮单位的零头，留到下一帧
        self.side_rest = 0.0         # 横向滚轮的零头
        self.zoom_rest = 0.0         # 不足一格的缩放
        self.switching = False       # 换窗口列表正开着，Alt 按住没放
        self.drag_scene = None       # 这次捏住拖动开始时鼠标下面是什么
        self.area = None             # 那个地图窗口的 (左, 上, 右, 下)，只算屏幕里的部分
        self.nudge = GRAB_NUDGE
        self.grab = None             # 正在拖地图：{"at": 鼠标位置, "seen": 最后看到捏住的时间}，左键按着
        self.can_grab = False        # 这次拖动还能不能按左键：松开过一次，就要等下一次捏住
        self.since = self.until = 0.0

    def turn(self, on):
        self.commit()
        self.let_go(back=False)
        self.on, self.rest, self.side_rest, self.zoom_rest = on, 0.0, 0.0, 0.0

    def commit(self):
        """放开 Alt，切到选中的窗口。"""
        if self.switching:
            self.switching = False
            self.send(("up", ALT))

    def _media_key(self, forward):
        key = MEDIA_NEXT if forward else MEDIA_PREV
        self.send(("down", key), ("up", key))

    def let_go(self, back=True):
        """松开拖地图时按着的左键，鼠标回到地图中间，下次往哪边拖都有地方。这次拖动剩下的部分也不再按。"""
        self.can_grab = False
        if self.grab:
            self.grab = None
            self.send(("left", 0x4), *([("move", self._middle())] if back else []))

    def _middle(self):
        """地图中间，左右错开一点，见 GRAB_NUDGE。"""
        left, top, right, bottom = self.area
        x = max((left + right) / 2, left + min(MAP_PANEL, 0.75 * (right - left)))
        return x + self.nudge, top + 0.55 * (bottom - top)       # 上面有浏览器的工具栏，所以比正中低一点

    def _grab(self, t, right, down):
        if self.grab is None:
            self.nudge = -self.nudge
            self.grab = {"at": self._middle(), "seen": t}
            self.send(("move", self.grab["at"]), ("left", 0x2))
        gain = DRAG_GAIN * user32.GetSystemMetrics(0)
        x, y = self.grab["at"][0] + right * gain, self.grab["at"][1] + down * gain
        left, top, far, low = self.area
        side, end = GRAB_EDGE * (far - left), GRAB_EDGE * (low - top)
        if not (left + side < x < far - side and top + end < y < low - end):
            self.nudge = -self.nudge
            x, y = self._middle()        # 快到边了：回到中间重新抓住，再接着走这一步
            self.send(("left", 0x4), ("move", (x, y)), ("left", 0x2))
            x, y = x + right * gain, y + down * gain
        self.grab["at"] = (min(max(x, left), far - 1), min(max(y, top), low - 1))
        self.grab["seen"] = t
        self.send(("move", self.grab["at"]))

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

    def handle(self, t, events, two_fingers, pinching=False):
        """two_fingers: 两指手形还在不在。放下手形就等于选定窗口。
        pinching: 有没有正捏住的手。拖地图时手不见了，过一会儿就松开左键。"""
        if not self.on:
            return
        for name, value in events:
            if name == g.DRAG_START:
                self.let_go()
                self.drag_scene, area = self.below()
                self.can_grab = self.drag_scene == context.MAP
                if self.can_grab:
                    left, top, width, height = screen()
                    self.area = (max(area[0], left), max(area[1], top), min(area[2], left + width), min(area[3], top + height))
            elif name == g.DRAG_END:
                self.let_go()
                self.drag_scene = None
            elif name == g.PAN:
                if self.can_grab:
                    self._grab(t, *value)
            elif name == g.SCROLL and self.drag_scene == context.MAP:
                pass                     # 地图里用 PAN 拖，不滚动
            elif name == g.SCROLL:       # 页面跟着手走：手往上，内容也往上；手往右，内容也往右（视野往左）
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
                self.let_go()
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
            elif name in (g.PAGE_NEXT, g.PAGE_PREV):
                self.commit()
                keys = PAGE_KEYS.get(self.scene())
                if keys:
                    key = keys[0] if name == g.PAGE_NEXT else keys[1]
                    self.send(("down", key), ("up", key))
                else:
                    self.skip(name == g.PAGE_NEXT)
            elif name in KEYS:
                self.commit()
                keys = KEYS[name]
                self.send(*[("down", k) for k in keys], *[("up", k) for k in reversed(keys)])
            elif name == g.STOP:
                self.commit()
                self.let_go()
        if self.grab and pinching:
            self.grab["seen"] = t
        elif self.grab and t - self.grab["seen"] > GRAB_LOST:
            self.let_go()                # 手不见了或不捏了，左键不能一直按着
        if self.switching and t - self.since >= SWITCH_MIN and (not two_fingers or t >= self.until):
            self.commit()
