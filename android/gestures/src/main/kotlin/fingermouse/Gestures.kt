// 手势识别：从电脑版 gestures.py 逐行移植过来，全部手势都在：张开手掌开始、握拳停止、捏住拖动、
// 食指移动和大拇指点击、两指挥动、大拇指往上/左/右指、打电话、双手缩放。
// 参数的名字、数值和意思都和 gestures.py 一样，改那边的时候这边要跟着改；测试会逐帧核对两边结果一致。
package fingermouse

import kotlin.math.abs
import kotlin.math.acos
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sqrt

const val WRIST = 0
const val THUMB_MCP = 2
const val THUMB_TIP = 4
const val INDEX_MCP = 5
const val INDEX_TIP = 8
const val MIDDLE_MCP = 9
const val MIDDLE_TIP = 12
const val PINKY_MCP = 17
val MCPS = intArrayOf(5, 9, 13, 17)
val TIPS = intArrayOf(8, 12, 16, 20)

// 手形
const val OPEN = "open"
const val FIST = "fist"
const val PINCH = "pinch"
const val TWO = "two"
const val POINT = "point"
const val CALL = "call"
const val THUMB = "thumb"
const val OTHER = "other"
const val THUMB_LEFT = "thumb_left"
const val THUMB_RIGHT = "thumb_right"

// 事件
const val START = "start"
const val STOP = "stop"
const val SCROLL = "scroll"        // 数值 = (右移, 下移)，手掌长度，已按方向锁处理过
const val PAN = "pan"              // 同一次拖动，不锁方向
const val DRAG_START = "drag_start"
const val DRAG_END = "drag_end"
const val PAGE_NEXT = "page_next"
const val PAGE_PREV = "page_prev"
const val VOICE = "voice"
const val PLAY = "play"
const val NEXT_WINDOW = "next_window"
const val PREV_WINDOW = "prev_window"
const val DESKTOP = "desktop"
const val ZOOM = "zoom"            // 数值 = 两手拉开了多少个手掌，靠近是负数
const val MOVE = "move"            // 食指移动，数值 = (右移, 下移, 速度)，手掌长度
const val HOLD = "hold"            // 大拇指开始动了：鼠标退回到这个时刻（数值）的位置
const val CLICK = "click"

object P {
    const val START_HOLD = 0.35
    const val START_SLOW = 0.6
    const val START_UPRIGHT = 0.55
    const val RESTART_GAP = 2.0
    const val START_SPEED = 2.5
    const val START_WAVE = 0.5
    const val START_JITTER = 4.0
    const val FIST_HOLD = 0.15
    const val FIST_BACK = 0.3
    const val FIST_AFTER_THUMB = 0.4
    const val LOST_TIMEOUT = 1.0
    const val IDLE_TIMEOUT = 15.0

    const val STRAIGHT = 0.65
    const val FOLDED = 0.45
    const val FIST_LEVEL = 0.30
    const val BACK_FINGERS_LOW = 0.18
    const val BACK_FINGERS_HIGH = 0.42
    const val BACK_FINGER = 0.55
    const val BACK_CURL = 0.40
    const val BACK_TURN = 0.3
    const val BACK_GAP = 0.52
    const val PINCH_SAG = 0.35
    const val PINKY_UP = 0.40
    const val PINKY_LEAD = 0.30
    const val THUMB_FINGERS = 0.42
    const val THUMB_FINGER = 0.50
    const val THUMB_CURL = 0.50
    const val THUMB_GAP = 0.60
    const val THUMB_REACH = 0.45
    const val THUMB_LEAN = 0.65
    const val SIGN_HOLD = 0.5
    const val LOOSE_INDEX = 0.48
    const val INDEX_FOLDED = 0.25

    const val PINCH_ON = 0.22
    const val PINCH_BENT = 0.70
    const val PINCH_RELEASE = 0.15
    const val PINCH_OPEN = 0.45
    const val POSE_HOLD = 0.06
    const val SCROLL_SLACK = 0.03
    const val SCROLL_DEADZONE = 0.12
    const val SCROLL_LOCK = 1.25
    const val SCROLL_UNLOCK = 0.30
    const val PINCH_OTHERS = 0.35

    const val SWIPE_SPEED = 2.5
    const val SWIPE_SIDE = 0.40
    const val SWIPE_VERTICAL = 0.50
    const val REPEAT_AFTER = 0.8
    const val REPEAT_EVERY = 0.5
    const val SWIPE_CONFIRM = 0.1
    const val SWIPE_ROOT = 0.4
    const val SWIPE_DOWN_INDEX = 0.45
    const val SWIPE_LOW = 1.5
    const val SWIPE_LOW_INDEX = 0.68
    const val SWIPE_RETURN = 1.0

