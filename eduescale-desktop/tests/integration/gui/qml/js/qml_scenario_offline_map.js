window.mapTestScripts = window.mapTestScripts || {};
Object.assign(window.mapTestScripts, {
    async checkOfflineViewport(count, presentId, absentId, timeout = 15000) {
        const deadline = Date.now() + timeout;
        while (true) {
            const data = await map.getSource('schools-live').getData();
            const ids = new Set(data.features.map(feature => feature.id));
            const present = data.features.find(feature => feature.id === presentId);
            const rendered = present && map.queryRenderedFeatures(
                map.project(present.geometry.coordinates), {layers: ['school-points']}
            ).some(feature => feature.id === presentId);
            if (data.features.length === count && ids.has(presentId) && !ids.has(absentId) && rendered) {
                if (performance.memory && performance.memory.usedJSHeapSize > 256 * 1024 * 1024)
                    throw new Error('El mapa superó el límite de memoria JavaScript');
                return;
            }
            if (Date.now() >= deadline)
                throw new Error(`Los marcadores visibles no coinciden con la extensión: ${data.features.length}/${count}, presente=${ids.has(presentId)}, ausente=${!ids.has(absentId)}, dibujado=${Boolean(rendered)}`);
            await new Promise(resolve => setTimeout(resolve, 50));
        }
    },
    positionOfflineSchool(schoolId) {
        map.getSource('schools-live').setData({
            type: 'FeatureCollection',
            features: schoolLayer.features.map(feature => feature.id === schoolId ? {
                ...feature,
                geometry: {
                    type: 'Point',
                    coordinates: [-77.03, -12.05]
                }
            } : feature)
        });
        map.jumpTo({
            center: [-77.03, -12.05],
            zoom: 9
        });
    },
    async checkOfflineLayers() {
        const deadline = Date.now() + 10000;
        while (
            schoolLayer.features.length !== 2 ||
            !map.getSource('schools-live') ||
            !map.getLayer('school-points') ||
            !map.getLayer('boundary-fill')
        ) {
            if (Date.now() >= deadline) throw new Error('La capa offline no está lista');
            await new Promise(resolve => setTimeout(resolve, 50));
        }
        if (
            schoolLayer.clustering ||
            map.getSource('schools-live').workerOptions.geojsonVtOptions.cluster ||
            map.getLayoutProperty('school-points', 'visibility') !== 'visible' ||
            map.getLayoutProperty('boundary-fill', 'visibility') !== 'visible'
        ) {
            throw new Error('La capa offline no está visible');
        }
    },
    async checkOfflineClassification(schoolId) {
        const deadline = Date.now() + 10000;
        while (true) {
            const data = await map.getSource('schools-live').getData();
            const feature = data.features.find(item => item.id === schoolId);
            if (feature && feature.properties.gestionTipo === 'mixta' &&
                    feature.properties.nivelGlifos === 'P · S') return;
            if (Date.now() >= deadline) throw new Error('La clasificación offline no se actualizó');
            await new Promise(resolve => setTimeout(resolve, 50));
        }
    },
    async waitForSchoolAndBoundary() {
        const deadline = Date.now() + 10000;
        const point = map.project([-77.03, -12.05]);
        while (
            !map.queryRenderedFeatures(point, { layers: ['school-points'] }).length ||
            !map.queryRenderedFeatures(point, { layers: ['boundary-fill'] })
                .some(feature => featureCode(feature) === '150101')
        ) {
            if (Date.now() >= deadline) throw new Error('No se dibujaron el colegio y el límite de Lima');
            await new Promise(resolve => setTimeout(resolve, 50));
        }
    },
    clickOfflineSchool() {
        return ((function() {
            const point = map.project([-77.03, -12.05]);
            if (!map.queryRenderedFeatures(point, {
                    layers: ['school-points']
                }).length) bridge.reportMapError('No se dibujó el colegio para la prueba');
            const boundaries = map.queryRenderedFeatures(point, {
                layers: ['boundary-fill']
            });
            if (!boundaries.length || featureCode(boundaries[0]) !== '150101') bridge.reportMapError('El colegio no está sobre Lima en la prueba');
            map.fire('click', {
                point: point,
                lngLat: map.unproject(point),
                originalEvent: {
                    target: map.getCanvas()
                }
            });
        })());
    },
    pickOfflineSchoolOrigin() {
        return ((function() {
            window.pickTravelOrigin('point');
            const point = map.project([-77.03, -12.05]);
            map.fire('click', {
                point: point,
                lngLat: map.unproject(point),
                originalEvent: {
                    target: map.getCanvas()
                }
            });
        })());
    },
    clickOfflineBoundary() {
        return ((function() {
            const point = map.project([-76.9, -12.05]);
            const boundaries = map.queryRenderedFeatures(point, {
                layers: ['boundary-fill']
            });
            if (!boundaries.length || featureCode(boundaries[0]) !== '150103') bridge.reportMapError('No se encontró el límite de Lima para la prueba');
            map.fire('click', {
                point: point,
                lngLat: map.unproject(point),
                originalEvent: {
                    target: map.getCanvas()
                }
            });
        })());
    },
    async clickSchoolCluster() {
        map.getSource('schools-live').setData({
            type: 'FeatureCollection',
            features: schoolLayer.features.map(feature => ({
                ...feature,
                geometry: {
                    type: 'Point',
                    coordinates: [-77.03, -12.05]
                }
            }))
        });
        const point = map.project([-77.03, -12.05]);
        const deadline = Date.now() + 10000;
        while (!map.queryRenderedFeatures(point, {
                layers: ['school-clusters']
            }).length) {
            if (Date.now() >= deadline) throw new Error('No se dibujó el grupo para la prueba');
            await new Promise(resolve => setTimeout(resolve, 50));
        }
        const zoom = map.getZoom();
        map.fire('click', {
            point: point,
            lngLat: map.unproject(point),
            originalEvent: {
                target: map.getCanvas()
            }
        });
        while (map.getZoom() <= zoom) {
            if (Date.now() >= deadline) throw new Error('El clic en el grupo no amplió el mapa');
            await new Promise(resolve => setTimeout(resolve, 50));
        }
        map.getSource('schools-live').setData({
            type: 'FeatureCollection',
            features: JSON.parse(JSON.stringify(schoolLayer.features))
        });
    },
    checkAppendDuringStyleTransition() {
        return (Promise.resolve().then(() => {
            const getSource = map.getSource;
            const original = schoolLayer.features.map(feature => ({
                schoolId: feature.id,
                longitud: feature.geometry.coordinates[0],
                latitud: feature.geometry.coordinates[1],
                gestionTipo: feature.properties.gestionTipo,
                nivelGlifos: feature.properties.nivelGlifos
            }));
            map.getSource = function(id) {
                return id === "schools-live" ? null : getSource.call(this, id);
            };
            try {
                window.appendSchoolLocations([{
                    schoolId: "style-transition-test",
                    latitud: -12,
                    longitud: -77
                }]);
                if (!schoolLayer.features.some(feature => feature.id === "style-transition-test")) throw new Error("Se perdieron colegios al cambiar el estilo");
            } finally {
                map.getSource = getSource;
                window.clearSchoolLocations();
                window.appendSchoolLocations(original);
            }
        }));
    },
    pickDistrictOrigin() {
        return ((function() {
            const point = map.project(interiorPoint(currentFeatures.find(f => featureCode(f) === '150101').geometry));
            map.fire('click', {
                point: point,
                lngLat: map.unproject(point),
                originalEvent: {
                    target: map.getCanvas()
                }
            });
        })());
    },
    pickPointInsideDistrict() {
        return ((function() {
            window.pickTravelOrigin('point');
            const point = map.project(interiorPoint(currentFeatures.find(f => featureCode(f) === '150101').geometry));
            map.fire('click', {
                point: point,
                lngLat: map.unproject(point),
                originalEvent: {
                    target: map.getCanvas()
                }
            });
        })());
    },
    async checkTravelArea() {
        if (
            !travelLayer.area ||
            travelLayer.area.geometry.type !== 'Polygon' ||
            !map.getLayer('travel-area-fill') ||
            map.getPaintProperty('travel-area-fill', 'fill-color') !== '#D14333' ||
            map.getPaintProperty('travel-area-fill', 'fill-opacity') !== 0.18 ||
            !insidePolygon([-77.2, -12.1], travelLayer.area.geometry.coordinates) ||
            insidePolygon([-73.2, -3.7], travelLayer.area.geometry.coordinates)
        ) {
            throw new Error('El área de alcance no es válida');
        }
        const data = await map.getSource('schools-live').getData();
        if (data.features.length !== 2) throw new Error('Se ocultaron colegios fuera del área: ' + data.features.length);
    },
    checkOfflineStyleChange() {
        return (new Promise((resolve, reject) => {
            map.once('style.load', () => setTimeout(async () => {
                try {
                    if (!travelLayer.area || !map.getLayer('travel-area-fill')) throw new Error('Se perdió el área al cambiar el estilo');
                    if (schoolLayer.clustering || map.getSource('schools-live').workerOptions.geojsonVtOptions.cluster) {
                        throw new Error('Se perdió la opción de agrupación al cambiar el estilo');
                    }
                    const deadline = Date.now() + 10000;
                    while ((await map.getSource('schools-live').getData()).features.length !== 2) {
                        if (Date.now() >= deadline) throw new Error('Se perdieron colegios al cambiar el estilo');
                        await new Promise(done => setTimeout(done, 50));
                    }
                    resolve();
                } catch (error) {
                    reject(error);
                }
            }, 0));
            window.setMapStyle('topographic');
        }));
    },
    checkSuggestedDistrictHighlight() {
        return (Promise.resolve().then(() => {
            if (!map.getFeatureState({
                    source: 'boundaries',
                    sourceLayer: 'boundaries',
                    id: '150801'
                }).selected) throw new Error('Huacho no quedó resaltado en el mapa');
            const layerIds = map.getStyle().layers.map(layer => layer.id);
            if (
                layerIds.indexOf('travel-area-fill') > layerIds.indexOf('boundary-fill') ||
                layerIds.indexOf('travel-road-area-fill') > layerIds.indexOf('boundary-fill')
            ) {
                throw new Error('Las áreas de alcance ocultan los distritos seleccionados');
            }
        }));
    },
});
