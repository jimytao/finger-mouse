"""控制时的迷你小窗：只画手的线条，总在最前，不抢键盘，不出现在 Alt+Tab 里。

拖动 = 移动，滚轮 = 变大变小，单击 = 暂停/继续，右键 = 退出。位置和大小会记住。
"""
import ctypes
import json
import tkinter as tk
from ctypes import wintypes

import gestures as g
from lang import SETTINGS, T

SMALL, NORMAL, LARGE = 40, 72, 240           # 宽度，高度按 4:3
ICONS = {g.START: "✓", g.STOP: "✕", g.NEXT_WINDOW: "→", g.PREV_WINDOW: "←", g.DESKTOP: "↓",
         g.CLICK: "●", g.VOICE: "🎤", g.PLAY: "⏯", g.PAGE_NEXT: "»", g.PAGE_PREV: "«"}
HELP = T("拖动：移动　滚轮：大小\n单击：暂停/继续　右键：退出",
         "Drag: move   Wheel: resize\nClick: pause/resume   Right-click: quit")
GREY, WHITE, GREEN, AMBER, BACK, READY = "#666666", "#dddddd", "#4fd86a", "#ffc83d", "#1c1c1c", "#1f7a35"

user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.FindWindowW.restype = user32.GetAncestor.restype = wintypes.HWND
user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
user32.IsWindow.argtypes = [wintypes.HWND]
user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND] + [ctypes.c_int] * 4 + [wintypes.UINT]


def find(title):
    return user32.FindWindowW(None, title)


def alive(hwnd):
    return bool(user32.IsWindow(hwnd))


def quiet(window):
    """让窗口不抢焦点、不进任务栏和 Alt+Tab。返回句柄。"""
    window.update_idletasks()
    hwnd = user32.GetAncestor(window.winfo_id(), 2)
    style = user32.GetWindowLongPtrW(hwnd, -20)
    user32.SetWindowLongPtrW(hwnd, -20, style | 0x08000000 | 0x80)     # 不激活 | 工具窗口
    return hwnd


