package pe.eduescale.contracts.eduescale

data class EduEscaleSchool(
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
    val gestionDependencia: String?,
    val codigoLocal: String?,
    val niveles: List<String>,
    val longitud: Double?,
    val latitud: Double?,
)

data class EduEscaleSchoolDocument(
    val totalCount: Int,
    val formatVersion: Int,
    val applicationVersion: String?,
    val baseDistrict: EduEscaleBaseDistrict? = null,
)

data class EduEscaleBaseDistrict(
    val name: String,
    val latitude: Double,
    val longitude: Double,
    val criterion: String,
)
