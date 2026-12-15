package kr.npay.connect.hwtest

import android.Manifest
import android.app.Activity
import android.app.AlertDialog
import android.content.Context
import android.content.pm.PackageManager
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.text.SpannableStringBuilder
import android.text.Spanned
import android.text.style.ForegroundColorSpan
import android.text.style.StyleSpan
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.WindowInsets
import android.view.WindowInsetsController
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.window.OnBackInvokedDispatcher
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors

/** 판정은 성공, 실패, 제외 셋뿐이다. 예는 성공, 아니요는 실패, 건너뛰기는 제외. */
enum class Verdict(val key: String) { OK("ok"), FAIL("fail"), SKIP("skip") }

fun word(verdict: Verdict?): String = when (verdict) {
    Verdict.OK -> tr("성공", "Passed")
    Verdict.FAIL -> tr("실패", "Failed")
    Verdict.SKIP -> tr("제외", "Skipped")
    null -> tr("미확인", "Not checked")
}

fun tone(verdict: Verdict?): Int = when (verdict) {
    Verdict.OK -> C.green
    Verdict.FAIL -> C.red
    Verdict.SKIP -> C.skip
    null -> C.faint
}

/** 항목별 판정과 짧은 이유. 단말에 남아 첫 화면과 검수 결과에서 다시 읽는다. */
object Results {
    private fun prefs(context: Context) = context.getSharedPreferences("verdicts", Context.MODE_PRIVATE)
    fun get(context: Context, id: String): Verdict? = prefs(context).getString(id, null)?.let { key ->
        Verdict.values().firstOrNull { it.key == key }
    }
    fun reason(context: Context, id: String): String = prefs(context).getString("$id.reason", null).orEmpty()
    fun set(context: Context, id: String, verdict: Verdict, reason: String) =
        prefs(context).edit().putString(id, verdict.key).putString("$id.reason", reason).apply()
    fun clear(context: Context) = prefs(context).edit().clear().apply()
}

/** 검수 항목 하나. run은 Step으로 화면을 그리고 판정을 남긴다. */
class Item(val id: String, val icon: String, val name: String, val run: (Step) -> Unit)

/** 결과 화면의 보조 글자 버튼(리더 복구, 블루투스 켜기 등). note로 버튼 아래에 한 줄을 남길 수 있다. */
class Extra(val label: String, val run: (note: (String) -> Unit) -> Unit)

/** 자동 항목의 결과. conclusion이 결과 화면의 한 줄 결론이고, 마침표를 뗀 것이 저장하는 이유다. */
class Outcome(
    val verdict: Verdict,
    val conclusion: String,
    val facts: List<Pair<String, String>> = emptyList(),
    val hint: String = "",
    val extra: Extra? = null,
)

/**
 * 항목 하나를 검수하는 동안의 화면과 수명. 항목을 떠나면(다음, 뒤로, 다시 시도) alive가 false가 되고
 * onLeave로 맡긴 정리(센서 해제, 카메라 닫기, 검색 중단 등)가 돈다. 늦게 온 작업 결과는 버려진다.
 */
class Step(val activity: MainActivity, val item: Item, val index: Int, val total: Int) {
    var alive = true
        private set
    /** 결과가 정해졌는지. 자동 항목의 결과는 처음 것 하나만 받는다(시간 초과와 늦은 응답이 겹칠 때). */
    var settled = false
        private set
    private val cleanups = mutableListOf<() -> Unit>()
    private val main get() = activity.main

    fun onLeave(block: () -> Unit) { cleanups += block }

    fun leave() {
        if (!alive) return
        alive = false
        cleanups.asReversed().forEach { runCatching(it) }
        cleanups.clear()
    }

    fun post(block: () -> Unit) { main.post { if (alive) block() } }
    fun later(ms: Long, block: () -> Unit) { main.postDelayed({ if (alive) block() }, ms) }

