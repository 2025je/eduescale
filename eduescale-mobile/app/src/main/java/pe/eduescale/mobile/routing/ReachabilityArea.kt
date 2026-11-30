package pe.eduescale.mobile.routing

import pe.eduescale.mobile.data.SchoolCoordinates
import java.io.IOException
import kotlin.math.asin
import kotlin.math.atan2
import kotlin.math.cos
import kotlin.math.sin

enum class ReachabilityMode {
    STRAIGHT_LINE,
    ROAD,
}

data class ReachabilityArea(
    val origin: SchoolCoordinates,
    val maximumMinutes: Int,
    val mode: ReachabilityMode,
    val boundary: List<SchoolCoordinates>,
)

internal fun circularReachabilityBoundary(
    origin: SchoolCoordinates,
    maximumMinutes: Int,
    speedKilometersPerHour: Double = STRAIGHT_LINE_SPEED_KILOMETERS_PER_HOUR,
): List<SchoolCoordinates> {
    require(maximumMinutes in MINIMUM_REACHABILITY_MINUTES..MAXIMUM_REACHABILITY_MINUTES)
    require(speedKilometersPerHour.isFinite() && speedKilometersPerHour > 0.0)
    requireValidOrigin(origin)

    val distanceMeters = speedKilometersPerHour * 1000.0 * maximumMinutes / 60.0
    val boundary =
        (0 until REACHABILITY_SPOKES).map { index ->
            destinationAtBearing(origin, index, distanceMeters)
        }
    return boundary + boundary.first()
}

internal suspend fun sampledRoadReachabilityBoundary(
    origin: SchoolCoordinates,
    maximumMinutes: Int,
    travelTimes: suspend (List<SchoolCoordinates>) -> List<Double?>,
): List<SchoolCoordinates> {
    require(maximumMinutes in MINIMUM_REACHABILITY_MINUTES..MAXIMUM_REACHABILITY_MINUTES)
    requireValidOrigin(origin)

    val thresholdSeconds = maximumMinutes * 60.0
    val maximumDistanceMeters =
        MAX_ROAD_SEARCH_SPEED_KILOMETERS_PER_HOUR * 1000.0 * maximumMinutes / 60.0
    val reachableDistances = DoubleArray(REACHABILITY_SPOKES)
    val outsideDistances = DoubleArray(REACHABILITY_SPOKES) { maximumDistanceMeters }

    repeat(ROAD_SEARCH_ITERATIONS) {
        val sampleDistances =
            DoubleArray(REACHABILITY_SPOKES) { index ->
                (reachableDistances[index] + outsideDistances[index]) / 2.0
            }
        val samples =
            sampleDistances.mapIndexed { index, distance ->
                destinationAtBearing(origin, index, distance)
            }
        val durations = travelTimes(samples)
        if (durations.size != REACHABILITY_SPOKES) {
            throw IOException("El resultado de tiempos por carretera está incompleto.")
        }
        durations.forEachIndexed { index, duration ->
            if (duration != null && (!duration.isFinite() || duration < 0.0)) {
                throw IOException("El resultado de tiempo por carretera no es válido.")
            }
            if (duration != null && duration <= thresholdSeconds) {
                reachableDistances[index] = sampleDistances[index]
            } else {
                outsideDistances[index] = sampleDistances[index]
            }
        }
    }

    if (reachableDistances.count { it > MINIMUM_AREA_RADIUS_METERS } < MINIMUM_REACHABLE_SPOKES) {
        throw IOException("No se pudo calcular un área por carretera desde esta ubicación.")
    }
    val boundary =
        reachableDistances.mapIndexed { index, distance ->
            destinationAtBearing(origin, index, distance)
        }
    return boundary + boundary.first()
}

private fun destinationAtBearing(
    origin: SchoolCoordinates,
    bearingIndex: Int,
    distanceMeters: Double,
): SchoolCoordinates {
    val bearing = 2.0 * Math.PI * bearingIndex / REACHABILITY_SPOKES
    val angularDistance = distanceMeters / EARTH_RADIUS_METERS
    val latitudeRadians = Math.toRadians(origin.latitude)
    val longitudeRadians = Math.toRadians(origin.longitude)
    val destinationLatitude =
        asin(
            sin(latitudeRadians) * cos(angularDistance) +
                cos(latitudeRadians) * sin(angularDistance) * cos(bearing),
        )
    val destinationLongitude =
        longitudeRadians +
            atan2(
                sin(bearing) * sin(angularDistance) * cos(latitudeRadians),
                cos(angularDistance) - sin(latitudeRadians) * sin(destinationLatitude),
            )
    return SchoolCoordinates(
        latitude = Math.toDegrees(destinationLatitude),
        longitude = normalizeLongitude(Math.toDegrees(destinationLongitude)),
    )
}

private fun normalizeLongitude(longitude: Double): Double = ((longitude + 540.0) % 360.0) - 180.0

private fun requireValidOrigin(origin: SchoolCoordinates) {
    require(
        origin.latitude.isFinite() && origin.latitude in -90.0..90.0 &&
            origin.longitude.isFinite() && origin.longitude in -180.0..180.0,
    )
}

internal const val MINIMUM_REACHABILITY_MINUTES = 5
internal const val MAXIMUM_REACHABILITY_MINUTES = 120
internal const val STRAIGHT_LINE_SPEED_KILOMETERS_PER_HOUR = 40.0

private const val EARTH_RADIUS_METERS = 6_371_008.8
private const val REACHABILITY_SPOKES = 24
private const val ROAD_SEARCH_ITERATIONS = 10
private const val MAX_ROAD_SEARCH_SPEED_KILOMETERS_PER_HOUR = 180.0
private const val MINIMUM_AREA_RADIUS_METERS = 1.0
private const val MINIMUM_REACHABLE_SPOKES = 3
