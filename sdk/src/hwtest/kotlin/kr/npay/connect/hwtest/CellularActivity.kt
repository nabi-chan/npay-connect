package kr.npay.connect.hwtest

import android.Manifest
import android.content.pm.PackageManager
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.telephony.TelephonyManager

/** LTE: 모뎀 유무, SIM, 망 사업자, 데이터 망 종류, 신호 세기. 2초마다 새로 읽는다. */
class CellularActivity : TestActivity() {
    override val checkId = "cellular"
    override val permissions = arrayOf(Manifest.permission.READ_PHONE_STATE)

    private var running = false
    private val tick = object : Runnable {
        override fun run() {
            if (!running) return
            refresh()
            main.postDelayed(this, 2000)
        }
    }
    private var status: android.widget.TextView? = null
    private var signalView: android.widget.TextView? = null

    override fun build() {
        clear()
        section(tr("모뎀과 SIM", "Modem and SIM"))
        if (!packageManager.hasSystemFeature(PackageManager.FEATURE_TELEPHONY)) {
            line(tr("이 기기는 전화·데이터 기능(telephony)을 알리지 않아요.", "This device does not report telephony."))
        }
        status = line()
        section(tr("신호 세기", "Signal strength"))
        signalView = readout("-")
        note(tr("2초마다 새로 읽어요.", "Refreshed every 2 seconds."))
        refresh()
    }

    override fun onResume() {
        super.onResume()
        running = true
        main.post(tick)
    }

    override fun onPause() {
        running = false
        super.onPause()
    }

    private fun refresh() {
        val view = status ?: return
        val phone = getSystemService(TelephonyManager::class.java)
        if (phone == null) {
            view.text = tr("TelephonyManager가 없어요.", "No TelephonyManager.")
            return
        }
        val lines = mutableListOf<String>()
        lines += tr("모뎀 수: ", "Modems: ") + phone.activeModemCount
        lines += "SIM: " + simState(phone.simState)
        lines += tr("SIM 사업자: ", "SIM operator: ") + phone.simOperatorName.ifEmpty { "-" }
        lines += tr("망 사업자: ", "Network operator: ") + phone.networkOperatorName.ifEmpty { "-" }
        lines += tr("데이터 망: ", "Data network: ") + try {
            networkType(phone.dataNetworkType)
        } catch (e: SecurityException) {
            tr("전화 권한이 없어요", "no phone permission")
        }
        val signal = phone.signalStrength
        signalView?.text = if (signal == null) tr("신호 없음", "No signal") else
            signal.cellSignalStrengths.firstOrNull()?.let { "${it.dbm} dBm" } ?: tr("단계 ", "Level ") + signal.level
        if (signal != null) {
            lines += tr("신호 단계: ", "Signal level: ") + signal.level + "/4"
            signal.cellSignalStrengths.forEach { lines += "${it.javaClass.simpleName.removePrefix("CellSignalStrength")}: ${it.dbm} dBm" }
        }
        val connectivity = getSystemService(ConnectivityManager::class.java)
        @Suppress("DEPRECATION") val cellular = connectivity.allNetworks.any {
            connectivity.getNetworkCapabilities(it)?.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR) == true
        }
        lines += tr("모바일 데이터 연결: ", "Mobile data connected: ") + cellular
        view.text = lines.joinToString("\n")
    }

    private fun simState(state: Int): String = when (state) {
        TelephonyManager.SIM_STATE_ABSENT -> tr("없음", "absent")
        TelephonyManager.SIM_STATE_READY -> tr("준비됨", "ready")
        TelephonyManager.SIM_STATE_PIN_REQUIRED -> tr("PIN 필요", "PIN required")
        TelephonyManager.SIM_STATE_PUK_REQUIRED -> tr("PUK 필요", "PUK required")
        TelephonyManager.SIM_STATE_NETWORK_LOCKED -> tr("망 잠김", "network locked")
        TelephonyManager.SIM_STATE_NOT_READY -> tr("준비 안 됨", "not ready")
        TelephonyManager.SIM_STATE_PERM_DISABLED -> tr("영구 비활성", "permanently disabled")
        TelephonyManager.SIM_STATE_CARD_IO_ERROR -> tr("카드 입출력 오류", "card I/O error")
        TelephonyManager.SIM_STATE_CARD_RESTRICTED -> tr("카드 제한", "card restricted")
        else -> tr("알 수 없음", "unknown") + " ($state)"
    }

    private fun networkType(type: Int): String = when (type) {
        TelephonyManager.NETWORK_TYPE_LTE -> "LTE"
        TelephonyManager.NETWORK_TYPE_NR -> "5G NR"
        TelephonyManager.NETWORK_TYPE_HSPAP, TelephonyManager.NETWORK_TYPE_HSPA,
        TelephonyManager.NETWORK_TYPE_HSDPA, TelephonyManager.NETWORK_TYPE_HSUPA -> "HSPA"
        TelephonyManager.NETWORK_TYPE_UMTS -> "UMTS"
        TelephonyManager.NETWORK_TYPE_EDGE -> "EDGE"
        TelephonyManager.NETWORK_TYPE_GPRS -> "GPRS"
        TelephonyManager.NETWORK_TYPE_IWLAN -> "IWLAN"
        TelephonyManager.NETWORK_TYPE_UNKNOWN -> tr("없음", "none")
        else -> "type $type"
    }
}