    /** 작업 스레드에서 task를 돌리고 결과를 화면 스레드로 넘긴다. */
    fun <T> io(task: () -> T, then: (Result<T>) -> Unit) {
        activity.pool.execute { val r = runCatching(task); post { then(r) } }
    }

    fun granted(vararg permissions: String) = permissions.all {
        activity.checkSelfPermission(it) == PackageManager.PERMISSION_GRANTED
    }

    private val ctx: Context get() = activity

    // ---- 화면 조각 ----

    private fun hero(fill: Int): View = FrameLayout(ctx).apply {
        background = oval(fill)
        addView(IconView(ctx, item.icon, C.icon, 1.6f), FrameLayout.LayoutParams(ctx.dp(44), ctx.dp(44), Gravity.CENTER))
    }

    private fun body(heroColor: Int = C.surface): LinearLayout = LinearLayout(ctx).apply {
        orientation = LinearLayout.VERTICAL
        gravity = Gravity.CENTER_HORIZONTAL
        setPadding(ctx.dp(32), ctx.dp(28), ctx.dp(32), ctx.dp(24))
        addView(hero(heroColor), LinearLayout.LayoutParams(ctx.dp(88), ctx.dp(88)).apply { topMargin = ctx.dp(30) })
        addView(ctx.text(item.name, 30f, 700).apply { gravity = Gravity.CENTER }, wrap(top = 22, bottom = 10))
    }

