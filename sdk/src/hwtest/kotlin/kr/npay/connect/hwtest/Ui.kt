package kr.npay.connect.hwtest

import android.content.Context
import android.content.res.ColorStateList
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.Path
import android.graphics.RectF
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.widget.TextView
import java.util.Locale
import kotlin.math.abs
import kotlin.math.atan2
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sqrt

/** 기기 언어가 한국어면 ko, 아니면 en. */
fun tr(ko: String, en: String): String = if (Locale.getDefault().language == "ko") ko else en

/** 시안(selfcheck.html)의 .light / .dark 색 토큰. 액티비티를 만들 때 시스템 밤 모드에 맞춰 고른다. */
class Tokens(val dark: Boolean) {
    private fun pick(light: Long, night: Long) = (if (dark) night else light).toInt()
    val bg = pick(0xFFF2F4F3, 0xFF0F1311)
    val surface = pick(0xFFFFFFFF, 0xFF181D1A)
    val sunken = pick(0xFFE8ECEA, 0xFF222925)
    val ink = pick(0xFF16201A, 0xFFE6ECE8)
    val muted = pick(0xFF5B6761, 0xFF97A39C)
    val faint = pick(0xFFA3ADA7, 0xFF5A645E)
    val line = pick(0xFFDFE5E1, 0xFF2A322D)
    val green = pick(0xFF0B7D43, 0xFF3DD68C)
    val greenSoft = pick(0xFFE2F2E8, 0xFF173323)
    val onGreen = pick(0xFFFFFFFF, 0xFF0B130E)
    val red = pick(0xFFC2352A, 0xFFF26B60)
    val redSoft = pick(0xFFFBEAE8, 0xFF3A2220)
    val skip = pick(0xFF66716B, 0xFF8E9993)
    val skipSoft = pick(0xFFE7EBE9, 0xFF252C28)
    val icon = pick(0xFF3E4943, 0xFFC9D2CD)
    val iconBg = pick(0xFFF0F3F1, 0xFF222925)
    /** 터치 칸: 시안의 #D9DFDB 칸과 흰 테두리. 다크에서는 가라앉은 면과 바탕색 테두리. */
    val cell = pick(0xFFD9DFDB, 0xFF222925)
    val cellEdge = pick(0xFFFFFFFF, 0xFF0F1311)
}

/** 지금 쓰는 토큰. MainActivity.onCreate가 밤 모드에 맞게 바꾼다. */
var C = Tokens(false)

fun Context.dp(value: Number): Int = (value.toFloat() * resources.displayMetrics.density + 0.5f).toInt()
fun Context.dpf(value: Number): Float = value.toFloat() * resources.displayMetrics.density

fun face(weight: Int): Typeface = Typeface.create(Typeface.DEFAULT, weight, false)

fun shape(color: Int, radius: Float, stroke: Int = 0, strokeColor: Int = 0) = GradientDrawable().apply {
    setColor(color)
    cornerRadius = radius
    if (stroke > 0) setStroke(stroke, strokeColor)
}

fun oval(color: Int) = GradientDrawable().apply {
    shape = GradientDrawable.OVAL
    setColor(color)
}

/** 누르면 물결이 퍼지는 배경. */
fun ripple(content: android.graphics.drawable.Drawable?, mask: android.graphics.drawable.Drawable? = null) =
    RippleDrawable(ColorStateList.valueOf(if (C.dark) 0x22FFFFFF else 0x16000000), content, mask)

/** 글자 크기는 sp, 줄 간격은 시안의 line-height 배수. 숫자는 고정폭(tabular)으로 흔들리지 않게 한다. */
fun Context.text(value: CharSequence, size: Float, weight: Int = 400, color: Int = C.ink, lineHeight: Float = 1.3f) =
    TextView(this).apply {
        text = value
        textSize = size
        typeface = face(weight)
        setTextColor(color)
        setLineSpacing(0f, lineHeight)
        fontFeatureSettings = "tnum"
        includeFontPadding = false
    }

/** 52dp 알약 버튼. 주 버튼은 녹색 면, 보조 버튼은 가라앉은 면. */
fun Context.pill(label: String, primary: Boolean, onClick: () -> Unit): TextView = text(label, 17f, 700,
    if (primary) C.onGreen else C.ink).apply {
    gravity = Gravity.CENTER
    minHeight = dp(52)
    setPadding(dp(16), 0, dp(16), 0)
    background = ripple(shape(if (primary) C.green else C.sunken, dpf(26)))
    isClickable = true
    isFocusable = true
    setOnClickListener { onClick() }
}

