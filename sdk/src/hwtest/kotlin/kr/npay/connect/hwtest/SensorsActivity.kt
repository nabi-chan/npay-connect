package kr.npay.connect.hwtest

import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import android.os.SystemClock
import android.view.View
import android.widget.TextView
import kotlin.math.roundToInt

/**
 * 값을 보내는 센서마다 이름, 종류, 확인 방법, 실시간 값을 보여 준다.
 * 값이 한 번도 들어오지 않는 센서(한 번만 알리는 센서 포함)는 보이지 않는다. 처음 값이 오면 그때 나타난다.
 */
class SensorsActivity : TestActivity(), SensorEventListener {
    override val checkId = "sensors"

    private class Row(val panel: View, val value: TextView)

    private lateinit var sensors: SensorManager
    private val rows = HashMap<Sensor, Row>()
    private val shown = HashMap<Sensor, Long>()
    private var waiting: TextView? = null
    private var compass: Row? = null
    private var gravity: FloatArray? = null
    private var magnetic: FloatArray? = null

    override fun build() {
        clear()
        rows.clear()
        sensors = getSystemService(SensorManager::class.java)
        val live = sensors.getSensorList(Sensor.TYPE_ALL)
            .filter { it.reportingMode != Sensor.REPORTING_MODE_ONE_SHOT }
            .sortedBy { it.type }
        section(tr("센서", "Sensors"))
        waiting = line(if (live.isEmpty()) tr("이 기기에는 값을 보내는 센서가 없어요.", "This device has no sensors that report values.")
                       else tr("센서 값을 기다리는 중이에요. 값이 들어온 센서만 아래에 나와요.",
                               "Waiting for sensor values. Only sensors that report appear below."))
        if (sensors.getDefaultSensor(Sensor.TYPE_ACCELEROMETER) != null &&
            sensors.getDefaultSensor(Sensor.TYPE_MAGNETIC_FIELD) != null) {
            compass = hidden(tr("나침반", "Compass"), tr("가속도와 자기장으로 계산한 방위", "Heading from the accelerometer and magnetic field"),
                tr("기기를 평평하게 들고 천천히 한 바퀴 돌려요. 방위가 0°에서 359°까지 고르게 바뀌면 정상이에요.",
                   "Hold the device flat and turn it slowly once. The heading should change smoothly from 0° to 359°."))
        }
        for (sensor in live) {
            rows[sensor] = hidden(sensor.name, "${typeName(sensor.type)}, ${sensor.vendor}", guide(sensor.type))
        }
        register()
    }

    /** 숨긴 패널 하나: 제목(센서 이름), 종류, 확인 방법, 값. 처음 값이 오면 보인다. */
    private fun hidden(title: String, kind: String, how: String): Row {
        val heading = section(title)
        note(kind)
        line(how)
        val value = readout("")
        val panel = heading.parent as View
        panel.visibility = View.GONE
        return Row(panel, value)
    }

    override fun onResume() {
        super.onResume()
        if (rows.isNotEmpty()) register()
    }

    override fun onPause() {
        if (::sensors.isInitialized) sensors.unregisterListener(this)
        super.onPause()
    }

    private fun register() {
        for (sensor in rows.keys) sensors.registerListener(this, sensor, SensorManager.SENSOR_DELAY_UI)
    }

    override fun onSensorChanged(event: SensorEvent) {
        when (event.sensor.type) {
            Sensor.TYPE_ACCELEROMETER -> gravity = event.values.clone()
            Sensor.TYPE_MAGNETIC_FIELD -> magnetic = event.values.clone()
        }
        val now = SystemClock.elapsedRealtime()
        if (now - (shown[event.sensor] ?: 0L) < 200) return
        shown[event.sensor] = now
        val row = rows[event.sensor] ?: return
        row.panel.visibility = View.VISIBLE
        waiting?.text = tr("값이 들어온 센서 ${rows.values.count { it.panel.visibility == View.VISIBLE }}개",
                           "${rows.values.count { it.panel.visibility == View.VISIBLE }} sensors reporting")
        row.value.text = format(event)
        updateCompass()
    }

    override fun onAccuracyChanged(sensor: Sensor, accuracy: Int) {}