    private fun wrap(top: Int = 0, bottom: Int = 0) = LinearLayout.LayoutParams(
        ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply {
        topMargin = ctx.dp(top)
        bottomMargin = ctx.dp(bottom)
    }

    private fun centered(value: CharSequence, size: Float, weight: Int, color: Int, lineHeight: Float = 1.3f) =
        ctx.text(value, size, weight, color, lineHeight).apply { gravity = Gravity.CENTER }

    private fun instruction(value: String) = centered(value, 17f, 400, C.ink, 1.55f)
    private fun hint(value: String) = centered(value, 13f, 400, C.muted, 1.5f)

    /** 위 막대: 뒤로, 가운데 "i / N", 오른쪽 글자 버튼. */
    private fun bar(right: String?, onRight: () -> Unit): View = FrameLayout(ctx).apply {
        val back = FrameLayout(ctx).apply {
            addView(IconView(ctx, "back", C.ink, 2f), FrameLayout.LayoutParams(ctx.dp(22), ctx.dp(22), Gravity.CENTER))
            background = ripple(null, oval(-1))
            contentDescription = tr("뒤로", "Back")
            isClickable = true
            setOnClickListener { activity.leaveRun() }
        }
        addView(back, FrameLayout.LayoutParams(ctx.dp(48), ctx.dp(48), Gravity.START or Gravity.CENTER_VERTICAL).apply {
            marginStart = ctx.dp(4)
        })
        addView(ctx.text("$index / $total", 15f, 400, C.muted).apply {
            contentDescription = tr("$total 개 중 $index 번째", "Item $index of $total")
        }, FrameLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.CENTER))
        if (right != null) {
            addView(ctx.link(right) { onRight() }, FrameLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.END or Gravity.CENTER_VERTICAL).apply { marginEnd = ctx.dp(8) })
        }
    }

    private fun page(right: String?, onRight: () -> Unit, content: View, foot: View?) {
        val column = LinearLayout(ctx).apply {
            orientation = LinearLayout.VERTICAL
            addView(bar(right, onRight), LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ctx.dp(56)))
            addView(ScrollView(ctx).apply { addView(content) }, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
            if (foot != null) addView(foot)
        }
        activity.show(column, foot) { activity.leaveRun() }
    }

    // ---- 항목 화면 ----

    /** 자동 항목이 도는 중: 아이콘, 이름, 상태 한 줄, 작은 고리. 오른쪽 위 "중지"는 이 항목을 제외로 남긴다. */
    fun running(status: String): TextView {
        val line = centered(status, 18f, 500, C.muted)
        val content = body().apply {
            addView(line, wrap())
            addView(Spinner(ctx), LinearLayout.LayoutParams(ctx.dp(28), ctx.dp(28)).apply { topMargin = ctx.dp(22) })
        }
        page(tr("중지", "Stop"), { skip(tr("검수를 중지했어요", "Stopped")) }, content, null)
        return line
    }

    /** 사용자를 기다리는 자동 항목(카드): 안내, 남은 초 고리, 판정 기준. 시간이 다 되면 onTimeout. */
    fun waiting(text: String, seconds: Int, criteria: String, onTimeout: () -> Unit) {
        val ring = CountdownRing(ctx, seconds)
        val content = body().apply {
            addView(instruction(text), wrap(top = 4))
            addView(ring, LinearLayout.LayoutParams(ctx.dp(120), ctx.dp(120)).apply { topMargin = ctx.dp(30) })
            addView(hint(criteria), wrap(top = 10))
        }
        page(tr("건너뛰기", "Skip"), { skip(tr("건너뛰었어요", "Skipped")) }, content, null)
        fun tick() {
            if (settled) return
            if (ring.remaining <= 0) onTimeout() else later(1000) { ring.remaining -= 1; tick() }
        }
        tick()
    }

    /** 사람이 보고 답하는 항목: 안내와 실시간 화면, 질문, 아니요(실패) / 예(성공). 건너뛰기는 제외. */
    fun ask(text: String, live: View?, question: String, noReason: String, extra: View? = null) {
        val content = body().apply {
            if (text.isNotEmpty()) addView(instruction(text), wrap(top = 4))
            if (live != null) addView(live, (live.layoutParams as? LinearLayout.LayoutParams ?: wrap()).apply { topMargin = ctx.dp(26) })
            addView(centered(question, 20f, 700, C.ink), wrap(top = 40))
            if (extra != null) addView(extra, wrap(top = 12))
        }
        val foot = activity.footer(transparent = true,
            ctx.pill(tr("아니요", "No"), false) { answer(Verdict.FAIL, noReason) },
            ctx.pill(tr("예", "Yes"), true) { answer(Verdict.OK, "") })
        page(tr("건너뛰기", "Skip"), { skip(tr("건너뛰었어요", "Skipped")) }, content, foot)
    }

    /** 결과 화면. 판정을 저장하고, 오른쪽 위 "다시 시도", 아래 "다음"을 둔다. 처음 한 번만 받는다. */
    fun result(outcome: Outcome) {
        if (settled || !alive) return
        settled = true
        Results.set(activity, item.id, outcome.verdict, if (outcome.verdict == Verdict.OK) "" else outcome.conclusion.removeSuffix("."))
        val heroColor = when (outcome.verdict) {
            Verdict.OK -> C.greenSoft
            Verdict.FAIL -> C.redSoft
            Verdict.SKIP -> C.skipSoft
        }
        val content = body(heroColor).apply {
            addView(centered(word(outcome.verdict), 18f, 700, tone(outcome.verdict)), wrap())
            if (outcome.facts.isNotEmpty()) {
                val facts = SpannableStringBuilder()
                outcome.facts.forEachIndexed { i, (label, value) ->
                    if (i > 0) facts.append("\n")
                    val start = facts.length
                    facts.append(label)
                    facts.setSpan(ForegroundColorSpan(C.muted), start, facts.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
                    facts.append(" ").append(value)
                }
                addView(centered(facts, 15f, 400, C.ink, 2f), wrap(top = 22))
            }
            addView(centered(outcome.conclusion, 15f, 700, C.ink), wrap(top = if (outcome.facts.isEmpty()) 30 else 44))
            if (outcome.hint.isNotEmpty()) addView(hint(outcome.hint), wrap(top = 10))
            outcome.extra?.let { extra ->
                val note = hint("").apply { visibility = View.GONE }
                addView(ctx.link(extra.label, C.green) {
                    extra.run { text -> post { note.text = text; note.visibility = View.VISIBLE } }
                }, wrap(top = 12))
                addView(note, wrap(top = 4))
            }
        }
        val foot = activity.footer(transparent = true, ctx.pill(if (activity.lastReturns(this)) tr("완료", "Done") else tr("다음", "Next"), true) {
            activity.next()
        })
        page(tr("다시 시도", "Try again"), { activity.retry() }, content, foot)
    }

    /** 결과 화면 없이 판정을 남기고 다음 항목으로 간다(예·아니요, 건너뛰기, 터치 완료). */
    fun answer(verdict: Verdict, reason: String) {
        if (!alive) return
        settled = true
        Results.set(activity, item.id, verdict, reason)
        activity.next()
    }

    fun skip(reason: String) = answer(Verdict.SKIP, reason)

    /** 화면 전체를 쓰는 점검(화면, 터치). 시스템 바를 숨기고, 뒤로 가기는 onBack이 받는다. */
    fun fullScreen(view: View, onBack: () -> Unit) = activity.show(view, null, full = true, back = onBack)
}