    const val POINT_SETTLE = 0.25
    const val PRESS_SETTLE = 0.4
    const val INDEX_DROP = 0.06
    const val PRESS_DEPTH = 0.22
    const val PRESS_SPEED = 4.5
    const val PRESS_AGAIN = 2.7
    const val PRESS_TIME = 0.35
    const val SLOW_TIME = 0.6
    const val SLOW_OPEN = 0.45
    const val SLOW_AFTER = 0.8
    const val SLOW_STILL = 0.12
    const val PRESS_CONFIRM = 0.07
    const val THUMB_QUICK = 0.15
    const val THUMB_STILL = 0.5
    const val AIM_SLACK = 0.012
    const val ZOOM_DEADZONE = 0.20
    const val ZOOM_SLACK = 0.05
}

data class Event(val name: String, val x: Double = 0.0, val y: Double = 0.0, val z: Double = 0.0)

/** 一只手的一帧：pts 是 21 个点的像素坐标 (x, y)，world 是三维坐标 (米)。 */
class Detection(val side: String, val score: Double, val pts: Array<DoubleArray>, val world: Array<DoubleArray>)

private fun dist(a: DoubleArray, b: DoubleArray): Double {
    var s = 0.0
    for (i in a.indices) s += (a[i] - b[i]) * (a[i] - b[i])
    return sqrt(s)
}

/** 手掌大小。像素和三维坐标都能用。 */
fun palmSize(pts: Array<DoubleArray>): Double =
    max(max(dist(pts[MIDDLE_MCP], pts[WRIST]), 1.3 * dist(pts[PINKY_MCP], pts[INDEX_MCP])), 1e-6)

/** 食指到小指各自的伸直程度：1 伸直，0 完全弯曲。 */
fun straightness(world: Array<DoubleArray>): DoubleArray = DoubleArray(4) { k ->
    val mcp = MCPS[k]
    val idx = intArrayOf(WRIST, mcp, mcp + 1, mcp + 2, mcp + 3)
    val seg = Array(4) { j ->
        val v = DoubleArray(3) { c -> world[idx[j + 1]][c] - world[idx[j]][c] }
        val n = max(sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]), 1e-6)
        DoubleArray(3) { c -> v[c] / n }
    }
    var bend = 0.0
    for (j in 0 until 3) {
        val cos = (seg[j][0] * seg[j + 1][0] + seg[j][1] * seg[j + 1][1] + seg[j][2] * seg[j + 1][2]).coerceIn(-1.0, 1.0)
        bend += Math.toDegrees(acos(cos))
    }
    min(max(1.0 - (bend - 25.0) / 185.0, 0.0), 1.0)
}

private fun DoubleArray.mean() = sum() / size
private fun median(xs: Collection<Double>): Double {
    val s = xs.sorted()
    val n = s.size
    return if (n % 2 == 1) s[n / 2] else (s[n / 2 - 1] + s[n / 2]) / 2
}

/** One Euro 滤波：慢的时候多平滑来压住手抖，快的时候少平滑来跟上手。 */
class Smooth(private val still: Double = 1.2, private val follow: Double = 1.0) {
    private var t: Double? = null
    var x = DoubleArray(2)
    var v = DoubleArray(2)

    operator fun invoke(now: Double, value: DoubleArray): DoubleArray {
        val last = t
        if (last == null || now - last > 0.2) {
            t = now
            x = value.copyOf()
            v = DoubleArray(2)
            return value.copyOf()
        }
        val dt = max(now - last, 1e-3)
        t = now
        fun mix(hz: Double) = 1 / (1 + 1 / (2 * Math.PI * hz * dt))
        val m1 = mix(1.0)
        v = DoubleArray(2) { v[it] + m1 * ((value[it] - x[it]) / dt - v[it]) }
        val m2 = mix(still + follow * hypot(v[0], v[1]))
        x = DoubleArray(2) { x[it] + m2 * (value[it] - x[it]) }
        return x.copyOf()
    }
}

private class Hist(val t: Double, val gx: Double, val gy: Double, val tx: Double, val ty: Double)

private class Drag(var fromX: Double, var fromY: Double) {
    var moved = false
    var lastX = fromX
    var lastY = fromY
    var axis = -1            // 0 = 只左右，1 = 只上下，-1 = 自由
    var along = 0.0
    var off = 0.0
    var zoomed = false
}