/** 위 막대 오른쪽의 글자 버튼(중지, 건너뛰기, 다시 시도). 높이 48dp. */
fun Context.link(label: String, color: Int = C.ink, size: Float = 15f, onClick: () -> Unit): TextView =
    text(label, size, 700, color).apply {
        gravity = Gravity.CENTER
        minHeight = dp(48)
        setPadding(dp(12), 0, dp(12), 0)
        background = ripple(null, shape(-1, dpf(24)))
        isClickable = true
        isFocusable = true
        setOnClickListener { onClick() }
    }

/**
 * 24 그리드 선 아이콘. 시안의 SVG path를 그대로 옮겨 Canvas에 그린다.
 * 지원하는 명령은 M L H V C A Z(소문자 포함), 도형은 rect와 circle.
 */
object Icons {
    private val sources = mapOf(
        "back" to listOf("M15 5l-7 7 7 7"),
        "chev" to listOf("M9 5l7 7-7 7"),
        "check" to listOf("M5 12.5l4.5 4.5L19 7.5"),
        "x" to listOf("M6 6l12 12M18 6L6 18"),
        "dash" to listOf("M6 12h12"),
        "audio" to listOf("M4 9.5h3.5L12 6v12l-4.5-3.5H4z", "M15.5 9.5a3.5 3.5 0 010 5M18 7a7 7 0 010 10"),
        "bt" to listOf("M7 7.5l10 9-5 4.5V3l5 4.5-10 9"),
        "wifi" to listOf("M3 9.5a13 13 0 0118 0M6 12.8a8.5 8.5 0 0112 0M9 16a4 4 0 016 0", "circle 12 19 .8"),
        "lte" to listOf("M12 21V11", "M8.5 7.5a5 5 0 017 0M6 5a8.5 8.5 0 0112 0", "circle 12 10 1.2"),
        "acc" to listOf("M12 20V6M12 6l-3 3M12 6l3 3M4 20h16M4 20l3-3"),
        "mag" to listOf("M6 5v7a6 6 0 0012 0V5", "M6 8.5h3.5M14.5 8.5H18", "M9.5 5v7a2.5 2.5 0 005 0V5"),
        "compass" to listOf("circle 12 12 8.5", "M14.8 9.2l-1.7 4-3.9 1.6 1.7-4z"),
        "light" to listOf("circle 12 12 3.8",
            "M12 3v2.2M12 18.8V21M3 12h2.2M18.8 12H21M5.6 5.6l1.6 1.6M16.8 16.8l1.6 1.6M5.6 18.4l1.6-1.6M16.8 7.2l1.6-1.6"),
        "camera" to listOf("M4 8h3.5l1.8-2.5h5.4L16.5 8H20v11H4z", "circle 12 13 3.4"),
        "screen" to listOf("rect 6 3 12 18 2", "M6 17h12"),
        "touch" to listOf("M10 11V5.5a1.5 1.5 0 013 0V11",
            "M13 10.5a1.5 1.5 0 013 0v1a1.5 1.5 0 013 0V15a6 6 0 01-6 6h-1a6 6 0 01-5-2.7l-2.6-4a1.5 1.5 0 012.4-1.8L10 15"),
        "module" to listOf("rect 6.5 6.5 11 11 1.5",
            "M9.5 3v3.5M14.5 3v3.5M9.5 17.5V21M14.5 17.5V21M3 9.5h3.5M3 14.5h3.5M17.5 9.5H21M17.5 14.5H21"),
        "ic" to listOf("rect 3 6 18 12 2", "rect 6 9.5 4.5 4 .8"),
        "msr" to listOf("rect 3 6 18 12 2", "M3 9.5h18", "M6 14.5h5"),
        "rf" to listOf("rect 3 7 12 9 1.5", "M17.5 8.5a4 4 0 010 6M20 6.5a7 7 0 010 10"),
        "led" to listOf("M9 18h6M10 21h4",
            "M12 3a6 6 0 00-3.5 10.9c.6.5 1 1.2 1 2V16h5v-.1c0-.8.4-1.5 1-2A6 6 0 0012 3z"),
    )
    private val cache = HashMap<String, Path>()

