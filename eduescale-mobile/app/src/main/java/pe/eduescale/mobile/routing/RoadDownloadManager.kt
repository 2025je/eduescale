package pe.eduescale.mobile.routing

import android.content.Context
import androidx.work.ExistingWorkPolicy
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkInfo
import androidx.work.WorkManager
import androidx.work.await
import dagger.hilt.android.qualifiers.ApplicationContext
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.map
import javax.inject.Inject
import javax.inject.Singleton

data class RoadDownloadStatus(
    val running: Boolean = false,
    val downloadedBytes: Long = 0,
    val totalBytes: Long = 0,
    val completed: Boolean = false,
    val error: String? = null,
)

interface RoadDownloadManager {
    val status: Flow<RoadDownloadStatus>

    suspend fun enqueue()
}

@Singleton
class WorkManagerRoadDownloadManager
    @Inject
    constructor(
        @ApplicationContext context: Context,
    ) : RoadDownloadManager {
        private val manager = WorkManager.getInstance(context)

        override val status: Flow<RoadDownloadStatus> =
            manager.getWorkInfosForUniqueWorkFlow(WORK_NAME).map { work ->
                val info = work.firstOrNull { !it.state.isFinished } ?: work.lastOrNull()
                info?.toRoadDownloadStatus() ?: RoadDownloadStatus()
            }

        override suspend fun enqueue() {
            manager
                .enqueueUniqueWork(
                    WORK_NAME,
                    ExistingWorkPolicy.KEEP,
                    OneTimeWorkRequestBuilder<RoadDownloadWorker>().build(),
                ).await()
        }

        private companion object {
            const val WORK_NAME = "road-data-download"
        }
    }

private fun WorkInfo.toRoadDownloadStatus() =
    RoadDownloadStatus(
        running = !state.isFinished,
        downloadedBytes = progress.getLong(RoadDownloadWorker.DOWNLOADED, 0),
        totalBytes = progress.getLong(RoadDownloadWorker.TOTAL, 0),
        completed = state == WorkInfo.State.SUCCEEDED,
        error =
            if (state == WorkInfo.State.FAILED) {
                outputData.getString(RoadDownloadWorker.ERROR) ?: "No se pudieron descargar las carreteras."
            } else {
                null
            },
    )
