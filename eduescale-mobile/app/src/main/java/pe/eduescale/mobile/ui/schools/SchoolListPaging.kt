package pe.eduescale.mobile.ui.schools

import android.content.Context
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import androidx.paging.Pager
import androidx.paging.PagingConfig
import androidx.paging.PagingData
import androidx.paging.PagingSource
import androidx.paging.cachedIn
import androidx.paging.map
import androidx.room.Dao
import androidx.room.Database
import androidx.room.Entity
import androidx.room.Insert
import androidx.room.Query
import androidx.room.Room
import androidx.room.RoomDatabase
import androidx.room.withTransaction
import dagger.hilt.android.lifecycle.HiltViewModel
import dagger.hilt.android.qualifiers.ApplicationContext
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.flatMapLatest
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.update
import pe.eduescale.mobile.data.SchoolRecord
import timber.log.Timber
import java.util.UUID
import javax.inject.Inject
import javax.inject.Singleton

@Entity(tableName = "school_list_index", primaryKeys = ["generation", "position"])
internal data class SchoolListIndex(
    val generation: String,
    val position: Int,
    val schoolId: Int,
)

@Dao
internal interface SchoolListIndexDao {
    @Query("SELECT * FROM school_list_index WHERE generation = :generation ORDER BY position")
    fun pages(generation: String): PagingSource<Int, SchoolListIndex>

    @Query("DELETE FROM school_list_index")
    suspend fun clear()

    @Insert
    suspend fun insert(entries: List<SchoolListIndex>)
}

@Database(entities = [SchoolListIndex::class], version = 1, exportSchema = false)
internal abstract class SchoolListDatabase : RoomDatabase() {
    abstract fun index(): SchoolListIndexDao
}

@Singleton
class SchoolListPageStore
    @Inject
    constructor(
        @ApplicationContext context: Context,
    ) {
        private val database =
            Room.databaseBuilder(context, SchoolListDatabase::class.java, "school-list-cache.db").build()

        internal suspend fun replace(
            generation: String,
            schools: List<SchoolRecord>,
        ) {
            database.withTransaction {
                val dao = database.index()
                dao.clear()
                schools.chunked(INDEX_BATCH_SIZE).forEachIndexed { batch, records ->
                    dao.insert(
                        records.mapIndexed { index, school ->
                            SchoolListIndex(generation, batch * INDEX_BATCH_SIZE + index, school.id)
                        },
                    )
                }
            }
        }

        internal fun pages(generation: String) = database.index().pages(generation)

        private companion object {
            const val INDEX_BATCH_SIZE = 500
        }
    }

private data class SchoolListSnapshot(
    val generation: String,
    val schoolsById: Map<Int, SchoolRecord>,
)

data class SchoolListPagingState(
    val loading: Boolean = false,
    val error: String? = null,
)

@HiltViewModel
@OptIn(ExperimentalCoroutinesApi::class)
class SchoolListPagingViewModel
    @Inject
    constructor(
        private val store: SchoolListPageStore,
    ) : ViewModel() {
        private val snapshot = MutableStateFlow<SchoolListSnapshot?>(null)
        private val mutableState = MutableStateFlow(SchoolListPagingState())
        val state = mutableState.asStateFlow()
        val pages =
            snapshot
                .flatMapLatest { current ->
                    if (current == null) {
                        flowOf(PagingData.empty())
                    } else {
                        Pager(PagingConfig(pageSize = 40, enablePlaceholders = false)) {
                            store.pages(current.generation)
                        }.flow.map { data ->
                            data.map { index ->
                                checkNotNull(current.schoolsById[index.schoolId]) {
                                    "El índice de colegios no corresponde a los datos importados."
                                }
                            }
                        }
                    }
                }.cachedIn(viewModelScope)

        suspend fun update(schools: List<SchoolRecord>) {
            mutableState.update { it.copy(loading = true, error = null) }
            try {
                val generation = UUID.randomUUID().toString()
                store.replace(generation, schools)
                snapshot.value = SchoolListSnapshot(generation, schools.associateBy(SchoolRecord::id))
                mutableState.update { it.copy(loading = false) }
            } catch (error: android.database.sqlite.SQLiteException) {
                Timber.e(error, "No se pudo preparar la lista de colegios.")
                mutableState.update {
                    it.copy(loading = false, error = "No se pudo preparar la lista de colegios.")
                }
            }
        }
    }
