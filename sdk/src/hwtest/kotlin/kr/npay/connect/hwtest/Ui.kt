package kr.npay.connect.hwtest

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.res.ColorStateList
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.WindowInsets
import android.view.WindowInsetsController
import android.widget.Button
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.ScrollView
import android.widget.TextView
import java.util.Locale
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors

/** 기기 언어가 한국어면 ko, 아니면 en. */
fun tr(ko: String, en: String): String = if (Locale.getDefault().language == "ko") ko else en

fun failure(e: Throwable): String = tr("실패: ", "Failed: ") + (e.message ?: e.javaClass.simpleName)

/** 네이버 그린을 신호색으로, 차가운 회녹색 바탕에 잉크 글자. 강조는 판정 상태 한 곳에만 쓴다. */
object Palette {
    const val GREEN = 0xFF03C75A.toInt()       // 네이버 그린: 진행 막대, 상태 점, 선택
    const val ACTION = 0xFF008F46.toInt()      // 주 버튼 면과 강조 글자(흰 글자 대비 약 4:1)
    const val GREEN_SOFT = 0xFFE3F8EC.toInt()
    const val INK = 0xFF1A1F1C.toInt()
    const val MUTED = 0xFF5F6B65.toInt()
    const val PAPER = 0xFFF2F5F3.toInt()
    const val SURFACE = 0xFFFFFFFF.toInt()
    const val LINE = 0xFFDCE3DF.toInt()
    const val FAIL = 0xFFD93A3A.toInt()
    const val FAIL_SOFT = 0xFFFDECEC.toInt()
}

/** 한 가족의 굵기와 크기 단계(13/15/18/26/44sp). */
object Type {
    const val CAPTION = 13f
    const val BODY = 15f
    const val SECTION = 18f
    const val TITLE = 26f
    const val READOUT = 44f
    fun face(weight: Int): Typeface = Typeface.create(Typeface.DEFAULT, weight, false)
}

fun Context.dp(value: Int): Int = (value * resources.displayMetrics.density).toInt()

fun shape(color: Int, radius: Float, stroke: Int = 0, strokeColor: Int = 0) = GradientDrawable().apply {
    setColor(color)
    cornerRadius = radius
    if (stroke > 0) setStroke(stroke, strokeColor)
}

fun Context.text(value: CharSequence, size: Float = Type.BODY, weight: Int = 400, color: Int = Palette.INK) =
    TextView(this).apply {
        text = value
        textSize = size
        typeface = Type.face(weight)
        setTextColor(color)
        setLineSpacing(0f, 1.25f)
    }

/** 주 버튼은 액션 그린 면에 흰 글자, 보조 버튼은 흰 면에 선 테두리. 둥근 정도 12dp. */
fun Context.action(label: String, kind: String = "secondary", onClick: () -> Unit): Button = Button(this).apply {
    text = label
    isAllCaps = false
    textSize = Type.BODY
    typeface = Type.face(600)
    stateListAnimator = null
    minHeight = dp(48)
    minimumHeight = dp(48)
    setPadding(dp(20), 0, dp(20), 0)
    val radius = dp(12).toFloat()
    val (fill, edge, ink) = when (kind) {
        "primary" -> Triple(Palette.ACTION, Palette.ACTION, Palette.SURFACE)
        "danger" -> Triple(Palette.SURFACE, Palette.FAIL, Palette.FAIL)
        else -> Triple(Palette.SURFACE, Palette.LINE, Palette.INK)
    }
    setTextColor(ink)
    background = RippleDrawable(ColorStateList.valueOf(0x22000000), shape(fill, radius, dp(1), edge), null)
    setOnClickListener { onClick() }
}

/** targetSdk 35는 화면 끝까지 그리므로 시스템 바만큼 여백을 두고, 밝은 바탕에 맞게 바 아이콘을 어둡게 한다.
 *  window.insetsController는 DecorView가 있어야 하므로 setContentView 뒤에 부른다. */
fun Activity.insetBars(root: View) {
    root.setOnApplyWindowInsetsListener { view, insets ->
        val bars = insets.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout())
        view.setPadding(bars.left, bars.top, bars.right, bars.bottom)
        insets
    }
    val light = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS or WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS
    window.insetsController?.setSystemBarsAppearance(light, light)
}

