package pe.eduescale.mobile.data

import pe.eduescale.contracts.eduescale.EduEscaleBaseDistrict
import pe.eduescale.contracts.eduescale.EduEscaleSchool

data class SchoolRecord(
    val id: Int,
    val departamento: String?,
    val provincia: String?,
    val distrito: String?,
    val nombre: String?,
    val direccion: String?,
    val localidad: String?,
    val cp: String?,
    val turno: String?,
    val alumnos: String?,
    val secciones: String?,
    val gestion: String?,
    val codigoLocal: String?,
    val niveles: List<String>,
    val longitud: Double?,
    val latitud: Double?,
    val estadisticasPorNivel: Map<String, SchoolLevelStatistics> = emptyMap(),
    val ofertaEducativa: List<SchoolScheduleRow> = emptyList(),
    val gestionDependencias: Set<String> = emptySet(),
    val gestionDependenciaDesconocida: Boolean = false,
    val nivelesPorGestionDependencia: Map<String, Set<String>> = emptyMap(),
) {
    val coordinates: SchoolCoordinates?
        get() {
            val longitude = longitud ?: return null
            val latitude = latitud ?: return null
            return SchoolCoordinates(latitude, longitude)
        }

    val hasCoordinates: Boolean
        get() = coordinates != null
}

data class SchoolLevelStatistics(
    val alumnos: String?,
    val secciones: String?,
)

data class SchoolScheduleRow(
    val nivel: String?,
    val aulas: String?,
    val alumnos: String?,
    val turno: String?,
)

data class SchoolFile(
    // Both counts refer to source rows, before grouping by local.
    val totalCount: Int,
    val withoutCoordinates: Int,
    val schools: List<SchoolRecord>,
    val formatVersion: Int,
    val applicationVersion: String? = null,
    val schoolsWithoutCoordinates: List<SchoolRecord> = emptyList(),
    val baseDistrict: EduEscaleBaseDistrict? = null,
)

private data class SchoolGroupKey(
    val codigoLocal: String?,
    val departamento: String?,
    val provincia: String?,
    val distrito: String?,
    val nombre: String?,
    val gestion: String?,
    val recordId: Int?,
)

internal object SchoolPresentation {
    private const val MAX_MERCATOR_LATITUDE = 85.05112878
    private const val MAX_LONGITUDE = 180.0

    private fun coordinates(
        longitude: Double?,
        latitude: Double?,
    ): SchoolCoordinates? {
        if (longitude == null || latitude == null) return null
        val valid =
            longitude.isFinite() &&
                latitude.isFinite() &&
                longitude in -MAX_LONGITUDE..MAX_LONGITUDE &&
                latitude in -MAX_MERCATOR_LATITUDE..MAX_MERCATOR_LATITUDE
        return if (valid) SchoolCoordinates(latitude = latitude, longitude = longitude) else null
    }

    fun fromContract(
        school: EduEscaleSchool,
        id: Int,
    ): SchoolRecord =
        with(school) {
            val coordinates = coordinates(longitud, latitud)

            val distinctLevels = niveles.distinct()
            SchoolRecord(
                id = id,
                departamento = departamento,
                provincia = provincia,
                distrito = distrito,
                nombre = nombre,
                direccion = direccion,
                localidad = localidad,
                cp = cp,
                turno = turno,
                alumnos = alumnos,
                secciones = secciones,
                gestion = gestion,
                codigoLocal = codigoLocal,
                niveles = distinctLevels,
                longitud = coordinates?.longitude,
                latitud = coordinates?.latitude,
                estadisticasPorNivel =
                    distinctLevels.singleOrNull()?.let { nivel ->
                        mapOf(nivel to SchoolLevelStatistics(alumnos, secciones))
                    } ?: emptyMap(),
                ofertaEducativa =
                    listOf(
                        SchoolScheduleRow(
                            nivel = distinctLevels.joinToString(" / ").takeIf(String::isNotBlank),
                            aulas = secciones,
                            alumnos = alumnos,
                            turno = turno?.takeIf(String::isNotBlank),
                        ),
                    ),
                gestionDependencias = setOfNotNull(gestionDependencia?.takeIf(String::isNotBlank)),
                gestionDependenciaDesconocida =
                    gestion == "publica" &&
                        gestionDependencia !in setOf("A1", "A2", "A3", "A4"),
                nivelesPorGestionDependencia =
                    gestionDependencia
                        ?.takeIf(String::isNotBlank)
                        ?.let { mapOf(it to distinctLevels.toSet()) }
                        .orEmpty(),
            )
        }

