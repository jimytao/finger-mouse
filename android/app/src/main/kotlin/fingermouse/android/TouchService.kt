package fingermouse.android

import android.accessibilityservice.AccessibilityService
import android.accessibilityservice.GestureDescription
import android.content.Context
import android.content.Intent
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.Path
import android.graphics.PixelFormat
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.util.DisplayMetrics
import android.util.Log
import android.view.Gravity
import android.view.View
import android.view.WindowManager
import android.view.accessibility.AccessibilityEvent
import fingermouse.Finger
import fingermouse.Global
import fingermouse.Scenes
import kotlin.math.max
import kotlin.math.min
import kotlin.math.pow

/**
 * 无障碍服务：在屏幕上模拟手指（按住滑动、点一下、双指缩放）、执行返回/回桌面/切 App，画光标小圆点，
 * 并记下前台是哪个 App（地图里拖动不锁方向）。不读取屏幕上的内容。只在主线程调用。
 */
class TouchService : AccessibilityService() {
    private val main = Handler(Looper.getMainLooper())
    private var finger: Finger? = null
    private var busy = false
    private var stroke: GestureDescription.StrokeDescription? = null
    private var dot: View? = null
    private var dotParams: WindowManager.LayoutParams? = null
    var width = 1080.0
        private set
    var height = 1920.0
        private set
    /** 前台 App 的包名。 */
    var front: String? = null
        private set

    override fun onServiceConnected() {
        val wm = getSystemService(Context.WINDOW_SERVICE) as WindowManager
        if (Build.VERSION.SDK_INT >= 30) {
            val b = wm.currentWindowMetrics.bounds
            width = b.width().toDouble()
            height = b.height().toDouble()
        } else {
            val m = DisplayMetrics()
            @Suppress("DEPRECATION")
            wm.defaultDisplay.getRealMetrics(m)
            width = m.widthPixels.toDouble()
            height = m.heightPixels.toDouble()
        }
        finger = Finger(width, height)
        instance = this
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent?) {
        if (event?.eventType != AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED) return
        val pkg = event.packageName?.toString() ?: return
        if (pkg == packageName || pkg == "com.android.systemui") return     // 通知栏、本 App 不算
        front = pkg
    }

    fun scene(): String = Scenes.classify(front)

    override fun onInterrupt() {}

    override fun onDestroy() {
        pointer(0.0, 0.0, false)
        if (instance === this) instance = null
        super.onDestroy()
    }

    // ---- 按住拖动 ----
    fun dragBegin() {
        finger?.begin()
        pump()
    }

    fun dragBy(dx: Double, dy: Double) {
        finger?.move(dx, dy)
        pump()
    }

    fun dragEnd() {
        finger?.end()
        pump()
    }

    /** 上一段做完了才发下一段。 */
    private fun pump() {
        if (busy) return
        val f = finger ?: return
        val seg = f.next() ?: return
        val path = Path().apply {
            moveTo(seg.fromX.toFloat(), seg.fromY.toFloat())
            lineTo(seg.toX.toFloat(), seg.toY.toFloat())
        }
        val next = if (Build.VERSION.SDK_INT >= 26) {
            val last = stroke
            if (seg.first || last == null) GestureDescription.StrokeDescription(path, 0, seg.durationMs, seg.willContinue)
            else last.continueStroke(path, 0, seg.durationMs, seg.willContinue)
        } else {
            GestureDescription.StrokeDescription(path, 0, seg.durationMs)     // Android 7 没有“一直按着”，每段单独滑
        }
        stroke = if (seg.willContinue) next else null
        send(GestureDescription.Builder().addStroke(next).build(), onCancel = { f.restart() })
    }

    private fun send(gesture: GestureDescription, onCancel: () -> Unit = {}) {
        busy = true
        val sent = dispatchGesture(gesture, object : GestureResultCallback() {
            override fun onCompleted(description: GestureDescription?) {
                busy = false
                pump()
            }

            override fun onCancelled(description: GestureDescription?) {
                busy = false
                stroke = null
                onCancel()
                pump()
            }
        }, null)
        if (!sent) {
            busy = false
            stroke = null
            onCancel()
        }
    }