    private fun format(event: SensorEvent): String = when (event.sensor.type) {
        // 값이 하나인 센서는 숫자 하나만 크게
        Sensor.TYPE_LIGHT, Sensor.TYPE_PROXIMITY, Sensor.TYPE_PRESSURE, Sensor.TYPE_AMBIENT_TEMPERATURE,
        Sensor.TYPE_RELATIVE_HUMIDITY, Sensor.TYPE_STEP_COUNTER, Sensor.TYPE_HEART_RATE ->
            "%.1f %s".format(event.values[0], unit(event.sensor.type))
        else -> event.values.take(3).joinToString("  ") { "%.2f".format(it) } + " " + unit(event.sensor.type)
    }.trim()

    private fun updateCompass() {
        val row = compass ?: return
        val g = gravity ?: return
        val m = magnetic ?: return
        val rotation = FloatArray(9)
        if (!SensorManager.getRotationMatrix(rotation, null, g, m)) return
        val orientation = SensorManager.getOrientation(rotation, FloatArray(3))
        val degrees = ((Math.toDegrees(orientation[0].toDouble()) + 360) % 360).roundToInt()
        val names = listOf("N", "NE", "E", "SE", "S", "SW", "W", "NW")
        row.panel.visibility = View.VISIBLE
        row.value.text = "$degrees° ${names[((degrees + 22) % 360) / 45]}"
    }

    /** 센서 종류별로 손으로 확인하는 방법. */
    private fun guide(type: Int): String = when (type) {
        Sensor.TYPE_ACCELEROMETER, Sensor.TYPE_ACCELEROMETER_UNCALIBRATED -> tr(
            "평평한 곳에 두면 한 축이 약 9.8, 나머지는 0에 가까워요. 기기를 세우거나 눕히면 9.8이 다른 축으로 옮겨 가요.",
            "Lying flat, one axis reads about 9.8 and the others near 0. Stand the device up or tilt it and 9.8 moves to another axis.")
        Sensor.TYPE_GRAVITY -> tr("기기를 기울이면 약 9.8이 기운 방향의 축으로 옮겨 가요.",
            "Tilt the device and about 9.8 moves to the axis it tilts toward.")
        Sensor.TYPE_LINEAR_ACCELERATION -> tr("가만히 두면 0에 가깝고, 빠르게 밀거나 흔들면 값이 커져요.",
            "At rest it stays near 0. Push or shake the device quickly and the values grow.")
        Sensor.TYPE_GYROSCOPE, Sensor.TYPE_GYROSCOPE_UNCALIBRATED -> tr(
            "가만히 두면 0에 가깝고, 기기를 돌리는 동안만 돌리는 축의 값이 커져요.",
            "At rest it stays near 0. While you rotate the device, the value of that axis grows.")
        Sensor.TYPE_MAGNETIC_FIELD, Sensor.TYPE_MAGNETIC_FIELD_UNCALIBRATED -> tr(
            "기기 방향을 바꾸면 값이 바뀌어요. 자석을 가까이 대면 값이 크게 뛰어요.",
            "The values change as you turn the device. A magnet brought close makes them jump.")
        Sensor.TYPE_LIGHT -> tr("손으로 센서를 가리면 0 가까이 내려가고, 밝은 조명에 대면 올라가요.",
            "Cover the sensor with your hand and it drops near 0. Hold it toward a bright light and it rises.")
        Sensor.TYPE_PROXIMITY -> tr("화면 윗부분에 손을 대면 값이 작아지고(가까움), 떼면 커져요.",
            "Put your hand over the top of the screen and the value drops (near). Take it away and it rises.")
        Sensor.TYPE_PRESSURE -> tr("평지에서 950~1050 hPa 근처면 정상이에요. 높은 곳으로 옮기면 조금 내려가요.",
            "Around 950-1050 hPa at ground level is normal. It drops slightly when carried higher.")
        Sensor.TYPE_AMBIENT_TEMPERATURE -> tr("방 온도와 비슷한지 봐요.", "Check that it is close to the room temperature.")
        Sensor.TYPE_RELATIVE_HUMIDITY -> tr("입김을 불면 값이 올라가요.", "Breathe on it and the value rises.")
        Sensor.TYPE_ROTATION_VECTOR, Sensor.TYPE_GAME_ROTATION_VECTOR, Sensor.TYPE_GEOMAGNETIC_ROTATION_VECTOR -> tr(
            "기기를 이리저리 돌리면 값이 부드럽게 바뀌어요. 멈추면 값도 멈춰요.",
            "Turn the device around and the values change smoothly. They settle when you stop.")
        Sensor.TYPE_STEP_COUNTER -> tr("기기를 들고 몇 걸음 걸으면 숫자가 늘어요.", "Carry the device for a few steps and the count goes up.")
        Sensor.TYPE_STEP_DETECTOR -> tr("기기를 들고 걸으면 한 걸음마다 값이 와요.", "Carry the device and walk; a value arrives with each step.")
        else -> tr("기기를 움직이거나 주변을 바꿔 값이 따라 바뀌는지 봐요.",
            "Move the device or change its surroundings and check that the values follow.")
    }

