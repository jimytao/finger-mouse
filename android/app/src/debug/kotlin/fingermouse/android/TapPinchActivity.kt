package fingermouse.android

import android.app.Activity
import android.os.Bundle
import android.view.MotionEvent
import android.view.ScaleGestureDetector
import android.view.View
import android.widget.Button
import android.widget.FrameLayout

/** 自动测试用：上半屏一个按钮数点击次数，下半屏记录双指缩放了多少倍。 */
class TapPinchActivity : Activity() {
    var taps = 0
    var scale = 1f
    lateinit var button: Button
    lateinit var area: View

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val root = FrameLayout(this)
        area = object : View(this) {
            val detector = ScaleGestureDetector(context, object : ScaleGestureDetector.SimpleOnScaleGestureListener() {
                override fun onScale(d: ScaleGestureDetector): Boolean {
                    scale *= d.scaleFactor
                    return true
                }
            })

            override fun onTouchEvent(event: MotionEvent): Boolean {
                detector.onTouchEvent(event)
                return true
            }
        }
        root.addView(area, FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT))
        button = Button(this).apply {
            text = "点我"
            setOnClickListener { taps++ }
        }
        root.addView(button, FrameLayout.LayoutParams(400, 200).apply { topMargin = 200; leftMargin = 100 })
        setContentView(root)
    }
}
