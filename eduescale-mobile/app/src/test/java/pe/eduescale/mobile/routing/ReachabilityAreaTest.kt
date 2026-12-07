package pe.eduescale.mobile.routing

import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNotNull
import org.junit.Test
import pe.eduescale.mobile.data.SchoolCoordinates
import java.io.IOException

class ReachabilityAreaTest {
    private val origin = SchoolCoordinates(-12.0, -77.0)

    @Test
    fun straightLineBoundaryIsClosedAndUsesRequestedTravelTime() {
        val boundary = circularReachabilityBoundary(origin, maximumMinutes = 30)

        assertEquals(25, boundary.size)
        assertEquals(boundary.first(), boundary.last())
        assertNotEquals(origin, boundary.first())
    }

    @Test
    fun roadBoundarySamplesAClosedSingleContour() =
        runTest {
            var sampleCount = 0
            val boundary =
                sampledRoadReachabilityBoundary(origin, maximumMinutes = 30) { samples ->
                    sampleCount += 1
                    samples.mapIndexed { index, _ ->
                        if (index < 12) 60.0 else 3_600.0
                    }
                }

            assertEquals(10, sampleCount)
            assertEquals(25, boundary.size)
            assertEquals(boundary.first(), boundary.last())
            assertNotEquals(origin, boundary.first())
        }

    @Test
    fun roadBoundaryReportsWhenNoSampleIsReachable() =
        runTest {
            val error =
                try {
                    sampledRoadReachabilityBoundary(origin, maximumMinutes = 30) {
                        List(24) { null }
                    }
                    null
                } catch (exception: IOException) {
                    exception
                }

            assertNotNull(error)
        }
}
