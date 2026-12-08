package kr.npay.connect.hwtest

import android.Manifest
import android.bluetooth.BluetoothAdapter
import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothManager
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.net.wifi.WifiManager
import android.nfc.NfcAdapter
import android.nfc.Tag
import android.provider.Settings
import android.widget.TextView

/** 블루투스(켜기 요청, 주변 기기 검색), Wi-Fi(상태, 검색), Android NFC(어댑터, 태그 읽기). */
class WirelessActivity : TestActivity() {
    override val checkId get() = intent.getStringExtra(EXTRA_CHECK) ?: "bluetooth"
    override val permissions get() = when (checkId) {
        "bluetooth" -> arrayOf(Manifest.permission.BLUETOOTH_SCAN, Manifest.permission.BLUETOOTH_CONNECT)
        "wifi" -> arrayOf(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.NEARBY_WIFI_DEVICES)
        else -> emptyArray()
    }

    private val receivers = mutableListOf<BroadcastReceiver>()
    private var nfcReading = false

    override fun build() {
        clear()
        when (checkId) {
            "wifi" -> buildWifi()
            "nfc" -> buildNfc()
            else -> buildBluetooth()
        }
    }

    override fun onPause() {
        if (nfcReading) {
            NfcAdapter.getDefaultAdapter(this)?.disableReaderMode(this)
            nfcReading = false
        }
        super.onPause()
    }

    override fun onDestroy() {
        receivers.forEach { runCatching { unregisterReceiver(it) } }
        runCatching { getSystemService(BluetoothManager::class.java)?.adapter?.cancelDiscovery() }
        super.onDestroy()
    }

    private fun listen(vararg actions: String, onReceive: (Intent) -> Unit) {
        val receiver = object : BroadcastReceiver() {
            override fun onReceive(context: Context, intent: Intent) = onReceive(intent)
        }
        val filter = IntentFilter().apply { actions.forEach(::addAction) }
        registerReceiver(receiver, filter, Context.RECEIVER_EXPORTED)
        receivers += receiver
    }

    private fun buildBluetooth() {
        section(tr("블루투스", "Bluetooth"))
        val adapter = getSystemService(BluetoothManager::class.java)?.adapter
        if (adapter == null) {
            line(tr("블루투스 어댑터가 없어요.", "No Bluetooth adapter."))
            return
        }
        val state = line()
        fun refresh() {
            state.text = try {
                tr("켜짐: ", "On: ") + adapter.isEnabled +
                    if (granted(Manifest.permission.BLUETOOTH_CONNECT)) "\n" + tr("이름: ", "Name: ") + adapter.name else ""
            } catch (e: SecurityException) {
                failure(e)
            }
        }
        refresh()
        button(tr("켜기 요청", "Ask to turn on")) {
            startActivity(Intent(BluetoothAdapter.ACTION_REQUEST_ENABLE))
        }
        val found = line()
        val seen = linkedMapOf<String, String>()
        listen(BluetoothDevice.ACTION_FOUND, BluetoothAdapter.ACTION_DISCOVERY_FINISHED,
            BluetoothAdapter.ACTION_STATE_CHANGED) { intent ->
            when (intent.action) {
                BluetoothDevice.ACTION_FOUND -> {
                    val device = intent.getParcelableExtra(BluetoothDevice.EXTRA_DEVICE, BluetoothDevice::class.java)
                    val rssi = intent.getShortExtra(BluetoothDevice.EXTRA_RSSI, Short.MIN_VALUE)
                    if (device != null) {
                        val name = try { device.name } catch (e: SecurityException) { null }
                        seen[device.address] = "${name ?: tr("이름 없음", "No name")}  ${device.address}  $rssi dBm"
                        found.text = seen.values.joinToString("\n")
                    }
                }
                BluetoothAdapter.ACTION_DISCOVERY_FINISHED ->
                    found.text = (seen.values.joinToString("\n").ifEmpty { tr("찾은 기기가 없어요.", "No devices found.") }) +
                        "\n" + tr("검색을 마쳤어요.", "Scan finished.")
                BluetoothAdapter.ACTION_STATE_CHANGED -> refresh()
            }
        }
        button(tr("주변 기기 검색 (약 12초)", "Scan nearby devices (about 12 s)"), primary = true) {
            seen.clear()
            found.text = try {
                if (!adapter.isEnabled) tr("먼저 블루투스를 켜 주세요.", "Turn Bluetooth on first.")
                else if (adapter.startDiscovery()) tr("검색하는 중…", "Scanning…")
                else tr("검색을 시작하지 못했어요.", "Could not start scanning.")
            } catch (e: SecurityException) {
                failure(e)
            }
        }
    }

