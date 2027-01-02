package fingermouse

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test
import java.io.File
import kotlin.math.abs

/**
 * 逐帧核对：同样的模拟手，Kotlin 版和电脑版 gestures.py 认出的手形、触发的事件要完全一样。
 * 数据由 android/tools/make_fixtures.py 生成（GitHub 上每次自动生成），包括快慢、远近、抖动、掉帧、低帧率、遮挡等变化。
 */
class MatchPythonTest {
    private val file = File(System.getProperty("fixtures") ?: System.getenv("FIXTURES") ?: "build/fixtures.txt")

    @Test
    fun sameAsPython() {
        assumeTrue("没有 $file，先运行 android/tools/make_fixtures.py", file.exists())
        var runs = 0
        var frames = 0
        val wrong = mutableListOf<String>()
        val results = LinkedHashMap<String, MutableList<String>>()     // 场景 -> 每次触发了什么
        file.bufferedReader().use { input ->
            var name = ""
            var tracker = Tracker()
            var fired = mutableListOf<String>()
            var bad = false
            var line = input.readLine()
            while (line != null) {
                val parts = line.split(" ")
                when (parts[0]) {
                    "run" -> {
                        name = line.substring(4)
                        tracker = Tracker()
                        fired = mutableListOf()
                        bad = false
                        runs++
                    }
                    "f" -> {
                        frames++
                        val t = parts[1].toDouble()
                        val dets = (0 until parts[2].toInt()).map { parse(input.readLine()) }
                        val outs = tracker.update(t, dets)
                        for (out in outs) {
                            val want = input.readLine().split(" ")
                            val got = listOf("r", out.hand.pose, out.hand.raw)
                            val wantEvents = want.drop(3).map { e -> e.split(":").let { Event(it[0], it[1].toDouble(), it[2].toDouble(), it[3].toDouble()) } }
                            val same = want.take(3) == got && wantEvents.size == out.events.size &&
                                wantEvents.zip(out.events).all { (w, e) -> w.name == e.name && abs(w.x - e.x) < 1e-9 && abs(w.y - e.y) < 1e-9 && abs(w.z - e.z) < 1e-9 }
                            if (!same && !bad) {
                                bad = true
                                if (wrong.size < 15) wrong.add("$name  t=$t  电脑版: ${want.drop(1)}  Kotlin: ${got.drop(1)} ${out.events}")
                            }
                            fired += out.events.map { it.name }.filter { it !in setOf(SCROLL, PAN, DRAG_START, DRAG_END, MOVE, HOLD, ZOOM) }
                        }
                    }
                    "end" -> {
                        results.getOrPut(name.substringBefore("|")) { mutableListOf() }.add(fired.joinToString(","))
                        if (bad) wrong.add("")
                    }
                }
                line = input.readLine()
            }
        }
        println("核对了 $runs 次、$frames 帧")
        for ((scene, list) in results) {
            val common = list.groupingBy { it }.eachCount().maxByOrNull { it.value }
            println("  $scene：最常见的结果「${common?.key}」${common?.value}/${list.size}")
        }
        wrong.filter { it.isNotEmpty() }.forEach { println("不一致：$it") }
        assertTrue("有文件却没有数据", runs > 0)
        assertEquals("和电脑版不一致的次数", 0, wrong.count { it.isEmpty() })
    }

    private fun parse(line: String): Detection {
        val p = line.split(" ")
        val nums = p.drop(3).map { it.toDouble() }
        val pts = Array(21) { doubleArrayOf(nums[2 * it], nums[2 * it + 1]) }
        val world = Array(21) { doubleArrayOf(nums[42 + 3 * it], nums[43 + 3 * it], nums[44 + 3 * it]) }
        return Detection(p[1], p[2].toDouble(), pts, world)
    }
}
