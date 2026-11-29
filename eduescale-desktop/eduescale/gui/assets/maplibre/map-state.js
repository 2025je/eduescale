let bridge = null;
let map = null;
let hierarchy = null;
let districtFeatures = null;
let districtFeaturesPromise = null;
let currentLevel = "department";
let currentFeatures = [];
let schoolFeatures = [];
let schoolFeatureIds = new Set();
let travelArea = null;
let travelRoadArea = null;
let travelRoadCircle = null;
let travelRenderMeasurement = null;
let travelOriginMarker = null;
let travelOriginLookupId = 0;
let travelPickMode = "";
let travelEnabled = false;
let schoolMode = false;
let schoolOverlay = false;
let schoolsVisible = true;
let schoolClustering = false;
let schoolLayerReady = false;
let schoolFitReportTimer = null;
let selectedCodes = new Set();
let currentRequestId = 0;
let currentParentCodes = [];
let currentSelectionCodes = [];
let currentMapStyle = "osm";
let mapStyleChangeId = 0;
let pendingError = "";
let popup = null;
function reportError(error) {
    const message = error && error.message ? error.message : String(error);
    if (bridge)
        bridge.reportMapError(message);
    else
        pendingError = message;
}

window.addEventListener("error", event => reportError(event.message));
window.addEventListener("unhandledrejection", event => reportError(event.reason));

