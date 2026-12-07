package pe.eduescale.mobile.map

import org.maplibre.android.camera.CameraUpdateFactory
import org.maplibre.android.geometry.LatLng
import org.maplibre.android.geometry.LatLngBounds
import org.maplibre.android.maps.MapLibreMap
import org.maplibre.android.maps.MapView
import org.maplibre.android.maps.Style
import org.maplibre.android.style.layers.FillLayer
import org.maplibre.android.style.layers.PropertyFactory.fillColor
import org.maplibre.android.style.layers.PropertyFactory.fillOpacity
import org.maplibre.android.style.layers.PropertyFactory.fillOutlineColor
import org.maplibre.android.style.sources.GeoJsonSource
import org.maplibre.geojson.Feature
import org.maplibre.geojson.FeatureCollection
import org.maplibre.geojson.Point
import org.maplibre.geojson.Polygon
import pe.eduescale.mobile.data.SchoolCoordinates
import pe.eduescale.mobile.routing.ReachabilityArea

internal class ReachabilityAreaOverlay {
    var area: ReachabilityArea? = null
        private set

    fun setArea(
        style: Style?,
        area: ReachabilityArea?,
    ) {
        if (this.area == area) return
        this.area = area
        if (style != null) render(style)
    }

    fun render(style: Style) {
        style.getLayer(LAYER)?.let(style::removeLayer)
        style.getSource(SOURCE)?.let(style::removeSource)
        val current = area ?: return

        fun SchoolCoordinates.point(): Point = Point.fromLngLat(longitude, latitude)
        val polygon =
            Polygon.fromLngLats(
                listOf(current.boundary.map { it.point() }),
            )
        style.addSource(GeoJsonSource(SOURCE, FeatureCollection.fromFeatures(listOf(Feature.fromGeometry(polygon)))))
        val layer =
            FillLayer(LAYER, SOURCE).withProperties(
                fillColor("#358B67"),
                fillOpacity(0.18f),
                fillOutlineColor("#1766D1"),
            )
        if (style.getLayer(SchoolMapController.CLUSTER_LAYER) != null) {
            style.addLayerBelow(layer, SchoolMapController.CLUSTER_LAYER)
        } else {
            style.addLayer(layer)
        }
    }

    fun focusArea(
        mapView: MapView,
        map: MapLibreMap?,
    ) {
        val current = area ?: return
        if (mapView.width == 0 || mapView.height == 0) return
        val bounds = LatLngBounds.Builder()
        current.boundary.forEach { point ->
            bounds.include(LatLng(point.latitude, point.longitude))
        }
        map?.animateCamera(CameraUpdateFactory.newLatLngBounds(bounds.build(), 48))
    }

    private companion object {
        const val SOURCE = "eduescale-reachability-area"
        const val LAYER = "eduescale-reachability-area-fill"
    }
}
