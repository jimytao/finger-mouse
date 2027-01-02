package fingermouse.android

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.graphics.Bitmap
import android.graphics.Matrix
import android.media.AudioManager
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.util.Log
import android.util.Size
import android.view.KeyEvent
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.resolutionselector.ResolutionSelector
import androidx.camera.core.resolutionselector.ResolutionStrategy
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import androidx.lifecycle.LifecycleService
import com.google.mediapipe.framework.image.BitmapImageBuilder
import com.google.mediapipe.framework.image.MPImage
import com.google.mediapipe.tasks.core.BaseOptions
import com.google.mediapipe.tasks.vision.core.RunningMode
import com.google.mediapipe.tasks.vision.handlandmarker.HandLandmarker
import com.google.mediapipe.tasks.vision.handlandmarker.HandLandmarkerResult
import fingermouse.Controller
import fingermouse.Detection
import fingermouse.Global
import fingermouse.Media
import fingermouse.Output
import fingermouse.SCENE_OTHER
import fingermouse.Tracker
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors
import kotlin.math.max

/**
 * 开着前置摄像头，每帧用 MediaPipe 找手，交给手势识别，再把手势变成滑动和切歌。
 * 必须在 App 打开时启动（安卓规定），之后切到别的 App 也一直在运行，通知栏里有它。
 */
class HandService : LifecycleService(), Output {
    private val main = Handler(Looper.getMainLooper())
    private val worker: ExecutorService = Executors.newSingleThreadExecutor()
    private val tracker = Tracker()
    private lateinit var controller: Controller
    private var landmarker: HandLandmarker? = null
    private var begin = 0L
    private var lastStamp = 0L
    private var active = false
    private var shown = false

    override fun onCreate() {
        super.onCreate()
        running = true
        notify("待机：张开手掌停一下开始")
        val screen = resources.displayMetrics
        val touch = TouchService.instance
        controller = Controller(this, touch?.width ?: screen.widthPixels.toDouble(), touch?.height ?: screen.heightPixels.toDouble())
        begin = SystemClock.uptimeMillis()
        try {
            landmarker = HandLandmarker.createFromOptions(this, HandLandmarker.HandLandmarkerOptions.builder()
                .setBaseOptions(BaseOptions.builder().setModelAssetPath("hand_landmarker.task").build())
                .setRunningMode(RunningMode.LIVE_STREAM)
                .setNumHands(2)                        // 双手缩放要看两只手
                .setResultListener { result, image -> onHands(result, image) }
                .setErrorListener { e -> Log.e(TAG, "MediaPipe", e) }
                .build())
        } catch (e: Exception) {
            Log.e(TAG, "加载手部模型失败", e)
            notify("加载手部模型失败：${e.message}")
            return
        }
        val future = ProcessCameraProvider.getInstance(this)
        future.addListener({ bindCamera(future.get()) }, ContextCompat.getMainExecutor(this))
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        super.onStartCommand(intent, flags, startId)
        if (intent?.action == ACTION_STOP) stopSelf()
        return START_NOT_STICKY
    }

    override fun onDestroy() {
        running = false
        controller.end()
        TouchService.instance?.pointer(0.0, 0.0, false)
        worker.shutdown()
        landmarker?.close()
        super.onDestroy()
    }

