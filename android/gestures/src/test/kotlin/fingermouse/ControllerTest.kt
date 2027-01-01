package fingermouse

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.math.abs

class ControllerTest {
    private class Log : Output {
        val calls = mutableListOf<String>()
        var moved = doubleArrayOf(0.0, 0.0)
        override fun dragBegin() { calls += "begin" }
        override fun dragBy(dx: Double, dy: Double) { moved[0] += dx; moved[1] += dy; calls += "move" }
        override fun dragEnd() { calls += "end" }
        override fun media(key: Media) { calls += key.name }
        override fun status(active: Boolean) { calls += if (active) "on" else "off" }
    }

    @Test
    fun pinchDragMovesTheFingerTheSameWayAsTheHand() {
        val log = Log()
        val c = Controller(log, 1000.0)
        c.handle(listOf(Event(START), Event(DRAG_START), Event(SCROLL, 0.0, -0.1), Event(PAN, 0.0, -0.1), Event(SCROLL, 0.0, -0.2), Event(DRAG_END)))
        assertEquals(listOf("on", "begin", "move", "move", "end"), log.calls)
        assertEquals(-300.0, log.moved[1], 1e-9)      // 手往上，手指往上划，页面往上走
    }

    @Test
    fun stopAlwaysLiftsTheFinger() {
        val log = Log()
        val c = Controller(log, 1000.0)
        c.handle(listOf(Event(DRAG_START), Event(SCROLL, 0.0, 0.1), Event(STOP)))
        assertEquals(listOf("begin", "move", "end", "off"), log.calls)
        c.end()
        assertEquals(4, log.calls.size)             // 已经抬起来了，不会再抬一次
    }

    @Test
    fun thumbSkipsTracks() {
        val log = Log()
        Controller(log, 1000.0).handle(listOf(Event(PAGE_NEXT), Event(PAGE_PREV), Event(PLAY)))
        assertEquals(listOf("NEXT", "PREVIOUS", "PLAY_PAUSE"), log.calls)
    }

    @Test
    fun scrollWithoutDragStartIsIgnored() {
        val log = Log()
        Controller(log, 1000.0).handle(listOf(Event(SCROLL, 0.0, 0.1)))
        assertTrue(log.calls.isEmpty())
    }

    @Test
    fun fingerPressesInTheMiddleFollowsAndPausesBeforeLifting() {
        val f = Finger(1000.0, 2000.0)
        assertNull(f.next())
        f.begin()
        val first = f.next()!!
        assertTrue(first.first && first.willContinue)
        assertEquals(500.0, first.fromX, 1e-9)
        assertEquals(1000.0, first.fromY, 1e-9)
        f.move(0.0, -100.0)
        f.move(0.0, -50.0)
        val step = f.next()!!
        assertEquals(first.toY - 150.0, step.toY, 1e-9)
        assertEquals(step.fromX, first.toX, 1e-9)           // 每段都接着上一段的终点
        val still = f.next()!!
        assertTrue(still.willContinue)                       // 手停着，手指还按着
        f.end()
        val lift = f.next()!!
        assertFalse(lift.willContinue)
        assertTrue(abs(lift.toX - lift.fromX) <= 1 && lift.toY == lift.fromY)   // 松手前停住，不甩
        assertTrue(lift.durationMs >= Finger.LIFT_MS)
        assertNull(f.next())
    }

    @Test
    fun fingerStartsAgainInTheMiddleAtTheEdge() {
        val f = Finger(1000.0, 2000.0)
        f.begin()
        f.next()
        f.move(0.0, -850.0)          // 会划出屏幕上边的安全区
        val toEdge = f.next()!!
        assertEquals(200.0, toEdge.toY, 1e-9)               // 先走到边
        assertTrue(toEdge.willContinue)
        val lift = f.next()!!
        assertFalse(lift.willContinue)
        val again = f.next()!!
        assertTrue(again.first)
        assertEquals(1000.0, again.fromY, 1e-9)
        val rest = f.next()!!
        assertEquals(again.toY - 49.0, rest.toY, 1e-9)     // 剩下的移动没有丢
        assertTrue(f.next()!!.willContinue)
    }
}