    fun path(name: String): Path = cache.getOrPut(name) {
        Path().also { p -> sources.getValue(name).forEach { shapeInto(p, it) } }
    }

    private fun shapeInto(p: Path, src: String) {
        val parts = src.split(' ')
        when (parts[0]) {
            "circle" -> p.addCircle(parts[1].toFloat(), parts[2].toFloat(), parts[3].toFloat(), Path.Direction.CW)
            "rect" -> {
                val (x, y, w, h, r) = parts.drop(1).map { it.toFloat() }
                p.addRoundRect(RectF(x, y, x + w, y + h), r, r, Path.Direction.CW)
            }
            else -> SvgPath(src).into(p)
        }
    }

    /** SVG path 문자열 해석기. 호(A)는 중심 표기로 바꿔 Path.arcTo로 그린다(회전 없는 호만 쓴다). */
    private class SvgPath(val s: String) {
        var i = 0
        var x = 0f
        var y = 0f
        var sx = 0f
        var sy = 0f

        fun skip() { while (i < s.length && (s[i] == ' ' || s[i] == ',')) i++ }
        fun hasNumber(): Boolean { skip(); return i < s.length && (s[i].isDigit() || s[i] == '-' || s[i] == '.' || s[i] == '+') }
        fun number(): Float {
            skip()
            val start = i
            if (s[i] == '-' || s[i] == '+') i++
            var dot = false
            while (i < s.length && (s[i].isDigit() || (s[i] == '.' && !dot))) { if (s[i] == '.') dot = true; i++ }
            return s.substring(start, i).toFloat()
        }
        fun flag(): Boolean { skip(); return s[i++] == '1' }

        fun into(p: Path) {
            var cmd = 'M'
            while (true) {
                skip()
                if (i >= s.length) return
                if (s[i].isLetter()) cmd = s[i++]
                val rel = cmd.isLowerCase()
                val ox = if (rel) x else 0f
                val oy = if (rel) y else 0f
                when (cmd.uppercaseChar()) {
                    'M' -> {
                        x = ox + number(); y = oy + number(); sx = x; sy = y
                        p.moveTo(x, y)
                        cmd = if (rel) 'l' else 'L'  // 이어지는 좌표쌍은 선
                    }
                    'L' -> { x = ox + number(); y = oy + number(); p.lineTo(x, y) }
                    'H' -> { x = ox + number(); p.lineTo(x, y) }
                    'V' -> { y = oy + number(); p.lineTo(x, y) }
                    'C' -> {
                        val x1 = ox + number(); val y1 = oy + number()
                        val x2 = ox + number(); val y2 = oy + number()
                        x = ox + number(); y = oy + number()
                        p.cubicTo(x1, y1, x2, y2, x, y)
                    }
                    'A' -> {
                        val rx = number(); val ry = number(); number()
                        val large = flag(); val sweep = flag()
                        val ex = ox + number(); val ey = oy + number()
                        arc(p, rx, ry, large, sweep, ex, ey)
                        x = ex; y = ey
                    }
                    'Z' -> { p.close(); x = sx; y = sy }
                    else -> throw IllegalArgumentException("svg $cmd")
                }
                if (cmd.uppercaseChar() == 'Z' && hasNumber()) cmd = 'L'
            }
        }

        /** SVG 끝점 표기 호를 중심 표기로 바꾼다(SVG 1.1 부록 F.6.5, 회전 0). */
        fun arc(p: Path, rx0: Float, ry0: Float, large: Boolean, sweep: Boolean, ex: Float, ey: Float) {
            var rx = abs(rx0)
            var ry = abs(ry0)
            val hx = (x - ex) / 2
            val hy = (y - ey) / 2
            val lambda = hx * hx / (rx * rx) + hy * hy / (ry * ry)
            if (lambda > 1) { rx *= sqrt(lambda); ry *= sqrt(lambda) }
            val num = rx * rx * ry * ry - rx * rx * hy * hy - ry * ry * hx * hx
            val den = rx * rx * hy * hy + ry * ry * hx * hx
            val coef = (if (large == sweep) -1 else 1) * sqrt(max(0f, num / den))
            val cxp = coef * rx * hy / ry
            val cyp = -coef * ry * hx / rx
            val cx = cxp + (x + ex) / 2
            val cy = cyp + (y + ey) / 2
            fun angle(ux: Float, uy: Float) = Math.toDegrees(atan2(uy.toDouble(), ux.toDouble())).toFloat()
            val start = angle((hx - cxp) / rx, (hy - cyp) / ry)
            var delta = angle((-hx - cxp) / rx, (-hy - cyp) / ry) - start
            if (!sweep && delta > 0) delta -= 360f
            if (sweep && delta < 0) delta += 360f
            p.arcTo(RectF(cx - rx, cy - ry, cx + rx, cy + ry), start, delta, false)
        }
    }
}

