package kr.npay.connect.hwtest

import android.Manifest
import android.media.AudioAttributes
import android.media.AudioDeviceInfo
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioRecord
import android.media.AudioTrack
import android.media.MediaRecorder
import kotlin.math.PI
import kotlin.math.log10
import kotlin.math.max
import kotlin.math.sin
import kotlin.math.sqrt

/** 마이크 레벨, 녹음 뒤 스피커 재생, 1kHz 톤. 재생은 소리가 난다. */
class AudioActivity : TestActivity() {
    override val checkId get() = intent.getStringExtra(EXTRA_CHECK) ?: "mic"
    override val permissions get() = if (checkId == "mic") arrayOf(Manifest.permission.RECORD_AUDIO) else emptyArray()

    private val rate = 16000
    @Volatile private var metering = false
    @Volatile private var recorded: ShortArray? = null

    override fun build() {
        clear()
        val audio = getSystemService(AudioManager::class.java)
        val mic = checkId == "mic"
        section(if (mic) tr("입력 장치", "Input devices") else tr("출력 장치", "Output devices"))
        val devices = audio.getDevices(if (mic) AudioManager.GET_DEVICES_INPUTS else AudioManager.GET_DEVICES_OUTPUTS)
        line(devices.joinToString("\n") { typeName(it.type) + " (" + it.productName + ")" }
            .ifEmpty { tr("찾은 장치가 없어요.", "No devices found.") })
        if (mic) buildMicrophone() else buildSpeaker()
    }

    private fun buildMicrophone() {
        section(tr("마이크 레벨", "Microphone level"))
        if (!granted(Manifest.permission.RECORD_AUDIO)) {
            line(tr("마이크 권한이 없어요.", "No microphone permission."))
            return
        }
        note(tr("말하거나 손뼉을 쳐서 숫자가 올라가는지 봐요.", "Speak or clap and watch the number rise."))
        val level = readout("-")
        val bar = meter()
        button(tr("측정 시작 / 멈춤", "Start / stop measuring"), primary = true) {
            if (metering) metering = false else startMeter(level, bar)
        }

        section(tr("녹음 뒤 재생", "Record and play back"))
        val status = line(tr("5초 녹음한 뒤 스피커로 재생해요. 소리가 나요.",
            "Records 5 seconds, then plays it on the speaker. This makes sound."))
        button(tr("녹음 (5초)", "Record (5 s)")) {
            metering = false
            status.text = tr("녹음하는 중…", "Recording…")
            background({
                val data = record(5)
                recorded = data
                tr("녹음했어요. 최대 ", "Recorded. Peak ") + "%.1f dBFS".format(peakDb(data))
            }) { status.text = it }
        }
        button(tr("재생", "Play")) {
            val data = recorded
            if (data == null) {
                status.text = tr("먼저 녹음해 주세요.", "Record first.")
            } else {
                background({ play(data); tr("재생했어요.", "Played.") }) { status.text = it }
            }
        }

    }

    private fun buildSpeaker() {
        section(tr("스피커 톤", "Speaker tone"))
        val tone = line(tr("1kHz 소리를 1초 동안 내요.", "Plays a 1 kHz tone for 1 second."))
        button(tr("톤 재생", "Play tone")) {
            background({
                play(ShortArray(rate) { (sin(2 * PI * 1000 * it / rate) * 12000).toInt().toShort() })
                tr("재생했어요.", "Played.")
            }) { tone.text = it }
        }
    }

    override fun onPause() {
        metering = false
        super.onPause()
    }