private class Swipe(val fromX: Double, val fromY: Double, val root: Double, var peak: Double, val t: Double)
private class Pending(val since: Double, val wx: Int, val wy: Int, val start: Double, val reach: Double, val sunk: Boolean)
private class Repeat(val dir: Int, val start: Double, val reach: Double, var next: Double)
private class ThumbRow(val t: Double, val v: Double, val rx: Double, val ry: Double)

private class Aim(t: Double, var px: DoubleArray, var armed: Double) {
    val smooth = Smooth()
    var pos = DoubleArray(2)
    var at: DoubleArray? = null
    var t = t
    var still = 0.0
    val log = ArrayDeque<ThumbRow>()
    val bend = ArrayDeque<DoubleArray>()
    var since: Double? = null
    var last = -9.0
    var low = 0.0
    var clicked = false
    var index = 0.0
}

/** 跟踪一只手。每帧调用 update()，返回这一帧触发的事件。 */
class HandGestures {
    var lastSeen: Double? = null
    var pts: Array<DoubleArray>? = null
    private val sizes = ArrayDeque<Double>()
    private val hist = ArrayDeque<Hist>()
    var size = 1.0
    private var fingers: DoubleArray? = null
    var right = true
    private var back = 0.0
    private var backFist = false
    private var curl = 1.0
    private var side = DoubleArray(2)
    private var lie = DoubleArray(2)
    private var gap = 1.0
    private var restTop = 0.0
    private var pointedAt = -1e9
    private var wideAt = -1e9
    private var thumbAt = -1e9
    private var tight = 1.0
    var pose = OTHER
        private set
    private var poseSince = 0.0
    var raw = OTHER
        private set
    private var candidate = OTHER
    private var candidateSince = 0.0
    private var openAt = -1e9
    private var stoppedAt = -1e9

    var active = false
        private set
    private var lastAction = 0.0
    private var openFor = 0.0
    private var drag: Drag? = null
    private var signed: String? = null
    private var swipe: Swipe? = null
    private var pending: Pending? = null
    private var repeat: Repeat? = null
    private var low = -1e9
    private var locked = false
    private var aim: Aim? = null
    private var lastSwipeX = 0
    private var lastSwipeY = 0
    private var lastSwipeSet = false
    private var lastSwipeT = -1e9

    init { sleep() }

    private fun sleep() {
        active = false
        openFor = 0.0
        drag = null
        swipe = null
        pending = null
        repeat = null
        low = -1e9
        locked = false
        aim = null
        signed = null
        lastSwipeSet = false
        lastSwipeT = -1e9
    }

    /** 拖动时的手指根位置（像素），双手缩放用。 */
    val gripX get() = hist.last().gx
    val gripY get() = hist.last().gy
    internal fun markZoomed() { drag?.zoomed = true }
    internal val dragging get() = drag != null

    fun update(t: Double, rawPts: Array<DoubleArray>, world: Array<DoubleArray>): List<Event> {
        val pts = Array(21) { doubleArrayOf(rawPts[it][0], rawPts[it][1]) }
        this.pts = pts
        val seen = lastSeen
        if (seen != null && t - seen > 0.25) {
            hist.clear()
            drag = null
            swipe = null
            pending = null
            repeat = null
            aim = null
            openFor = 0.0
        }
        lastSeen = t

        val ps = palmSize(pts)
        sizes.addLast(ps)
        if (sizes.size > 12) sizes.removeFirst()
        size = median(sizes)
        val raw = straightness(world)
        gap = dist(pts[THUMB_TIP], pts[INDEX_TIP]) / ps
        curl = TIPS.indices.sumOf { dist(pts[TIPS[it]], pts[MCPS[it]]) } / 4 / ps
        val ax = (pts[INDEX_MCP][0] - pts[WRIST][0]) / ps
        val ay = (pts[INDEX_MCP][1] - pts[WRIST][1]) / ps
        val bx = (pts[PINKY_MCP][0] - pts[WRIST][0]) / ps
        val by = (pts[PINKY_MCP][1] - pts[WRIST][1]) / ps
        back = (ay * bx - ax * by) * (if (right) 1 else -1)
        side = doubleArrayOf((pts[THUMB_TIP][0] - pts[INDEX_MCP][0]) / ps, (pts[THUMB_TIP][1] - pts[INDEX_MCP][1]) / ps)
        lie = doubleArrayOf((pts[THUMB_TIP][0] - pts[THUMB_MCP][0]) / ps, (pts[THUMB_TIP][1] - pts[THUMB_MCP][1]) / ps)
        val old = fingers ?: raw
        fingers = DoubleArray(4) { old[it] + 0.6 * (raw[it] - old[it]) }
        if (gap > P.PINCH_OPEN) wideAt = t
        hist.addLast(Hist(t, (pts[INDEX_MCP][0] + pts[MIDDLE_MCP][0]) / 2, (pts[INDEX_MCP][1] + pts[MIDDLE_MCP][1]) / 2,
            (pts[INDEX_TIP][0] + pts[MIDDLE_TIP][0]) / 2, (pts[INDEX_TIP][1] + pts[MIDDLE_TIP][1]) / 2))
        while (t - hist.first().t > 1.0) hist.removeFirst()
        settlePose(t)

        if (!active) return tryStart(t, pts)

        if (pose == THUMB || pose == THUMB_LEFT || pose == THUMB_RIGHT) thumbAt = t
        val afterThumb = poseSince - thumbAt < 0.3
        val need = if (afterThumb) P.FIST_AFTER_THUMB else if (backFist) P.FIST_BACK else P.FIST_HOLD
        if (pose == FIST && this.raw == FIST && t - poseSince >= need) {
            sleep()
            stoppedAt = t
            return listOf(Event(STOP))
        }
        val events = drag(t) + swipe(t) + sign(t) + point(t)
        if (events.isNotEmpty() || pose == PINCH || pose == TWO || pose == POINT) {
            lastAction = t
        } else if (t - lastAction > P.IDLE_TIMEOUT) {
            sleep()
            return listOf(Event(STOP))
        }
        return events
    }