class Mini:
    def __init__(self, bones, settings=SETTINGS):
        self.bones, self.settings = bones, settings
        self.paused = self.closed = False
        self.drag = self.tip = None
        self.icon, self.icon_until, self.raised, self.ready_until = "", 0.0, -1e9, 0.0
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True, "-alpha", 0.85)
        self.canvas = tk.Canvas(self.root, highlightthickness=0, bg=BACK, cursor="hand2")
        self.canvas.pack()
        for event, action in (("<ButtonPress-1>", self._press), ("<B1-Motion>", self._move),
                              ("<ButtonRelease-1>", self._release), ("<MouseWheel>", self._wheel),
                              ("<ButtonRelease-3>", lambda e: self._close()),
                              ("<Enter>", self._show_help), ("<Leave>", self._hide_help)):
            self.canvas.bind(event, action)
        self.root.protocol("WM_DELETE_WINDOW", self._close)
        self._load()
        self.root.deiconify()
        self.hwnd = quiet(self.root)

    # ---- 位置和大小 ----
    def _load(self):
        area = wintypes.RECT()
        user32.SystemParametersInfoW(0x30, 0, ctypes.byref(area), 0)
        try:
            saved = json.loads(self.settings.read_text(encoding="utf-8"))
            self.w, x, y = int(saved["width"]), int(saved["x"]), int(saved["y"])
        except (OSError, ValueError, KeyError, TypeError):
            self.w, x, y = NORMAL, None, None
        self.w = min(max(self.w, SMALL), LARGE)
        self.h = self.w * 3 // 4
        if x is None:
            x, y = area.right - self.w - 12, area.bottom - self.h - 12
        self._place(x, y)

    def _place(self, x, y):
        """放到 (x, y)，但不让它跑到所有屏幕外面去。"""
        left, top, width, height = (user32.GetSystemMetrics(i) for i in (76, 77, 78, 79))
        self.x = min(max(x, left), left + width - self.w)
        self.y = min(max(y, top), top + height - self.h)
        self.canvas.config(width=self.w, height=self.h)
        self.root.geometry(f"{self.w}x{self.h}+{self.x}+{self.y}")

    def _save(self):
        try:
            try:
                saved = dict(json.loads(self.settings.read_text(encoding="utf-8")))
            except (OSError, ValueError, TypeError):
                saved = {}
            saved.update(width=self.w, x=self.x, y=self.y)       # 别的设置（比如语言）要留着
            self.settings.write_text(json.dumps(saved), encoding="utf-8")
        except OSError as e:
            print(T("小窗位置没存上：", "Could not save the window position:"), e)

    # ---- 鼠标 ----
    def _press(self, e):
        self._hide_help()
        self.drag = (e.x_root, e.y_root, self.x, self.y, False)

    def _move(self, e):
        if not self.drag:
            return
        x0, y0, x, y, moved = self.drag
        dx, dy = e.x_root - x0, e.y_root - y0
        if moved or abs(dx) + abs(dy) > 4:       # 手抖一点点仍算单击
            self.drag = (x0, y0, x, y, True)
            self._place(x + dx, y + dy)

    def _release(self, _):
        drag, self.drag = self.drag, None
        if drag and drag[4]:
            self._save()
        elif drag:
            self.paused = not self.paused

    def _wheel(self, e):
        right, bottom = self.x + self.w, self.y + self.h
        self.w = min(max(self.w + (8 if e.delta > 0 else -8), SMALL), LARGE)
        self.h = self.w * 3 // 4
        self._place(right - self.w, bottom - self.h)      # 右下角不动
        self._save()

    def _close(self):
        self.closed = True

    def _show_help(self, _):
        if self.tip or self.drag:
            return
        self.tip = tk.Toplevel(self.root)
        self.tip.withdraw()
        self.tip.overrideredirect(True)
        self.tip.attributes("-topmost", True)
        tk.Label(self.tip, text=HELP, bg="#333333", fg="white", padx=8, pady=5, justify="left",
                 font=("Microsoft YaHei", 9)).pack()
        self.tip.update_idletasks()
        w, h = self.tip.winfo_reqwidth(), self.tip.winfo_reqheight()
        y = self.y - h - 6 if self.y - h - 6 > 0 else self.y + self.h + 6
        self.tip.geometry(f"+{max(self.x + self.w - w, 0)}+{y}")
        self.tip.deiconify()
        quiet(self.tip)

    def _hide_help(self, _=None):
        if self.tip:
            self.tip.destroy()
            self.tip = None

    # ---- 每帧 ----
    def show(self, t, seen, frame_size, events):
        """画出这一帧。返回 False 表示用户要退出。"""
        for name, value in events:
            icon = ("＋" if value > 0 else "－") if name == g.ZOOM else ICONS.get(name)
            if name == g.START:
                self.ready_until = t + 0.4       # 整个小窗闪一下绿色：可以用了
            if icon:
                self.icon, self.icon_until = icon, t + 0.8
        active = any(hand.active for _, hand in seen)
        c, w, h = self.canvas, self.w, self.h
        c.delete("all")
        c.config(bg=READY if t < self.ready_until and not self.paused else BACK)
        sx, sy = w / frame_size[0], h / frame_size[1]
        for _, hand in seen:
            p = hand.pts * [sx, sy]
            color = GREY if self.paused else GREEN if hand.active else WHITE
            for a, b in self.bones:
                c.create_line(*p[a], *p[b], fill=color, width=max(1, w / 60))
        edge = AMBER if self.paused else GREEN if active else WHITE if seen else GREY
        c.create_rectangle(1, 1, w - 1, h - 1, outline=edge, width=2)
        if self.paused:
            for x in (0.42, 0.58):
                c.create_line(w * x, h * .3, w * x, h * .7, fill=AMBER, width=max(3, w / 14))
        elif t < self.icon_until:
            c.create_text(w / 2, h / 2, text=self.icon, fill=AMBER, font=("Segoe UI Symbol", -int(h * .6), "bold"))
        if t - self.raised > 0.5:                # 保持在最前，但不抢焦点
            user32.SetWindowPos(self.hwnd, wintypes.HWND(-1), 0, 0, 0, 0, 0x1 | 0x2 | 0x10 | 0x40)
            self.raised = t
        self.root.update()
        return not self.closed

    def destroy(self):
        self.root.destroy()
