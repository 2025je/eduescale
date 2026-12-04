package pe.eduescale.mobile.routing

import android.Manifest
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.Context
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.SystemClock
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat
import androidx.work.CoroutineWorker
import androidx.work.ForegroundInfo
import androidx.work.WorkerParameters
import androidx.work.workDataOf
import dagger.hilt.EntryPoint
import dagger.hilt.InstallIn
import dagger.hilt.android.EntryPointAccessors
import dagger.hilt.components.SingletonComponent
import timber.log.Timber
import java.io.IOException

@EntryPoint
@InstallIn(SingletonComponent::class)
interface RoadDownloadWorkerEntryPoint {
    fun roadRouting(): RoadRoutingPort
}

class RoadDownloadWorker(
    context: Context,
    parameters: WorkerParameters,
) : CoroutineWorker(context, parameters) {
    override suspend fun doWork(): Result {
        val routing =
            EntryPointAccessors
                .fromApplication(applicationContext, RoadDownloadWorkerEntryPoint::class.java)
                .roadRouting()
        return try {
            setForeground(foregroundInfo(0, 0))
            var lastUpdate = 0L
            routing.download { downloaded, total ->
                val now = SystemClock.elapsedRealtime()
                if (now - lastUpdate >= PROGRESS_INTERVAL_MILLIS || downloaded == total) {
                    lastUpdate = now
                    setProgressAsync(workDataOf(DOWNLOADED to downloaded, TOTAL to total))
                    if (
                        Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU ||
                        ContextCompat.checkSelfPermission(
                            applicationContext,
                            Manifest.permission.POST_NOTIFICATIONS,
                        ) == PackageManager.PERMISSION_GRANTED
                    ) {
                        notificationManager.notify(NOTIFICATION_ID, notification(downloaded, total))
                    }
                }
            }
            Result.success()
        } catch (error: IOException) {
            failure(error, "No se pudieron descargar las carreteras.")
        } catch (error: SecurityException) {
            failure(error, "Android no permitió descargar las carreteras.")
        } catch (error: IllegalStateException) {
            failure(error, "No se pudo iniciar la descarga en segundo plano.")
        }
    }

    private fun failure(
        error: Exception,
        fallback: String,
    ): Result {
        Timber.e(error, fallback)
        return Result.failure(workDataOf(ERROR to (error.message ?: fallback)))
    }

    private val notificationManager: NotificationManager
        get() = applicationContext.getSystemService(NotificationManager::class.java)

    private fun foregroundInfo(
        downloaded: Long,
        total: Long,
    ): ForegroundInfo {
        notificationManager.createNotificationChannel(
            NotificationChannel(CHANNEL_ID, "Descarga de carreteras", NotificationManager.IMPORTANCE_LOW),
        )
        return ForegroundInfo(
            NOTIFICATION_ID,
            notification(downloaded, total),
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC else 0,
        )
    }

    private fun notification(
        downloaded: Long,
        total: Long,
    ): Notification =
        NotificationCompat
            .Builder(applicationContext, CHANNEL_ID)
            .setSmallIcon(android.R.drawable.stat_sys_download)
            .setContentTitle("Descargando carreteras")
            .setContentText("EduEscale está preparando los datos de rutas.")
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .setProgress(
                PERCENT_MAX,
                if (total > 0) ((downloaded * PERCENT_MAX / total).coerceIn(0, PERCENT_MAX.toLong())).toInt() else 0,
                total <= 0,
            ).build()

    companion object {
        const val DOWNLOADED = "downloaded"
        const val TOTAL = "total"
        const val ERROR = "error"
        private const val CHANNEL_ID = "road_downloads"
        private const val NOTIFICATION_ID = 2071
        private const val PROGRESS_INTERVAL_MILLIS = 500L
        private const val PERCENT_MAX = 100
    }
}