    // ---- 手形 ----
    private fun rawPose(): String {
        val f = fingers!!
        val (index, middle, ring, pinky) = f.toList()
        val seen = lastSeen!!
        val rest = (middle + ring + pinky) / 3
        restTop = if (pose == PINCH) max(restTop, rest) else rest
        if (pose == POINT) pointedAt = seen
        backFist = back > P.BACK_TURN && seen - pointedAt > 1.0 && P.BACK_FINGERS_LOW < f.mean() && f.mean() < P.BACK_FINGERS_HIGH &&
            f.max() < P.BACK_FINGER && curl < P.BACK_CURL && gap < P.BACK_GAP
        if (backFist) return FIST
        val curling = seen - pointedAt < 0.5 && maxOf(middle, ring, pinky) < P.PINCH_OTHERS
        if (seen - pointedAt > 1.0 && maxOf(middle, ring, pinky) < 0.12 && index < P.LOOSE_INDEX && gap < P.PINCH_ON) return FIST
        if (pose == PINCH) {
            tight = min(tight, gap)
            if (!released()) return PINCH
        } else if (gap < P.PINCH_ON && !curling && P.INDEX_FOLDED < index && index < P.PINCH_BENT &&
            (rest > 0.6 || seen - wideAt < 0.5)) {
            tight = gap
            return PINCH
        }
        val others = (index + middle + ring) / 3
        if (pinky > P.PINKY_UP && pinky - others > P.PINKY_LEAD && max(index, middle) < 0.5) return CALL
        thumbOut()?.let { return it }
        if (f.mean() < P.FIST_LEVEL && pinky < P.PINKY_UP - 0.1 && index < P.INDEX_FOLDED && middle < P.FOLDED) return FIST
        var slack = if (pose == TWO) 0.1 else 0.0
        if (min(index, middle) > P.STRAIGHT - slack && max(ring, pinky) < P.FOLDED + slack) return TWO
        slack = if (pose == POINT) 0.15 else 0.0
        if (index > P.STRAIGHT - slack && maxOf(middle, ring, pinky) < P.FOLDED + slack / 2) return POINT
        if (f.min() > P.STRAIGHT - 0.1 && f.mean() > P.STRAIGHT) return OPEN
        return OTHER
    }

    /** 四指收着、大拇指伸出来：返回指向哪边，不是就返回 null。 */
    private fun thumbOut(): String? {
        val f = fingers!!
        val slack = if (pose == THUMB || pose == THUMB_LEFT || pose == THUMB_RIGHT) 0.08 else 0.0
        if (f.mean() > P.THUMB_FINGERS + slack || f.max() > P.THUMB_FINGER + slack ||
            curl > P.THUMB_CURL + slack || gap < P.THUMB_GAP - slack) return null
        val (r, down) = side.toList()
        val (flat, tall) = lie.toList()
        if (max(abs(r), -down) < P.THUMB_REACH - slack) return null
        if (-down > abs(r)) return THUMB
        if (abs(r) > abs(down) && flat * r > 0 && abs(flat) > (P.THUMB_LEAN - slack) * abs(tall)) {
            return if (r < 0) THUMB_LEFT else THUMB_RIGHT
        }
        return null
    }