/** 선 아이콘 하나. weight는 24 그리드 단위의 선 굵기라 크기에 따라 함께 커진다. */
class IconView(context: Context, name: String, var color: Int = C.icon, private val weight: Float = 1.7f) : View(context) {
    var name: String = name
        set(value) { field = value; invalidate() }
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeCap = Paint.Cap.ROUND
        strokeJoin = Paint.Join.ROUND
    }

    override fun onDraw(canvas: Canvas) {
        val side = min(width, height) / 24f
        canvas.save()
        canvas.translate((width - side * 24) / 2, (height - side * 24) / 2)
        canvas.scale(side, side)
        paint.color = color
        paint.strokeWidth = weight
        canvas.drawPath(Icons.path(name), paint)
        canvas.restore()
    }
}

/** 자동 항목이 도는 동안의 작은 고리(28dp, 선 3dp). */
class Spinner(context: Context) : View(context) {
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE }
    private val oval = RectF()

    override fun onDraw(canvas: Canvas) {
        val w = context.dpf(3)
        paint.strokeWidth = w
        oval.set(w / 2, w / 2, width - w / 2, height - w / 2)
        paint.color = C.sunken
        canvas.drawOval(oval, paint)
        paint.color = C.green
        val turn = (System.currentTimeMillis() % 900L) * 360f / 900f
        canvas.drawArc(oval, turn - 90, 90f, false, paint)
        postInvalidateOnAnimation()
    }
}

/** 남은 초를 보여 주는 고리(120dp). 녹색 호가 남은 시간만큼 남는다. */
class CountdownRing(context: Context, private val total: Int) : View(context) {
    var remaining: Int = total
        set(value) { field = value; invalidate(); contentDescription = tr("${value}초 남음", "$value seconds left") }
    private val ring = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE; strokeCap = Paint.Cap.ROUND }
    private val digits = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        textAlign = Paint.Align.CENTER
        typeface = face(700)
        fontFeatureSettings = "tnum"
    }
    private val oval = RectF()

    override fun onDraw(canvas: Canvas) {
        val unit = width / 120f
        ring.strokeWidth = 8 * unit
        oval.set(8 * unit, 8 * unit, 112 * unit, 112 * unit)  // 반지름 52
        ring.color = C.sunken
        canvas.drawOval(oval, ring)
        ring.color = C.green
        if (remaining > 0) canvas.drawArc(oval, -90f, 360f * remaining / total, false, ring)
        digits.color = C.ink
        digits.textSize = TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_SP, 34f, resources.displayMetrics)
        canvas.drawText("$remaining", width / 2f, height / 2f - (digits.descent() + digits.ascent()) / 2, digits)
    }
}

/** LED 항목의 색 견본 네 개(40dp 원, 사이 10dp). 지금 켜진 색은 3dp 테두리를 3dp 띄워 두른다. */
class Swatches(context: Context, private val colors: IntArray) : View(context) {
    var current = -1
        set(value) { field = value; invalidate() }
    private val fill = Paint(Paint.ANTI_ALIAS_FLAG)
    private val edge = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE }

    override fun onMeasure(widthMeasureSpec: Int, heightMeasureSpec: Int) =
        setMeasuredDimension(context.dp(colors.size * 50 - 10 + 12), context.dp(52))

    override fun onDraw(canvas: Canvas) {
        val d = context.dpf(1)
        colors.forEachIndexed { i, color ->
            val cx = (6 + 20 + i * 50) * d
            val cy = 26 * d
            fill.color = color
            canvas.drawCircle(cx, cy, 20 * d, fill)
            edge.color = C.line
            edge.strokeWidth = d
            canvas.drawCircle(cx, cy, 19.5f * d, edge)
            if (i == current) {
                edge.color = C.ink
                edge.strokeWidth = 3 * d
                canvas.drawCircle(cx, cy, 24.5f * d, edge)
            }
        }
    }
}
