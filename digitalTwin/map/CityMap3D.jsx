import React, { useEffect, useRef, useState } from 'react';
import maplibregl from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
import {
  FALLBACK_BUILDINGS_GEOJSON,
  getBuildingColorExpression,
  registerBuildingLayer,
} from '../buildings/BuildingLayer';
import {
  ENVIRONMENT_LAYER_OPTIONS,
  FALLBACK_ENVIRONMENT_GEOJSON,
  FALLBACK_WIND_CORRIDORS_GEOJSON,
  getEnvironmentFillColorExpression,
  registerEnvironmentLayers,
} from '../environment/EnvironmentLayer';

export function CityMap3D({
  zonesGeoJson = FALLBACK_ENVIRONMENT_GEOJSON,
  buildingsGeoJson = FALLBACK_BUILDINGS_GEOJSON,
  windCorridorsGeoJson = FALLBACK_WIND_CORRIDORS_GEOJSON,
  initialCenter = [29.0365, 40.9898],
  initialZoom = 15.6,
  defaultEnvMetric = 'aqi',
  onSelectLocation,
  onSelectBuilding,
}) {
  const mapContainerRef = useRef(null);
  const mapRef = useRef(null);
  const [selectedZoneId, setSelectedZoneId] = useState(null);
  const [selectedBuildingId, setSelectedBuildingId] = useState(null);
  const [activeEnvMetric, setActiveEnvMetric] = useState(defaultEnvMetric);
  const [showWind, setShowWind] = useState(true);

  useEffect(() => {
    if (!mapContainerRef.current || mapRef.current) return;

    const map = new maplibregl.Map({
      container: mapContainerRef.current,
      style: 'https://tiles.openfreemap.org/styles/liberty',
      center: initialCenter,
      zoom: initialZoom,
      pitch: 55,
      bearing: -18,
      antialias: true,
    });

    map.addControl(new maplibregl.NavigationControl(), 'top-right');

    map.on('load', () => {
      // 1. Çevresel veri ve rüzgâr koridoru katmanları (en altta)
      registerEnvironmentLayers(
        map,
        zonesGeoJson,
        windCorridorsGeoJson,
        activeEnvMetric
      );

      // 2. Mahalle/Bölge sınır çizgisi
      map.addLayer({
        id: 'ecotwin-zones-outline',
        type: 'line',
        source: 'ecotwin-env-zones',
        paint: {
          'line-color': '#10b981',
          'line-width': 2,
        },
      });

      // 3. 3D Bina ekstrüzyon katmanı (üst katmanda)
      registerBuildingLayer(map, buildingsGeoJson, (buildingData) => {
        setSelectedBuildingId(buildingData.id);
        if (onSelectBuilding) {
          onSelectBuilding(buildingData);
        }
      });

      map.on('click', 'ecotwin-env-fill', (e) => {
        const buildingHits = map.queryRenderedFeatures(e.point, {
          layers: ['ecotwin-buildings-3d'],
        });
        if (buildingHits.length > 0) return;

        const feature = e.features?.[0];
        if (!feature) return;

        const props = feature.properties;
        setSelectedZoneId(props.id);

        if (onSelectLocation) {
          onSelectLocation({
            id: props.id,
            name: props.name,
            latitude: Number(props.latitude),
            longitude: Number(props.longitude),
            aqi: Number(props.aqi),
            temperature_c: Number(props.temperature_c),
            green_area_pct: Number(props.green_area_pct),
            solar_radiation_wm2: Number(props.solar_radiation_wm2),
          });
        }
      });

      map.on('mouseenter', 'ecotwin-env-fill', () => {
        map.getCanvas().style.cursor = 'pointer';
      });

      map.on('mouseleave', 'ecotwin-env-fill', () => {
        map.getCanvas().style.cursor = '';
      });
    });

    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.isStyleLoaded()) return;

    const envSource = map.getSource('ecotwin-env-zones');
    if (envSource) envSource.setData(zonesGeoJson);
  }, [zonesGeoJson]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.isStyleLoaded()) return;

    const buildingSource = map.getSource('ecotwin-buildings');
    if (buildingSource) buildingSource.setData(buildingsGeoJson);
  }, [buildingsGeoJson]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.isStyleLoaded()) return;

    const windSource = map.getSource('ecotwin-wind-corridors');
    if (windSource) windSource.setData(windCorridorsGeoJson);
  }, [windCorridorsGeoJson]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.getLayer('ecotwin-env-fill')) return;

    map.setPaintProperty(
      'ecotwin-env-fill',
      'fill-color',
      getEnvironmentFillColorExpression(activeEnvMetric)
    );
  }, [activeEnvMetric]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.getLayer('ecotwin-wind-lines')) return;

    const visibility = showWind ? 'visible' : 'none';
    map.setLayoutProperty('ecotwin-wind-lines', 'visibility', visibility);
    if (map.getLayer('ecotwin-wind-labels')) {
      map.setLayoutProperty('ecotwin-wind-labels', 'visibility', visibility);
    }
  }, [showWind]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.getLayer('ecotwin-zones-outline')) return;

    map.setPaintProperty('ecotwin-zones-outline', 'line-width', [
      'case',
      ['==', ['get', 'id'], selectedZoneId || ''],
      4,
      2,
    ]);
  }, [selectedZoneId]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.getLayer('ecotwin-buildings-3d')) return;

    map.setPaintProperty(
      'ecotwin-buildings-3d',
      'fill-extrusion-color',
      getBuildingColorExpression(selectedBuildingId)
    );
  }, [selectedBuildingId]);

  const isMockActive =
    zonesGeoJson?.meta?.is_mock ||
    buildingsGeoJson?.meta?.is_mock ||
    windCorridorsGeoJson?.meta?.is_mock;

  return (
    <div className="relative w-full h-full min-h-[500px] rounded-xl overflow-hidden border border-slate-700">
      <div ref={mapContainerRef} className="w-full h-full" />

      {/* Harita Üstü Çevresel Katman Seçici */}
      <div className="absolute top-3 left-3 z-10 flex flex-wrap items-center gap-1.5 bg-slate-900/90 backdrop-blur-sm p-2 rounded-lg border border-slate-700">
        {ENVIRONMENT_LAYER_OPTIONS.map((option) => (
          <button
            key={option.id}
            type="button"
            onClick={() => setActiveEnvMetric(option.id)}
            className={`px-2.5 py-1 text-xs font-medium rounded transition-colors ${
              activeEnvMetric === option.id
                ? 'bg-emerald-600 text-white'
                : 'bg-slate-800 text-slate-300 hover:bg-slate-700'
            }`}
          >
            {option.label}
          </button>
        ))}

        <button
          type="button"
          onClick={() => setShowWind((prev) => !prev)}
          className={`px-2.5 py-1 text-xs font-medium rounded border transition-colors ${
            showWind
              ? 'bg-sky-900/80 text-sky-200 border-sky-600'
              : 'bg-slate-800 text-slate-400 border-slate-700'
          }`}
        >
          Rüzgâr Koridoru: {showWind ? 'Açık' : 'Kapalı'}
        </button>
      </div>

      {isMockActive && (
        <span className="absolute bottom-3 left-3 bg-amber-950/90 text-amber-200 text-xs px-2.5 py-1 rounded border border-amber-700">
          Mock Veri Aktif (SampleData)
        </span>
      )}
    </div>
  );
}