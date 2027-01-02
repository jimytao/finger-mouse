package fingermouse.android

import android.Manifest
import android.app.Activity
import android.content.ComponentName
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.view.ViewGroup
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.core.content.ContextCompat

/** 三步：允许摄像头、打开无障碍服务、开始。 */
class MainActivity : Activity() {
    private lateinit var status: TextView
    private lateinit var cameraButton: Button
    private lateinit var touchButton: Button
    private lateinit var startButton: Button

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val pad = (20 * resources.displayMetrics.density).toInt()
        val column = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(pad, pad * 2, pad, pad)
        }
        fun text(s: String, size: Float = 16f) = TextView(this).apply {
            text = s
            textSize = size
            setPadding(0, pad / 2, 0, pad / 2)
        }.also { column.addView(it) }
        fun button(label: String, onClick: () -> Unit) = Button(this).apply {
            text = label
            setOnClickListener { onClick() }
        }.also { column.addView(it, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT)) }

        text("Finger Mouse 安卓原型", 22f)
        status = text("")
        cameraButton = button("1. 允许使用摄像头") { askCamera() }
        touchButton = button("2. 打开无障碍服务") { startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)) }
        startButton = button("3. 开始") { toggle() }
        text("""
            用法：手机立在支架上，前置摄像头对着你的手，离 30 到 80 厘米。

            • 张开手掌停一下：开始识别（通知栏显示“识别中”，屏幕上出现橙色光标）
            • 握拳：停止识别
            • 只伸食指移动：光标跟着走；大拇指往掌心按一下：在光标处点一下
            • 拇指和食指捏住拖动：滑动屏幕。在地图 App 里可以往任意方向拖
            • 两只手都捏住，拉开或靠近：放大或缩小（以光标为中心）
            • 食指中指并拢，往右挥：回到上一个 App；往左挥：返回；往下挥：回桌面
            • 四指收起，大拇指指右：下一首；指左：上一首；竖大拇指：播放 / 暂停
            • 小指和大拇指伸出（打电话的手势）：打开语音助手

            开始以后可以切到别的 App，识别会一直在通知栏里运行。不用时点通知上的“停止”。
        """.trimIndent(), 15f)
        setContentView(ScrollView(this).apply { addView(column) })
    }

    override fun onResume() {
        super.onResume()
        refresh()
    }

    private fun hasCamera() = ContextCompat.checkSelfPermission(this, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED

    private fun touchOn(): Boolean {
        val mine = ComponentName(this, TouchService::class.java).flattenToString()
        val on = Settings.Secure.getString(contentResolver, Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES) ?: ""
        return on.split(':').any { it.equals(mine, ignoreCase = true) }
    }

    private fun refresh() {
        val camera = hasCamera()
        val touch = touchOn()
        cameraButton.isEnabled = !camera
        cameraButton.text = if (camera) "1. 摄像头：已允许" else "1. 允许使用摄像头"
        touchButton.text = if (touch) "2. 无障碍服务：已打开" else "2. 打开无障碍服务（找到 Finger Mouse，打开）"
        startButton.isEnabled = camera
        startButton.text = if (HandService.running) "3. 停止" else "3. 开始"
        status.text = when {
            !camera -> "先允许使用摄像头。"
            !touch -> "还没打开无障碍服务：切歌能用，滑屏不能用。"
            HandService.running -> "正在运行。张开手掌停一下开始识别。"
            else -> "准备好了，点“开始”。"
        }
    }

    private fun askCamera() {
        val want = mutableListOf(Manifest.permission.CAMERA)
        if (Build.VERSION.SDK_INT >= 33) want += Manifest.permission.POST_NOTIFICATIONS
        requestPermissions(want.toTypedArray(), 1)
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        refresh()
    }

    private fun toggle() {
        val intent = Intent(this, HandService::class.java)
        if (HandService.running) stopService(intent) else ContextCompat.startForegroundService(this, intent)
        startButton.postDelayed({ refresh() }, 300)
    }
}
