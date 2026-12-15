package pe.eduescale.mobile.data

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Test
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.io.StringReader
import java.nio.charset.StandardCharsets
import java.nio.file.Files
import java.nio.file.Paths
import java.util.Base64
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

class SchoolDataReaderTest {
    @Test
    fun keepsBaseDistrictInImportedSchoolFile() {
        val json =
            """
            {"formato":"eduescale","version":1,
             "distrito_base":{"nombre":"Lima","latitud":-12.0,"longitud":-77.0,"criterio":"Plaza"},
             "colegios":[]}
            """.trimIndent()
        val origin = SchoolDataReader.read(StringReader(json)).baseDistrict
        assertEquals("Lima", origin?.name)
        assertEquals(-12.0, origin?.latitude)
        assertEquals(-77.0, origin?.longitude)
        assertEquals("Plaza", origin?.criterion)
    }

    @Test
    fun readsVersionTwoAndPreservesManagementLevelPairsWhenGrouping() {
        val json =
            """
            {"formato":"eduescale","version":2,"colegios":[
              {"nombre":"Colegio","codigo_local":"1","gestion":"publica","gestion_dependencia":"A1",
               "nivel":"primaria","longitud":-77,"latitud":-12},
              {"nombre":"Colegio","codigo_local":"1","gestion":"publica","gestion_dependencia":"A4",
               "nivel":"inicial","longitud":-77,"latitud":-12}
            ]}
            """.trimIndent()
        val file = SchoolDataReader.read(StringReader(json))
        assertEquals(2, file.formatVersion)
        assertEquals(1, file.schools.size)
        assertEquals(setOf("A1", "A4"), file.schools.single().gestionDependencias)
        assertEquals(
            1,
            filterSchools(
                file.schools,
                "",
                SchoolFilters(
                    gestiones = setOf("publica_convenio"),
                    niveles = setOf("inicial"),
                ),
            ).size,
        )
        assertEquals(
            0,
            filterSchools(
                file.schools,
                "",
                SchoolFilters(
                    gestiones = setOf("publica_directa"),
                    niveles = setOf("inicial"),
                ),
            ).size,
        )
    }

    @Test
    fun marksLegacyPublicManagementAsUnknown() {
        val json = """{"formato":"eduescale","version":1,"colegios":[{"gestion":"publica","nivel":"primaria"}]}"""
        val file = SchoolDataReader.read(StringReader(json))
        assertEquals(true, file.schoolsWithoutCoordinates.single().gestionDependenciaDesconocida)
    }

    @Test
    fun readsCompressedEduEscaleZip() {
        val json = """{"formato":"eduescale","version":1,"colegios":[{"nombre":"Colegio ZIP","longitud":-77.0,"latitud":-12.0}]}"""
        val archiveBytes = ByteArrayOutputStream()
        ZipOutputStream(archiveBytes).use { archive ->
            archive.putNextEntry(ZipEntry("colegios.json"))
            archive.write(json.toByteArray(StandardCharsets.UTF_8))
            archive.closeEntry()
        }

        val parsed = SchoolDataReader.read(ByteArrayInputStream(archiveBytes.toByteArray()))

        assertEquals(1, parsed.totalCount)
        assertEquals("Colegio ZIP", parsed.schools.single().nombre)
    }

    @Test
    fun readsPlainJsonFromInputStream() {
        val json = """{"formato":"eduescale","version":1,"colegios":[]}"""

        val parsed =
            SchoolDataReader.read(
                ByteArrayInputStream(json.toByteArray(StandardCharsets.UTF_8)),
            )

        assertEquals(0, parsed.totalCount)
        assertEquals(1, parsed.formatVersion)
        assertNull(parsed.applicationVersion)
        assertEquals(emptyList<SchoolRecord>(), parsed.schools)
    }

    @Test
    fun readsJsonWithMetadataAndRejectsMismatchedCount() {
        val validJson =
            """
            {
              "formato": "eduescale",
              "version": 1,
              "metadatos": {
                "generado_en": "2026-11-11T12:00:00Z",
                "cantidad_colegios": 1,
                "crs": "EPSG:4326",
                "aplicacion": "EduEscale Desktop",
                "version_aplicacion": "0.1.0"
              },
              "colegios": [{"nombre": "Con metadatos"}]
            }
            """.trimIndent()

        val parsed =
            SchoolDataReader.read(
                ByteArrayInputStream(validJson.toByteArray(StandardCharsets.UTF_8)),
            )
        assertEquals(1, parsed.totalCount)
        assertEquals(1, parsed.formatVersion)
        assertEquals("0.1.0", parsed.applicationVersion)

        val invalidJson = validJson.replace("\"cantidad_colegios\": 1", "\"cantidad_colegios\": 2")
        assertThrows(IllegalArgumentException::class.java) {
            SchoolDataReader.read(
                ByteArrayInputStream(invalidJson.toByteArray(StandardCharsets.UTF_8)),
            )
        }
    }