/** 점검 결과. 첫 화면의 타일과 진행도가 읽는다. */
object Results {
    const val OK = "ok"
    const val FAIL = "fail"
    private fun prefs(context: Context) = context.getSharedPreferences("results", Context.MODE_PRIVATE)
    fun get(context: Context, id: String): String? = prefs(context).getString(id, null)
    fun set(context: Context, id: String, value: String) = prefs(context).edit().putString(id, value).apply()
    fun clear(context: Context) = prefs(context).edit().clear().apply()
}

/** 점검 항목 하나. 같은 화면 클래스를 쓰는 항목(마이크·스피커 등)은 인텐트의 EXTRA_CHECK로 구분한다. */
data class Check(val id: String, val title: () -> String, val detail: () -> String, val screen: Class<out Activity>)

const val EXTRA_CHECK = "check"

val CHECKS = listOf(
    Check("mic", { tr("마이크", "Microphone") }, { tr("소리 크기와 5초 녹음 뒤 재생", "Sound level, 5-second recording played back") },
        AudioActivity::class.java),
    Check("speaker", { tr("스피커", "Speaker") }, { tr("1kHz 톤과 출력 장치", "1 kHz tone and output devices") },
        AudioActivity::class.java),
    Check("bluetooth", { tr("블루투스", "Bluetooth") }, { tr("켜기와 주변 기기 검색", "Turning on and scanning nearby devices") },
        WirelessActivity::class.java),
    Check("wifi", { "Wi-Fi" }, { tr("연결 상태와 주변 네트워크 검색", "Connection and scanning networks") },
        WirelessActivity::class.java),
    Check("nfc", { "NFC" }, { tr("Android NFC 어댑터와 태그 읽기", "Android NFC adapter and reading a tag") },
        WirelessActivity::class.java),
    Check("cellular", { "LTE" }, { tr("SIM, 망 등록, 신호 세기", "SIM, network, signal strength") },
        CellularActivity::class.java),
    Check("sensors", { tr("센서", "Sensors") }, { tr("센서별 실시간 값과 확인 방법", "Live value and how to check each sensor") },
        SensorsActivity::class.java),
    Check("camera", { tr("카메라", "Camera") }, { tr("카메라마다 미리보기", "Preview of each camera") },
        CameraActivity::class.java),
    Check("screen", { tr("화면", "Screen") }, { tr("단색과 계조로 얼룩, 불량 화소", "Solid colors and a ramp for stains and dead pixels") },
        ScreenActivity::class.java),
    Check("touch", { tr("터치", "Touch") }, { tr("여러 손가락으로 그리기", "Draw with several fingers") },
        TouchActivity::class.java),
    Check("reader", { tr("카드 리더", "Card reader") }, { tr("모듈 확인, MSR, IC, RF, LED", "Module, MSR, IC, RF, LED") },
        ReaderActivity::class.java),
)

/** 점검 화면의 공통 틀: 제목과 할 일, 흰 패널 목록, 아래에 고정된 판정 줄(문제 있음 / 정상). */
abstract class TestActivity : Activity() {
    protected lateinit var column: LinearLayout
    private lateinit var current: LinearLayout
    protected val main = Handler(Looper.getMainLooper())
    protected lateinit var worker: ExecutorService
    abstract val checkId: String
    open val permissions: Array<String> = emptyArray()
    /** false면 내용이 스크롤되지 않고 남은 공간을 채운다(터치 그리기). */
    open val scrolls = true

