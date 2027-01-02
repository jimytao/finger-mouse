// 把手势事件变成手机上的操作。这里不碰安卓，只算“手指该按在哪、往哪走”，所以能在电脑上测试。
package fingermouse

import kotlin.math.abs
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.min

enum class Media { NEXT, PREVIOUS, PLAY_PAUSE }

/** 手机上对应电脑快捷键的系统操作。 */
enum class Global { BACK, HOME, LAST_APP }

const val MAP = "map"
const val SCENE_OTHER = "other"

/** 前台 App 是哪种场景。地图里捏住拖动是自由拖，别处是锁方向的滚动，和电脑版一样。 */
object Scenes {
    val MAPS = setOf(
        "com.google.android.apps.maps", "com.autonavi.minimap", "com.baidu.BaiduMap", "com.tencent.map",
        "com.sogou.map.android.maps", "net.osmand", "net.osmand.plus", "com.here.app.maps", "app.organicmaps",
        "com.mapswithme.maps.pro", "com.google.earth")

    fun classify(pkg: String?): String = if (pkg != null && pkg in MAPS) MAP else SCENE_OTHER
}

/** 真正去操作手机的那一边（无障碍服务、媒体键）。坐标都是屏幕像素。 */
interface Output {
    fun dragBegin()
    /** 手指往右、往下移动多少像素。页面跟着手走：手往上，手指也往上划，内容往上走。 */
    fun dragBy(dx: Double, dy: Double)
    fun dragEnd()
    fun media(key: Media)
    fun status(active: Boolean)
    /** 屏幕上的光标（小圆点）移到哪，显不显示。 */
    fun pointer(x: Double, y: Double, visible: Boolean)
    fun tap(x: Double, y: Double)
    /** 以 (x, y) 为中心双指缩放，steps 格，正数放大。 */
    fun pinch(x: Double, y: Double, steps: Int)
    fun global(action: Global)
    fun voice()
    /** 前台是哪种场景：MAP 或 SCENE_OTHER。 */
    fun scene(): String
}

/** 最近一秒光标走过的位置，用来退回到大拇指动之前（电脑版 control.Trail）。 */
class Trail {
    private val rows = ArrayDeque<Pair<Double, DoubleArray>>()

    fun add(t: Double, pos: DoubleArray) {
        rows.removeAll { t - it.first >= 1.0 }
        rows.addLast(t to pos.copyOf())
    }

    fun at(t: Double): DoubleArray? {
        if (rows.isEmpty()) return null
        return rows.lastOrNull { it.first <= t }?.second ?: rows.first().second
    }
}

class Controller(private val out: Output, var width: Double, var height: Double) {
    var dragGain = DRAG_SCREENS * max(width, height)      // 手移动一个手掌，手指划过多少像素
    private var dragging = false
    private var dragScene = SCENE_OTHER
    private var zoomRest = 0.0
    private var windowAt = -1e9
    private var active = false
    var x = width / 2
        private set
    var y = height / 2
        private set
    private val trail = Trail()

    fun handle(t: Double, events: List<Event>) {
        for (e in events) {
            when (e.name) {
                START -> {
                    active = true
                    out.status(true)
                    out.pointer(x, y, true)
                }
                STOP -> {
                    end()
                    active = false
                    out.status(false)
                    out.pointer(x, y, false)
                }
                DRAG_START -> {
                    end()
                    dragScene = out.scene()
                    out.dragBegin()
                    dragging = true
                }
                SCROLL -> if (dragging && dragScene != MAP) out.dragBy(e.x * dragGain, e.y * dragGain)
                PAN -> if (dragging && dragScene == MAP) out.dragBy(e.x * dragGain, e.y * dragGain)
                DRAG_END -> end()
                ZOOM -> {
                    end()
                    zoomRest += e.x / ZOOM_STEP
                    val steps = zoomRest.toInt()
                    if (steps != 0) {
                        zoomRest -= steps
                        out.pinch(x, y, steps)
                    }
                }
                MOVE -> {
                    val gain = aimGain(e.z) * width
                    x = min(max(x + e.x * gain, 0.0), width - 1)
                    y = min(max(y + e.y * gain, 0.0), height - 1)
                    trail.add(t, doubleArrayOf(x, y))
                    out.pointer(x, y, active)
                }
                HOLD -> trail.at(e.x)?.let {
                    x = it[0]
                    y = it[1]
                    trail.add(t, it)
                    out.pointer(x, y, active)
                }
                CLICK -> out.tap(x, y)
                NEXT_WINDOW, PREV_WINDOW, DESKTOP -> {
                    // 电脑上挥到一边停住会一直切下一个窗口；手机上只有“回到上一个 App”，所以连续的只算第一下
                    if (t - windowAt >= WINDOW_GAP) {
                        out.global(when (e.name) {
                            NEXT_WINDOW -> Global.LAST_APP
                            PREV_WINDOW -> Global.BACK
                            else -> Global.HOME
                        })
                    }
                    windowAt = t
                }
                PAGE_NEXT -> out.media(Media.NEXT)
                PAGE_PREV -> out.media(Media.PREVIOUS)
                PLAY -> out.media(Media.PLAY_PAUSE)
                VOICE -> out.voice()
            }
        }
    }