    private fun buildWifi() {
        section("Wi-Fi")
        val wifi = applicationContext.getSystemService(WifiManager::class.java)
        if (wifi == null) {
            line(tr("Wi-Fi가 없어요.", "No Wi-Fi."))
            return
        }
        val state = line()
        fun refresh() {
            val connectivity = getSystemService(ConnectivityManager::class.java)
            val caps = connectivity.getNetworkCapabilities(connectivity.activeNetwork)
            val onWifi = caps?.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) == true
            @Suppress("DEPRECATION") val info = wifi.connectionInfo
            state.text = tr("켜짐: ", "On: ") + wifi.isWifiEnabled + "\n" +
                tr("연결: ", "Connected: ") + onWifi +
                if (onWifi && info != null) "\nSSID ${info.ssid}\n${info.rssi} dBm, ${info.linkSpeed} Mbps, ${info.frequency} MHz" else ""
        }
        refresh()
        button(tr("Wi-Fi 설정 열기", "Open Wi-Fi settings")) { startActivity(Intent(Settings.Panel.ACTION_WIFI)) }
        val results = line()
        listen(WifiManager.SCAN_RESULTS_AVAILABLE_ACTION, WifiManager.WIFI_STATE_CHANGED_ACTION) { intent ->
            if (intent.action == WifiManager.WIFI_STATE_CHANGED_ACTION) {
                refresh()
                return@listen
            }
            results.text = try {
                wifi.scanResults.sortedByDescending { it.level }.take(30).joinToString("\n") {
                    "${it.wifiSsid ?: tr("이름 없음", "No name")}  ${it.level} dBm  ${it.frequency} MHz"
                }.ifEmpty { tr("찾은 네트워크가 없어요.", "No networks found.") }
            } catch (e: SecurityException) {
                failure(e)
            }
        }
        button(tr("주변 네트워크 검색", "Scan networks"), primary = true) {
            refresh()
            @Suppress("DEPRECATION") val started = wifi.startScan()
            results.text = if (started) tr("검색하는 중…", "Scanning…")
            else tr("검색을 시작하지 못했어요(잦은 검색은 막혀요).", "Could not start scanning (frequent scans are throttled).")
        }
    }

    private fun buildNfc() {
        section("NFC")
        val nfc = NfcAdapter.getDefaultAdapter(this)
        if (nfc == null) {
            line(tr("Android NFC 어댑터가 없어요. 카드 리더의 RF는 '카드 리더' 화면에서 봐요.",
                "No Android NFC adapter. The card reader's RF is in the 'Card reader' screen."))
            return
        }
        line(tr("켜짐: ", "On: ") + nfc.isEnabled)
        val tag = line()
        button(tr("태그 읽기", "Read a tag"), primary = true) {
            if (!nfc.isEnabled) {
                tag.text = tr("NFC가 꺼져 있어요.", "NFC is off.")
                return@button
            }
            tag.text = tr("태그를 대 주세요…", "Hold a tag near the device…")
            nfcReading = true
            nfc.enableReaderMode(this, { found: Tag ->
                ui { show(tag, found) }
            }, NfcAdapter.FLAG_READER_NFC_A or NfcAdapter.FLAG_READER_NFC_B or NfcAdapter.FLAG_READER_NFC_F or
                NfcAdapter.FLAG_READER_NFC_V, null)
        }
    }

    private fun show(view: TextView, tag: Tag) {
        view.text = "ID " + tag.id.joinToString("") { "%02X".format(it) } + "\n" +
            tag.techList.joinToString(", ") { it.substringAfterLast('.') }
    }
}
