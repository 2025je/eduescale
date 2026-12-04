package pe.eduescale.mobile.data

import androidx.paging.PagingSource
import androidx.room.Room
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.annotation.Config
import pe.eduescale.mobile.activity.ActivityHistoryRecord

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35])
class ActivityHistoryPagingTest {
    @Test
    fun pagesInterleavedCommentsAndRemindersInGlobalTimestampOrder() =
        runBlocking {
            val database =
                Room
                    .inMemoryDatabaseBuilder(
                        RuntimeEnvironment.getApplication(),
                        SchoolActivityDatabase::class.java,
                    ).build()
            try {
                val dao = database.schoolActivityDao()
                repeat(30) { index ->
                    dao.insertComment(SchoolCommentEntity("c$index", "school", "Nota", index.toLong(), 100L + index))
                    dao.insertReminder(SchoolReminderEntity("r$index", "school", "Colegio", "Alarma", 200L + index))
                }
                val source = dao.historyPagingSource()
                val first =
                    source.load(PagingSource.LoadParams.Refresh(key = null, loadSize = 10, placeholdersEnabled = false))
                        as PagingSource.LoadResult.Page<Int, ActivityHistoryRecord>
                assertEquals(10, first.data.size)
                assertEquals((229L downTo 220L).toList(), first.data.map { it.sortTimestamp })
                assertNotNull(first.nextKey)
                val second =
                    source.load(
                        PagingSource.LoadParams.Append(
                            key = first.nextKey!!,
                            loadSize = 10,
                            placeholdersEnabled = false,
                        ),
                    ) as PagingSource.LoadResult.Page<Int, ActivityHistoryRecord>
                assertEquals((219L downTo 210L).toList(), second.data.map { it.sortTimestamp })
                val all =
                    dao.historyPagingSource().load(
                        PagingSource.LoadParams.Refresh(key = null, loadSize = 60, placeholdersEnabled = false),
                    ) as PagingSource.LoadResult.Page<Int, ActivityHistoryRecord>
                assertEquals(60, all.data.size)
                assertEquals(
                    (229L downTo 200L).toList() + (129L downTo 100L).toList(),
                    all.data.map { it.sortTimestamp },
                )
            } finally {
                database.close()
            }
        }
}
