export {};

declare global {
    type MapProperties = Record<
        string,
        string | number | boolean | null | undefined
    >;
    type MapGeometry =
        | import("geojson").Point
        | import("geojson").LineString
        | import("geojson").MultiLineString
        | import("geojson").Polygon
        | import("geojson").MultiPolygon;
    type MapFeature = import("geojson").Feature<
        MapGeometry,
        MapProperties
    > & {
        geometry: MapGeometry;
        properties: MapProperties;
    };
    type MapFeatureCollection = import("geojson").FeatureCollection<
        MapGeometry,
        MapProperties
    > & { features: MapFeature[] };
    type PlaceEntry = {
        level: BoundaryLevel;
        code: string;
        label: string;
        subtitle: string;
        key: string;
    };
    type MapHierarchy = {
        departments: MapFeatureCollection;
        provinces: MapFeatureCollection;
        districts: MapFeatureCollection;
        metadata?: {
            department_count?: number;
            province_count?: number;
            district_count?: number;
        };
    };
    type MapCoordinate = [number, number];
    type CoordinateTree = number[] | CoordinateTree[];
    type PolygonCoordinates = import("geojson").Position[][];
    type MapFilter = import("maplibre-gl").ExpressionSpecification;
    type BoundaryLevel = "department" | "province" | "district";
    type MapStyleConfig =
        | { type: "empty" }
        | { type: "style"; url: string }
        | { type: "raster"; tiles: string[]; attribution: string }
        | { type: "protomaps"; flavor: string };
    type PlaceSearchResult = {
        level: BoundaryLevel | "school" | "point";
        code: string;
        label: string;
        subtitle: string;
    };
    type MapBridge = {
        initializeMapView(): void;
        reportCamera(longitude: number, latitude: number, zoom: number): void;
        reportCursor(longitude: number, latitude: number, area: string, school: string): void;
        reportZoom(zoom: number): void;
        reportBearing(bearing: number): void;
        reportMeasure(meters: number, points: number): void;
        reportContextMenu(
            longitude: number, latitude: number, x: number, y: number,
            area: string, schoolId: string, schoolName: string
        ): void;
        clearCursor(): void;
        reportSchoolViewport(west: number, south: number, east: number, north: number): void;
        reportMapError(message: string): void;
        reportMapReady(
            level: string,
            featureCount: number,
            requestId: number,
            zoom: number,
            bounds: string,
            minZoom: number
        ): void;
        setSelectionFromWeb(level: string, codes: string): void;
        setTravelOriginFromWeb(
            latitude: number,
            longitude: number,
            districtName: string,
            originRevision: number
        ): void;
        setTravelOriginDistrictFromWeb(districtName: string): void;
        setTravelOriginCriterionFromWeb(criterion: string): void;
        reportTravelError(message: string): void;
        reportTravelAreaRendered(
            requestId: number,
            seconds: number,
            error: string
        ): void;
        reportTravelDistrictSuggestionsFromWeb(suggestions: string): void;
        reportSchoolMapView(bounds: string, zoom: number): void;
        selectSchoolFromWeb(schoolId: string): void;
    };
    type BoundaryController = {
        setHierarchy(value: MapHierarchy): void;
        readonly level: string;
        readonly placeHighlight: MapFeature | import("geojson").FeatureCollection;
        readonly features: MapFeature[];
        readonly provinces: MapFeatureCollection | null;
        searchPlaces(query: string, limit?: number): PlaceSearchResult[];
        searchCandidates(): PlaceSearchResult[];
        focusPlace(level: string, code: string): boolean;
        clearPlaceHighlight(): void;
        departmentFeatures(): MapFeature[];
        featureCode(feature: MapFeature): string;
        normalizeFeatures(
            features: MapFeature[],
            level: string
        ): MapFeature[];
        getVisibleFeatures(
            level: string,
            parentCodes: string[]
        ): Promise<MapFeature[]>;
        polygons(geometry: import("geojson").Geometry): PolygonCoordinates[];
        insidePolygon(point: number[], polygon: number[][][]): boolean;
        interiorPoint(geometry: import("geojson").Geometry): MapCoordinate | null;
        districtSuggestionsForAreas(areas: unknown[]): Promise<
            Array<{ code: string; latitude: number; longitude: number }>
        >;
        setSelectedCodes(codes: string[]): void;
        setMapView(
            level: string,
            parentCodes: string[],
            codes: string[],
            requestId: number
        ): void;
        selectBoundary(code: string): void;
        setOriginBoundary(code: string): void;
        restoreAfterStyle(isCurrent: () => boolean): void;
    };
    type SchoolLayer = {
        readonly features: Array<
            import("geojson").Feature<
                import("geojson").Point,
                MapProperties,
                string | number
            >
        >;
        readonly mode: boolean;
        readonly overlay: boolean;
        readonly visible: boolean;
        readonly clustering: boolean;
        readonly ready: boolean;
        markReady(): void;
        appendSchoolLocations(locations: SchoolLocation[]): void;
        removeSchoolLocations(ids: string[]): void;
        fitSchoolFeatures(): void;
        focusSchool(longitude: number, latitude: number): void;
        clearSchoolLocations(): void;
        setSchoolMode(enabled: boolean): void;
        setSchoolOverlay(enabled: boolean): void;
        setSchoolsVisible(visible: boolean): void;
        setSchoolClustering(enabled: boolean): void;
        setSchoolVisits(statuses: Record<string, string>): void;
    };
    type SchoolLocation = {
        schoolId: string;
        nombre?: string;
        longitud: number;
        latitud: number;
        gestionTipo?: string;
        nivelGlifos?: string;
    };
    type LayerOp =
        | {op: "add"; spec: import("maplibre-gl").LayerSpecification}
        | {op: "remove"; id: string}
        | {op: "paint" | "layout"; id: string; property: string; value: unknown}
        | {op: "filter"; id: string; filter: import("maplibre-gl").FilterSpecification | null}
        | {op: "order"; ids: string[]};
    type LayerStyles = {
        schools: {size: number; colorMode: "gestion" | "nivel" | "uniform"; color: string; labels: boolean};
        districts: {
            outlineColor: string; outlineWidth: number;
        };
        selectedDistricts: {
            fillColor: string; fillOpacity: number;
            outlineColor: string; outlineWidth: number;
        };
        routes: {color: string; width: number; showLabel: boolean};
        roads: {
        majorColor: string; secondaryColor: string; minorColor: string;
        majorWidth: number; secondaryWidth: number; minorWidth: number;
    };
        reach: {
            color: string; opacity: number;
            band1: string; band2: string; band3: string; band4: string;
            radiusKm: number;
        };
        origin: {color: string; size: number; opacity: number};
        visits: {visible: boolean};
    };
    type TravelLayer = {
        readonly route: import("geojson").GeoJSON | null;
        setRoute(route: import("geojson").GeoJSON | null): void;
        readonly enabled: boolean;
        readonly pickMode: string;
        readonly area: import("geojson").GeoJSON | null;
        readonly roadArea: import("geojson").GeoJSON | null;
        readonly roadCircle: import("geojson").GeoJSON | null;
        readonly roadRadius: import("geojson").GeoJSON | null;
        readonly origin: {lng: number; lat: number; label: string} | null;
        readonly originGeoJson: import("geojson").FeatureCollection;
        setOrigin(coordinates: number[], districtName?: string): void;
        setDistrictOrigin(feature: MapFeature, fallback: number[] | null): Promise<void>;
        findDistrictAtPoint(point: number[]): Promise<MapFeature | null | undefined>;
        districtLabel(feature: MapFeature): string;
        refreshRadius(radiusKm: number): void;
        pickTravelOrigin(mode: string): void;
        setTravelEnabled(enabled: boolean): void;
        setTravelArea(
            area: import("geojson").GeoJSON | null,
            requestId?: number | null,
            method?: string,
            originRevision?: number
        ): void;
        suggestDistrictsWithinTravelArea(
            includeStraight: boolean,
            includeRoad: boolean
        ): Promise<void>;
    };
    type TravelRenderMeasurement = {
        onSourceData: (event: import("maplibre-gl").MapSourceDataEvent) => void;
        onRender: () => void;
        timeout: number;
    };

    const maplibregl: typeof import("maplibre-gl");
    const pmtiles: typeof import("pmtiles");
    const basemaps: typeof import("@protomaps/basemaps");
    const EduescaleGeo: {
        bbox(feature: import("geojson").Feature): number[];
        booleanIntersects(
            left: import("geojson").Feature,
            right: import("geojson").Feature
        ): boolean;
        booleanPointInPolygon(
            point: number[],
            polygon: import("geojson").Feature
        ): boolean;
    };
    const qt: { webChannelTransport: unknown };
    const QWebChannel: new (
        transport: unknown,
        callback: (channel: { objects: { mapBridge: MapBridge } }) => void
    ) => object;

    interface Window {
        createBoundaryController(
            getMap: () => import("maplibre-gl").Map | null,
            getBridge: () => MapBridge | null,
            getTravel: () => TravelLayer | null,
            reportError: (error: unknown) => void
        ): BoundaryController;
        createSchoolLayer(
            getMap: () => import("maplibre-gl").Map | null,
            getBridge: () => MapBridge | null
        ): SchoolLayer;
        createTravelLayer(
            getMap: () => import("maplibre-gl").Map | null,
            getBridge: () => MapBridge | null,
            boundaries: BoundaryController
        ): TravelLayer;
        restoreMapCamera(camera: {
            longitude: number;
            latitude: number;
            zoom: number;
        }): void;
        setMapStyle(styleName: string): void;
        zoomMapBy(delta: number): void;
        setMapBearing(bearing: number): void;
        rotateMapBy(delta: number): void;
        resetMapBearing(): void;
        setMeasureMode(active: boolean): void;
        clearMeasure(): void;
        addMeasurePoint(longitude: number, latitude: number): void;
        centerMapAt(longitude: number, latitude: number): void;
        setTravelOriginAt(longitude: number, latitude: number): void;
        undoMeasurePoint(): void;
        setOfflineMapBase(baseUrl: string): void;
        setSelectedCodes(codes: string[]): void;
        setMapView(
            level: string,
            parentCodes: string[],
            codes: string[],
            requestId: number
        ): void;
        selectBoundary(code: string): void;
        setOriginBoundary(code: string): void;
        searchPlaces(query: string): string;
        searchCandidates(): string;
        focusPlace(level: string, code: string): boolean;
        clearPlaceHighlight(): void;
        appendSchoolLocations(locations: SchoolLocation[]): void;
        fitSchoolFeatures(): void;
        focusSchool(longitude: number, latitude: number): void;
        clearSchoolLocations(): void;
        setSchoolMode(enabled: boolean): void;
        setSchoolOverlay(enabled: boolean): void;
        setSchoolsVisible(visible: boolean): void;
        setSchoolClustering(enabled: boolean): void;
        setSchoolVisits(statuses: Record<string, string>): void;
        setRoute(route: import("geojson").GeoJSON | null): void;
        setLayerStyles(styles: LayerStyles): void;
        applyLayerOps(ops: LayerOp[]): void;
        pickTravelOrigin(mode: string): void;
        setTravelEnabled(enabled: boolean): void;
        setTravelArea(
            area: import("geojson").GeoJSON | null,
            requestId?: number | null,
            method?: string,
            originRevision?: number
        ): void;
        suggestDistrictsWithinTravelArea(
            includeStraight: boolean,
            includeRoad: boolean
        ): Promise<void>;
        resizeMap(): void;
    }
}
