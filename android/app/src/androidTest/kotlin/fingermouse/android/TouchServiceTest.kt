package fingermouse.android

import android.app.UiAutomation
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

/** 在模拟器上：打开无障碍服务，用它模拟手指按住往上划，看长列表有没有往下滚。摄像头和识别速度只能在真手机上试。 */
@RunWith(AndroidJUnit4::class)
class TouchServiceTest {
    @Test
    fun draggingUpScrollsTheListDown() {
        val inst = InstrumentationRegistry.getInstrumentation()
        val ui = inst.getUiAutomation(UiAutomation.FLAG_DONT_SUPPRESS_ACCESSIBILITY_SERVICES)
        val me = "${inst.targetContext.packageName}/fingermouse.android.TouchService"
        ui.executeShellCommand("settings put secure enabled_accessibility_services $me").close()
        ui.executeShellCommand("settings put secure accessibility_enabled 1").close()
        var waited = 0
        while (TouchService.instance == null && waited < 100) {
            Thread.sleep(100)
            waited++
        }
        val touch = TouchService.instance
        assertNotNull("无障碍服务没有连上", touch)

        val scenario = ActivityScenario.launch(ScrollActivity::class.java)
        Thread.sleep(1000)
        inst.runOnMainSync { touch!!.dragBegin() }
        repeat(8) {
            Thread.sleep(60)
            inst.runOnMainSync { touch!!.dragBy(0.0, -80.0) }      // 手往上：手指往上划
        }
        Thread.sleep(300)
        inst.runOnMainSync { touch!!.dragEnd() }
        Thread.sleep(1500)
        var moved = 0
        scenario.onActivity { moved = it.scroll.scrollY }
        assertTrue("列表应该往下滚了约 600 像素，实际 $moved", moved > 300)
        scenario.close()
    }
}
