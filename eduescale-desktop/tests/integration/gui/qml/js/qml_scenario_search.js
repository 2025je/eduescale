window.mapTestScripts = window.mapTestScripts || {};
Object.assign(window.mapTestScripts, {
    showLimaForBaseDistrict() {
        map.jumpTo({center: [-77.03, -12.05], zoom: 10});
    },
    hasLimaDistrictOutline() {
        return map.getLayoutProperty("boundary-outline", "visibility") !== "none"
            && map.queryRenderedFeatures({layers: ["boundary-outline"]})
                .some(feature => String(feature.properties.mapId) === "150101");
    },
    baseDistrictPickActive() {
        return travelLayer.pickMode === "district";
    },
    clickLimaForBaseDistrict() {
        const point = map.project([-77.03, -12.05]);
        map.fire("click", {
            point,
            lngLat: map.unproject(point),
            originalEvent: {target: map.getCanvas()}
        });
    },
    checkClusteringInitiallyDisabled() {
        return (Promise.resolve().then(() => {
            if (schoolLayer.clustering || map.getSource('schools-live').workerOptions.geojsonVtOptions.cluster) {
                throw new Error('La agrupación debe iniciar desactivada');
            }
        }));
    },
    async checkHiddenSchoolBatch() {
        if (map.getLayoutProperty('school-points', 'visibility') !== 'none') {
            bridge.reportMapError('Los colegios ocultos siguen visibles');
        }
        const deadline = Date.now() + 10000;
        while ((await map.getSource('schools-live').getData()).features.length !== 1201) {
            if (Date.now() >= deadline) {
                bridge.reportMapError('Se perdieron colegios mientras estaban ocultos');
                break;
            }
            await new Promise(resolve => setTimeout(resolve, 50));
        }
    },
    async waitForResultsArea() {
        const deadline = Date.now() + 10000;
        while (
            !travelLayer.area ||
            !map.getLayer('travel-area-fill') ||
            (await map.getSource('schools-live').getData()).features.length !== 1201
        ) {
            if (Date.now() >= deadline) throw new Error('Falta el área o se ocultaron colegios en resultados');
            await new Promise(resolve => setTimeout(resolve, 50));
        }
    },
    checkRoadCircleRadius() {
        return (Promise.resolve().then(() => {
            const origin = travelLayer.origin;
            const circle = travelLayer.roadCircle.geometry.coordinates[0];
            const road = travelLayer.roadArea.features[0].geometry.coordinates[0];
            const distance = point => maplibregl.LngLat.convert(origin).distanceTo(maplibregl.LngLat.convert(point));
            const circleDistances = circle.map(distance);
            const radius = Math.max(...road.map(distance));
            if (
                Math.abs(Math.max(...circleDistances) - radius) > 1 ||
                Math.abs(Math.min(...circleDistances) - radius) > 1
            ) {
                throw new Error('El círculo no corresponde al área vial');
            }
        }));
    },
    checkRoadCircleAfterStyleChange() {
        return (new Promise(resolve => {
            map.once('style.load', () => setTimeout(() => {
                if (
                    !travelLayer.roadCircle ||
                    !map.getLayer('travel-road-circle-outline') ||
                    !map.getSource('travel-road-circle')
                ) {
                    bridge.reportMapError('Se perdió el círculo al cambiar el estilo');
                }
                resolve();
            }, 0));
            window.setMapStyle('topographic');
        }));
    },
    async waitForClusteredSchools() {
        const deadline = Date.now() + 10000;
        while (
            !schoolLayer.clustering ||
            !map.getLayer('school-clusters') ||
            !map.queryRenderedFeatures({ layers: ['school-clusters'] })
                .some(f => f.properties.point_count >= 1000)
        ) {
            if (Date.now() >= deadline) throw new Error('No se agruparon los colegios');
            await new Promise(resolve => setTimeout(resolve, 50));
        }
        if (!travelLayer.area) throw new Error('Se perdió el área de alcance');
        const data = await map.getSource('schools-live').getData();
        if (data.features.length !== 1201) throw new Error('Se perdieron colegios al agrupar');
    },
    checkHiddenSchoolsAfterStyleChange() {
        return (new Promise(resolve => {
            map.once('style.load', () => setTimeout(async () => {
                for (const id of [
                    'school-clusters', 'school-cluster-count', 'school-points', 'school-level-icons'
                ]) {
                    if (map.getLayoutProperty(id, 'visibility') !== 'none') {
                        bridge.reportMapError('Una capa de colegios no está oculta: ' + id);
                    }
                }
                if (!travelLayer.area) bridge.reportMapError('Se perdió el área de alcance');
                const deadline = Date.now() + 10000;
                while ((await map.getSource('schools-live').getData()).features.length !== 1201) {
                    if (Date.now() >= deadline) {
                        bridge.reportMapError('Se perdieron colegios ocultos');
                        break;
                    }
                    await new Promise(done => setTimeout(done, 50));
                }
                resolve();
            }, 0));
            window.setMapStyle('satellite');
        }));
    },
    async waitForVisibleClusters() {
        const deadline = Date.now() + 10000;
        while (
            !schoolLayer.clustering ||
            !map.getLayer('school-clusters') ||
            map.getLayoutProperty('school-clusters', 'visibility') !== 'visible'
        ) {
            if (Date.now() >= deadline) throw new Error('No se restauraron los colegios agrupados');
            await new Promise(resolve => setTimeout(resolve, 50));
        }
    },
    async waitForUnclusteredSchools() {
        const deadline = Date.now() + 10000;
        while (
            schoolLayer.clustering ||
            !map.getLayer('school-points') ||
            map.queryRenderedFeatures({ layers: ['school-clusters'] }).length ||
            map.queryRenderedFeatures({ layers: ['school-points'] }).length < 1000
        ) {
            if (Date.now() >= deadline) throw new Error('No se restauraron los puntos individuales');
            await new Promise(resolve => setTimeout(resolve, 50));
        }
    },
});
