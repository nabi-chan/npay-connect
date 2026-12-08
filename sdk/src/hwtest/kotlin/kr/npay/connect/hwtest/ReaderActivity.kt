package kr.npay.connect.hwtest

import kr.npay.connect.LedZone
import kr.npay.connect.NpayHardware
import kr.npay.connect.ReaderException

/** 카드 리더 모듈(MSR, IC, RF, LED)을 SDK로 검사한다. 리더 서비스는 한 번에 한 요청만 처리한다. */
class ReaderActivity : TestActivity() {
    override val checkId = "reader"

    private val hardware = NpayHardware()

    override fun build() {
        clear()
        section(tr("읽기 전에", "Before you start"))
        line(tr("결과는 카드 내용이 아니라 모듈 응답의 요약(종류, 길이)만 보여 줘요. LED 검사는 리더의 불빛이 바뀌어요.",
            "Results are only summaries of the module's replies (type, length), never card data. The LED test changes the reader's lights."))
        run(tr("모듈 확인", "Module identity"), tr("모델과 펌웨어 빌드를 읽어요(예: NC1-KIC P10010).",
            "Reads the model and firmware build (for example NC1-KIC P10010).")) { hardware.verifyModule() }
        run("RF", tr("카드를 RF 영역에 대고 눌러 주세요.", "Hold a card on the RF area, then press.")) {
            tr("카드 종류: ", "Card type: ") + hardware.detectRfType().name
        }
        run("IC", tr("IC 카드를 꽂고 눌러 주세요.", "Insert an IC card, then press.")) {
            "ATR " + hardware.readAtrLength() + tr("바이트", " bytes")
        }
        run("MSR", tr("누른 뒤 카드를 긁어 주세요(최대 25초).", "Press, then swipe a card (up to 25 s).")) {
            val tracks = hardware.readTrackLengths()
            tr("트랙 길이: ", "Track lengths: ") + "${tracks.track1} / ${tracks.track2} / ${tracks.track3}"
        }
        run(tr("LED", "LED"), tr("MSR과 IC 영역을 빨강, 초록, 파랑, 흰색 순서로 켜고 끕니다.",
            "Turns the MSR and IC zones red, green, blue and white, then off.")) {
            for (zone in LedZone.values()) {
                for ((r, g, b) in listOf(Triple(255, 0, 0), Triple(0, 255, 0), Triple(0, 0, 255), Triple(255, 255, 255))) {
                    hardware.setLed(zone, r, g, b)
                    Thread.sleep(600)
                }
                hardware.setLed(zone, 0, 0, 0, 0)
            }
            tr("LED를 모두 바꿔 봤어요.", "Cycled every LED.")
        }
        run(tr("복구 확인", "Recovery check"), tr("중단된 검사를 정리하고 모듈을 다시 확인해요.",
            "Clears an interrupted check and verifies the module again.")) {
            hardware.verifyRecovery()
            tr("정상 응답을 확인했어요.", "Production identity verified.")
        }
    }

    private fun run(title: String, hint: String, task: () -> String) {
        section(title)
        val result = line(hint)
        button(tr("검사", "Run"), primary = true) {
            result.text = tr("검사하는 중…", "Testing…")
            background({
                try {
                    task()
                } catch (e: ReaderException) {
                    tr("리더 오류: ", "Reader error: ") + e.reason.name
                } catch (e: SecurityException) {
                    tr("리더 서비스에 연결할 수 없어요: ", "Cannot reach the reader service: ") + e.message
                }
            }) { result.text = it }
        }
    }
}