    val heading: String get() = CHECKS.first { it.id == checkId }.title()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        worker = Executors.newSingleThreadExecutor()
        column = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(32), 0, dp(32), dp(24))
        }
        current = column
        val check = CHECKS.first { it.id == checkId }
        val header = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(32), dp(24), dp(32), dp(12))
            addView(text(check.title(), Type.TITLE, 700))
            addView(text(check.detail(), Type.BODY, 400, Palette.MUTED))
        }
        val body: View = if (scrolls) ScrollView(this).apply { addView(column) } else column
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(Palette.PAPER)
            addView(header)
            addView(body, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
            addView(verdictBar())
        }
        setContentView(root)
        insetBars(root)  // 창 장식(DecorView)은 setContentView 뒤에 생긴다
        val missing = permissions.filter { !granted(it) }
        if (missing.isEmpty()) build() else requestPermissions(missing.toTypedArray(), 1)
    }

    private fun verdictBar(): View = LinearLayout(this).apply {
        orientation = LinearLayout.HORIZONTAL
        gravity = Gravity.CENTER_VERTICAL
        setBackgroundColor(Palette.SURFACE)
        setPadding(dp(32), dp(12), dp(32), dp(12))
        val saved = when (Results.get(context, checkId)) {
            Results.OK -> tr("지난번 결과: 정상", "Last result: working")
            Results.FAIL -> tr("지난번 결과: 문제 있음", "Last result: problem found")
            else -> tr("확인한 뒤 결과를 남겨 주세요.", "Check, then record the result.")
        }
        addView(text(saved, Type.BODY, 400, Palette.MUTED), LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        addView(action(tr("문제 있음", "Problem found"), "danger") { record(Results.FAIL) })
        addView(View(context), LinearLayout.LayoutParams(dp(12), 1))
        addView(action(tr("정상", "Working"), "primary") { record(Results.OK) })
    }

    private fun record(value: String) {
        Results.set(this, checkId, value)
        finish()
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        build()
    }

    override fun onDestroy() {
        worker.shutdownNow()
        super.onDestroy()
    }

    /** 내용을 처음부터 다시 그린다. 권한 응답 뒤에도 불린다. */
    abstract fun build()

    fun clear() {
        column.removeAllViews()
        current = column
    }

    fun granted(permission: String): Boolean = checkSelfPermission(permission) == PackageManager.PERMISSION_GRANTED

    /** 흰 패널을 하나 열고 제목을 단다. 이어지는 line·button·meter는 이 패널에 들어간다. */
    fun section(title: String): TextView {
        val panel = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            background = shape(Palette.SURFACE, dp(16).toFloat(), dp(1), Palette.LINE)
            setPadding(dp(20), dp(16), dp(20), dp(16))
        }
        column.addView(panel, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
            ViewGroup.LayoutParams.WRAP_CONTENT).apply { topMargin = dp(12) })
        current = panel
        return text(title, Type.SECTION, 700).also { panel.addView(it) }
    }

    fun line(value: String = ""): TextView = text(value).apply {
        setTextIsSelectable(true)
        setPadding(0, dp(4), 0, 0)
    }.also { current.addView(it) }

    fun note(value: String): TextView = text(value, Type.CAPTION, 400, Palette.MUTED).apply {
        setPadding(0, dp(4), 0, 0)
    }.also { current.addView(it) }

    /** 크게 보여 줄 실시간 수치. 고정폭 숫자로 흔들리지 않게 한다. */
    fun readout(value: String = "-"): TextView = text(value, Type.READOUT, 500).apply {
        fontFeatureSettings = "tnum"
        setPadding(0, dp(4), 0, 0)
    }.also { current.addView(it) }

    fun button(label: String, primary: Boolean = false, onClick: () -> Unit): Button =
        action(label, if (primary) "primary" else "secondary", onClick).also {
            current.addView(it, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT).apply { topMargin = dp(12) })
        }

    fun meter(): ProgressBar = ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal).apply {
        max = 100
        progressTintList = ColorStateList.valueOf(Palette.GREEN)
        progressBackgroundTintList = ColorStateList.valueOf(Palette.LINE)
        minimumHeight = dp(8)
    }.also { current.addView(it, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(8)).apply { topMargin = dp(8) }) }

    fun add(view: View, params: ViewGroup.LayoutParams) = current.addView(view, params)

    /** task를 작업 스레드에서 돌리고, 결과(또는 실패 문구)를 화면 스레드에서 show로 넘긴다. */
    fun background(task: () -> String, show: (String) -> Unit) {
        worker.execute {
            val result = try {
                task()
            } catch (e: Exception) {
                failure(e)
            }
            main.post { if (!isDestroyed) show(result) }
        }
    }

    fun ui(block: () -> Unit) {
        main.post { if (!isDestroyed) block() }
    }
}

