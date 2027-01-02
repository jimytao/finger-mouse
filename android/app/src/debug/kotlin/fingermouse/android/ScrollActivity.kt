package fingermouse.android

import android.app.Activity
import android.os.Bundle
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView

/** 自动测试用的长列表。 */
class ScrollActivity : Activity() {
    lateinit var scroll: ScrollView

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val column = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        for (i in 1..200) column.addView(TextView(this).apply {
            text = "第 $i 行"
            textSize = 24f
            setPadding(40, 30, 40, 30)
        })
        scroll = ScrollView(this).apply { addView(column) }
        setContentView(scroll)
    }
}
