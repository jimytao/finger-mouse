# Finger Mouse 安卓原型

用手机的前置摄像头看手势，控制整部手机。手势和电脑版一样，对应到手机上的操作：

| 手势 | 电脑版 | 手机版 |
|---|---|---|
| 张开手掌停一下 / 握拳 | 开始 / 停止识别 | 一样 |
| 只伸食指移动 | 移动鼠标 | 移动屏幕上的橙色光标 |
| 大拇指往掌心按一下 | 点击 | 在光标处点一下 |
| 捏住拖动 | 滚动；地图里按住左键拖 | 模拟手指滑屏；地图 App 里不锁方向 |
| 双手捏住拉开 / 靠近 | Ctrl+滚轮缩放 | 以光标为中心双指缩放 |
| 两指往右挥 | Alt+Tab 下一个窗口，停住连续切 | 回到上一个 App（连按两下“最近任务”），不连续切 |
| 两指往左挥 | Alt+Shift+Tab | 返回 |
| 两指往下挥 | Win+D 全部最小化 | 回桌面 |
| 大拇指指右 / 指左 | 幻灯片翻页、视频快进，别处切歌 | 下一首 / 上一首（媒体键） |
| 竖大拇指 | 播放暂停 | 一样 |
| 打电话手势 | Win+H 语音输入 | 打开语音助手 |

手机上没有的：在幻灯片、视频里用拇指翻页快进（手机上统一是媒体键）、挥到一边停住连续切窗口、
再挥一次恢复最小化的窗口、小窗里显示手的骨架、录制手势。

## 装到手机上

1. 在 GitHub 仓库的 **Actions** 里打开最新一次 **Android**，在页面底部下载 `finger-mouse-debug-apk`，解压得到 `app-debug.apk`。
2. 把它传到手机上点开安装。手机会问是否允许安装未知来源的应用，允许这一次就行。
3. 打开 Finger Mouse，按页面上的三步：允许摄像头 → 打开无障碍服务（在列表里找到 Finger Mouse 打开）→ 开始。

需要 Android 7 以上，建议 Android 8 以上（按住拖动更顺）。

## 代码

- `gestures/`：纯 Kotlin，不依赖安卓。`Gestures.kt` 是从 `gestures.py` 逐行移植的手势识别（全部手势），
  `Controller.kt` 把手势变成光标、点按、“手指按在哪、往哪划”、双指缩放、系统操作和媒体键。
- `app/`：摄像头和 MediaPipe（`HandService.kt`）、无障碍服务（`TouchService.kt`）、设置页面（`MainActivity.kt`）。
  手部模型直接用仓库里的 `models/hand_landmarker.task`。

## 测试

`tools/make_fixtures.py` 用 `sim.py` 的模拟手做 34 种手势和似是而非的动作（包括双手缩放），每种在 14 种变化下
（快慢、远近、歪、侧、关节抖动、像素抖动、掉帧、连续掉帧、15 帧每秒、遮挡、左右手标签跳）左右手各做一次，
交给电脑版 `gestures.py`，把每帧的坐标和结果写下来。`gestures/` 的测试用同样的坐标跑 Kotlin 版，逐帧核对手形和事件完全一样。

```
python android/tools/make_fixtures.py android/gestures/build/fixtures.txt
cd android && ./gradlew :gestures:test
```

GitHub Actions 每次都会重新生成数据、跑测试、编安装包，并在 Android 10 模拟器上试无障碍服务能不能把长列表滑动、点中按钮、双指放大。
摄像头、识别速度、手机发热和耗电只能在真手机上试。