    private fun released(): Boolean {
        val f = fingers!!
        val limit = min(max(tight + P.PINCH_RELEASE, 0.24), 0.34)
        val sagged = restTop - (f[1] + f[2] + f[3]) / 3 > P.PINCH_SAG
        return gap > limit || sagged || f[0] < P.INDEX_FOLDED
    }

    private fun settlePose(t: Double) {
        raw = rawPose()
        if (raw != candidate) {
            candidate = raw
            candidateSince = t
        }
        if (raw != pose && t - candidateSince >= P.POSE_HOLD) {
            pose = raw
            poseSince = candidateSince
        }
    }

    private fun at(ago: Double): Hist {
        val target = hist.last().t - ago + 0.017
        for (i in hist.indices.reversed()) if (hist[i].t <= target) return hist[i]
        return hist.first()
    }

    // ---- 张开手掌停半秒：开始识别 ----
    private fun tryStart(t: Double, pts: Array<DoubleArray>): List<Event> {
        val old = at(0.1)
        val new = hist.last()
        val dt = new.t - old.t
        val moved = max(hypot(new.tx - old.tx, new.ty - old.ty) - P.START_JITTER, 0.0)
        val facing = dist(pts[PINKY_MCP], pts[INDEX_MCP]) > 0.4 * size
        var frame = t - openAt
        openAt = t
        if (frame > 0.25) frame = 0.0
        if (raw != OPEN || !facing) {
            openFor = max(openFor - 2 * frame, 0.0)
            return emptyList()
        }
        val waving = dt <= 0 || moved / size / dt > P.START_SPEED
        openFor += frame * (if (waving) P.START_WAVE else 1.0)
        val upright = pts[WRIST][1] - pts[MIDDLE_MCP][1] > P.START_UPRIGHT * size
        val quick = upright && t - stoppedAt >= P.RESTART_GAP
        if (openFor < (if (quick) P.START_HOLD else P.START_SLOW)) return emptyList()
        sleep()
        active = true
        lastAction = t
        return listOf(Event(START))
    }

    // ---- 捏住拖动：滚动 ----
    private fun drag(t: Double): List<Event> {
        val hereX = hist.last().gx
        val hereY = hist.last().gy
        if (pose != PINCH) {
            val ended = drag?.moved == true
            drag = null
            return if (ended) listOf(Event(DRAG_END)) else emptyList()
        }
        val d = drag ?: run {
            drag = Drag(hereX, hereY)
            return emptyList()
        }
        if (d.zoomed) return emptyList()
        if (raw != PINCH) return emptyList()
        if (!d.moved) {
            val dx = abs(hereX - d.fromX) / size
            val dy = abs(hereY - d.fromY) / size
            if (hypot(dx, dy) < P.SCROLL_DEADZONE) return emptyList()
            d.axis = if (dy >= P.SCROLL_LOCK * dx) 1 else if (dx >= P.SCROLL_LOCK * dy) 0 else -1
            d.moved = true
            d.lastX = hereX
            d.lastY = hereY
            return listOf(Event(DRAG_START))
        }
        val step = doubleArrayOf((hereX - d.lastX) / size, (hereY - d.lastY) / size)
        val far = sqrt(step[0] * step[0] + step[1] * step[1])
        if (far <= P.SCROLL_SLACK) return emptyList()
        val k = 1 - P.SCROLL_SLACK / far
        step[0] *= k
        step[1] *= k
        d.lastX += step[0] * size
        d.lastY += step[1] * size
        val free = Event(PAN, step[0], step[1])
        if (d.axis >= 0) {
            val main = d.axis
            d.along += abs(step[main])
            d.off += abs(step[1 - main])
            if (d.off > P.SCROLL_UNLOCK) {
                d.axis = -1
            } else {
                if (d.along > P.SCROLL_UNLOCK) {
                    d.along = 0.0
                    d.off = 0.0
                }
                step[1 - main] = 0.0
            }
        }
        return listOf(Event(SCROLL, step[0], step[1]), free)
    }

    // ---- 打电话、大拇指往上/左/右指：停半秒触发一次 ----
    private fun sign(t: Double): List<Event> {
        val name = SIGNS[pose]
        if (name == null) {
            signed = null
            return emptyList()
        }
        if (signed == pose || t - poseSince < P.SIGN_HOLD || raw != pose) return emptyList()
        signed = pose
        return listOf(Event(name))
    }


