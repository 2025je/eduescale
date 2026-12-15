package pe.eduescale.mobile.data

import pe.eduescale.contracts.eduescale.EduEscaleSchool
import pe.eduescale.contracts.eduescale.EduEscaleSchoolDocument
import pe.eduescale.contracts.eduescale.EduEscaleSchoolReader
import java.io.IOException
import java.io.InputStream
import java.io.Reader

object SchoolDataReader {
    @Throws(IOException::class, IllegalArgumentException::class)
    fun read(source: InputStream): SchoolFile = read(source, null)

    @Throws(IOException::class, IllegalArgumentException::class)
    fun read(
        source: InputStream,
        password: String?,
    ): SchoolFile {
        val collector = SchoolCollector()
        val document = EduEscaleSchoolReader.read(source, password, collector::clear, collector::add)
        return collector.finish(document)
    }

    @Throws(IOException::class, IllegalArgumentException::class)
    fun read(source: Reader): SchoolFile {
        val collector = SchoolCollector()
        val document = EduEscaleSchoolReader.read(source, collector::clear, collector::add)
        return collector.finish(document)
    }

    private class SchoolCollector {
        private val schools = mutableListOf<SchoolRecord>()
        private var withoutCoordinates = 0

        fun clear() {
            schools.clear()
            withoutCoordinates = 0
        }

        fun add(school: EduEscaleSchool) {
            val record = SchoolPresentation.fromContract(school, schools.size)
            if (!record.hasCoordinates) {
                withoutCoordinates += 1
            }
            schools += record
        }

        fun finish(document: EduEscaleSchoolDocument): SchoolFile {
            val groupedSchools = SchoolPresentation.groupSchools(schools)
            return SchoolFile(
                totalCount = document.totalCount,
                withoutCoordinates = withoutCoordinates,
                schools = groupedSchools.filter(SchoolRecord::hasCoordinates),
                formatVersion = document.formatVersion,
                applicationVersion = document.applicationVersion,
                schoolsWithoutCoordinates = groupedSchools.filterNot(SchoolRecord::hasCoordinates),
                baseDistrict = document.baseDistrict,
            )
        }
    }
}
