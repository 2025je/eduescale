package pe.eduescale.contracts.eduescale

import com.google.gson.JsonParser
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test
import java.io.ByteArrayInputStream
import java.io.StringReader
import java.util.Base64

class EduEscaleSchoolReaderTest {
    @Test
    fun readsOptionalBaseDistrictAndRejectsInvalidCoordinates() {
        val schools = mutableListOf<EduEscaleSchool>()
        val origin = """"distrito_base":{"nombre":"Lima · Lima · Lima","latitud":-12.0,"longitud":-77.0,"criterio":"Plaza de Armas"}"""
        val document = """{"formato":"eduescale","version":1,$origin,"colegios":[]}"""
        val parsed = EduEscaleSchoolReader.read(StringReader(document), schools::clear, schools::add)
        assertEquals(EduEscaleBaseDistrict("Lima · Lima · Lima", -12.0, -77.0, "Plaza de Armas"), parsed.baseDistrict)
        assertThrows(IllegalArgumentException::class.java) {
            EduEscaleSchoolReader.read(StringReader(document.replace("-12.0", "91")), schools::clear, schools::add)
        }
        val old =
            EduEscaleSchoolReader.read(
                StringReader("""{"formato":"eduescale","version":1,"colegios":[]}"""),
                schools::clear,
                schools::add,
            )
        assertEquals(null, old.baseDistrict)
    }

    @Test
    fun readsRecordsWithoutMobilePresentationTypes() {
        val schools = mutableListOf<EduEscaleSchool>()
        val document =
            EduEscaleSchoolReader.read(
                StringReader(
                    """{"formato":"eduescale","version":2,"colegios":[{"nombre":"Colegio","nivel":"inicial"}]}""",
                ),
                schools::clear,
                schools::add,
            )

        assertEquals(2, document.formatVersion)
        assertEquals(1, document.totalCount)
        assertEquals("Colegio", schools.single().nombre)
        assertEquals(listOf("inicial"), schools.single().niveles)
    }

    @Test
    fun resetsRecordsForRepeatedSchoolArrays() {
        val schools = mutableListOf<EduEscaleSchool>()
        val document =
            EduEscaleSchoolReader.read(
                StringReader(
                    """{"formato":"eduescale","version":1,"colegios":[{"nivel":"inicial"}],"colegios":[{"nombre":"Último"}]}""",
                ),
                schools::clear,
                schools::add,
            )

        assertEquals(1, document.totalCount)
        assertEquals("Último", schools.single().nombre)
    }

    @Test
    fun reportsInvalidDocumentAfterEmittingProvisionalRecords() {
        val schools = mutableListOf<EduEscaleSchool>()
        assertThrows(IllegalArgumentException::class.java) {
            EduEscaleSchoolReader.read(
                StringReader(
                    """{"formato":"eduescale","version":1,"colegios":[{"nivel":"inicial"}]}""",
                ),
                schools::clear,
                schools::add,
            )
        }
        assertEquals(1, schools.size)
    }

    @Test
    fun readsDesktopFixturesInAllSupportedContainers() {
        for (format in listOf("json", "zip", "encrypted", "v2")) {
            val text =
                checkNotNull(javaClass.getResourceAsStream("/desktop-contract-$format.base64")) {
                    "No se encontró el fixture $format."
                }.bufferedReader(Charsets.US_ASCII).use { it.readText().trim() }
            val schools = mutableListOf<EduEscaleSchool>()
            val document =
                EduEscaleSchoolReader.read(
                    ByteArrayInputStream(Base64.getDecoder().decode(text)),
                    if (format == "encrypted") "contraseña segura" else null,
                    schools::clear,
                    schools::add,
                )

            assertEquals(format, 2, document.totalCount)
            assertEquals(format, if (format == "v2") 2 else 1, document.formatVersion)
            assertEquals(format, if (format == "v2") "Colegio contrato v2" else "Colegio contrato", schools[0].nombre)
        }
    }

    @Test
    fun validatesSharedVersionOneCases() {
        val text =
            checkNotNull(javaClass.getResourceAsStream("/eduescale-v1-cases.json")) {
                "No se encontraron los casos de contrato."
            }.bufferedReader(Charsets.UTF_8).use { it.readText() }
        for (case in JsonParser.parseString(text).asJsonArray) {
            val entry = case.asJsonObject
            val document = entry.get("document").toString()
            val schools = mutableListOf<EduEscaleSchool>()
            if (entry.get("valid").asBoolean) {
                val result = EduEscaleSchoolReader.read(StringReader(document), schools::clear, schools::add)
                assertEquals(entry.get("name").asString, 1, result.totalCount)
            } else {
                assertThrows(IllegalArgumentException::class.java) {
                    EduEscaleSchoolReader.read(StringReader(document), schools::clear, schools::add)
                }
            }
        }
    }
}