    // ---- 只伸食指：移动鼠标；大拇指按一下：点击 ----
    private fun point(t: Double): List<Event> {
        if (justSwipedDown(t)) {
            aim = null
            return emptyList()
        }
        if (pose != POINT) {
            aim = null
            return emptyList()
        }
        val pts = pts!!
        val ps = palmSize(pts)
        val thumb = dist(pts[THUMB_TIP], pts[MIDDLE_MCP]) / ps
        val a = aim ?: Aim(t, pts[INDEX_TIP].copyOf(), poseSince + P.PRESS_SETTLE).also { aim = it }
        val dt = t - a.t
        a.t = t
        a.log.addLast(ThumbRow(t, thumb, pts[INDEX_MCP][0], pts[INDEX_MCP][1]))
        while (t - a.log.first().t > 0.8) a.log.removeFirst()
        val events = mutableListOf<Event>()
        val near = a.log.filter { t - it.t < 0.12 }.map { it.v }
        if (near.max() - near.min() > P.THUMB_QUICK) {
            if (t >= a.still) events.add(Event(HOLD, thumbOnset(a.log)))
            a.still = t + P.THUMB_STILL
        }
        events += press(t, thumb, a)

        a.pos = doubleArrayOf(a.pos[0] + (pts[INDEX_TIP][0] - a.px[0]) / size, a.pos[1] + (pts[INDEX_TIP][1] - a.px[1]) / size)
        a.px = pts[INDEX_TIP].copyOf()
        val tip = a.smooth(t, a.pos)
        val f = fingers!!
        a.bend.addLast(doubleArrayOf(t, f[0]))
        while (t - a.bend.first()[0] > 0.12) a.bend.removeFirst()
        val folding = a.bend.maxOf { it[1] } - f[0] > P.INDEX_DROP
        val at = a.at
        if (at == null || folding || raw != POINT || t < max(a.still, poseSince + P.POINT_SETTLE)) {
            a.at = tip
            return events
        }
        var sx = tip[0] - at[0]
        var sy = tip[1] - at[1]
        val far = sqrt(sx * sx + sy * sy)
        if (far > P.AIM_SLACK && dt > 0) {
            val k = 1 - P.AIM_SLACK / far
            sx *= k
            sy *= k
            a.at = doubleArrayOf(at[0] + sx, at[1] + sy)
            events.add(Event(MOVE, sx, sy, hypot(a.smooth.v[0], a.smooth.v[1])))
        }
        return events
    }

    /** 大拇指这次是从什么时候开始动的，再往前留一点，因为手会先跟着晃。 */
    private fun thumbOnset(log: ArrayDeque<ThumbRow>): Double {
        val rows = log.toList()
        val lastRow = rows.last()
        val way = if (lastRow.v > rows.filter { lastRow.t - it.t < 0.12 }.minOf { it.v } + P.THUMB_QUICK / 2) 1 else -1
        var i = rows.size - 1
        while (i > 0 && (rows[i].v - rows[i - 1].v) * way > 0.015) i--
        return rows[i].t - 0.1
    }

    private fun press(t: Double, thumb: Double, a: Aim): List<Event> {
        if (t < a.armed) return emptyList()
        val f = fingers!!
        val since = a.since
        if (since == null) {
            val from = max(a.armed, t - P.PRESS_TIME)
            val rows = a.log.filter { it.t >= from }
            var fast = 0.0
            var any = false
            for (j in 0 until rows.size - 1) {
                val v = (rows[j].v - rows[j + 1].v) / max(rows[j + 1].t - rows[j].t, 1e-3)
                fast = if (any) max(fast, v) else v
                any = true
            }
            val need = if (t - a.last < 0.5) P.PRESS_AGAIN else P.PRESS_SPEED
            if (raw == POINT && fast > need && rows.maxOf { it.v } - thumb > P.PRESS_DEPTH) {
                a.since = t
                a.low = thumb
                a.clicked = false
                a.index = f[0]
                return emptyList()
            }
            val opened = slowPress(t, thumb, a) ?: return emptyList()
            a.since = t
            a.low = thumb
            a.clicked = false
            a.index = f[0]
            val frozen = t < a.still
            a.still = t + P.THUMB_STILL
            return if (frozen) emptyList() else listOf(Event(HOLD, opened))
        }
        a.low = min(a.low, thumb)
        if (thumb > a.low + 0.5 * P.PRESS_DEPTH) {
            val quick = !a.clicked && raw == POINT
            a.since = null
            a.armed = t
            if (quick) a.last = t
            return if (quick) listOf(Event(CLICK)) else emptyList()
        }
        if (a.clicked || t - since < P.PRESS_CONFIRM) return emptyList()
        a.clicked = true
        val steady = raw == POINT && f[0] > a.index - 0.12
        if (steady) a.last = t
        return if (steady) listOf(Event(CLICK)) else emptyList()
    }