    private fun unit(type: Int): String = when (type) {
        Sensor.TYPE_ACCELEROMETER, Sensor.TYPE_GRAVITY, Sensor.TYPE_LINEAR_ACCELERATION,
        Sensor.TYPE_ACCELEROMETER_UNCALIBRATED -> "m/s²"
        Sensor.TYPE_GYROSCOPE, Sensor.TYPE_GYROSCOPE_UNCALIBRATED -> "rad/s"
        Sensor.TYPE_MAGNETIC_FIELD, Sensor.TYPE_MAGNETIC_FIELD_UNCALIBRATED -> "µT"
        Sensor.TYPE_LIGHT -> "lx"
        Sensor.TYPE_PRESSURE -> "hPa"
        Sensor.TYPE_PROXIMITY -> "cm"
        Sensor.TYPE_AMBIENT_TEMPERATURE -> "°C"
        Sensor.TYPE_RELATIVE_HUMIDITY -> "%"
        Sensor.TYPE_STEP_COUNTER -> tr("걸음", "steps")
        Sensor.TYPE_HEART_RATE -> "bpm"
        else -> ""
    }

    private fun typeName(type: Int): String = when (type) {
        Sensor.TYPE_ACCELEROMETER -> tr("가속도", "Accelerometer")
        Sensor.TYPE_ACCELEROMETER_UNCALIBRATED -> tr("가속도(보정 전)", "Accelerometer (uncalibrated)")
        Sensor.TYPE_GYROSCOPE -> tr("자이로", "Gyroscope")
        Sensor.TYPE_GYROSCOPE_UNCALIBRATED -> tr("자이로(보정 전)", "Gyroscope (uncalibrated)")
        Sensor.TYPE_MAGNETIC_FIELD -> tr("자기장", "Magnetic field")
        Sensor.TYPE_MAGNETIC_FIELD_UNCALIBRATED -> tr("자기장(보정 전)", "Magnetic field (uncalibrated)")
        Sensor.TYPE_LIGHT -> tr("조도", "Light")
        Sensor.TYPE_PROXIMITY -> tr("근접", "Proximity")
        Sensor.TYPE_PRESSURE -> tr("기압", "Pressure")
        Sensor.TYPE_AMBIENT_TEMPERATURE -> tr("온도", "Temperature")
        Sensor.TYPE_RELATIVE_HUMIDITY -> tr("습도", "Humidity")
        Sensor.TYPE_GRAVITY -> tr("중력", "Gravity")
        Sensor.TYPE_LINEAR_ACCELERATION -> tr("선형 가속도", "Linear acceleration")
        Sensor.TYPE_ROTATION_VECTOR -> tr("회전 벡터", "Rotation vector")
        Sensor.TYPE_GAME_ROTATION_VECTOR -> tr("게임 회전 벡터", "Game rotation vector")
        Sensor.TYPE_GEOMAGNETIC_ROTATION_VECTOR -> tr("지자기 회전 벡터", "Geomagnetic rotation vector")
        Sensor.TYPE_STEP_COUNTER -> tr("걸음 수", "Step counter")
        Sensor.TYPE_STEP_DETECTOR -> tr("걸음 감지", "Step detector")
        else -> tr("기타 센서", "Other sensor") + " ($type)"
    }
}
