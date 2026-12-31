# Finger Mouse

[中文说明](README.zh.md)

Control Windows with hand gestures and an ordinary webcam. I made it to watch lectures without keeping a hand on the desk.

![Demo of all gestures](docs/demo.gif)

The hand movements in the demo are real recordings, recognized by this program. The computer screen is a mock-up. [Full video](docs/demo.mp4)

## Install with an AI assistant

If you use an AI assistant that can run commands on your computer, such as Claude Code, Codex or Cursor, paste this:

```text
Read https://raw.githubusercontent.com/jimytao/finger-mouse/main/AGENTS.md
and install Finger Mouse on this computer for me, following that guide.
```

It asks you a few things, such as which folder to use, and does the rest, including Python.

## Install by hand

You need Windows 10 or 11, a webcam, and [Python 3.12 or newer](https://www.python.org/downloads/) or [uv](https://docs.astral.sh/uv/). When you install Python, tick **Add python.exe to PATH**.

1. On this page choose **Code → Download ZIP** and unzip it, or clone the repository.
2. Double-click `control.bat`. The first start installs what it needs into the project folder, about 400 MB.

To try the gestures first without controlling anything, open `start.bat` instead.

## Gestures

Your hand shape chooses the action. Moving your hand gives the direction.

| Action | Gesture |
|---|---|
| Start tracking | Open palm, fastest with fingers up, waving is fine |
| Stop tracking | Make a fist |
| Scroll | Pinch thumb and index finger and drag in any direction. Start roughly straight and it stays up/down (or left/right) even if your hand drifts; start at a slant and it moves freely. To leave the straight line, move clearly sideways |
| Drag a map | On Google Maps and other map sites the same pinch holds the left mouse button, so the map follows your hand in any direction. Put the pointer on the map first. When you let go, or reach the edge, the pointer jumps back to the middle, so you can keep dragging the same way |
| Zoom | Open both palms, pinch with both, then pull apart or move together |
| Move the mouse | Point with your index finger only. Slow is precise, fast goes far |
| Click | Keep pointing, open your thumb, then press it back in. Twice for a double click |
| Switch window | Index and middle finger together, swipe left or right. Stay at the side to keep switching |
| Next / previous | Fist with the thumb pointing right for next, left for previous, like the arrow keys. Hold for half a second, and open your hand before the next one. In a slide show it turns the slide, in a video it seeks, otherwise it skips the track that is playing |
| Minimize all | Same two fingers, swipe down. Lower the fingers and swipe down again to restore |
| Play or pause | Thumb up, hold for half a second |
| Voice typing | Thumb and little finger out, like a phone call, hold for half a second |

Zoom and scroll act on the window under the mouse pointer.

While it runs, the only window is a tiny one that shows your hand. It appears a few seconds after you start. Drag it to move it, use the wheel to resize it, click it to pause, right-click it to quit. The border is gray when no hand is seen, white when a hand is seen, green while tracking (it flashes green when you can start) and yellow when paused.

## Privacy

Camera pictures are processed in memory on your computer. They are never saved or uploaded. `record.bat` saves only the positions of your hand joints, in the `data` folder on your computer. Voice typing is the Windows feature (Win+H), so Microsoft's terms apply to it.

## Good to know

- It has only been tuned on one person's hands and one laptop. It may need adjusting for you.
- The pointer is fine for buttons, tabs and videos. Small links are hard to hit.
- Only one program can use the camera at a time. If the picture is black, close the other one.
- The interface is English or Chinese and follows your Windows language. To choose, start it with `control.bat --lang en`.

## Adjusting it

The settings are at the top of each file:

- `control.py`: scroll speed `SCROLL_GAIN` (both directions), map drag speed `DRAG_GAIN`, mouse speed `AIM_SLOW` and `AIM_FAST`, zoom speed `ZOOM_STEP`
- `gestures.py`: how each gesture is recognized. `SCROLL_LOCK` and `SCROLL_UNLOCK` set how easily scrolling locks to one direction, `THUMB_REACH` and `THUMB_LEAN` how far and how level the thumb must point
- `context.py`: which windows count as a map, a slide show or a video. Run it on its own to see what it detects

`record.bat` records you swiping, scrolling, clicking and pointing from far away; the picture shows how far your hand is. The list is `TAKES` in `preview.py`. `replay.py` then checks how many were recognized. Comments in the code are in Chinese.

To run the tests: `.venv\Scripts\python.exe -m unittest`. `test_control.py` sends real mouse and key events, and stops them before they reach any program.

## Credits

Hand tracking uses [MediaPipe](https://github.com/google-ai-edge/mediapipe) and its hand landmark model, both Apache 2.0. The code here is under the [MIT License](LICENSE).
