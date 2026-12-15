package pe.eduescale.mobile.routing

import android.database.sqlite.SQLiteException
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.Job
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.catch
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import org.json.JSONException
import pe.eduescale.mobile.data.SchoolCoordinates
import pe.eduescale.mobile.data.SchoolRecord
import pe.eduescale.mobile.data.distanceInMeters
import timber.log.Timber
import java.io.IOException
import javax.inject.Inject

data class RoadRoutingState(
    val supportsRoadRouting: Boolean = true,
    val available: Boolean = false,
    val storedBytes: Long = 0,
    val downloading: Boolean = false,
    val deleting: Boolean = false,
    val downloadedBytes: Long = 0,
    val totalBytes: Long = 0,
    val calculating: Boolean = false,
    val distances: Map<Int, Double?> = emptyMap(),
    val orderedSchools: List<SchoolRecord> = emptyList(),
    val inputSchools: List<SchoolRecord> = emptyList(),
    val inputOrigin: SchoolCoordinates? = null,
    val error: String? = null,
    val routeSchoolId: Int? = null,
    val routeOrigin: SchoolCoordinates? = null,
    val routeDestination: SchoolCoordinates? = null,
    val route: RoadRoute? = null,
    val routeCalculating: Boolean = false,
    val routeError: String? = null,
    val reachabilityArea: ReachabilityArea? = null,
    val areaCalculating: Boolean = false,
    val areaError: String? = null,
)

private fun downloadSchedulingError(scheduled: Boolean) =
    if (scheduled) {
        "No se pudo consultar la descarga de carreteras; vuelve a abrir la aplicación."
    } else {
        "No se pudo programar la descarga de carreteras."
    }

