"""看前台是什么窗口：地图、幻灯片放映、视频，还是别的。同一个手势在不同地方做不同的事，见 control.py。
只在 Windows 上能用。

单独运行会每半秒看一次前台窗口，变了就打印出来，用来核对下面的关键词：
    .venv\\Scripts\\python.exe context.py
"""
import ctypes
import os
import sys
import time
from ctypes import wintypes
from pathlib import Path

MAP, SLIDES, VIDEO, OTHER = "map", "slides", "video", "other"

SHELL = {"Shell_TrayWnd", "Shell_SecondaryTrayWnd", "Progman", "WorkerW"}      # 任务栏和桌面

# ---- 可以调的关键词（都用小写）----
BROWSERS = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe",
            "360se.exe", "360chrome.exe", "qqbrowser.exe", "sogouexplorer.exe"}
MAP_WORDS = ("google maps", "google 地图", "google 地圖", "bing maps", "必应地图", "百度地图", "高德地图",
             "openstreetmap", "apple maps")
SLIDE_WORDS = ("google slides", "google 幻灯片", "google 簡報")
SLIDESHOW_WORDS = ("slide show", "幻灯片放映", "投影片放映")    # PowerPoint 放映窗口的标题
VIDEO_WORDS = ("youtube", "bilibili", "哔哩哔哩", "netflix", "优酷", "爱奇艺", "腾讯视频", "disney+", "prime video")
VIDEO_APPS = {"vlc.exe", "potplayermini64.exe", "potplayermini.exe", "mpc-hc64.exe", "mpc-be64.exe",
              "microsoft.media.player.exe"}


def classify(exe, cls, title):
    """由前台窗口的程序名、窗口类名和标题，猜它是哪种场景。"""
    exe, low = exe.lower(), title.lower()
    if exe == "powerpnt.exe":
        # 只有放映时才算：编辑时按左右键会移动文字光标
        return SLIDES if cls == "screenClass" or any(w in low for w in SLIDESHOW_WORDS) else OTHER
    if exe in BROWSERS:
        for words, kind in ((MAP_WORDS, MAP), (SLIDE_WORDS, SLIDES), (VIDEO_WORDS, VIDEO)):
            if any(w in low for w in words):
                return kind
        return OTHER
    return VIDEO if exe in VIDEO_APPS else OTHER


def describe(hwnd):
    """窗口的 (程序名, 窗口类名, 标题)。看不到就是空字符串。"""
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                    ctypes.POINTER(wintypes.DWORD)]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    if not hwnd:
        return "", "", ""
    title, cls = ctypes.create_unicode_buffer(512), ctypes.create_unicode_buffer(256)
    hwnd = wintypes.HWND(hwnd)
    user32.GetWindowTextW(hwnd, title, 512)
    user32.GetClassNameW(hwnd, cls, 256)
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    exe = ""
    handle = kernel32.OpenProcess(0x1000, False, pid.value)      # 只要查询名字的最低权限
    if handle:
        path, size = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        if kernel32.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(size)):
            exe = Path(path.value).name
        kernel32.CloseHandle(handle)
    return exe, cls.value, title.value


def foreground_window():
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetForegroundWindow.restype = wintypes.HWND
    return user32.GetForegroundWindow()


def foreground():
    return describe(foreground_window())


def window_under_pointer():
    """鼠标下面的窗口。滚轮和拖动都是发给它的，不是发给前台窗口。
    下面是任务栏、桌面或本程序自己的小窗时，改用前台窗口。"""
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.WindowFromPoint.argtypes, user32.WindowFromPoint.restype = [wintypes.POINT], wintypes.HWND
    user32.GetAncestor.argtypes, user32.GetAncestor.restype = [wintypes.HWND, wintypes.UINT], wintypes.HWND
    p, pid, cls = wintypes.POINT(), wintypes.DWORD(), ctypes.create_unicode_buffer(256)
    user32.GetCursorPos(ctypes.byref(p))
    hwnd = user32.GetAncestor(user32.WindowFromPoint(p), 2)        # 2 = 最外层的窗口
    user32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
    user32.GetClassNameW(wintypes.HWND(hwnd), cls, 256)
    return foreground_window() if not hwnd or pid.value == os.getpid() or cls.value in SHELL else hwnd


def under_pointer():
    """鼠标下面是 (哪种场景, 窗口的 (左, 上, 右, 下))。出错就当作“别的”。"""
    try:
        hwnd, rect = window_under_pointer(), wintypes.RECT()
        if not hwnd or not ctypes.windll.user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(rect)):
            return OTHER, None
        return classify(*describe(hwnd)), (rect.left, rect.top, rect.right, rect.bottom)
    except OSError:
        return OTHER, None


def current():
    """现在前台是哪种场景。出错就当作“别的”。"""
    try:
        return classify(*foreground())
    except OSError:
        return OTHER


if __name__ == "__main__":
    from lang import T
    print(T("切换到不同窗口看看，Ctrl+C 退出", "Switch between windows to see them. Ctrl+C quits"))
    last = None
    try:
        while True:
            start = time.perf_counter()
            seen = foreground()
            took = (time.perf_counter() - start) * 1000
            if seen != last:
                last = seen
                print(f"{classify(*seen):7} {took:5.2f} ms  {seen[0]:24} {seen[1]:28} {seen[2]}")
                sys.stdout.flush()
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
