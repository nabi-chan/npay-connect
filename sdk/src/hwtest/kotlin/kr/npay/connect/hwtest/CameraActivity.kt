package kr.npay.connect.hwtest

import android.Manifest
import android.graphics.SurfaceTexture
import android.hardware.camera2.CameraCaptureSession
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraDevice
import android.hardware.camera2.CameraManager
import android.hardware.camera2.params.OutputConfiguration
import android.hardware.camera2.params.SessionConfiguration
import android.util.Size
import android.view.Surface
import android.view.TextureView
import android.widget.LinearLayout

/** 카메라마다 미리보기를 띄운다. */
class CameraActivity : TestActivity() {
    override val checkId = "camera"
    override val permissions = arrayOf(Manifest.permission.CAMERA)

    private var device: CameraDevice? = null
    private var session: CameraCaptureSession? = null
    private var preview: TextureView? = null
    private var status: android.widget.TextView? = null

    override fun build() {
        clear()
        if (!granted(Manifest.permission.CAMERA)) {
            line(tr("카메라 권한이 없어요.", "No camera permission."))
            return
        }
        val cameras = getSystemService(CameraManager::class.java)
        val ids = try {
            cameras.cameraIdList.toList()
        } catch (e: Exception) {
            line(failure(e))
            return
        }
        section(tr("미리보기", "Preview"))
        if (ids.isEmpty()) {
            line(tr("이 기기에는 카메라가 없어요.", "This device reports no cameras."))
            return
        }
        status = line(tr("카메라를 골라 주세요.", "Choose a camera."))
        for (id in ids) {
            val facing = when (cameras.getCameraCharacteristics(id).get(CameraCharacteristics.LENS_FACING)) {
                CameraCharacteristics.LENS_FACING_FRONT -> tr("앞", "front")
                CameraCharacteristics.LENS_FACING_BACK -> tr("뒤", "back")
                CameraCharacteristics.LENS_FACING_EXTERNAL -> tr("외부", "external")
                else -> "-"
            }
            button(tr("카메라 ", "Camera ") + "$id ($facing)") { open(cameras, id) }
        }
        preview = TextureView(this).also {
            add(it, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, dp(360)).apply { topMargin = dp(12) })
        }
    }

    override fun onPause() {
        close()
        super.onPause()
    }

    private fun close() {
        session?.close()
        session = null
        device?.close()
        device = null
    }

    private fun open(cameras: CameraManager, id: String) {
        close()
        val view = preview ?: return
        if (!view.isAvailable) {
            view.surfaceTextureListener = object : TextureView.SurfaceTextureListener {
                override fun onSurfaceTextureAvailable(texture: SurfaceTexture, width: Int, height: Int) = open(cameras, id)
                override fun onSurfaceTextureSizeChanged(texture: SurfaceTexture, width: Int, height: Int) {}
                override fun onSurfaceTextureDestroyed(texture: SurfaceTexture) = true
                override fun onSurfaceTextureUpdated(texture: SurfaceTexture) {}
            }
            return
        }
        status?.text = tr("카메라 $id 를 여는 중…", "Opening camera $id…")
        try {
            cameras.openCamera(id, mainExecutor, object : CameraDevice.StateCallback() {
                override fun onOpened(camera: CameraDevice) {
                    device = camera
                    start(cameras, camera, view)
                }

                override fun onDisconnected(camera: CameraDevice) = camera.close()

                override fun onError(camera: CameraDevice, error: Int) {
                    camera.close()
                    status?.text = tr("카메라 오류 ", "Camera error ") + error
                }
            })
        } catch (e: Exception) {
            status?.text = failure(e)
        }
    }

    private fun start(cameras: CameraManager, camera: CameraDevice, view: TextureView) {
        val map = cameras.getCameraCharacteristics(camera.id).get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP)
        val sizes = map?.getOutputSizes(SurfaceTexture::class.java)?.toList().orEmpty()
        val size = sizes.filter { it.width <= 1280 && it.height <= 720 }.maxByOrNull { it.width * it.height }
            ?: sizes.minByOrNull { it.width * it.height } ?: Size(640, 480)
        val texture = view.surfaceTexture ?: return
        texture.setDefaultBufferSize(size.width, size.height)
        val surface = Surface(texture)
        val request = camera.createCaptureRequest(CameraDevice.TEMPLATE_PREVIEW).apply { addTarget(surface) }.build()
        camera.createCaptureSession(SessionConfiguration(SessionConfiguration.SESSION_REGULAR,
            listOf(OutputConfiguration(surface)), mainExecutor, object : CameraCaptureSession.StateCallback() {
                override fun onConfigured(s: CameraCaptureSession) {
                    session = s
                    s.setRepeatingRequest(request, null, main)
                    status?.text = tr("카메라 ", "Camera ") + camera.id + ", ${size.width}×${size.height}"
                }

                override fun onConfigureFailed(s: CameraCaptureSession) {
                    status?.text = tr("미리보기를 시작하지 못했어요.", "Could not start the preview.")
                }
            }))
    }
}