    private fun newRecord(): AudioRecord {
        val minimum = AudioRecord.getMinBufferSize(rate, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
        val record = AudioRecord(MediaRecorder.AudioSource.MIC, rate, AudioFormat.CHANNEL_IN_MONO,
            AudioFormat.ENCODING_PCM_16BIT, max(minimum, rate / 5 * 2) * 2)
        if (record.state != AudioRecord.STATE_INITIALIZED) {
            record.release()
            throw IllegalStateException(tr("마이크를 열지 못했어요.", "Could not open the microphone."))
        }
        return record
    }

    private fun startMeter(level: android.widget.TextView, bar: android.widget.ProgressBar) {
        metering = true
        worker.execute {
            try {
                val record = newRecord()
                val chunk = ShortArray(rate / 10)
                record.startRecording()
                try {
                    while (metering) {
                        val n = record.read(chunk, 0, chunk.size)
                        if (n <= 0) continue
                        val db = rmsDb(chunk, n)
                        ui {
                            level.text = "%.1f dBFS".format(db)
                            bar.progress = ((db + 90) / 90 * 100).toInt().coerceIn(0, 100)
                        }
                    }
                } finally {
                    record.stop()
                    record.release()
                }
            } catch (e: Exception) {
                metering = false
                ui { level.text = failure(e) }
            }
        }
    }

    private fun record(seconds: Int): ShortArray {
        val data = ShortArray(rate * seconds)
        val record = newRecord()
        record.startRecording()
        try {
            var done = 0
            while (done < data.size) {
                val n = record.read(data, done, data.size - done)
                if (n <= 0) throw IllegalStateException("AudioRecord.read $n")
                done += n
            }
        } finally {
            record.stop()
            record.release()
        }
        return data
    }

    private fun play(data: ShortArray) {
        val track = AudioTrack.Builder()
            .setAudioAttributes(AudioAttributes.Builder()
                .setUsage(AudioAttributes.USAGE_MEDIA)
                .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                .build())
            .setAudioFormat(AudioFormat.Builder()
                .setSampleRate(rate)
                .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                .setChannelMask(AudioFormat.CHANNEL_OUT_MONO)
                .build())
            .setTransferMode(AudioTrack.MODE_STATIC)
            .setBufferSizeInBytes(data.size * 2)
            .build()
        try {
            track.write(data, 0, data.size)
            track.play()
            Thread.sleep(data.size * 1000L / rate + 200)
            track.stop()
        } finally {
            track.release()
        }
    }

    private fun rmsDb(data: ShortArray, n: Int): Double {
        var sum = 0.0
        for (i in 0 until n) sum += data[i].toDouble() * data[i]
        val rms = sqrt(sum / n) / Short.MAX_VALUE
        return if (rms > 0) 20 * log10(rms) else -90.0
    }

    private fun peakDb(data: ShortArray): Double {
        val peak = data.maxOfOrNull { kotlin.math.abs(it.toInt()) } ?: 0
        return if (peak > 0) 20 * log10(peak.toDouble() / Short.MAX_VALUE) else -90.0
    }

    private fun typeName(type: Int): String = when (type) {
        AudioDeviceInfo.TYPE_BUILTIN_MIC -> tr("내장 마이크", "Built-in microphone")
        AudioDeviceInfo.TYPE_BUILTIN_SPEAKER -> tr("내장 스피커", "Built-in speaker")
        AudioDeviceInfo.TYPE_BUILTIN_EARPIECE -> tr("수화부", "Earpiece")
        AudioDeviceInfo.TYPE_WIRED_HEADSET -> tr("유선 헤드셋", "Wired headset")
        AudioDeviceInfo.TYPE_WIRED_HEADPHONES -> tr("유선 헤드폰", "Wired headphones")
        AudioDeviceInfo.TYPE_USB_DEVICE, AudioDeviceInfo.TYPE_USB_HEADSET -> "USB"
        AudioDeviceInfo.TYPE_BLUETOOTH_A2DP -> "Bluetooth A2DP"
        AudioDeviceInfo.TYPE_BLUETOOTH_SCO -> "Bluetooth SCO"
        AudioDeviceInfo.TYPE_TELEPHONY -> tr("통화", "Telephony")
        AudioDeviceInfo.TYPE_REMOTE_SUBMIX -> "Remote submix"
        else -> "type $type"
    }
}
