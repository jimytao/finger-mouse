# Finger mouse

[English](README.md)

用摄像头识别手势来控制 Windows。

## 让 AI 帮你装

如果你在用能在电脑上执行命令的 AI 助手（比如 Claude Code、Codex、Cursor），把这段话发给它：

```text
请阅读 https://raw.githubusercontent.com/jimytao/finger-mouse/main/AGENTS.md
按照里面的步骤，在这台电脑上帮我装好 Finger Mouse。
```

它会问你几个问题，比如装在哪个文件夹，其他的包括 Python 都由它来装。

## 自己装

先装好 [Python 3.12 或更新的版本](https://www.python.org/downloads/)，安装时勾选 **Add python.exe to PATH**。然后下载 ZIP 并解压，双击 `control.bat`，第一次会自动安装，约 400 MB。

## 怎么用

- 双击 `control.bat`：真的控制电脑。没有别的窗口，几秒后会出现一个迷你小窗：拖动=移动，滚轮=大小，单击=暂停/继续，右键=退出
- 双击 `start.bat`：只试手势，不控制电脑；点“打开控制”就变成真的控制，按 Q 退出
- 双击 `record.bat`：录手势，用来调准。每次都是：张开手掌 → 准备 → 做动作 → 握拳结束，全部约 1 分半

手的形状决定做什么，移动方向决定往哪走。

| 想做的事 | 手势 | 状态 |
|---|---|---|
| 开始识别 | 张开手掌，手指朝上最快，晃一晃也行 | 已做 |
| 停止识别 | 握拳，直到再次张开手掌 | 已做 |
| 滑动 | 拇指食指捏住，往任意方向拖，松开。开头拖得基本是直的，就只上下（或只左右）走，手歪一点也不会斜；开头就斜着拖，像看地图一样自由走。滚着滚着想换方向，明显往旁边拖一下就解锁 | 已做 |
| 换窗口 | 食指中指并拢伸直，左右挥；停在一边不动会连续切换 | 已做 |
| 全部最小化 | 同样两指，往下挥；放下两指再挥一次就恢复 | 已做 |
| 移动鼠标 | 只伸出食指，移动手指；慢动更精细，快动走得远 | 已做 |
| 点击 | 伸着食指，大拇指张开再按回去，快慢都行，慢按时手要停稳；连按两下是双击 | 已做 |
| 放大缩小 | 两只手都张开，再各自捏住，拉开放大，靠近缩小 | 已做 |
| 播放/暂停 | 竖大拇指，停半秒 | 已做 |
| 语音输入 | 拇指小指伸出，停半秒 | 已做 |

- `gestures.py`：手势逻辑，可调的参数在最上面；方向锁定的灵敏度调 `SCROLL_LOCK` 和 `SCROLL_UNLOCK`
- `control.py`：把手势变成滚轮和按键；滚动快慢调 `SCROLL_GAIN`（上下左右共用），缩放快慢调 `ZOOM_STEP`，鼠标快慢调 `AIM_SLOW` 和 `AIM_FAST`
- `overlay.py`：控制时角落里的小窗
- `preview.py`：摄像头、预览窗口和录制
- `replay.py`：用 `data/` 里的录制检查识别效果
- `test_gestures.py`、`test_record.py`、`sim.py`：用模拟的手检查手势逻辑和录制流程
- `test_control.py`：检查发出的滚轮和按键，会在半路拦下，不影响桌面
- `data/`：录下的关节坐标，不含画面

- `lang.py`：界面语言，跟着 Windows 走，也可以在 `settings.json` 里写 `"lang": "zh"` 或 `"en"`
- `setup.bat`：安装，第一次打开时会自动运行

手部模型来自 Google MediaPipe（`hand_landmarker/float16/1`，Apache 2.0）。代码用 MIT 许可证。
