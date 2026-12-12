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
import {
  FALLBACK_INTERVENTIONS_GEOJSON,
  FALLBACK_SIMULATED_ENVIRONMENT_GEOJSON,
  INTERVENTION_FILTER_OPTIONS,
  registerInterventionLayers,
  updateInterventionLayerState,
} from '../interventions/InterventionLayer';

export function CityMap3D({
  zonesGeoJson = FALLBACK_ENVIRONMENT_GEOJSON,
  simulatedZonesGeoJson = FALLBACK_SIMULATED_ENVIRONMENT_GEOJSON,
  buildingsGeoJson = FALLBACK_BUILDINGS_GEOJSON,
  windCorridorsGeoJson = FALLBACK_WIND_CORRIDORS_GEOJSON,
  interventionsGeoJson = FALLBACK_INTERVENTIONS_GEOJSON,
  initialCenter = [29.0365, 40.9898],
  initialZoom = 15.6,
  defaultEnvMetric = 'aqi',
  isSimulated,
  onSimulationModeChange,
  onSelectLocation,
  onSelectBuilding,
  onSelectIntervention,
}) {
  const mapContainerRef = useRef(null);
  const mapRef = useRef(null);
  const [selectedZoneId, setSelectedZoneId] = useState(null);
  const [selectedBuildingId, setSelectedBuildingId] = useState(null);
  const [activeEnvMetric, setActiveEnvMetric] = useState(defaultEnvMetric);
  const [showWind, setShowWind] = useState(true);
  const [simulationMode, setSimulationMode] = useState(Boolean(isSimulated));
  const [interventionFilter, setInterventionFilter] = useState('all');

  useEffect(() => {
    if (typeof isSimulated === 'boolean') {
      setSimulationMode(isSimulated);
    }
  }, [isSimulated]);

  const handleToggleSimulation = () => {
    setSimulationMode((prev) => {
      const next = !prev;
      if (onSimulationModeChange) {
        onSimulationModeChange(next);
      }
      return next;
    });
  };

  useEffect(() => {
    if (!mapContainerRef.current || mapRef.current) return;

    const initialZones = simulationMode ? simulatedZonesGeoJson : zonesGeoJson;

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
      // 1. Çevresel veri ve rüzgâr koridoru katmanları
      registerEnvironmentLayers(
        map,
        initialZones,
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

      // 3. 3D Bina ekstrüzyon katmanı
      registerBuildingLayer(map, buildingsGeoJson, (buildingData) => {
        setSelectedBuildingId(buildingData.id);
        if (onSelectBuilding) {
          onSelectBuilding(buildingData);
        }
      });

      // 4. 3D Müdahale simülasyon katmanları (Güneş paneli, yeşil çatı, ağaçlandırma)
      registerInterventionLayers(
        map,
        interventionsGeoJson,
        simulationMode,
        onSelectIntervention
      );

      map.on('click', 'ecotwin-env-fill', (e) => {
        const upperLayers = ['ecotwin-buildings-3d'];
        if (map.getLayer('ecotwin-interventions-3d')) {
          upperLayers.push('ecotwin-interventions-3d');
        }
        const upperHits = map.queryRenderedFeatures(e.point, {
          layers: upperLayers,
        });
        if (upperHits.length > 0) return;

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
            is_simulated: simulationMode,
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
    if (envSource) {
      envSource.setData(simulationMode ? simulatedZonesGeoJson : zonesGeoJson);
    }
  }, [simulationMode, zonesGeoJson, simulatedZonesGeoJson]);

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
    if (!map || !map.isStyleLoaded()) return;

    const interventionSource = map.getSource('ecotwin-interventions');
    if (interventionSource) interventionSource.setData(interventionsGeoJson);
  }, [interventionsGeoJson]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.isStyleLoaded()) return;

    updateInterventionLayerState(map, simulationMode, interventionFilter);
  }, [simulationMode, interventionFilter]);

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

  const activeZoneMeta = simulationMode
    ? simulatedZonesGeoJson?.meta
    : zonesGeoJson?.meta;

  const isMockActive =
    activeZoneMeta?.is_mock ||
    buildingsGeoJson?.meta?.is_mock ||
    windCorridorsGeoJson?.meta?.is_mock ||
    (simulationMode && interventionsGeoJson?.meta?.is_mock);

  return (
    <div className="relative w-full h-full min-h-[500px] rounded-xl overflow-hidden border border-slate-700">
      <div ref={mapContainerRef} className="w-full h-full" />

      {/* Harita Üstü Çevresel ve Simülasyon Kontrol Çubuğu */}
      <div className="absolute top-3 left-3 z-10 flex flex-col gap-2 max-w-[calc(100%-60px)]">
        <div className="flex flex-wrap items-center gap-1.5 bg-slate-900/90 backdrop-blur-sm p-2 rounded-lg border border-slate-700">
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
            Rüzgâr: {showWind ? 'Açık' : 'Kapalı'}
          </button>

          <button
            type="button"
            onClick={handleToggleSimulation}
            className={`px-2.5 py-1 text-xs font-semibold rounded border transition-colors ${
              simulationMode
                ? 'bg-indigo-600 text-white border-indigo-400'
                : 'bg-slate-800 text-slate-200 border-slate-600 hover:bg-slate-700'
            }`}
          >
            {simulationMode ? 'Mod: Simulated (Sonrası)' : 'Mod: Baseline (Mevcut)'}
          </button>
        </div>

        {/* Simülasyon Modu Aktifken Müdahale Filtreleri */}
        {simulationMode && (
          <div className="flex flex-wrap items-center gap-1.5 bg-slate-900/90 backdrop-blur-sm px-2 py-1.5 rounded-lg border border-indigo-700/70 w-fit">
            {INTERVENTION_FILTER_OPTIONS.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => setInterventionFilter(item.id)}
                className={`px-2 py-0.5 text-xs rounded transition-colors ${
                  interventionFilter === item.id
                    ? 'bg-indigo-600 text-white'
                    : 'bg-slate-800 text-slate-300 hover:bg-slate-700'
                }`}
              >
                {item.label}
              </button>
            ))}
          </div>
        )}
      </div>

      {/* Alt Bilgi ve Veri Etiketleri (Sözleşme Bölüm 5.1 & 10.4) */}
      <div className="absolute bottom-3 left-3 z-10 flex flex-wrap items-center gap-2">
        {simulationMode && (
          <span className="bg-indigo-950/90 text-indigo-200 text-xs px-2.5 py-1 rounded border border-indigo-600">
            Simülasyon Projeksiyonu (is_simulated: true)
          </span>
        )}
        {isMockActive && (
          <span className="bg-amber-950/90 text-amber-200 text-xs px-2.5 py-1 rounded border border-amber-700">
            Mock Veri Aktif (SampleData)
          </span>
        )}
      </div>
    </div>
  );
}