package kr.npay.connect.hwtest

import android.app.Activity
import android.app.AlertDialog
import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.LinearGradient
import android.graphics.Paint
import android.graphics.Path
import android.graphics.Shader
import android.os.Bundle
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.ViewGroup
import android.view.WindowInsets
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView

/** 화면 전체를 단색과 회색 계조로 채운다. 누르면 다음 패턴, 길게 누르면 결과를 남기고 끝난다. */
class ScreenActivity : Activity() {
    private val colors = intArrayOf(Color.BLACK, Color.WHITE, Color.RED, Color.GREEN, Color.BLUE, Color.GRAY)
    private var index = 0

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val pattern = PatternView(this)
        val hint = text(tr("누르면 다음 색이 나와요. 다 봤으면 길게 눌러 결과를 남겨요.",
            "Tap for the next pattern. When you have seen them all, long-press to record the result."),
            Type.BODY, 500, Color.WHITE).apply {
            background = shape(0xCC1A1F1C.toInt(), dp(16).toFloat())
            gravity = Gravity.CENTER
            setPadding(dp(24), dp(16), dp(24), dp(16))
        }
        setContentView(FrameLayout(this).apply {
            addView(pattern)
            addView(hint, FrameLayout.LayoutParams(dp(520), ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.CENTER))
            setOnClickListener {
                hint.visibility = View.GONE
                index = (index + 1) % (colors.size + 1)
                pattern.step = index
                pattern.invalidate()
            }
            setOnLongClickListener {
                ask()
                true
            }
        })
        window.insetsController?.hide(WindowInsets.Type.systemBars())
    }

    private fun ask() {
        AlertDialog.Builder(this)
            .setTitle(tr("화면 결과", "Screen result"))
            .setMessage(tr("얼룩, 줄, 불량 화소가 없었나요?", "Were there no stains, lines or dead pixels?"))
            .setPositiveButton(tr("정상", "Working")) { _, _ -> record(Results.OK) }
            .setNegativeButton(tr("문제 있음", "Problem found")) { _, _ -> record(Results.FAIL) }
            .setNeutralButton(tr("계속 보기", "Keep looking"), null)
            .show()
    }

    private fun record(value: String) {
        Results.set(this, "screen", value)
        finish()
    }

    private inner class PatternView(context: Context) : View(context) {
        var step = 0
        private val paint = Paint()

        override fun onDraw(canvas: Canvas) {
            if (step < colors.size) {
                canvas.drawColor(colors[step])
            } else {
                paint.shader = LinearGradient(0f, 0f, width.toFloat(), 0f, Color.BLACK, Color.WHITE, Shader.TileMode.CLAMP)
                canvas.drawRect(0f, 0f, width.toFloat(), height.toFloat(), paint)
            }
        }
    }
}

/** 손가락마다 선을 그린다. 지금 닿은 수와 동시에 닿았던 최대 수를 보여 준다. */
class TouchActivity : TestActivity() {
    override val checkId = "touch"
    override val scrolls = false

    override fun build() {
        clear()
        val bar = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
        }
        val info: TextView = text(tr("화면 전체에 선을 그어 끊기는 곳이 없는지 봐요.",
            "Draw across the whole area and look for gaps."), Type.BODY, 500)
        bar.addView(info, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        lateinit var canvas: DrawView
        bar.addView(action(tr("지우기", "Clear")) { canvas.clear() })
        column.addView(bar, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
            ViewGroup.LayoutParams.WRAP_CONTENT).apply { bottomMargin = dp(12) })
        canvas = DrawView(this) { now, most ->
            info.text = tr("지금 닿은 손가락 $now, 동시에 최대 $most", "Touching now $now, at most $most at once")
        }
        canvas.background = shape(Palette.INK, dp(16).toFloat())
        canvas.clipToOutline = true
        column.addView(canvas, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
    }

    private class DrawView(context: Context, val report: (Int, Int) -> Unit) : View(context) {
        private val palette = intArrayOf(Palette.GREEN, Color.WHITE, 0xFF4DA3FF.toInt(), 0xFFFFC53D.toInt(),
            0xFFFF6B6B.toInt(), 0xFFB18CFF.toInt(), 0xFF5CE1E6.toInt(), 0xFFFF9F43.toInt(), Color.LTGRAY, 0xFF9BE15D.toInt())
        private val strokes = mutableListOf<Pair<Path, Int>>()
        private val live = HashMap<Int, Path>()
        private val paint = Paint().apply {
            style = Paint.Style.STROKE
            strokeWidth = 10f
            strokeCap = Paint.Cap.ROUND
            strokeJoin = Paint.Join.ROUND
            isAntiAlias = true
        }
        private var most = 0

        fun clear() {
            strokes.clear()
            live.clear()
            most = 0
            report(0, 0)
            invalidate()
        }

        override fun onTouchEvent(event: MotionEvent): Boolean {
            val i = event.actionIndex
            when (event.actionMasked) {
                MotionEvent.ACTION_DOWN, MotionEvent.ACTION_POINTER_DOWN -> {
                    val id = event.getPointerId(i)
                    val path = Path().apply { moveTo(event.getX(i), event.getY(i)) }
                    live[id] = path
                    strokes += path to palette[id % palette.size]
                }
                MotionEvent.ACTION_MOVE -> for (p in 0 until event.pointerCount) {
                    live[event.getPointerId(p)]?.lineTo(event.getX(p), event.getY(p))
                }
                MotionEvent.ACTION_UP, MotionEvent.ACTION_POINTER_UP, MotionEvent.ACTION_CANCEL ->
                    live.remove(event.getPointerId(i))
            }
            val now = when (event.actionMasked) {
                MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> 0
                MotionEvent.ACTION_POINTER_UP -> event.pointerCount - 1
                else -> event.pointerCount
            }
            most = maxOf(most, now)
            report(now, most)
            invalidate()
            return true
        }

        override fun onDraw(canvas: Canvas) {
            for ((path, color) in strokes) {
                paint.color = color
                canvas.drawPath(path, paint)
            }
        }
    }
}