/** 첫 화면: 여덟 항목의 체크리스트. 확인한 개수와 상태 점이 이 앱의 중심이다. */
class MainActivity : Activity() {
    private lateinit var grid: LinearLayout
    private lateinit var progress: TextView
    private lateinit var bar: ProgressBar

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        progress = text("", Type.SECTION, 700)
        bar = ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal).apply {
            max = CHECKS.size
            progressTintList = ColorStateList.valueOf(Palette.GREEN)
            progressBackgroundTintList = ColorStateList.valueOf(Palette.LINE)
        }
        val summary = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.END
            addView(progress.apply { gravity = Gravity.END })
            addView(bar, LinearLayout.LayoutParams(dp(220), dp(8)).apply { topMargin = dp(8) })
            addView(text(tr("결과 지우기", "Clear results"), Type.CAPTION, 500, Palette.ACTION).apply {
                setPadding(0, dp(10), 0, 0)
                setOnClickListener {
                    Results.clear(context)
                    refresh()
                }
            })
        }
        val titles = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            addView(text(tr("하드웨어 점검", "Hardware test"), Type.TITLE, 700))
            addView(text("${Build.MANUFACTURER} ${Build.MODEL}, Android ${Build.VERSION.RELEASE}\n${Build.DISPLAY}",
                Type.CAPTION, 400, Palette.MUTED).apply { setTextIsSelectable(true) })
        }
        val header = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            setPadding(dp(32), dp(24), dp(32), dp(8))
            addView(titles, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
            addView(summary)
        }
        grid = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(24), dp(8), dp(24), dp(24))
        }
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(Palette.PAPER)
            addView(header)
            addView(ScrollView(context).apply { addView(grid) },
                LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        }
        setContentView(root)
        insetBars(root)  // 창 장식(DecorView)은 setContentView 뒤에 생긴다
    }

    override fun onResume() {
        super.onResume()
        refresh()
    }

    private fun refresh() {
        val done = CHECKS.count { Results.get(this, it.id) != null }
        progress.text = tr("${CHECKS.size}개 중 ${done}개 확인", "$done of ${CHECKS.size} checked")
        bar.progress = done
        grid.removeAllViews()
        CHECKS.forEach { check ->
            grid.addView(row(check), LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT).apply { setMargins(dp(8), dp(6), dp(8), dp(6)) })
        }
    }

    /** 항목 한 줄: 왼쪽에 이름과 설명, 오른쪽에 상태 칩. */
    private fun row(check: Check): View {
        val result = Results.get(this, check.id)
        val (label, dot, fill, edge) = when (result) {
            Results.OK -> listOf(tr("정상", "Working"), Palette.GREEN, Palette.GREEN_SOFT, Palette.GREEN)
            Results.FAIL -> listOf(tr("문제 있음", "Problem found"), Palette.FAIL, Palette.FAIL_SOFT, Palette.FAIL)
            else -> listOf(tr("확인 전", "Not checked"), Palette.LINE, Palette.SURFACE, Palette.LINE)
        }
        val status = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(10), dp(4), dp(12), dp(4))
            background = shape(fill as Int, dp(999).toFloat())
            addView(View(context).apply { background = shape(dot as Int, dp(5).toFloat()) },
                LinearLayout.LayoutParams(dp(10), dp(10)).apply { rightMargin = dp(6) })
            addView(text(label as String, Type.CAPTION, 600, if (result == Results.FAIL) Palette.FAIL else Palette.INK))
        }
        val texts = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            addView(text(check.title(), Type.SECTION, 700))
            addView(text(check.detail(), Type.CAPTION, 400, Palette.MUTED).apply { setPadding(0, dp(2), 0, 0) })
        }
        return LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            minimumHeight = dp(76)
            setPadding(dp(20), dp(14), dp(16), dp(14))
            background = RippleDrawable(ColorStateList.valueOf(0x14000000),
                shape(Palette.SURFACE, dp(16).toFloat(), if (result == null) dp(1) else dp(2), edge as Int), null)
            isClickable = true
            isFocusable = true
            contentDescription = check.title() + ", " + label
            addView(texts, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
            addView(status)
            setOnClickListener {
                startActivity(Intent(this@MainActivity, check.screen).putExtra(EXTRA_CHECK, check.id))
            }
        }
    }
}