@HiltViewModel
class RoadRoutingViewModel
    @Inject
    constructor(
        private val routing: RoadRoutingPort,
        private val downloadManager: RoadDownloadManager,
    ) : ViewModel() {
        private val mutableState =
            MutableStateFlow(
                RoadRoutingState(
                    supportsRoadRouting = routing.supportsRoadRouting,
                    available = routing.isAvailable(),
                    storedBytes = routing.storedBytes(),
                    downloading = routing.supportsRoadRouting,
                ),
            )
        val state = mutableState.asStateFlow()
        private var calculation: Job? = null
        private var routeCalculation: Job? = null
        private var areaCalculation: Job? = null
        private var schools: List<SchoolRecord> = emptyList()
        private var origin: SchoolCoordinates? = null
        private var selectedSchool: SchoolRecord? = null
        private var selectedOrigin: SchoolCoordinates? = null
        private var enqueueing = false
        private var downloadCompleted = false

        init {
            if (routing.supportsRoadRouting) {
                viewModelScope.launch {
                    downloadManager.status
                        .catch { error ->
                            if (error !is SQLiteException && error !is IllegalStateException) throw error
                            Timber.e(error, "No se pudo consultar la descarga de carreteras.")
                            emit(
                                RoadDownloadStatus(
                                    running = true,
                                    error = "No se pudo consultar la descarga de carreteras.",
                                ),
                            )
                        }.collect { status ->
                            if (!enqueueing || status.running) {
                                updateDownloadStatus(status)
                            }
                        }
                }
            }
        }

        fun download() {
            if (!routing.supportsRoadRouting) {
                mutableState.update {
                    it.copy(error = "Las rutas por carretera solo están disponibles en EduEscale Completa.")
                }
                return
            }
            if (mutableState.value.downloading || mutableState.value.deleting) return
            enqueueing = true
            downloadCompleted = false
            mutableState.update {
                it.copy(downloading = true, downloadedBytes = 0, totalBytes = 0, error = null)
            }
            viewModelScope.launch {
                var scheduled = false
                try {
                    downloadManager.enqueue()
                    scheduled = true
                    enqueueing = false
                    updateDownloadStatus(downloadManager.status.first())
                } catch (error: SQLiteException) {
                    Timber.e(error, "No se pudo programar la descarga de carreteras.")
                    mutableState.update {
                        it.copy(
                            downloading = scheduled,
                            error = downloadSchedulingError(scheduled),
                        )
                    }
                } catch (error: SecurityException) {
                    Timber.e(error, "Android no permitió programar la descarga de carreteras.")
                    mutableState.update {
                        it.copy(
                            downloading = scheduled,
                            error =
                                if (scheduled) {
                                    downloadSchedulingError(true)
                                } else {
                                    "Android no permitió programar la descarga."
                                },
                        )
                    }
                } catch (error: IllegalStateException) {
                    Timber.e(error, "No se pudo programar la descarga de carreteras.")
                    mutableState.update {
                        it.copy(
                            downloading = scheduled,
                            error = downloadSchedulingError(scheduled),
                        )
                    }
                } finally {
                    enqueueing = false
                }
            }
        }

        private fun updateDownloadStatus(status: RoadDownloadStatus) {
            mutableState.update {
                it.copy(
                    downloading = status.running,
                    downloadedBytes = status.downloadedBytes,
                    totalBytes = status.totalBytes,
                    available = routing.isAvailable(),
                    storedBytes = routing.storedBytes(),
                    error = status.error ?: if (status.running) null else it.error,
                )
            }
            if (status.completed && !downloadCompleted && routing.isAvailable()) {
                calculate()
                calculateSelectedRoute()
            }
            downloadCompleted = status.completed
        }

        fun delete() {
            if (!routing.supportsRoadRouting || mutableState.value.downloading ||
                mutableState.value.deleting || mutableState.value.storedBytes == 0L
            ) {
                return
            }
            calculation?.cancel()
            routeCalculation?.cancel()
            areaCalculation?.cancel()
            mutableState.update {
                it.copy(
                    deleting = true,
                    calculating = false,
                    routeCalculating = false,
                    areaCalculating = false,
                    reachabilityArea = null,
                    areaError = null,
                    error = null,
                )
            }
            viewModelScope.launch {
                var failure: String? = null
                try {
                    routing.delete()
                    mutableState.update {
                        it.copy(
                            available = routing.isAvailable(),
                            storedBytes = routing.storedBytes(),
                            distances = emptyMap(),
                            orderedSchools = schools,
                            route = null,
                            routeCalculating = false,
                            routeError = null,
                        )
                    }
                } catch (error: IOException) {
                    failure = error.message ?: "No se pudieron eliminar las carreteras."
                } catch (error: SecurityException) {
                    failure = error.message ?: "Android no permitió eliminar las carreteras."
                } finally {
                    mutableState.update {
                        it.copy(
                            deleting = false,
                            available = routing.isAvailable(),
                            storedBytes = routing.storedBytes(),
                        )
                    }
                }
                if (failure != null) {
                    calculate()
                    if (mutableState.value.route == null) calculateSelectedRoute()
                    mutableState.update { it.copy(error = failure) }
                } else {
                    calculate()
                }
            }
        }

        fun updateInputs(
            schools: List<SchoolRecord>,
            origin: SchoolCoordinates?,
        ) {
            if (this.schools == schools && this.origin == origin) return
            this.schools = schools
            this.origin = origin
            calculate()
        }

        fun updateSelectedRoute(
            school: SchoolRecord?,
            origin: SchoolCoordinates?,
            forceOriginChange: Boolean = false,
        ) {
            if (
                selectedSchool == school &&
                (
                    selectedOrigin == origin ||
                        (!forceOriginChange && (mutableState.value.route != null || mutableState.value.routeCalculating))
                )
            ) {
                return
            }
            selectedSchool = school
            selectedOrigin = origin
            calculateSelectedRoute()
        }

        fun calculateReachabilityArea(
            origin: SchoolCoordinates?,
            maximumMinutes: Int,
            mode: ReachabilityMode,
        ) {
            areaCalculation?.cancel()
            if (origin == null) {
                mutableState.update {
                    it.copy(
                        reachabilityArea = null,
                        areaCalculating = false,
                        areaError = "Activa la ubicación para calcular el área de alcance.",
                    )
                }
                return
            }
            if (maximumMinutes !in MINIMUM_REACHABILITY_MINUTES..MAXIMUM_REACHABILITY_MINUTES) {
                mutableState.update {
                    it.copy(
                        reachabilityArea = null,
                        areaCalculating = false,
                        areaError = "El tiempo debe estar entre 5 y 120 minutos.",
                    )
                }
                return
            }
            if (mode == ReachabilityMode.STRAIGHT_LINE) {
                val boundary = circularReachabilityBoundary(origin, maximumMinutes)
                mutableState.update {
                    it.copy(
                        reachabilityArea =
                            ReachabilityArea(
                                origin = origin,
                                maximumMinutes = maximumMinutes,
                                mode = mode,
                                boundary = boundary,
                            ),
                        areaCalculating = false,
                        areaError = null,
                    )
                }
                return
            }
            if (!mutableState.value.supportsRoadRouting) {
                mutableState.update {
                    it.copy(
                        reachabilityArea = null,
                        areaCalculating = false,
                        areaError = "El área por carretera solo está disponible en EduEscale Completa.",
                    )
                }
                return
            }
            if (!mutableState.value.available || mutableState.value.deleting) {
                mutableState.update {
                    it.copy(
                        reachabilityArea = null,
                        areaCalculating = false,
                        areaError = "Descarga las carreteras en Archivos para calcular el área.",
                    )
                }
                return
            }

            mutableState.update {
                it.copy(
                    reachabilityArea = null,
                    areaCalculating = true,
                    areaError = null,
                )
            }
            areaCalculation =
                viewModelScope.launch {
                    try {
                        val boundary = routing.roadReachabilityBoundary(origin, maximumMinutes)
                        currentCoroutineContext().ensureActive()
                        if (boundary.size < 4 || boundary.first() != boundary.last()) {
                            throw IOException("El área por carretera no es válida.")
                        }
                        mutableState.update {
                            it.copy(
                                reachabilityArea =
                                    ReachabilityArea(
                                        origin = origin,
                                        maximumMinutes = maximumMinutes,
                                        mode = mode,
                                        boundary = boundary,
                                    ),
                                areaCalculating = false,
                                areaError = null,
                            )
                        }
                    } catch (error: IOException) {
                        currentCoroutineContext().ensureActive()
                        mutableState.update {
                            it.copy(
                                areaCalculating = false,
                                areaError = error.message ?: "No se pudo calcular el área por carretera.",
                            )
                        }
                    } catch (error: JSONException) {
                        currentCoroutineContext().ensureActive()
                        mutableState.update {
                            it.copy(
                                areaCalculating = false,
                                areaError = error.message ?: "La respuesta del área por carretera no es válida.",
                            )
                        }
                    }
                }
        }

        fun clearReachabilityArea() {
            areaCalculation?.cancel()
            areaCalculation = null
            mutableState.update {
                it.copy(reachabilityArea = null, areaCalculating = false, areaError = null)
            }
        }

        private fun calculateSelectedRoute() {
            routeCalculation?.cancel()
            val school = selectedSchool
            val location = selectedOrigin
            val destination = school?.coordinates
            mutableState.update {
                it.copy(
                    routeSchoolId = school?.id,
                    routeOrigin = location,
                    routeDestination = destination,
                    route = null,
                    routeCalculating = false,
                    routeError = null,
                )
            }
            if (location == null || destination == null || !mutableState.value.available || mutableState.value.deleting) {
                resumeInterruptedMatrix()
                return
            }
            if (calculation?.isActive == true) calculation?.cancel()
            mutableState.update { it.copy(routeCalculating = true) }
            routeCalculation =
                viewModelScope.launch {
                    try {
                        val route = routing.route(location, destination)
                        currentCoroutineContext().ensureActive()
                        mutableState.update { it.copy(route = route, routeCalculating = false) }
                    } catch (error: IOException) {
                        currentCoroutineContext().ensureActive()
                        mutableState.update {
                            it.copy(routeCalculating = false, routeError = error.message ?: "No se pudo calcular la ruta.")
                        }
                    } catch (error: JSONException) {
                        currentCoroutineContext().ensureActive()
                        mutableState.update {
                            it.copy(routeCalculating = false, routeError = "La respuesta de la ruta no es válida.")
                        }
                    }
                    resumeInterruptedMatrix()
                }
        }

        private fun resumeInterruptedMatrix() {
            if (mutableState.value.calculating && calculation?.isActive != true) calculate()
        }

        private fun calculate() {
            calculation?.cancel()
            val location = origin
            val snapshot = schools
            val targets = snapshot.filter { it.coordinates != null }
            mutableState.update {
                it.copy(
                    distances = emptyMap(),
                    orderedSchools = snapshot,
                    calculating = false,
                    inputSchools = snapshot,
                    inputOrigin = location,
                    error = null,
                )
            }
            if (location == null || mutableState.value.deleting || targets.isEmpty()) return
            if (!mutableState.value.available) {
                val byId =
                    targets
                        .mapNotNull { school ->
                            distanceInMeters(school, location)?.let { school.id to it }
                        }.toMap()
                mutableState.update {
                    it.copy(
                        distances = byId,
                        orderedSchools =
                            snapshot.sortedBy { school ->
                                byId[school.id] ?: Double.POSITIVE_INFINITY
                            },
                    )
                }
                return
            }
            mutableState.update { it.copy(calculating = true, error = null) }
            calculation =
                viewModelScope.launch {
                    try {
                        val distances = routing.distances(location, targets.mapNotNull { it.coordinates })
                        currentCoroutineContext().ensureActive()
                        if (distances.size != targets.size) {
                            throw IOException("El resultado de rutas está incompleto.")
                        }
                        val byId = targets.mapIndexed { index, school -> school.id to distances[index] }.toMap()
                        mutableState.update {
                            it.copy(
                                distances = byId,
                                orderedSchools = snapshot.sortedBy { school -> byId[school.id] ?: Double.POSITIVE_INFINITY },
                                calculating = false,
                            )
                        }
                    } catch (error: IOException) {
                        currentCoroutineContext().ensureActive()
                        mutableState.update { it.copy(calculating = false, error = error.message ?: "No se pudieron calcular las rutas.") }
                    } catch (error: JSONException) {
                        currentCoroutineContext().ensureActive()
                        mutableState.update { it.copy(calculating = false, error = error.message ?: "La respuesta de rutas no es válida.") }
                    }
                }
        }
    }
