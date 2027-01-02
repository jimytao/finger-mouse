package fingermouse.android

import android.app.UiAutomation
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

/**
 * 在模拟器上：打开无障碍服务，用它模拟手指按住往上划、点一下按钮、双指拉开，看界面有没有反应。
 * 摄像头和识别速度只能在真手机上试。
 */
@RunWith(AndroidJUnit4::class)
class TouchServiceTest {
    private val inst = InstrumentationRegistry.getInstrumentation()

    private fun service(): TouchService {
        val ui = inst.getUiAutomation(UiAutomation.FLAG_DONT_SUPPRESS_ACCESSIBILITY_SERVICES)
        val me = "${inst.targetContext.packageName}/fingermouse.android.TouchService"
        ui.executeShellCommand("settings put secure enabled_accessibility_services $me").close()
        ui.executeShellCommand("settings put secure accessibility_enabled 1").close()
        var waited = 0
        while (TouchService.instance == null && waited < 100) {
            Thread.sleep(100)
            waited++
        }
        assertNotNull("无障碍服务没有连上", TouchService.instance)
        return TouchService.instance!!
    }

    @Test
    fun tappingHitsTheButton() {
        val touch = service()
        val scenario = ActivityScenario.launch(TapPinchActivity::class.java)
        Thread.sleep(1000)
        val where = IntArray(2)
        var w = 0
        var h = 0
        scenario.onActivity {
            it.button.getLocationOnScreen(where)
            w = it.button.width
            h = it.button.height
        }
        inst.runOnMainSync { touch.tap(where[0] + w / 2.0, where[1] + h / 2.0) }
        Thread.sleep(800)
        var taps = 0
        scenario.onActivity { taps = it.taps }
        assertEquals("点一下按钮", 1, taps)
        scenario.close()
    }

    @Test
    fun pinchingOutZoomsIn() {
        val touch = service()
        val scenario = ActivityScenario.launch(TapPinchActivity::class.java)
        Thread.sleep(1000)
        inst.runOnMainSync { touch.pinch(touch.width / 2, touch.height * 0.7, 2) }
        Thread.sleep(1200)
        var scale = 1f
        scenario.onActivity { scale = it.scale }
        assertTrue("两指拉开应该放大，实际 $scale 倍", scale > 1.3f)
        scenario.close()
    }

    @Test
    fun draggingUpScrollsTheListDown() {
        val touch = service()

        val scenario = ActivityScenario.launch(ScrollActivity::class.java)
        Thread.sleep(1000)
        inst.runOnMainSync { touch.dragBegin() }
        repeat(8) {
            Thread.sleep(60)
            inst.runOnMainSync { touch.dragBy(0.0, -80.0) }      // 手往上：手指往上划
        }
        Thread.sleep(300)
        inst.runOnMainSync { touch.dragEnd() }
        Thread.sleep(1500)
        var moved = 0
        scenario.onActivity { moved = it.scroll.scrollY }
        assertTrue("列表应该往下滚了约 600 像素，实际 $moved", moved > 300)
        scenario.close()
    }
}
