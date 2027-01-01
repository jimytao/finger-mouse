# Finger Mouse 安卓原型

用手机的前置摄像头看手势，控制整部手机。现在只有两件事：

- **捏住拖动**：拇指和食指捏住，上下拖动，屏幕跟着滑（用无障碍服务模拟手指）
- **切歌**：四指收起、大拇指指右是下一首，指左是上一首，竖大拇指是播放/暂停（媒体键）

张开手掌停一下开始识别，握拳停止，和电脑版一样。

## 装到手机上

1. 在 GitHub 仓库的 **Actions** 里打开最新一次 **Android**，在页面底部下载 `finger-mouse-debug-apk`，解压得到 `app-debug.apk`。
2. 把它传到手机上点开安装。手机会问是否允许安装未知来源的应用，允许这一次就行。
3. 打开 Finger Mouse，按页面上的三步：允许摄像头 → 打开无障碍服务（在列表里找到 Finger Mouse 打开）→ 开始。

需要 Android 7 以上，建议 Android 8 以上（按住拖动更顺）。

## 代码

- `gestures/`：纯 Kotlin，不依赖安卓。`Gestures.kt` 是从 `gestures.py` 逐行移植的手势识别（只移植了开始、停止、捏住拖动、大拇指手势），
  `Controller.kt` 把手势变成“手指按在哪、往哪划”和媒体键。
- `app/`：摄像头和 MediaPipe（`HandService.kt`）、无障碍服务（`TouchService.kt`）、设置页面（`MainActivity.kt`）。
  手部模型直接用仓库里的 `models/hand_landmarker.task`。

## 测试

`tools/make_fixtures.py` 用 `sim.py` 的模拟手做 22 种手势和似是而非的动作，每种在 14 种变化下
（快慢、远近、歪、侧、关节抖动、像素抖动、掉帧、连续掉帧、15 帧每秒、遮挡、左右手标签跳）左右手各做一次，
交给电脑版 `gestures.py`，把每帧的坐标和结果写下来。`gestures/` 的测试用同样的坐标跑 Kotlin 版，逐帧核对手形和事件完全一样。

```
python android/tools/make_fixtures.py android/gestures/build/fixtures.txt
cd android && ./gradlew :gestures:test
```

GitHub Actions 每次都会重新生成数据、跑测试、编安装包，并在 Android 10 模拟器上试一次无障碍服务能不能把长列表滑动。
摄像头、识别速度、手机发热和耗电只能在真手机上试。