    /** 手停着、大拇指张开过、再慢慢收回来。返回开始收的时刻，不是就返回 null。 */
    private fun slowPress(t: Double, thumb: Double, a: Aim): Double? {
        val from = max(a.armed, t - P.SLOW_TIME)
        val rows = a.log.filter { it.t >= from }
        if (raw != POINT || rows.isEmpty()) return null
        val top = rows.maxOf { it.v }
        val opened = rows.filter { it.v > top - 0.03 }.maxOf { it.t }
        if (top < P.SLOW_OPEN || top - thumb < P.PRESS_DEPTH || opened < max(poseSince + P.SLOW_AFTER, a.armed + 0.1)) return null
        val roots = rows.filter { it.t >= opened }
        val spread = max(roots.maxOf { it.rx } - roots.minOf { it.rx }, roots.maxOf { it.ry } - roots.minOf { it.ry })
        if (spread / size > P.SLOW_STILL) return null
        return opened
    }

    // ---- 两指并拢挥动：左右换窗口，往下全部最小化 ----
    private fun swipe(t: Double): List<Event> {
        val busy = swipe != null || pending != null
        if (pose != TWO && pose != OTHER && !justSwipedDown(t)) locked = false
        if (pose != TWO && !((pose == OTHER || pose == POINT) && busy)) {
            swipe = null
            pending = null
            repeat = null
            return emptyList()
        }
        if (locked) return emptyList()
        val p = pending
        if (p != null) {
            if (t - p.since > 0.4) {
                pending = null
            } else if (t - p.since >= P.SWIPE_CONFIRM && (raw == TWO || p.sunk && stillTwo())) {
                pending = null
                lastSwipeX = p.wx
                lastSwipeY = p.wy
                lastSwipeSet = true
                lastSwipeT = t
                if (p.wx != 0) {
                    repeat = Repeat(p.wx, p.start, p.reach, t + P.REPEAT_AFTER)
                } else {
                    locked = true
                    repeat = null
                    low = t
                }
                return listOf(Event(swipeEvent(p.wx, p.wy)!!))
            }
            return emptyList()
        }
        val again = keepSwitching(t)
        if (again.isNotEmpty()) return again
        val old = at(0.07)
        val new = hist.last()
        val dt = new.t - old.t
        if (dt < 0.01 || (swipe == null && old.t < poseSince)) return emptyList()
        val speed = hypot(new.tx - old.tx, new.ty - old.ty) / size / dt
        val s = swipe
        if (s == null) {
            if (speed > P.SWIPE_SPEED) swipe = Swipe(old.tx, old.ty, old.gy, speed, t)
            return emptyList()
        }
        s.peak = max(s.peak, speed)
        if (speed > 0.4 * s.peak && t - s.t < 0.7) return emptyList()
        swipe = null
        val dx = (new.tx - s.fromX) / size
        val dy = (new.ty - s.fromY) / size
        val wx: Int
        val wy: Int
        if (abs(dy) > abs(dx)) {
            wx = 0
            wy = if (dy > 0) 1 else -1
        } else {
            wx = if (dx > 0) 1 else -1
            wy = 0
        }
        if (swipeEvent(wx, wy) == null || max(abs(dx), abs(dy)) < (if (wx != 0) P.SWIPE_SIDE else P.SWIPE_VERTICAL)) return emptyList()
        if (lastSwipeSet && (lastSwipeX != wx || lastSwipeY != wy) && t - lastSwipeT < P.SWIPE_RETURN) return emptyList()
        val sunk = wx == 0 && wy == 1 && (new.gy - s.root) / size > P.SWIPE_ROOT
        pending = Pending(t, wx, wy, s.fromX, abs(dx), sunk)
        return emptyList()
    }

    private fun swipeEvent(wx: Int, wy: Int): String? = when {
        wx == 1 && wy == 0 -> NEXT_WINDOW
        wx == -1 && wy == 0 -> PREV_WINDOW
        wx == 0 && wy == 1 -> DESKTOP
        else -> null
    }

    /** 往下挥完，两指朝着镜头时的样子：食指没收起来，无名指和小指收着。 */
    private fun stillTwo(): Boolean {
        val f = fingers!!
        return (raw == POINT || raw == OTHER) && f[0] > P.SWIPE_DOWN_INDEX && max(f[2], f[3]) < P.FOLDED
    }

    /** 正在往下挥，或者刚挥完手还没变样子：看起来像只伸食指，其实不是。 */
    private fun justSwipedDown(t: Double): Boolean {
        if (pose != POINT) return false
        if (swipe != null || pending != null) return true
        if (fingers!![0] > P.SWIPE_LOW_INDEX) low = -1e9
        return t - low < P.SWIPE_LOW
    }

