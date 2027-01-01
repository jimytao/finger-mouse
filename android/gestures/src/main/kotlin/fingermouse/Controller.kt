// 把手势事件变成手机上的操作。这里不碰安卓，只算“手指该按在哪、往哪走”，所以能在电脑上测试。
package fingermouse

import kotlin.math.abs
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.min

enum class Media { NEXT, PREVIOUS, PLAY_PAUSE }

/** 真正去操作手机的那一边（无障碍服务、媒体键）。 */
interface Output {
    fun dragBegin()
    /** 手指往右、往下移动多少像素。页面跟着手走：手往上，手指也往上划，内容往上走。 */
    fun dragBy(dx: Double, dy: Double)
    fun dragEnd()
    fun media(key: Media)
    fun status(active: Boolean)
}

class Controller(private val out: Output, var pixelsPerPalm: Double) {
    private var dragging = false

    fun handle(events: List<Event>) {
        for (e in events) {
            when (e.name) {
                START -> out.status(true)
                STOP -> {
                    end()
                    out.status(false)
                }
                DRAG_START -> {
                    end()
                    out.dragBegin()
                    dragging = true
                }
                SCROLL -> if (dragging) out.dragBy(e.x * pixelsPerPalm, e.y * pixelsPerPalm)
                DRAG_END -> end()
                PAGE_NEXT -> out.media(Media.NEXT)
                PAGE_PREV -> out.media(Media.PREVIOUS)
                PLAY -> out.media(Media.PLAY_PAUSE)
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
