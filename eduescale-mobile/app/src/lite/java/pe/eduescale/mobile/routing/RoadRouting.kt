package pe.eduescale.mobile.routing

import pe.eduescale.mobile.data.SchoolCoordinates
import java.io.IOException
import javax.inject.Inject

class RoadRouting
    @Inject
    constructor() : RoadRoutingPort {
        override val supportsRoadRouting = false

        override fun isAvailable() = false

        override fun storedBytes() = 0L

        override suspend fun download(progress: (Long, Long) -> Unit): Unit =
            throw IOException("Las rutas por carretera solo están disponibles en EduEscale Completa.")

        override suspend fun delete() = Unit

        override suspend fun distances(
            origin: SchoolCoordinates,
            targets: List<SchoolCoordinates>,
        ): List<Double?> = throw IOException("Las rutas por carretera solo están disponibles en EduEscale Completa.")

        override suspend fun roadReachabilityBoundary(
            origin: SchoolCoordinates,
            maximumMinutes: Int,
        ): List<SchoolCoordinates> = throw IOException("El área por carretera solo está disponible en EduEscale Completa.")

        override suspend fun route(
            origin: SchoolCoordinates,
            destination: SchoolCoordinates,
        ): RoadRoute = throw IOException("Las rutas por carretera solo están disponibles en EduEscale Completa.")
    }