    fun groupSchools(schools: List<SchoolRecord>): List<SchoolRecord> {
        val groups = linkedMapOf<SchoolGroupKey, MutableList<SchoolRecord>>()
        schools.forEach { school ->
            val localCode = school.codigoLocal?.takeIf(String::isNotBlank)
            val key =
                SchoolGroupKey(
                    codigoLocal = localCode,
                    departamento = school.departamento,
                    provincia = school.provincia,
                    distrito = school.distrito,
                    nombre = school.nombre,
                    gestion = school.gestion,
                    recordId = if (localCode == null) school.id else null,
                )
            groups.getOrPut(key) { mutableListOf() }.add(school)
        }
        return groups.values.map(::mergeSchoolGroup)
    }

    private fun mergeSchoolGroup(group: List<SchoolRecord>): SchoolRecord {
        val first = group.first()
        if (group.size == 1) return first

        return first.copy(
            turno =
                group
                    .mapNotNull { it.turno?.takeIf(String::isNotBlank) }
                    .distinct()
                    .joinToString(" / ")
                    .takeIf(String::isNotEmpty),
            alumnos = sumValues(group.map { it.alumnos }),
            secciones = sumValues(group.map { it.secciones }),
            niveles =
                group
                    .flatMap { it.niveles }
                    .distinct()
                    .sortedBy { levelOrder.indexOf(it).let { index -> if (index < 0) Int.MAX_VALUE else index } },
            gestionDependencias = group.flatMap { it.gestionDependencias }.toSet(),
            gestionDependenciaDesconocida = group.any { it.gestionDependenciaDesconocida },
            nivelesPorGestionDependencia =
                group
                    .flatMap { it.nivelesPorGestionDependencia.entries }
                    .groupBy({ it.key }, { it.value })
                    .mapValues { (_, values) -> values.flatten().toSet() },
            longitud = group.firstOrNull(SchoolRecord::hasCoordinates)?.longitud,
            latitud = group.firstOrNull(SchoolRecord::hasCoordinates)?.latitud,
            estadisticasPorNivel =
                group
                    .flatMap { it.estadisticasPorNivel.entries }
                    .groupBy({ it.key }, { it.value })
                    .mapValues { (_, statistics) ->
                        SchoolLevelStatistics(
                            alumnos = sumValues(statistics.map { it.alumnos }),
                            secciones = sumValues(statistics.map { it.secciones }),
                        )
                    },
            ofertaEducativa =
                group
                    .flatMap { it.ofertaEducativa }
                    .groupBy { it.nivel to it.turno }
                    .map { (key, rows) ->
                        SchoolScheduleRow(
                            nivel = key.first,
                            aulas = sumValues(rows.map(SchoolScheduleRow::aulas)),
                            alumnos = sumValues(rows.map(SchoolScheduleRow::alumnos)),
                            turno = key.second,
                        )
                    }.sortedWith(
                        compareBy<SchoolScheduleRow> {
                            levelOrder.indexOf(it.nivel).let { index ->
                                if (index < 0) Int.MAX_VALUE else index
                            }
                        }.thenBy { it.nivel.orEmpty() }
                            .thenBy { it.turno.orEmpty() },
                    ),
        )
    }

    private fun sumValues(values: List<String?>): String? {
        val numbers = values.mapNotNull { it?.toLongOrNull() }
        return numbers
            .takeIf(List<Long>::isNotEmpty)
            ?.sum()
            ?.toString()
            ?: values.firstOrNull { !it.isNullOrBlank() }
    }

    private val levelOrder = listOf("primaria", "secundaria", "cetpro")
}