    // ---- 点一下、双指缩放：手指没按着的时候才做 ----
    fun tap(x: Double, y: Double) {
        if (busy || finger?.down == true) return
        val path = Path().apply { moveTo(x.toFloat(), y.toFloat()) }
        send(GestureDescription.Builder().addStroke(GestureDescription.StrokeDescription(path, 0, 40)).build())
    }

    fun pinch(x: Double, y: Double, steps: Int) {
        if (busy || finger?.down == true || steps == 0) return
        val near = 0.4 * width           // 安卓的双指缩放要两指先分开一段距离才开始认
        val far = min(near * PINCH_STEP.pow(kotlin.math.abs(steps)), 0.9 * width)
        val (from, to) = if (steps > 0) near to far else far to near        // 两指分开 = 放大
        val cx = min(max(x, far / 2 + 1), width - far / 2 - 1)
        val cy = min(max(y, 1.0), height - 1)
        fun line(a: Double, b: Double) = Path().apply {
            moveTo((cx + a / 2).toFloat(), cy.toFloat())
            lineTo((cx + b / 2).toFloat(), cy.toFloat())
        }
        val g = GestureDescription.Builder()
            .addStroke(GestureDescription.StrokeDescription(line(from, to), 0, PINCH_MS))
            .addStroke(GestureDescription.StrokeDescription(line(-from, -to), 0, PINCH_MS))
            .build()
        send(g)
    }

    // ---- 系统操作 ----
    fun global(action: Global) {
        when (action) {
            Global.BACK -> performGlobalAction(GLOBAL_ACTION_BACK)
            Global.HOME -> performGlobalAction(GLOBAL_ACTION_HOME)
            Global.LAST_APP -> {
                // 连按两下“最近任务”键：大多数安卓手机会回到上一个 App
                performGlobalAction(GLOBAL_ACTION_RECENTS)
                main.postDelayed({ performGlobalAction(GLOBAL_ACTION_RECENTS) }, 350)
            }
        }
    }

    /** 打开语音助手。电脑上是 Win+H 在输入框里听写；手机上没有对应的全局操作。 */
    fun voice() {
        for (action in listOf(Intent.ACTION_VOICE_COMMAND, Intent.ACTION_ASSIST)) {
            try {
                startActivity(Intent(action).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                return
            } catch (e: Exception) {
                Log.w(HandService.TAG, "打不开语音助手：$action", e)
            }
        }
    }

    // ---- 光标 ----
    fun pointer(x: Double, y: Double, visible: Boolean) {
        val wm = getSystemService(Context.WINDOW_SERVICE) as WindowManager
        var view = dot
        if (!visible) {
            if (view != null) {
                try { wm.removeView(view) } catch (_: Exception) {}
                dot = null
            }
            return
        }
        val size = (DOT_DP * resources.displayMetrics.density).toInt()
        val params = dotParams ?: WindowManager.LayoutParams(
            size, size, WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE or
                WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN or WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
            PixelFormat.TRANSLUCENT).apply { gravity = Gravity.TOP or Gravity.START }.also { dotParams = it }
        params.x = (x - size / 2).toInt()
        params.y = (y - size / 2).toInt()
        if (view == null) {
            view = Dot(this)
            try {
                wm.addView(view, params)
                dot = view
            } catch (e: Exception) {
                Log.w(HandService.TAG, "画不了光标", e)
            }
        } else {
            wm.updateViewLayout(view, params)
        }
    }

    /** 光标：白边的半透明橙色圆点，点在它的正中间。 */
    private class Dot(context: Context) : View(context) {
        private val fill = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = 0xCCFF9800.toInt() }
        private val ring = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            color = 0xFFFFFFFF.toInt()
            style = Paint.Style.STROKE
            strokeWidth = 3f
        }

        override fun onDraw(canvas: Canvas) {
            val r = width / 2f - 2
            canvas.drawCircle(width / 2f, height / 2f, r, fill)
            canvas.drawCircle(width / 2f, height / 2f, r, ring)
        }
    }

    companion object {
        const val PINCH_STEP = 1.4      // 缩放一格，两指距离变成几倍
        const val PINCH_MS = 220L
        const val DOT_DP = 22

        @Volatile
        var instance: TouchService? = null
            private set
    }
}