    private fun bindCamera(provider: ProcessCameraProvider) {
        val analysis = ImageAnalysis.Builder()
            .setResolutionSelector(ResolutionSelector.Builder().setResolutionStrategy(
                ResolutionStrategy(Size(640, 480), ResolutionStrategy.FALLBACK_RULE_CLOSEST_HIGHER_THEN_LOWER)).build())
            .setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST)
            .setOutputImageFormat(ImageAnalysis.OUTPUT_IMAGE_FORMAT_RGBA_8888)
            .build()
        analysis.setAnalyzer(worker) { image ->
            try {
                val bitmap = image.toBitmap()
                // 转正，再左右镜像：和电脑版一样，画面里的左右就是用户自己的左右
                val m = Matrix().apply {
                    postRotate(image.imageInfo.rotationDegrees.toFloat())
                    postScale(-1f, 1f)
                }
                val frame = Bitmap.createBitmap(bitmap, 0, 0, bitmap.width, bitmap.height, m, true)
                val stamp = max(SystemClock.uptimeMillis(), lastStamp + 1)
                lastStamp = stamp
                landmarker?.detectAsync(BitmapImageBuilder(frame).build(), stamp)
            } catch (e: Exception) {
                Log.e(TAG, "处理画面出错", e)
            } finally {
                image.close()
            }
        }
        try {
            provider.unbindAll()
            provider.bindToLifecycle(this, CameraSelector.DEFAULT_FRONT_CAMERA, analysis)
        } catch (e: Exception) {
            Log.e(TAG, "打不开前置摄像头", e)
            notify("打不开前置摄像头：${e.message}")
        }
    }

    /** MediaPipe 的线程里调用。坐标换算成长边 640 像素的画面，和电脑版一样，阈值才能通用。 */
    private fun onHands(result: HandLandmarkerResult, image: MPImage) {
        val scale = 640.0 / max(image.width, image.height)
        val w = image.width * scale
        val h = image.height * scale
        val dets = result.landmarks().indices.map { i ->
            val lm = result.landmarks()[i]
            val world = result.worldLandmarks()[i]
            val side = result.handedness()[i][0]
            Detection(
                if (side.categoryName() == "Right") "Left" else "Right",     // 画面镜像过，左右对调
                side.score().toDouble(),
                Array(21) { doubleArrayOf(lm[it].x() * w, lm[it].y() * h) },
                Array(21) { doubleArrayOf(world[it].x().toDouble(), world[it].y().toDouble(), world[it].z().toDouble()) })
        }
        val t = (result.timestampMs() - begin) / 1000.0
        main.post {
            if (!running) return@post
            controller.handle(t, tracker.update(t, dets).flatMap { it.events })
        }
    }

    // ---- Output：真的去操作手机 ----
    override fun dragBegin() {
        val touch = TouchService.instance
        if (touch == null) notify("无障碍服务没打开，滑不了屏幕") else touch.dragBegin()
    }

    override fun dragBy(dx: Double, dy: Double) {
        TouchService.instance?.dragBy(dx, dy)
    }

    override fun dragEnd() {
        TouchService.instance?.dragEnd()
    }

    override fun media(key: Media) {
        val code = when (key) {
            Media.NEXT -> KeyEvent.KEYCODE_MEDIA_NEXT
            Media.PREVIOUS -> KeyEvent.KEYCODE_MEDIA_PREVIOUS
            Media.PLAY_PAUSE -> KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE
        }
        val audio = getSystemService(Context.AUDIO_SERVICE) as AudioManager
        audio.dispatchMediaKeyEvent(KeyEvent(KeyEvent.ACTION_DOWN, code))
        audio.dispatchMediaKeyEvent(KeyEvent(KeyEvent.ACTION_UP, code))
    }

    override fun status(active: Boolean) {
        this.active = active
        notify(if (active) "识别中：食指移光标，拇指按一下点击，捏住拖动滑屏，握拳停止" else "待机：张开手掌停一下开始")
    }

    override fun pointer(x: Double, y: Double, visible: Boolean) {
        TouchService.instance?.pointer(x, y, visible)
    }

    override fun tap(x: Double, y: Double) {
        TouchService.instance?.tap(x, y)
    }

    override fun pinch(x: Double, y: Double, steps: Int) {
        TouchService.instance?.pinch(x, y, steps)
    }

    override fun global(action: Global) {
        TouchService.instance?.global(action)
    }

    override fun voice() {
        TouchService.instance?.voice()
    }

    override fun scene(): String = TouchService.instance?.scene() ?: SCENE_OTHER

    private fun notify(text: String) {
        val nm = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        if (Build.VERSION.SDK_INT >= 26) {
            nm.createNotificationChannel(NotificationChannel(CHANNEL, "手势识别", NotificationManager.IMPORTANCE_LOW))
        }
        val stop = PendingIntent.getService(this, 0, Intent(this, HandService::class.java).setAction(ACTION_STOP),
            PendingIntent.FLAG_IMMUTABLE)
        val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        val n: Notification = NotificationCompat.Builder(this, CHANNEL)
            .setSmallIcon(android.R.drawable.ic_menu_camera)
            .setContentTitle("Finger Mouse")
            .setContentText(text)
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .setContentIntent(open)
            .addAction(0, "停止", stop)
            .build()
        if (shown) {
            nm.notify(1, n)          // 已经在前台了，只换文字。不再调 startForeground，在后台调会被安卓拒绝
        } else {
            val type = if (Build.VERSION.SDK_INT >= 30) ServiceInfo.FOREGROUND_SERVICE_TYPE_CAMERA else 0
            ServiceCompat.startForeground(this, 1, n, type)
            shown = true
        }
    }

    companion object {
        const val TAG = "FingerMouse"
        const val CHANNEL = "hands"
        const val ACTION_STOP = "fingermouse.STOP"

        @Volatile
        var running = false
            private set
    }
}