/** 첫 화면, 항목 검수, 검수 완료, 검수 결과를 한 액티비티에서 바꿔 가며 보여 준다. */
class MainActivity : Activity() {
    val main = Handler(Looper.getMainLooper())
    val pool: ExecutorService = Executors.newCachedThreadPool()
    /** 리더 서비스는 한 번에 한 요청만 받으므로 리더 호출은 이 스레드 하나로 줄 세운다. */
    val reader: ExecutorService = Executors.newSingleThreadExecutor()

    private lateinit var root: FrameLayout
    private lateinit var items: List<Item>
    private var back: () -> Unit = { finish() }
    private var foot: View? = null
    private var footPadding = IntArray(4)
    private var insetBottom = 0
    private var full = false

    private var queue: List<Item> = emptyList()
    private var pos = 0
    /** 한 항목만 검수했을 때 돌아갈 화면. null이면 끝난 뒤 검수 완료 화면을 보여 준다. */
    private var returnTo: (() -> Unit)? = null
    private var step: Step? = null
    private var resumeStep = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        C = Tokens(resources.configuration.isNightModeActive)
        window.setBackgroundDrawable(android.graphics.drawable.ColorDrawable(C.bg))
        items = buildItems(this)
        root = FrameLayout(this).apply { setBackgroundColor(C.bg) }
        setContentView(root)
        // targetSdk 35는 화면 끝까지 그리므로 시스템 바만큼 띄운다. 아래 여백은 바닥 버튼 영역이 맡는다.
        root.setOnApplyWindowInsetsListener { view, insets ->
            val bars = insets.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout())
            view.setPadding(bars.left, bars.top, bars.right, 0)
            insetBottom = bars.bottom
            applyBottom()
            insets
        }
        val light = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS or WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS
        window.insetsController?.setSystemBarsAppearance(if (C.dark) 0 else light, light)
        onBackInvokedDispatcher.registerOnBackInvokedCallback(OnBackInvokedDispatcher.PRIORITY_DEFAULT) { back() }
        val missing = PERMISSIONS.filter { checkSelfPermission(it) != PackageManager.PERMISSION_GRANTED }
        if (missing.isNotEmpty()) requestPermissions(missing.toTypedArray(), 1)
        showHome()
    }

    override fun onStop() {
        // 다른 앱으로 나가면 진행 중인 항목을 멈추고, 돌아오면 그 항목을 처음부터 다시 검수한다.
        val s = step
        if (s != null && !s.settled) {
            s.leave()
            resumeStep = true
        }
        super.onStop()
    }

    override fun onRestart() {
        super.onRestart()
        if (resumeStep) {
            resumeStep = false
            open()
        }
    }

    override fun onDestroy() {
        step?.leave()
        pool.shutdownNow()
        reader.shutdownNow()
        super.onDestroy()
    }

    /** 화면 하나를 띄운다. foot은 아래 시스템 바만큼 늘어나는 바닥 영역, full이면 시스템 바를 숨긴다. */
    fun show(view: View, foot: View?, full: Boolean = false, back: () -> Unit) {
        root.removeAllViews()
        root.addView(view, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))
        this.back = back
        this.foot = foot
        if (foot != null) footPadding = intArrayOf(foot.paddingLeft, foot.paddingTop, foot.paddingRight, foot.paddingBottom)
        applyBottom()
        if (full != this.full) {
            this.full = full
            window.insetsController?.let {
                if (full) {
                    it.systemBarsBehavior = WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
                    it.hide(WindowInsets.Type.systemBars())
                } else {
                    it.show(WindowInsets.Type.systemBars())
                }
            }
        }
    }

    private fun applyBottom() {
        val f = foot
        if (f != null) f.setPadding(footPadding[0], footPadding[1], footPadding[2], footPadding[3] + insetBottom)
        else if (root.childCount > 0 && !full) root.getChildAt(0).setPadding(0, 0, 0, insetBottom)
    }

    /** 바닥 버튼 영역(위 10dp, 옆 20dp, 아래 16dp). 버튼이 둘이면 10dp 사이를 두고 나눠 갖는다. */
    fun footer(transparent: Boolean, vararg buttons: View): LinearLayout = LinearLayout(this).apply {
        orientation = LinearLayout.HORIZONTAL
        setPadding(dp(20), dp(10), dp(20), dp(16))
        if (!transparent) setBackgroundColor(C.surface)
        buttons.forEachIndexed { i, b ->
            addView(b, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f).apply {
                if (i > 0) marginStart = dp(10)
            })
        }
    }

    // ---- 검수 순서 ----

    /** list를 차례로 검수한다. returnTo가 있으면 끝난 뒤 그 화면으로, 없으면 검수 완료 화면으로 간다. */
    private fun run(list: List<Item>, returnTo: (() -> Unit)?) {
        if (list.isEmpty()) return
        queue = list
        pos = 0
        this.returnTo = returnTo
        open()
    }

    private fun open() {
        step?.leave()
        val s = Step(this, queue[pos], pos + 1, queue.size)
        step = s
        s.item.run(s)
    }

    fun retry() = open()

    /** 마지막 항목이고 끝나면 원래 화면으로 돌아가는지(아래 버튼을 "완료"로 쓴다). */
    fun lastReturns(s: Step) = s.index == s.total && returnTo != null

    fun next() {
        step?.leave()
        step = null
        pos++
        if (pos < queue.size) open() else (returnTo ?: { showDone(queue) })()
    }

    fun leaveRun() {
        step?.leave()
        step = null
        (returnTo ?: ::showHome)()
    }

    // ---- 첫 화면 ----

    private fun showHome() {
        val title = text(tr("하드웨어 점검", "Hardware test"), 19f, 700).apply {
            // 결과 지우기는 제목을 길게 눌러서 한다(시안에 메뉴가 없다).
            setOnLongClickListener { confirmClear(); true }
        }
        val appBar = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(20), 0, dp(24), 0)
            addView(title, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
            val verdicts = items.map { Results.get(context, it.id) }
            if (verdicts.any { it != null }) addView(counts(verdicts))
        }
        val list = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            items.forEachIndexed { i, item ->
                if (i > 0) addView(divider())
                addView(homeRow(item))
            }
        }
        val start = footer(false, pill(tr("검수 시작", "Start"), true) { run(items, null) })
        val column = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            addView(appBar, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(56)))
            addView(sheet(list), LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f).apply { topMargin = dp(4) })
            addView(start)
        }
        show(column, start) { finish() }
    }

    private fun counts(verdicts: List<Verdict?>): TextView {
        val s = SpannableStringBuilder()
        listOf(Verdict.OK, Verdict.FAIL, Verdict.SKIP).forEachIndexed { i, v ->
            if (i > 0) s.append("   ")
            s.append(word(v)).append(" ")
            val at = s.length
            s.append(verdicts.count { it == v }.toString())
            s.setSpan(ForegroundColorSpan(C.ink), at, s.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
            s.setSpan(StyleSpan(android.graphics.Typeface.BOLD), at, s.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
        }
        return text(s, 13f, 400, C.muted)
    }

    private fun confirmClear() {
        AlertDialog.Builder(this, if (C.dark) android.R.style.Theme_DeviceDefault_Dialog_Alert
                                  else android.R.style.Theme_DeviceDefault_Light_Dialog_Alert)
            .setTitle(tr("결과 지우기", "Clear results"))
            .setMessage(tr("단말에 남은 검수 결과를 모두 지울까요?", "Clear all saved results on this device?"))
            .setPositiveButton(tr("지우기", "Clear")) { _, _ -> Results.clear(this); showHome() }
            .setNegativeButton(tr("취소", "Cancel"), null)
            .show()
    }

    /** 위 모서리만 20dp 둥근 흰 시트. 안의 목록은 스크롤된다. */
    private fun sheet(list: View): View = ScrollView(this).apply {
        background = GradientDrawable().apply {
            setColor(C.surface)
            val r = dpf(20)
            cornerRadii = floatArrayOf(r, r, r, r, 0f, 0f, 0f, 0f)
        }
        clipToOutline = true
        setPadding(0, dp(8), 0, 0)
        clipToPadding = false
        addView(list)
    }

    private fun divider() = View(this).apply {
        setBackgroundColor(C.line)
        layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(1))
    }

    private fun roundIcon(name: String, box: Int, glyph: Int) = FrameLayout(this).apply {
        background = oval(C.iconBg)
        addView(IconView(context, name), FrameLayout.LayoutParams(dp(glyph), dp(glyph), Gravity.CENTER))
        layoutParams = LinearLayout.LayoutParams(dp(box), dp(box))
    }

    /** 첫 화면의 한 줄(56dp): 아이콘, 이름, 결과 낱말, 화살표. 누르면 그 항목만 검수한다. */
    private fun homeRow(item: Item): View {
        val verdict = Results.get(this, item.id)
        return LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            minimumHeight = dp(56)
            setPadding(dp(24), 0, dp(20), 0)
            addView(roundIcon(item.icon, 40, 22))
            addView(text(item.name, 16f), LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f).apply {
                marginStart = dp(14)
            })
            addView(text(word(verdict), 13f, if (verdict == null) 500 else 700, tone(verdict)).apply {
                gravity = Gravity.END
                minWidth = dp(44)
            })
            addView(IconView(context, "chev", C.faint, 2f), LinearLayout.LayoutParams(dp(18), dp(18)).apply {
                marginStart = dp(17)
                marginEnd = dp(3)
            })
            background = ripple(null, shape(-1, 0f))
            isClickable = true
            contentDescription = item.name + ", " + word(verdict)
            setOnClickListener { run(listOf(item), ::showHome) }
        }
    }

    // ---- 검수 완료 ----

    private fun showDone(ran: List<Item>) {
        val verdicts = ran.map { Results.get(this, it.id) }
        val ok = verdicts.count { it == Verdict.OK }
        val fail = verdicts.count { it == Verdict.FAIL }
        val skip = verdicts.count { it == Verdict.SKIP }
        val bad = fail > 0
        val failed = ran.filter { Results.get(this, it.id) == Verdict.FAIL }
        val content = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER_HORIZONTAL
            setPadding(dp(32), dp(40), dp(32), dp(24))
            addView(FrameLayout(context).apply {
                background = oval(if (bad) C.redSoft else C.green)
                addView(IconView(context, if (bad) "x" else "check", if (bad) C.red else C.onGreen, 2.4f),
                    FrameLayout.LayoutParams(dp(56), dp(56), Gravity.CENTER))
                contentDescription = if (bad) tr("실패 있음", "Failures found") else tr("이상 없음", "No problems")
            }, LinearLayout.LayoutParams(dp(112), dp(112)).apply { topMargin = dp(40) })
            addView(text(tr("검수를 마쳤어요", "Inspection finished"), 30f, 700).apply { gravity = Gravity.CENTER },
                params(top = 28, bottom = 10))
            val sub = when {
                bad -> tr("실패한 항목이 ${fail}개 있어요", "$fail item(s) failed")
                skip > 0 -> tr("제외한 항목 말고는 이상이 없어요", "No problems apart from skipped items")
                else -> tr("모든 항목에 이상이 없어요", "No problems found")
            }
            addView(text(sub, 17f, 700, if (bad) C.red else C.green).apply { gravity = Gravity.CENTER }, params())
            addView(LinearLayout(context).apply {
                orientation = LinearLayout.HORIZONTAL
                listOf(Verdict.OK to ok, Verdict.FAIL to fail, Verdict.SKIP to skip).forEachIndexed { i, (v, n) ->
                    addView(tally(v, n), LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f).apply {
                        if (i > 0) marginStart = dp(12)
                    })
                }
            }, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply {
                topMargin = dp(30)
            })
            if (failed.isNotEmpty()) {
                addView(LinearLayout(context).apply {
                    orientation = LinearLayout.VERTICAL
                    background = shape(C.surface, dpf(18))
                    clipToOutline = true
                    failed.forEachIndexed { i, item ->
                        if (i > 0) addView(divider())
                        addView(failedRow(item))
                    }
                }, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply {
                    topMargin = dp(28)
                })
            }
            addView(text(tr("${ran.size}개 항목의 결과는 단말에 남아요. 첫 화면에서 다시 볼 수 있어요.",
                "Results of ${ran.size} items stay on this device. You can see them again on the first screen."),
                13f, 400, C.muted, 1.5f).apply { gravity = Gravity.CENTER }, params(top = 18))
        }
        val second = if (bad) pill(tr("실패한 항목 다시 검수", "Retry failed items"), true) { run(failed, null) }
                     else pill(tr("완료", "Done"), true) { showHome() }
        val foot = footer(true, pill(tr("결과 보기", "View results"), false) { showSummary() }, second)
        val column = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            addView(View(context), LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(56)))
            addView(ScrollView(context).apply { addView(content) }, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
            addView(foot)
        }
        show(column, foot) { showHome() }
    }

    private fun params(top: Int = 0, bottom: Int = 0) = LinearLayout.LayoutParams(
        ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply {
        topMargin = dp(top)
        bottomMargin = dp(bottom)
    }

    private fun tally(verdict: Verdict, count: Int) = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        gravity = Gravity.CENTER_HORIZONTAL
        background = shape(C.surface, dpf(16))
        setPadding(0, dp(14), 0, dp(12))
        addView(text("$count", 30f, 700, tone(verdict)))
        addView(text(word(verdict), 13f, 400, C.muted), params(top = 2))
    }

    private fun failedRow(item: Item) = LinearLayout(this).apply {
        orientation = LinearLayout.HORIZONTAL
        gravity = Gravity.CENTER_VERTICAL
        minimumHeight = dp(64)
        setPadding(dp(16), dp(12), dp(16), dp(12))
        addView(roundIcon(item.icon, 40, 20))
        addView(LinearLayout(context).apply {
            orientation = LinearLayout.VERTICAL
            addView(text(item.name, 15f, 700))
            val why = Results.reason(context, item.id)
            if (why.isNotEmpty()) addView(text(why, 13f, 400, C.muted), params(top = 2))
        }, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f).apply { marginStart = dp(12) })
        addView(text(word(Verdict.FAIL), 14f, 700, C.red), params())
    }

    // ---- 검수 결과 ----

    private fun showSummary() {
        val order = { v: Verdict? -> when (v) { Verdict.FAIL -> 0; Verdict.SKIP -> 1; Verdict.OK -> 2; null -> 3 } }
        val sorted = items.sortedBy { order(Results.get(this, it.id)) }
        val verdicts = items.map { Results.get(this, it.id) }
        val ok = verdicts.count { it == Verdict.OK }
        val fail = verdicts.count { it == Verdict.FAIL }
        val skip = verdicts.count { it == Verdict.SKIP }
        val unchecked = verdicts.count { it == null }
        val appBar = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(4), 0, dp(8), 0)
            addView(FrameLayout(context).apply {
                addView(IconView(context, "back", C.ink, 2f), FrameLayout.LayoutParams(dp(22), dp(22), Gravity.CENTER))
                background = ripple(null, oval(-1))
                contentDescription = tr("뒤로", "Back")
                isClickable = true
                setOnClickListener { showHome() }
            }, LinearLayout.LayoutParams(dp(48), dp(48)))
            addView(text(tr("검수 결과", "Results"), 19f, 700), params().apply { marginStart = dp(4) })
        }
        val headline = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            setPadding(dp(24), 0, dp(24), dp(12))
            addView(text(tr("${items.size}개 중 ${ok}개 성공", "$ok of ${items.size} passed"), 22f, 700))
            val rest = tr("실패 $fail, 제외 $skip", "$fail failed, $skip skipped") +
                if (unchecked > 0) tr(", 미확인 $unchecked", ", $unchecked not checked") else ""
            addView(text(rest, 14f, 400, C.muted), params().apply { marginStart = dp(10) })
        }
        val list = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            sorted.forEachIndexed { i, item ->
                if (i > 0) addView(divider())
                addView(summaryRow(item))
            }
        }
        val failed = items.filter { Results.get(this, it.id) == Verdict.FAIL }
        val home = pill(tr("처음으로", "Home"), false) { showHome() }
        val foot = if (failed.isEmpty()) footer(false, home)
                   else footer(false, home, pill(tr("실패한 항목 다시 검수", "Retry failed items"), true) { run(failed, null) })
        val column = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            addView(appBar, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(56)))
            addView(headline)
            addView(sheet(list), LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
            addView(foot)
        }
        show(column, foot) { showHome() }
    }

    /** 검수 결과의 한 줄. 실패는 이유와 "다시 검수", 제외는 이유를 함께 보여 준다. 줄 바탕은 칠하지 않는다. */
    private fun summaryRow(item: Item): View {
        val verdict = Results.get(this, item.id)
        return LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            minimumHeight = dp(56)
            setPadding(dp(24), dp(8), dp(20), dp(8))
            addView(roundIcon(item.icon, 40, 22))
            addView(LinearLayout(context).apply {
                orientation = LinearLayout.VERTICAL
                addView(text(item.name, 16f))
                val why = Results.reason(context, item.id)
                if (verdict != Verdict.OK && verdict != null && why.isNotEmpty()) {
                    addView(text(why, 12.5f, 400, C.muted), params(top = 2))
                }
            }, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f).apply { marginStart = dp(14) })
            if (verdict == Verdict.FAIL) {
                addView(text(tr("다시 검수", "Retry"), 14f, 700, C.green).apply {
                    gravity = Gravity.CENTER
                    minHeight = dp(48)  // 보이는 알약은 40dp, 누르는 영역은 48dp
                    setPadding(dp(14), 0, dp(14), 0)
                    background = android.graphics.drawable.InsetDrawable(
                        ripple(shape(C.surface, dpf(20), dp(1.5f), C.green)), 0, dp(4), 0, dp(4))
                    isClickable = true
                    setOnClickListener { run(listOf(item), ::showSummary) }
                }, params().apply { marginEnd = dp(12) })
            }
            addView(text(word(verdict), 13f, if (verdict == null) 500 else 700, tone(verdict)).apply {
                gravity = Gravity.END
                minWidth = dp(44)
            })
            contentDescription = item.name + ", " + word(verdict)
        }
    }

    companion object {
        /** 검수에 쓰는 실행 중 권한. ROM은 pm install -g로 미리 주지만, 따로 깐 APK는 처음에 묻는다. */
        val PERMISSIONS = listOf(Manifest.permission.RECORD_AUDIO, Manifest.permission.CAMERA,
            Manifest.permission.BLUETOOTH_SCAN, Manifest.permission.BLUETOOTH_CONNECT,
            Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.NEARBY_WIFI_DEVICES,
            Manifest.permission.READ_PHONE_STATE)
    }
}