    @Test
    fun readsDesktopEncryptedFileAndPersistsOnlyDecryptedData() {
        val encryptedBytes = desktopEncryptedFixtureBytes()
        val directory = Files.createTempDirectory("eduescale-protected").toFile()
        try {
            val storage = SchoolFileStorage(directory)
            val parsed =
                storage.save(
                    ByteArrayInputStream(encryptedBytes),
                    "fixture password",
                )
            assertEquals("Fixture cruzado", parsed.schools.single().nombre)
            assertEquals(1, parsed.formatVersion)
            assertEquals(parsed.applicationVersion, storage.restore()?.applicationVersion)
            assertEquals(parsed.formatVersion, storage.restore()?.formatVersion)
            assertEquals(
                "Fixture cruzado",
                storage
                    .restore()
                    ?.schools
                    ?.single()
                    ?.nombre,
            )
        } finally {
            directory.deleteRecursively()
        }
    }

    @Test
    fun rejectsIncorrectPasswordForEncryptedFile() {
        val encryptedBytes = desktopEncryptedFixtureBytes()

        assertThrows(IllegalArgumentException::class.java) {
            SchoolDataReader.read(
                ByteArrayInputStream(encryptedBytes),
                "incorrecta",
            )
        }
    }

    @Test
    fun readsVersionOneAndSkipsSchoolsWithoutUsableCoordinates() {
        val json =
            """
            {
              "formato": "eduescale",
              "version": 1,
              "colegios": [
                {
                  "departamento": "Loreto",
                  "provincia": "Maynas",
                  "distrito": "Iquitos",
                  "nombre": "Colegio Ejemplo",
                  "direccion": "Av. Principal",
                  "localidad": "Iquitos",
                  "cp": "Centro Poblado",
                  "turno": "Mañana",
                  "alumnos": 120,
                  "secciones": 6,
                  "gestion": "publica",
                  "nivel": "secundaria",
                  "longitud": -73.253,
                  "latitud": -3.749
                },
                {
                  "nombre": "Sin coordenadas",
                  "longitud": null,
                  "latitud": null
                }
              ]
            }
            """.trimIndent()

        val parsed = SchoolDataReader.read(StringReader(json))

        assertEquals(2, parsed.totalCount)
        assertEquals(1, parsed.withoutCoordinates)
        assertEquals(1, parsed.schools.size)
        assertEquals(1, parsed.schoolsWithoutCoordinates.size)
        assertEquals("Sin coordenadas", parsed.schoolsWithoutCoordinates.single().nombre)
        assertEquals("Colegio Ejemplo", parsed.schools.single().nombre)
        assertEquals("120", parsed.schools.single().alumnos)
        assertEquals("6", parsed.schools.single().secciones)
        assertEquals("publica", parsed.schools.single().gestion)
        assertEquals(listOf("secundaria"), parsed.schools.single().niveles)
        assertEquals(
            listOf(
                SchoolScheduleRow(
                    nivel = "secundaria",
                    aulas = "6",
                    alumnos = "120",
                    turno = "Mañana",
                ),
            ),
            parsed.schools.single().ofertaEducativa,
        )
        assertEquals(-73.253, parsed.schools.single().longitud!!, 0.000001)
        assertEquals(-3.749, parsed.schools.single().latitud!!, 0.000001)
    }

    @Test
    fun readsCetproAsAnEducationLevel() {
        val json =
            """
            {
              "formato": "eduescale",
              "version": 1,
              "colegios": [
                {
                  "nombre": "CETPRO Ejemplo",
                  "nivel": "cetpro",
                  "alumnos": 130,
                  "secciones": 7,
                  "turno": "Tarde y Noche",
                  "longitud": -76.5954,
                  "latitud": -7.0603
                }
              ]
            }
            """.trimIndent()

        val school = SchoolDataReader.read(StringReader(json)).schools.single()

        assertEquals(listOf("cetpro"), school.niveles)
        assertEquals(
            listOf(
                SchoolScheduleRow(
                    nivel = "cetpro",
                    aulas = "7",
                    alumnos = "130",
                    turno = "Tarde y Noche",
                ),
            ),
            school.ofertaEducativa,
        )
    }

    @Test
    fun rejectsFilesContainingInitialLevelRecords() {
        val json =
            """
            {
              "formato": "eduescale",
              "version": 1,
              "colegios": [
                {
                  "nombre": "Servicio Inicial",
                  "nivel": "inicial",
                  "longitud": -77.0,
                  "latitud": -12.0
                }
              ]
            }
            """.trimIndent()

        assertThrows(IllegalArgumentException::class.java) {
            SchoolDataReader.read(StringReader(json))
        }
    }