    /** 手不见了、服务停了：一定要把手指抬起来。 */
    fun end() {
        if (dragging) {
            dragging = false
            out.dragEnd()
        }
    }

    companion object {
        const val DRAG_SCREENS = 0.5   // 手移动一个手掌，手指划过屏幕长边的几分之几。嫌慢就调大
        const val AIM_SLOW = 0.16      // 食指慢慢动时，移动一个手掌，光标走屏幕宽度的几分之几（和电脑版一样）
        const val AIM_FAST = 0.90
        const val ZOOM_STEP = 0.25     // 两手拉开几分之几个手掌，缩放一格
        const val WINDOW_GAP = 1.2     // 秒

        fun aimGain(speed: Double): Double {
            val k = min(max((speed - 0.4) / 3.0, 0.0), 1.0)
            return AIM_SLOW + (AIM_FAST - AIM_SLOW) * k
        }
    }
}

/**
 * 一根模拟的手指。安卓只能一段一段地发手势，上一段做完才能接下一段，所以这里把手的移动攒起来，
 * 每次上一段做完就用 next() 要下一段。手指一直按着（willContinue），松手前先停一下，免得页面被甩出去（惯性滑动）。
 * 快划到屏幕边时，先抬起来，回到中间重新按下，接着划。
 */
class Finger(private val width: Double, private val height: Double) {
    data class Segment(val fromX: Double, val fromY: Double, val toX: Double, val toY: Double,
                       val durationMs: Long, val first: Boolean, val willContinue: Boolean)

    var down = false
        private set
    private var x = 0.0
    private var y = 0.0
    private var dx = 0.0
    private var dy = 0.0
    private var wantDown = false
    private var wantUp = false
    private var wiggle = 1.0

    fun begin() {
        wantDown = true
        wantUp = false
        dx = 0.0
        dy = 0.0
    }

    fun move(byX: Double, byY: Double) {
        if (!down && !wantDown) return
        dx += byX
        dy += byY
    }

    fun end() {
        if (down) wantUp = true
        wantDown = false
        dx = 0.0
        dy = 0.0
    }

    /** 安卓把这一段手势取消了（比如用户自己碰了屏幕）：还按着的话，从中间重新按下。 */
    fun restart() {
        if (down) {
            down = false
            wantDown = true
        }
    }

    /** 上一段做完了（或者现在空着）：下一段是什么。没有要做的就是 null。 */
    fun next(): Segment? {
        if (!down) {
            if (!wantDown) return null
            wantDown = false
            down = true
            x = width / 2
            y = height / 2
            y += 1
            return Segment(x, y - 1, x, y, 20, first = true, willContinue = true)
        }
        if (wantUp) {
            wantUp = false
            down = false
            return hold(false)
        }
        if (abs(dx) + abs(dy) >= 1) {
            val room = room()
            if (room <= 0.0) {
                // 已经在边上：停一下、抬起来，下一段从中间重新按下，攒着的移动留给下一段
                val keepX = dx
                val keepY = dy
                down = false
                val seg = hold(false)
                wantDown = true
                dx = keepX
                dy = keepY
                return seg
            }
            val part = min(room, 1.0)
            val tx = x + dx * part
            val ty = y + dy * part
            val len = hypot(tx - x, ty - y)
            val ms = min(max((len / SPEED).toLong(), MIN_MS), MAX_MS)
            val seg = Segment(x, y, tx, ty, ms, first = false, willContinue = true)
            x = tx
            y = ty
            dx *= 1 - part
            dy *= 1 - part
            if (abs(dx) + abs(dy) < 1) {
                dx = 0.0
                dy = 0.0
            }
            return seg
        }
        return hold(true)          // 手停着：手指也按着不动
    }

    /** 这次移动能走完几分之几才碰到边（可以大于 1）。 */
    private fun room(): Double {
        var k = Double.MAX_VALUE
        val lowX = EDGE * width
        val highX = (1 - EDGE) * width
        val lowY = EDGE * height
        val highY = (1 - EDGE) * height
        if (dx < 0) k = min(k, (x - lowX) / -dx) else if (dx > 0) k = min(k, (highX - x) / dx)
        if (dy < 0) k = min(k, (y - lowY) / -dy) else if (dy > 0) k = min(k, (highY - y) / dy)
        return max(k, 0.0)
    }

    /** 原地按着一会儿。安卓的手势不能是一个点，所以来回挪 1 像素。 */
    private fun hold(keep: Boolean): Segment {
        val seg = Segment(x, y, x + wiggle, y, if (keep) HOLD_MS else LIFT_MS, first = false, willContinue = keep)
        x += wiggle
        wiggle = -wiggle
        return seg
    }

    companion object {
        const val EDGE = 0.1          // 离屏幕边这么近（宽高的几分之几）就重新按
        const val SPEED = 3.0         // 手指最快每毫秒走几像素
        const val MIN_MS = 16L
        const val MAX_MS = 120L
        const val HOLD_MS = 50L
        const val LIFT_MS = 90L       // 抬起前停这么久，页面就不会被甩出去
    }
}
