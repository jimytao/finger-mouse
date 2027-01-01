package fingermouse.android

import android.accessibilityservice.AccessibilityService
import android.accessibilityservice.GestureDescription
import android.graphics.Path
import android.os.Build
import android.view.accessibility.AccessibilityEvent
import fingermouse.Finger

/** 无障碍服务：在屏幕上模拟一根手指按住、滑动、松开。只在主线程调用。 */
class TouchService : AccessibilityService() {
    private var finger: Finger? = null
    private var busy = false
    private var stroke: GestureDescription.StrokeDescription? = null

    override fun onServiceConnected() {
        val m = resources.displayMetrics
        finger = Finger(m.widthPixels.toDouble(), m.heightPixels.toDouble())
        instance = this
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent?) {}

    override fun onInterrupt() {}

    override fun onDestroy() {
        if (instance === this) instance = null
        super.onDestroy()
    }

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
        busy = true
        val sent = dispatchGesture(GestureDescription.Builder().addStroke(next).build(), object : GestureResultCallback() {
            override fun onCompleted(description: GestureDescription?) {
                busy = false
                pump()
            }

            override fun onCancelled(description: GestureDescription?) {
                busy = false
                stroke = null
                f.restart()
                pump()
            }
        }, null)
        if (!sent) {
            busy = false
            stroke = null
            f.restart()
        }
    }

    companion object {
        @Volatile
        var instance: TouchService? = null
            private set
    }
}