    @Test
    fun combinesLevelsAndTotalsForRecordsFromTheSameLocal() {
        val json =
            """
            {
              "formato": "eduescale",
              "version": 1,
              "colegios": [
                {
                  "codigo_local": "000123",
                  "departamento": "Loreto",
                  "provincia": "Maynas",
                  "distrito": "Iquitos",
                  "nombre": "Colegio Ejemplo",
                  "gestion": "publica",
                  "nivel": "secundaria",
                  "turno": "Mañana",
                  "alumnos": 80,
                  "secciones": 4,
                  "longitud": -73.253,
                  "latitud": -3.749
                },
                {
                  "codigo_local": "000123",
                  "departamento": "Loreto",
                  "provincia": "Maynas",
                  "distrito": "Iquitos",
                  "nombre": "Colegio Ejemplo",
                  "gestion": "publica",
                  "nivel": "primaria",
                  "turno": "Tarde",
                  "alumnos": 120,
                  "secciones": 6,
                  "longitud": -73.253,
                  "latitud": -3.749
                },
                {
                  "codigo_local": "000456",
                  "nombre": "Sin coordenadas",
                  "longitud": null,
                  "latitud": null
                }
              ]
            }
            """.trimIndent()

        val parsed = SchoolDataReader.read(StringReader(json))

        assertEquals(3, parsed.totalCount)
        assertEquals(1, parsed.withoutCoordinates)
        assertEquals(1, parsed.schools.size)
        assertEquals(listOf("primaria", "secundaria"), parsed.schools.single().niveles)
        assertEquals("200", parsed.schools.single().alumnos)
        assertEquals("10", parsed.schools.single().secciones)
        assertEquals(
            SchoolLevelStatistics(alumnos = "120", secciones = "6"),
            parsed.schools.single().estadisticasPorNivel["primaria"],
        )
        assertEquals(
            SchoolLevelStatistics(alumnos = "80", secciones = "4"),
            parsed.schools.single().estadisticasPorNivel["secundaria"],
        )
        assertEquals(
            listOf(
                SchoolScheduleRow(
                    nivel = "primaria",
                    aulas = "6",
                    alumnos = "120",
                    turno = "Tarde",
                ),
                SchoolScheduleRow(
                    nivel = "secundaria",
                    aulas = "4",
                    alumnos = "80",
                    turno = "Mañana",
                ),
            ),
            parsed.schools.single().ofertaEducativa,
        )
    }

    @Test
    fun rejectsUnsupportedFormatVersion() {
        val json = """{"formato":"eduescale","version":3,"colegios":[]}"""

        assertThrows(IllegalArgumentException::class.java) {
            SchoolDataReader.read(StringReader(json))
        }
    }

    @Test
    fun rejectsFilesWithoutTheEduEscaleFormatMarker() {
        val json = """{"formato":"otro","version":1,"colegios":[]}"""

        assertThrows(IllegalArgumentException::class.java) {
            SchoolDataReader.read(StringReader(json))
        }
    }

    @Test
    fun storedFileCanBeRestoredAfterTheAppIsRecreated() {
        val directory = Files.createTempDirectory("eduescale-store").toFile()
        try {
            val storage = SchoolFileStorage(directory)
            val json =
                """{"formato":"eduescale","version":1,"colegios":[{"nombre":"Colegio guardado","longitud":-77.0,"latitud":-12.0}]}"""
            storage.save(ByteArrayInputStream(json.toByteArray(StandardCharsets.UTF_8)))

            val restored = SchoolFileStorage(directory).restore()

            assertNotNull(restored)
            assertEquals("Colegio guardado", restored?.schools?.single()?.nombre)
        } finally {
            directory.deleteRecursively()
        }
    }

    @Test
    fun invalidImportDoesNotReplaceThePreviouslyStoredFile() {
        val directory = Files.createTempDirectory("eduescale-store").toFile()
        try {
            val storage = SchoolFileStorage(directory)
            val json =
                """{"formato":"eduescale","version":1,"colegios":[{"nombre":"Colegio guardado","longitud":-77.0,"latitud":-12.0}]}"""
            storage.save(ByteArrayInputStream(json.toByteArray(StandardCharsets.UTF_8)))

            assertThrows(IllegalArgumentException::class.java) {
                storage.save(ByteArrayInputStream("""{"formato":"otro"}""".toByteArray()))
            }
            val initialLevelJson =
                """{"formato":"eduescale","version":1,"colegios":[{"nombre":"Servicio Inicial","nivel":"inicial","longitud":-77.0,"latitud":-12.0}]}"""
            assertThrows(IllegalArgumentException::class.java) {
                storage.save(
                    ByteArrayInputStream(initialLevelJson.toByteArray(StandardCharsets.UTF_8)),
                )
            }

            assertEquals(
                "Colegio guardado",
                storage
                    .restore()
                    ?.schools
                    ?.single()
                    ?.nombre,
            )
        } finally {
            directory.deleteRecursively()
        }
    }

    private companion object {
        const val DESKTOP_ENCRYPTED_FIXTURE = "desktop-encrypted-school-data.base64"
    }

    private fun desktopEncryptedFixtureBytes(): ByteArray {
        val fixturePaths =
            listOf(
                Paths.get("..", "..", "eduescale-contracts", "tests", "fixtures", DESKTOP_ENCRYPTED_FIXTURE),
                Paths.get("..", "eduescale-contracts", "tests", "fixtures", DESKTOP_ENCRYPTED_FIXTURE),
            )
        val fixturePath =
            fixturePaths.firstOrNull { Files.isRegularFile(it) }
                ?: error("No se encontró el fixture cifrado de Desktop.")
        return Base64.getDecoder().decode(
            String(Files.readAllBytes(fixturePath), StandardCharsets.US_ASCII).trim(),
        )
    }
}
