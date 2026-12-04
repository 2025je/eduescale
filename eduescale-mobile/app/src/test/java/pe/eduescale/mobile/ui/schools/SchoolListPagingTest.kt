package pe.eduescale.mobile.ui.schools

import androidx.paging.PagingSource
import androidx.room.Room
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35])
class SchoolListPagingTest {
    @Test
    fun pagesFollowTheIndexedGlobalOrderAndExcludeOtherGenerations() =
        runBlocking {
            val database =
                Room
                    .inMemoryDatabaseBuilder(
                        RuntimeEnvironment.getApplication(),
                        SchoolListDatabase::class.java,
                    ).build()
            try {
                val dao = database.index()
                dao.insert((0 until 70).map { SchoolListIndex("current", it, 1000 - it) })
                dao.insert(listOf(SchoolListIndex("old", 0, 9999)))
                val source = dao.pages("current")
                val first =
                    source.load(PagingSource.LoadParams.Refresh(key = null, loadSize = 10, placeholdersEnabled = false))
                        as PagingSource.LoadResult.Page<Int, SchoolListIndex>
                assertEquals((1000 downTo 991).toList(), first.data.map { it.schoolId })
                val second =
                    source.load(
                        PagingSource.LoadParams.Append(
                            key = first.nextKey!!,
                            loadSize = 10,
                            placeholdersEnabled = false,
                        ),
                    ) as PagingSource.LoadResult.Page<Int, SchoolListIndex>
                assertEquals((990 downTo 981).toList(), second.data.map { it.schoolId })
            } finally {
                database.close()
            }
        }
}
