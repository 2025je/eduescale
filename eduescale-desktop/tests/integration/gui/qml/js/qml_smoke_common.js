window.mapTestScripts = window.mapTestScripts || {};
Object.assign(window.mapTestScripts, {
    async runCheck(check, marker) {
        try {
            await check();
            bridge.setTravelOriginDistrictFromWeb(marker);
        } catch (error) {
            bridge.reportMapError(String(error));
        }
    },
    async waitForCondition(condition, message) {
        const deadline = Date.now() + 10000;
        while (!condition()) {
            if (Date.now() >= deadline) throw new Error(message);
            await new Promise(resolve => setTimeout(resolve, 50));
        }
    },
    saveCamera() {
        window.cameraBeforeMaximize = {
            zoom: map.getZoom(),
            center: map.getCenter().toArray()
        };
    },
    waitForOriginArea(origin) {
        return this.waitForCondition(
            () => travelLayer.area && insidePolygon(origin, travelLayer.area.geometry.coordinates),
            'El área no sigue el marcador'
        );
    },
    async waitForMapResize() {
        const deadline = Date.now() + 10000;
        while (
            map.getCanvas().clientWidth !== map.getContainer().clientWidth ||
            map.getCanvas().clientHeight !== map.getContainer().clientHeight
        ) {
            if (Date.now() >= deadline) throw new Error('El mapa ampliado no se redimensionó');
            await new Promise(resolve => setTimeout(resolve, 50));
        }
    },
    async waitForRestoredCamera() {
        const deadline = Date.now() + 10000;
        while (
            !travelLayer.area ||
            Math.abs(map.getZoom() - cameraBeforeMaximize.zoom) > 0.001 ||
            Math.abs(map.getCenter().lng - cameraBeforeMaximize.center[0]) > 0.001 ||
            Math.abs(map.getCenter().lat - cameraBeforeMaximize.center[1]) > 0.001
        ) {
            if (Date.now() >= deadline) throw new Error('El mapa no conservó la vista o el área');
            await new Promise(resolve => setTimeout(resolve, 50));
        }
    },
});
