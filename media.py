"""切歌：让“正在播放”的那个程序切到下一首或上一首。

直接按键盘上的媒体键时，Windows 会交给它认为的“当前”程序，可能是一个暂停着的视频，而不是在放的音乐。
这里先问 Windows 现在谁在播放，再只叫它切歌。要用到微软的 winrt 小包（装好约 1 MB，在 requirements.txt 里）；
没装、出错，或者没有正在播放的，就退回去按媒体键。在单独的线程里做，不会卡住手势识别。
"""
import queue
import threading

try:
    from winrt.runtime import ApartmentType, init_apartment
    from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Manager
    from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionPlaybackStatus as Status
except ImportError:          # 没装这个包，或者不是 Windows
    Manager = None

WAIT = 0.5                   # 最多等播放程序回应多久（秒），等不到也不再按媒体键，免得切两次


def playing(sessions, status_of):
    """sessions 里第一个正在播放的；没有就 None。"""
    return next((s for s in sessions if status_of(s) == "playing"), None)


class Skipper:
    """skipper(True) 下一首，skipper(False) 上一首。fallback(forward) 是按媒体键。"""

    def __init__(self, fallback, available=None):
        self.fallback = fallback
        self.available = Manager is not None if available is None else available
        self.jobs = queue.Queue()
        self.thread = None

    def __call__(self, forward):
        if not self.available:
            self.fallback(forward)
            return
        if self.thread is None:
            self.thread = threading.Thread(target=self._run, daemon=True)
            self.thread.start()
        self.jobs.put(forward)

    def _run(self):
        try:
            init_apartment(ApartmentType.MULTI_THREADED)
        except Exception:
            pass                 # 已经初始化过也没关系；真不能用，下面会出错并退回媒体键
        manager = None
        while True:
            forward = self.jobs.get()
            try:
                if manager is None:
                    manager = Manager.request_async().get()
                done = self._skip(manager, forward)
            except Exception:    # 只是锦上添花：出什么错都退回媒体键，不能让识别停下来
                manager, done = None, False
            if not done:
                self.fallback(forward)

    @staticmethod
    def _skip(manager, forward):
        def status_of(session):
            return "playing" if session.get_playback_info().playback_status == Status.PLAYING else "other"
        session = playing(manager.get_sessions(), status_of)
        if session is None:
            return False         # 没有正在播放的：交给媒体键
        # 找到了就只叫它切。它说不支持也不再按媒体键，免得媒体键落到另一个程序（比如暂停着的视频）上
        op = session.try_skip_next_async() if forward else session.try_skip_previous_async()
        op.wait(WAIT)
        return True