    /** 手停在一边不动就接着切；手往回收一半就停。 */
    private fun keepSwitching(t: Double): List<Event> {
        val r = repeat
        if (r == null || raw != TWO) return emptyList()
        if ((hist.last().tx - r.start) / size * r.dir < 0.5 * r.reach) {
            repeat = null
            return emptyList()
        }
        if (t < r.next) return emptyList()
        r.next = t + P.REPEAT_EVERY
        lastSwipeX = r.dir
        lastSwipeY = 0
        lastSwipeSet = true
        lastSwipeT = t
        return listOf(Event(swipeEvent(r.dir, 0)!!))
    }

    companion object {
        val SIGNS = mapOf(CALL to VOICE, THUMB to PLAY, THUMB_LEFT to PAGE_PREV, THUMB_RIGHT to PAGE_NEXT)
    }
}

/** 把每帧看到的手对应到同一只手上。按位置跟，不靠模型给的左右标签。两只手都捏住时是缩放。 */
class Tracker {
    private class Track(val hand: HandGestures, var votes: Double)
    private val tracks = mutableListOf<Track>()
    private var zoomLast = 0.0
    private var zoomMoved = false
    private var zooming = false

    class Out(val side: String, val hand: HandGestures, val events: List<Event>)

    fun update(t: Double, detections: List<Detection>): List<Out> {
        tracks.removeAll { t - it.hand.lastSeen!! > P.LOST_TIMEOUT }
        data class Pair(val gap: Double, val i: Int, val j: Int)
        val pairs = mutableListOf<Pair>()
        for ((i, det) in detections.withIndex()) {
            for ((j, k) in tracks.withIndex()) {
                val a = centre(det.pts)
                val b = centre(k.hand.pts!!)
                val gap = hypot(a[0] - b[0], a[1] - b[1]) / max(palmSize(det.pts), palmSize(k.hand.pts!!))
                pairs.add(Pair(gap, i, j))
            }
        }
        val match = HashMap<Int, Track>()
        val used = HashSet<Int>()
        for (p in pairs.sortedWith(compareBy<Pair>({ it.gap }, { it.i }, { it.j }))) {
            if (p.gap < 2.0 && p.i !in match && p.j !in used) {
                match[p.i] = tracks[p.j]
                used.add(p.j)
            }
        }
        val out = mutableListOf<Out>()
        for ((i, det) in detections.withIndex()) {
            val k = match.getOrPut(i) { Track(HandGestures(), 0.0).also { tracks.add(it) } }
            k.votes = 0.95 * k.votes + (if (det.side == "Right") det.score else -det.score)
            k.hand.right = k.votes >= 0
            val events = k.hand.update(t, det.pts, det.world)
            out.add(Out(if (k.votes >= 0) "Right" else "Left", k.hand, events))
        }
        val both = tracks.map { it.hand }.filter { it.active && it.pose == PINCH }
        if (both.size != 2) {
            zooming = false
            return out
        }
        // 两只手都捏住：放大缩小，不滚动
        val step = zoom(t, both[0], both[1])
        val kept = out.map { o -> Out(o.side, o.hand, o.events.filter { it.name != SCROLL && it.name != PAN && it.name != DRAG_START }) }
        if (step != 0.0 && kept.isNotEmpty()) {
            return listOf(Out(kept[0].side, kept[0].hand, kept[0].events + Event(ZOOM, step))) + kept.drop(1)
        }
        return kept
    }

    /** 两只手之间的距离变了多少（手掌长度）。 */
    private fun zoom(t: Double, a: HandGestures, b: HandGestures): Double {
        a.markZoomed()
        b.markZoomed()
        val apart = hypot(a.gripX - b.gripX, a.gripY - b.gripY)
        if (!zooming) {
            zooming = true
            zoomLast = apart
            zoomMoved = false
            return 0.0
        }
        if (listOf(a, b).any { it.lastSeen != t || it.raw != PINCH }) return 0.0
        val size = (a.size + b.size) / 2
        var step = (apart - zoomLast) / size
        if (!zoomMoved) {
            if (abs(step) >= P.ZOOM_DEADZONE) {
                zoomMoved = true
                zoomLast = apart
            }
            return 0.0
        }
        if (abs(step) <= P.ZOOM_SLACK) return 0.0
        step -= Math.copySign(P.ZOOM_SLACK, step)
        zoomLast += step * size
        return step
    }

    private fun centre(pts: Array<DoubleArray>): DoubleArray =
        doubleArrayOf(MCPS.sumOf { pts[it][0] } / 4, MCPS.sumOf { pts[it][1] } / 4)
}
