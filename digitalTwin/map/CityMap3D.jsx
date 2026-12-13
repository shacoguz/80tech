import React, { useEffect, useRef, useState } from 'react';
import { Map, NavigationControl } from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
import {
  backendBuildingLayerId,
  FALLBACK_BUILDINGS_GEOJSON,
  registerBuildingLayer,
  registerTexturedBuildingLayers,
  setSelectedBuildingHighlight,
} from '../buildings/BuildingLayer';
import { registerBuildingTextures } from '../buildings/BuildingTextures';
import {
  FALLBACK_ENVIRONMENT_GEOJSON,
  FALLBACK_WIND_CORRIDORS_GEOJSON,
  registerAnalysisAreaLayer,
  registerEnvironmentLayers,
  registerGreenAreaLayer,
  setAirPollutionVisibility,
  setGreenAreaVisibility,
  setSolarRaysVisibility,
  setWindFlowVisibility,
} from '../environment/EnvironmentLayer';
import {
  buildSolar3DVolumetricFeatures,
  buildVisualLayersForCoordinate,
  computeAnimatedSolarParticles,
  computeAnimatedWindParticles,
  createCirclePolygonCoords,
  FALLBACK_POLLUTION_POINTS_GEOJSON,
  FALLBACK_SOLAR_RAYS_GEOJSON,
  normalizeExternalEnvironmentData,
} from '../environment/ExternalDataAdapter';
import {
  FALLBACK_INTERVENTIONS_GEOJSON,
  INTERVENTION_FILTER_OPTIONS,
  registerInterventionLayers,
  updateInterventionLayerState,
} from '../interventions/InterventionLayer';
import { applyScenarioOverlay } from './ScenarioOverlayLayer';

// OpenFreeMap binaları yalnızca görsel bağlamdır; backend analiz alanında bunlar gizlenir (çift çizim olmaz).
const OSM_BUILDING_CONTEXT_LAYERS = [
  'osm-bldg-ground-shadow',
  'osm-bldg-plinth',
  'osm-bldg-storefront',
  'osm-bldg-house-body',
  'osm-bldg-apt-body',
  'osm-bldg-tower-body',
  'osm-bldg-roof-terracotta',
  'osm-bldg-roof-slate',
];

const OSM_BUILDING_INTERACTIVE_LAYERS = [
  'osm-bldg-house-body',
  'osm-bldg-apt-body',
  'osm-bldg-tower-body',
  'osm-bldg-roof-terracotta',
  'osm-bldg-roof-slate',
];

const GLOBE_SATELLITE_3D_STYLE = {
  version: 8,
  name: 'EcoTwin Ultra-Detailed 3D City',
  projection: {
    type: 'globe',
  },
  glyphs: 'https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf',
  sources: {
    'esri-satellite': {
      type: 'raster',
      tiles: [
        'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
      ],
      tileSize: 256,
      maxzoom: 17,
      attribution: 'Esri World Imagery',
    },
    openfreemap: {
      type: 'vector',
      url: 'https://tiles.openfreemap.org/planet',
    },
    'ecotwin-terrain': {
      type: 'raster-dem',
      tiles: [
        'https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png',
      ],
      tileSize: 256,
      maxzoom: 14,
      encoding: 'terrarium',
    },
  },
  layers: [
    {
      id: 'base-ground-fallback',
      type: 'background',
      paint: {
        'background-color': '#0f172a',
      },
    },
    {
      id: 'satellite-base',
      type: 'raster',
      source: 'esri-satellite',
      minzoom: 0,
      maxzoom: 22,
      paint: {
        'raster-fade-duration': 150,
        'raster-contrast': 0.12,
        'raster-saturation': 0.14,
        'raster-brightness-max': 0.94,
      },
    },
    {
      id: 'osm-park-overlay',
      type: 'fill',
      source: 'openfreemap',
      'source-layer': 'landcover',
      minzoom: 11,
      filter: ['in', ['get', 'class'], ['literal', ['wood', 'grass', 'park']]],
      paint: {
        'fill-color': '#15803d',
        'fill-opacity': 0.18,
      },
    },
    {
      id: 'osm-water-overlay',
      type: 'fill',
      source: 'openfreemap',
      'source-layer': 'water',
      paint: {
        'fill-color': '#0284c7',
        'fill-opacity': 0.28,
      },
    },
    {
      id: 'osm-roads-casing',
      type: 'line',
      source: 'openfreemap',
      'source-layer': 'transportation',
      minzoom: 12,
      paint: {
        'line-color': 'rgba(2, 6, 23, 0.72)',
        'line-width': ['interpolate', ['linear'], ['zoom'], 12, 1.6, 18, 11],
      },
    },
    {
      id: 'osm-roads-subtle',
      type: 'line',
      source: 'openfreemap',
      'source-layer': 'transportation',
      minzoom: 12,
      paint: {
        'line-color': 'rgba(226, 232, 240, 0.48)',
        'line-width': ['interpolate', ['linear'], ['zoom'], 12, 0.8, 18, 7.5],
      },
    },
    {
      id: 'osm-bldg-ground-shadow',
      type: 'fill',
      source: 'openfreemap',
      'source-layer': 'building',
      minzoom: 14,
      filter: ['!=', ['get', 'hide_3d'], true],
      paint: {
        'fill-color': '#020617',
        'fill-opacity': 0.42,
        'fill-translate': [4, 4],
      },
    },
    {
      id: 'osm-bldg-plinth',
      type: 'fill-extrusion',
      source: 'openfreemap',
      'source-layer': 'building',
      minzoom: 14,
      filter: ['!=', ['get', 'hide_3d'], true],
      paint: {
        'fill-extrusion-color': '#1e293b',
        'fill-extrusion-base': ['coalesce', ['get', 'render_min_height'], 0],
        'fill-extrusion-height': [
          '+',
          ['coalesce', ['get', 'render_min_height'], 0],
          1.5,
        ],
        'fill-extrusion-opacity': 0.96,
      },
    },
    {
      id: 'osm-bldg-storefront',
      type: 'fill-extrusion',
      source: 'openfreemap',
      'source-layer': 'building',
      minzoom: 14.5,
      filter: [
        'all',
        ['!=', ['get', 'hide_3d'], true],
        ['>', ['coalesce', ['get', 'render_height'], 8], 11],
      ],
      paint: {
        'fill-extrusion-pattern': 'storefront-day',
        'fill-extrusion-base': [
          '+',
          ['coalesce', ['get', 'render_min_height'], 0],
          1.5,
        ],
        'fill-extrusion-height': [
          '+',
          ['coalesce', ['get', 'render_min_height'], 0],
          4.2,
        ],
        'fill-extrusion-vertical-gradient': true,
        'fill-extrusion-opacity': 0.96,
      },
    },
    {
      id: 'osm-bldg-house-body',
      type: 'fill-extrusion',
      source: 'openfreemap',
      'source-layer': 'building',
      minzoom: 13.5,
      filter: [
        'all',
        ['!=', ['get', 'hide_3d'], true],
        ['<=', ['coalesce', ['get', 'render_height'], 8], 11],
      ],
      paint: {
        'fill-extrusion-pattern': 'facade-house-day',
        'fill-extrusion-base': [
          '+',
          ['coalesce', ['get', 'render_min_height'], 0],
          1.4,
        ],
        'fill-extrusion-height': ['coalesce', ['get', 'render_height'], 7.5],
        'fill-extrusion-vertical-gradient': true,
        'fill-extrusion-opacity': 0.96,
      },
    },
    {
      id: 'osm-bldg-apt-body',
      type: 'fill-extrusion',
      source: 'openfreemap',
      'source-layer': 'building',
      minzoom: 13.5,
      filter: [
        'all',
        ['!=', ['get', 'hide_3d'], true],
        ['>', ['coalesce', ['get', 'render_height'], 8], 11],
        ['<=', ['coalesce', ['get', 'render_height'], 8], 24],
      ],
      paint: {
        'fill-extrusion-pattern': 'facade-apt-day',
        'fill-extrusion-base': [
          '+',
          ['coalesce', ['get', 'render_min_height'], 0],
          4.1,
        ],
        'fill-extrusion-height': ['coalesce', ['get', 'render_height'], 15],
        'fill-extrusion-vertical-gradient': true,
        'fill-extrusion-opacity': 0.96,
      },
    },
    {
      id: 'osm-bldg-tower-body',
      type: 'fill-extrusion',
      source: 'openfreemap',
      'source-layer': 'building',
      minzoom: 13.5,
      filter: [
        'all',
        ['!=', ['get', 'hide_3d'], true],
        ['>', ['coalesce', ['get', 'render_height'], 8], 24],
      ],
      paint: {
        'fill-extrusion-pattern': 'facade-tower-day',
        'fill-extrusion-base': [
          '+',
          ['coalesce', ['get', 'render_min_height'], 0],
          4.1,
        ],
        'fill-extrusion-height': ['coalesce', ['get', 'render_height'], 28],
        'fill-extrusion-vertical-gradient': true,
        'fill-extrusion-opacity': 0.96,
      },
    },
    {
      id: 'osm-bldg-roof-terracotta',
      type: 'fill-extrusion',
      source: 'openfreemap',
      'source-layer': 'building',
      minzoom: 14,
      filter: [
        'all',
        ['!=', ['get', 'hide_3d'], true],
        ['<=', ['coalesce', ['get', 'render_height'], 8], 20],
      ],
      paint: {
        'fill-extrusion-pattern': 'roof-terracotta',
        'fill-extrusion-base': ['coalesce', ['get', 'render_height'], 7.5],
        'fill-extrusion-height': [
          '+',
          ['coalesce', ['get', 'render_height'], 7.5],
          0.95,
        ],
        'fill-extrusion-opacity': 0.98,
      },
    },
    {
      id: 'osm-bldg-roof-slate',
      type: 'fill-extrusion',
      source: 'openfreemap',
      'source-layer': 'building',
      minzoom: 14,
      filter: [
        'all',
        ['!=', ['get', 'hide_3d'], true],
        ['>', ['coalesce', ['get', 'render_height'], 8], 20],
      ],
      paint: {
        'fill-extrusion-pattern': 'roof-slate',
        'fill-extrusion-base': ['coalesce', ['get', 'render_height'], 24],
        'fill-extrusion-height': [
          '+',
          ['coalesce', ['get', 'render_height'], 24],
          0.85,
        ],
        'fill-extrusion-opacity': 0.98,
      },
    },
    {
      id: 'osm-place-labels',
      type: 'symbol',
      source: 'openfreemap',
      'source-layer': 'place',
      minzoom: 2.5,
      layout: {
        'text-field': ['coalesce', ['get', 'name:tr'], ['get', 'name']],
        'text-font': ['Noto Sans Regular'],
        'text-size': ['interpolate', ['linear'], ['zoom'], 2.5, 11, 13, 15],
      },
      paint: {
        'text-color': '#f8fafc',
        'text-halo-color': 'rgba(2, 6, 23, 0.92)',
        'text-halo-width': 1.6,
      },
    },
    {
      id: 'osm-road-labels',
      type: 'symbol',
      source: 'openfreemap',
      'source-layer': 'transportation_name',
      minzoom: 14.5,
      layout: {
        'symbol-placement': 'line',
        'text-field': ['coalesce', ['get', 'name:tr'], ['get', 'name']],
        'text-font': ['Noto Sans Regular'],
        'text-size': 11,
      },
      paint: {
        'text-color': '#f1f5f9',
        'text-halo-color': 'rgba(2, 6, 23, 0.92)',
        'text-halo-width': 1.4,
      },
    },
  ],
};

// Orijinal OpenFreeMap bina katman tasarımı, backend binaları için şablon olarak kullanılır.
const OSM_BUILDING_TEMPLATES = GLOBE_SATELLITE_3D_STYLE.layers.filter((layer) =>
  OSM_BUILDING_CONTEXT_LAYERS.includes(layer.id)
);
const BACKEND_BUILDING_LAYERS = OSM_BUILDING_TEMPLATES.map((layer) => backendBuildingLayerId(layer.id));

export function CityMap3D({
  zonesGeoJson = FALLBACK_ENVIRONMENT_GEOJSON,
  buildingsGeoJson = FALLBACK_BUILDINGS_GEOJSON,
  windCorridorsGeoJson = FALLBACK_WIND_CORRIDORS_GEOJSON,
  pollutionPointsGeoJson = FALLBACK_POLLUTION_POINTS_GEOJSON,
  solarRaysGeoJson = FALLBACK_SOLAR_RAYS_GEOJSON,
  interventionsGeoJson = FALLBACK_INTERVENTIONS_GEOJSON,
  externalEnvData = null,
  dataEndpointUrl = null,
  initialCenter = [32.6380, 36.0],
  initialZoom = 2.1,
  initialPitch,
  initialBearing,
  isSimulated,
  flyToTarget = null,
  onSimulationModeChange,
  onSelectLocation,
  onSelectBuilding,
  onSelectIntervention,
  // CityCo ana arayüzü: Baseline/Simulated düğmesi ve haritadaki koordinat kutusu gizlenebilir (twin-preview
  // varsayılanları korur). selectedPoint: dışarıdan (ör. konum araması) seçilen nokta; tıklama ile aynı işlenir.
  showSimulationToggle = true,
  showCoordinatePopup = true,
  selectedPoint = null,
  // CityCo: AI senaryosunun temsili görselleştirmesi (twin_visual_hints) ve görünmezken animasyonu durdurma.
  scenarioOverlay = null,
  animationsPaused = false,
}) {
  const mapContainerRef = useRef(null);
  const mapRef = useRef(null);
  const showWindFlowRef = useRef(true);
  const showSolarRaysRef = useRef(true);
  const simulationModeRef = useRef(Boolean(isSimulated));
  const externalNormalizedRef = useRef(null);
  const selectedCoordRef = useRef(null);
  const windCurvesRef = useRef(null);
  const solarRaysRef = useRef(null);
  const osmBaseFiltersRef = useRef(null);
  const pendingFlyRef = useRef(null);
  const lastProfilePointRef = useRef(null);
  const mapLoadedRef = useRef(false);
  const scenarioOverlayRef = useRef(scenarioOverlay);
  const animationControlRef = useRef(null);
  const animationsPausedRef = useRef(animationsPaused);

  const [selectedBuildingId, setSelectedBuildingId] = useState(null);
  const [selectedCoordPopup, setSelectedCoordPopup] = useState(null);
  const [copiedPopup, setCopiedPopup] = useState(false);

  const [showWindFlow, setShowWindFlow] = useState(true);
  const [showAirPollution, setShowAirPollution] = useState(true);
  const [showGreenAreas, setShowGreenAreas] = useState(false);
  const [showSolarRays, setShowSolarRays] = useState(true);
  const [isNightMode, setIsNightMode] = useState(false);

  const [simulationMode, setSimulationMode] = useState(Boolean(isSimulated));
  const [interventionFilter, setInterventionFilter] = useState('all');

  const applyVisualsAroundCoordinate = (lng, lat, simMode = simulationModeRef.current) => {
    const map = mapRef.current;

    // Yalnızca bu koordinata ait veri kullanılır; başka bir noktanın verisi buraya çizilmez.
    const data = externalNormalizedRef.current;
    const samePoint = !data?.point ||
      (Math.abs(data.point.latitude - lat) < 1e-5 && Math.abs(data.point.longitude - lng) < 1e-5);
    const built = buildVisualLayersForCoordinate(
      lng,
      lat,
      samePoint ? data : null,
      simMode
    );

    windCurvesRef.current = built.windCorridorsGeoJson;
    solarRaysRef.current = built.solarRaysGeoJson;

    if (map) {
      const envSource = map.getSource('ecotwin-env-zones');
      if (envSource) envSource.setData(built.zonesGeoJson);

      const pollutionSource = map.getSource('ecotwin-pollution-points');
      if (pollutionSource) pollutionSource.setData(built.pollutionPointsGeoJson);

      const windSource = map.getSource('ecotwin-wind-corridors');
      if (windSource) windSource.setData(built.windCorridorsGeoJson);

      const solarSource = map.getSource('ecotwin-solar-rays');
      if (solarSource) solarSource.setData(built.solarRaysGeoJson);

      const solar3DHaloSource = map.getSource('ecotwin-solar-3d-halo');
      if (solar3DHaloSource) solar3DHaloSource.setData(built.solar3DHaloGeoJson);

      const solar3DBeamsSource = map.getSource('ecotwin-solar-3d-beams');
      if (solar3DBeamsSource) solar3DBeamsSource.setData(built.solar3DBeamsGeoJson);

      const solarGroundSpotsSource = map.getSource('ecotwin-solar-ground-spots');
      if (solarGroundSpotsSource) {
        solarGroundSpotsSource.setData(built.solarGroundSpotsGeoJson);
      }

      const pinSource = map.getSource('ecotwin-selected-point');
      if (pinSource) {
        pinSource.setData({
          type: 'FeatureCollection',
          features: [
            {
              type: 'Feature',
              properties: { latitude: lat, longitude: lng },
              geometry: { type: 'Point', coordinates: [lng, lat] },
            },
          ],
        });
      }
    }

    return built.telemetry;
  };

  // OpenFreeMap bağlam binalarını backend analiz dairesi içinde gizler (MapLibre 'distance' ifadesi).
  const applyOsmContextMask = (map, normalized) => {
    if (!osmBaseFiltersRef.current) {
      osmBaseFiltersRef.current = {};
      OSM_BUILDING_CONTEXT_LAYERS.forEach((id) => {
        if (map.getLayer(id)) osmBaseFiltersRef.current[id] = map.getFilter(id) || null;
      });
    }
    const hasBackendBuildings = (normalized?.buildingsGeoJson?.features?.length || 0) > 0
      && !normalized?.buildingsGeoJson?.truncated;
    Object.entries(osmBaseFiltersRef.current).forEach(([id, base]) => {
      if (!map.getLayer(id)) return;
      let filter = base;
      if (hasBackendBuildings && normalized.point && normalized.analysisRadiusM) {
        const outside = ['>', ['distance', {
          type: 'Point', coordinates: [normalized.point.longitude, normalized.point.latitude],
        }], normalized.analysisRadiusM];
        filter = base ? ['all', base, outside] : outside;
      }
      try {
        map.setFilter(id, filter);
      } catch (_) {}
    });
  };

  const applyProfileLayers = (normalized) => {
    const map = mapRef.current;
    if (!map || !map.getSource('ecotwin-buildings')) return;
    const empty = { type: 'FeatureCollection', features: [] };
    const isProfile = normalized?.kind === 'location_profile';
    const buildingsSource = map.getSource('ecotwin-buildings');
    if (buildingsSource) buildingsSource.setData(isProfile ? normalized.buildingsGeoJson : buildingsGeoJson);
    const greenSource = map.getSource('cityco-green-areas');
    if (greenSource) greenSource.setData(isProfile ? normalized.greenAreasGeoJson : empty);
    const areaSource = map.getSource('cityco-analysis-area');
    if (areaSource) {
      areaSource.setData(isProfile && normalized.point && normalized.analysisRadiusM ? {
        type: 'FeatureCollection',
        features: [{
          type: 'Feature',
          properties: { radius_m: normalized.analysisRadiusM },
          geometry: {
            type: 'Polygon',
            coordinates: createCirclePolygonCoords(normalized.point.longitude, normalized.point.latitude,
              normalized.analysisRadiusM, 72),
          },
        }],
      } : empty);
    }
    applyOsmContextMask(map, isProfile ? normalized : null);
    // Aynı noktanın verisi yeniden uygulanırsa (ör. senaryo zamanı) kullanıcının bina seçimi korunur.
    const pointKey = isProfile && normalized.point ? `${normalized.point.latitude},${normalized.point.longitude}` : null;
    const samePoint = pointKey !== null && pointKey === lastProfilePointRef.current;
    lastProfilePointRef.current = pointKey;
    setSelectedBuildingId((prev) => (samePoint && prev ? prev : isProfile ? normalized.selectedBuildingId : null));
  };

  const ingestExternalData = (payload) => {
    const normalized = normalizeExternalEnvironmentData(payload);
    if (!normalized) return;
    externalNormalizedRef.current = normalized;
    if (normalized.point) {
      selectedCoordRef.current = { ...normalized.point };
      setSelectedCoordPopup({ ...normalized.point });
    }
    applyProfileLayers(normalized);
    if (selectedCoordRef.current) {
      applyVisualsAroundCoordinate(
        selectedCoordRef.current.longitude,
        selectedCoordRef.current.latitude,
        simulationModeRef.current
      );
    }
  };

  useEffect(() => {
    if (!externalEnvData) {
      // Veri kaldırıldı (yeni konum yükleniyor veya hata): eski konumun binaları/görselleri gösterilmez.
      if (externalNormalizedRef.current) {
        externalNormalizedRef.current = null;
        applyProfileLayers(null);
        if (selectedCoordRef.current) {
          applyVisualsAroundCoordinate(selectedCoordRef.current.longitude, selectedCoordRef.current.latitude);
        }
      }
      return;
    }
    ingestExternalData(externalEnvData);
  }, [externalEnvData]);

  const flyCamera = (target) => {
    const map = mapRef.current;
    if (!map || !target) return;
    map.flyTo({
      center: [target.longitude, target.latitude],
      zoom: target.zoom ?? 16.2,
      pitch: target.pitch ?? 54,
      bearing: target.bearing ?? -22,
      duration: target.duration ?? 2600,
      essential: true,
    });
  };

  useEffect(() => {
    if (!flyToTarget) return;
    if (mapLoadedRef.current) flyCamera(flyToTarget);
    else pendingFlyRef.current = flyToTarget;
  }, [flyToTarget]);

  // Dışarıdan seçilen nokta (arama sonucu): işaretçi konur, eski konumun katmanları temizlenir; veri uydurulmaz.
  useEffect(() => {
    if (!selectedPoint) return;
    const { latitude, longitude } = selectedPoint;
    const prev = selectedCoordRef.current;
    if (prev && Math.abs(prev.latitude - latitude) < 1e-7 && Math.abs(prev.longitude - longitude) < 1e-7) return;
    selectedCoordRef.current = { latitude, longitude };
    setSelectedCoordPopup({ latitude, longitude });
    setSelectedBuildingId(null);
    const data = externalNormalizedRef.current;
    const samePoint = data?.point
      && Math.abs(data.point.latitude - latitude) < 1e-5 && Math.abs(data.point.longitude - longitude) < 1e-5;
    if (!samePoint && data) {
      externalNormalizedRef.current = null;
      applyProfileLayers(null);
    }
    if (mapLoadedRef.current) applyVisualsAroundCoordinate(longitude, latitude, simulationModeRef.current);
  }, [selectedPoint?.latitude, selectedPoint?.longitude]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!dataEndpointUrl) return;
    let isCancelled = false;

    fetch(dataEndpointUrl)
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
      })
      .then((payload) => {
        if (isCancelled) return;
        ingestExternalData(payload);
      })
      .catch(() => {});

    return () => {
      isCancelled = true;
    };
  }, [dataEndpointUrl]);

  useEffect(() => {
    const handleCustomExternalData = (event) => {
      ingestExternalData(event?.detail);
    };

    window.addEventListener('ecotwin:external-data', handleCustomExternalData);
    return () => {
      window.removeEventListener('ecotwin:external-data', handleCustomExternalData);
    };
  }, []);

  useEffect(() => {
    showWindFlowRef.current = showWindFlow;
  }, [showWindFlow]);

  useEffect(() => {
    showSolarRaysRef.current = showSolarRays;
  }, [showSolarRays]);

  useEffect(() => {
    simulationModeRef.current = simulationMode;
    if (selectedCoordRef.current) {
      applyVisualsAroundCoordinate(
        selectedCoordRef.current.longitude,
        selectedCoordRef.current.latitude,
        simulationMode
      );
    }
  }, [simulationMode]);

  useEffect(() => {
    if (typeof isSimulated === 'boolean') {
      setSimulationMode(isSimulated);
    }
  }, [isSimulated]);

  // Gece / Gündüz Görünümü ve Güneş Işıkları 3D Aydınlatma Senkronizasyonu
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    const suffix = isNightMode ? 'night' : 'day';
    [
      ['osm-bldg-storefront', 'storefront'],
      ['osm-bldg-house-body', 'facade-house'],
      ['osm-bldg-apt-body', 'facade-apt'],
      ['osm-bldg-tower-body', 'facade-tower'],
    ].forEach(([layerId, pattern]) => {
      [layerId, backendBuildingLayerId(layerId)].forEach((id) => {
        if (map.getLayer(id)) {
          map.setPaintProperty(id, 'fill-extrusion-pattern', `${pattern}-${suffix}`);
        }
      });
    });
    if (map.getLayer('satellite-base')) {
      map.setPaintProperty('satellite-base', 'raster-brightness-max', isNightMode ? 0.32 : 0.94);
    }

    try {
      map.setSky({
        'sky-color': isNightMode ? '#020617' : '#0f172a',
        'horizon-color': isNightMode ? '#0f172a' : showSolarRays ? '#92400e' : '#1e3a8a',
        'sky-horizon-blend': 0.5,
        'horizon-fog-blend': 0.45,
        'fog-color': isNightMode ? '#020617' : '#0f172a',
        'fog-ground-blend': 0.2,
        'atmosphere-blend': ['interpolate', ['linear'], ['zoom'], 1, 1, 5, 0.35, 7, 0],
      });
    } catch (_) {}

    try {
      map.setLight({
        anchor: 'viewport',
        color: isNightMode ? '#93c5fd' : showSolarRays ? '#fde68a' : '#e2e8f0',
        intensity: isNightMode ? 0.32 : showSolarRays ? 0.82 : 0.5,
        position: showSolarRays ? [1.6, 215, 32] : [1.4, 140, 45],
      });
    } catch (_) {}
  }, [isNightMode, showSolarRays]);

  const handleToggleDayNight = () => {
    setIsNightMode((prev) => {
      const nextIsNight = !prev;
      setShowSolarRays(!nextIsNight);
      return nextIsNight;
    });
  };

  const handleToggleSimulation = () => {
    setSimulationMode((prev) => {
      const next = !prev;
      if (onSimulationModeChange) {
        onSimulationModeChange(next);
      }
      return next;
    });
  };

  const handleFlyToGlobe = () => {
    if (!mapRef.current) return;
    try {
      mapRef.current.setProjection({ type: 'globe' });
    } catch (_) {}
    mapRef.current.flyTo({
      center: [32.6380, 36.0],
      zoom: 2.1,
      pitch: 10,
      bearing: 0,
      duration: 1600,
    });
  };

  const handleCopyPopupCoords = () => {
    if (!selectedCoordPopup) return;
    const text = `${selectedCoordPopup.latitude}, ${selectedCoordPopup.longitude}`;
    if (navigator.clipboard?.writeText) {
      navigator.clipboard.writeText(text).catch(() => {});
    }
    setCopiedPopup(true);
    setTimeout(() => setCopiedPopup(false), 1600);
  };

  useEffect(() => {
    if (!mapContainerRef.current || mapRef.current) return;

    let animationFrameId = null;
    let windPhase = 0;
    let solarPhase = 0;
    let lastTime = performance.now();

    const resolvedPitch =
      typeof initialPitch === 'number' ? initialPitch : initialZoom < 6 ? 10 : 54;
    const resolvedBearing =
      typeof initialBearing === 'number' ? initialBearing : initialZoom < 6 ? 0 : -22;

    let map;
    try {
      map = new Map({
        container: mapContainerRef.current,
        style: GLOBE_SATELLITE_3D_STYLE,
        center: initialCenter,
        zoom: initialZoom,
        minZoom: 1.5,
        maxZoom: 18.5,
        maxPitch: 56,
        pitch: resolvedPitch,
        bearing: resolvedBearing,
        antialias: true,
      });
    } catch (_) {
      return;
    }

    map.addControl(new NavigationControl({ visualizePitch: true }), 'top-right');

    registerBuildingTextures(map);

    map.on('styleimagemissing', () => {
      registerBuildingTextures(map);
    });

    map.on('zoom', () => {
      const currentZoom = map.getZoom();
      try {
        const currentProj = map.getProjection()?.type;
        if (currentZoom < 6 && currentProj !== 'globe') {
          map.setProjection({ type: 'globe' });
        } else if (currentZoom >= 6 && currentProj === 'globe') {
          map.setProjection({ type: 'mercator' });
        }
      } catch (_) {}
    });

    map.on('style.load', () => {
      registerBuildingTextures(map);

      try {
        map.setProjection({
          type: initialZoom < 6 ? 'globe' : 'mercator',
        });
      } catch (_) {}

      try {
        map.setSky({
          'sky-color': '#0f172a',
          'horizon-color': '#92400e',
          'sky-horizon-blend': 0.5,
          'horizon-fog-blend': 0.45,
          'fog-color': '#0f172a',
          'fog-ground-blend': 0.2,
          'atmosphere-blend': ['interpolate', ['linear'], ['zoom'], 1, 1, 5, 0.35, 7, 0],
        });
      } catch (_) {}

      try {
        map.setLight({
          anchor: 'viewport',
          color: '#fde68a',
          intensity: 0.82,
          position: [1.6, 215, 32],
        });
      } catch (_) {}
    });

    map.on('load', () => {
      registerGreenAreaLayer(map, undefined, false);
      registerAnalysisAreaLayer(map);
      registerEnvironmentLayers(
        map,
        zonesGeoJson,
        windCorridorsGeoJson,
        pollutionPointsGeoJson,
        solarRaysGeoJson
      );

      registerBuildingLayer(map, buildingsGeoJson, (buildingData) => {
        setSelectedBuildingId(buildingData.id);
        if (onSelectBuilding) {
          onSelectBuilding(buildingData);
        }
      }, BACKEND_BUILDING_LAYERS);
      // Orijinal dokulu bina görünümü backend binalarına uygulanır (çevre katmanlarının altına).
      registerTexturedBuildingLayers(map, OSM_BUILDING_TEMPLATES, 'ecotwin-env-fill');

      registerInterventionLayers(
        map,
        interventionsGeoJson,
        simulationMode,
        (item) => {
          if (onSelectIntervention) onSelectIntervention(item);
        }
      );

      mapLoadedRef.current = true;
      if (pendingFlyRef.current) {
        flyCamera(pendingFlyRef.current);
        pendingFlyRef.current = null;
      }

      if (externalNormalizedRef.current) {
        applyProfileLayers(externalNormalizedRef.current);
        if (selectedCoordRef.current) {
          applyVisualsAroundCoordinate(
            selectedCoordRef.current.longitude,
            selectedCoordRef.current.latitude,
            simulationModeRef.current
          );
        }
      }

      if (!map.getSource('ecotwin-selected-point')) {
        map.addSource('ecotwin-selected-point', {
          type: 'geojson',
          data: { type: 'FeatureCollection', features: [] },
        });
      }

      if (!map.getLayer('ecotwin-selected-point-ring')) {
        map.addLayer({
          id: 'ecotwin-selected-point-ring',
          type: 'circle',
          source: 'ecotwin-selected-point',
          paint: {
            'circle-radius': ['interpolate', ['linear'], ['zoom'], 3, 4, 11, 7, 15.6, 10],
            'circle-color': '#38bdf8',
            'circle-opacity': 0.24,
            'circle-stroke-width': 1.5,
            'circle-stroke-color': '#38bdf8',
          },
        });
      }

      if (!map.getLayer('ecotwin-selected-point-core')) {
        map.addLayer({
          id: 'ecotwin-selected-point-core',
          type: 'circle',
          source: 'ecotwin-selected-point',
          paint: {
            'circle-radius': ['interpolate', ['linear'], ['zoom'], 3, 2, 11, 3.5, 15.6, 4.5],
            'circle-color': '#0ea5e9',
            'circle-stroke-width': ['interpolate', ['linear'], ['zoom'], 3, 1, 12, 2],
            'circle-stroke-color': '#ffffff',
          },
        });
      }

      if (selectedCoordRef.current && !externalNormalizedRef.current) {
        applyVisualsAroundCoordinate(
          selectedCoordRef.current.longitude,
          selectedCoordRef.current.latitude,
          simulationModeRef.current
        );
      }

      // Windy rüzgâr + 3D "ışık süzmesi" parıltı animasyon döngüsü
      const animateEnvironmentEffects = (now) => {
        const dt = now - lastTime;
        lastTime = now;

        if (showWindFlowRef.current && windCurvesRef.current) {
          windPhase = (windPhase + dt * 0.00055) % 1;
          const particleSource = map.getSource('ecotwin-wind-particles');
          if (particleSource) {
            particleSource.setData(
              computeAnimatedWindParticles(windCurvesRef.current, windPhase)
            );
          }
        }

        if (showSolarRaysRef.current && solarRaysRef.current) {
          solarPhase = (solarPhase + dt * 0.00048) % 1;

          const { beamsGeoJson } = buildSolar3DVolumetricFeatures(
            solarRaysRef.current,
            solarPhase
          );
          const solar3DBeamsSource = map.getSource('ecotwin-solar-3d-beams');
          if (solar3DBeamsSource) {
            solar3DBeamsSource.setData(beamsGeoJson);
          }

          const solarParticleSource = map.getSource('ecotwin-solar-particles');
          if (solarParticleSource) {
            solarParticleSource.setData(
              computeAnimatedSolarParticles(solarRaysRef.current, solarPhase)
            );
          }
        }

        animationFrameId = requestAnimationFrame(animateEnvironmentEffects);
      };
      // Harita görünmezken (ör. açılış ekranı üstteyken) rüzgâr/güneş animasyonu durur: her karede setData
      // çağrısı haritayı yeniden çizdirdiği için kaydırma sırasında ana iş parçacığını meşgul eder.
      animationControlRef.current = {
        start: () => {
          if (animationFrameId) return;
          lastTime = performance.now();
          animationFrameId = requestAnimationFrame(animateEnvironmentEffects);
        },
        stop: () => {
          if (animationFrameId) cancelAnimationFrame(animationFrameId);
          animationFrameId = null;
        },
      };
      if (!animationsPausedRef.current) animationControlRef.current.start();

      if (scenarioOverlayRef.current) applyScenarioOverlay(map, scenarioOverlayRef.current);

      map.getCanvas().style.cursor = 'crosshair';

      map.on('click', (e) => {
        // Backend binasına tıklama: yalnızca bina seçimi (registerBuildingLayer işler), konum değişmez.
        const backendLayers = ['ecotwin-buildings-3d', ...BACKEND_BUILDING_LAYERS].filter((id) => map.getLayer(id));
        const backendHits = backendLayers.length
          ? map.queryRenderedFeatures(e.point, { layers: backendLayers })
          : [];
        if (backendHits.length > 0) return;

        const latitude = Number(e.lngLat.lat.toFixed(6));
        const longitude = Number(e.lngLat.lng.toFixed(6));

        selectedCoordRef.current = { latitude, longitude };
        setSelectedCoordPopup({ latitude, longitude });
        setCopiedPopup(false);
        setSelectedBuildingId(null);
        // Yeni konumun verisi gelene kadar eski konumun backend binaları ve yeşil alanları gösterilmez.
        externalNormalizedRef.current = null;
        applyProfileLayers(null);

        // Yeni konumun verisi gelene kadar eski konumun görselleri temizlenir (veri uydurulmaz).
        const telemetry = applyVisualsAroundCoordinate(
          longitude,
          latitude,
          simulationModeRef.current
        );

        // OpenFreeMap binası yalnızca görsel bağlamdır; backend tarafından analiz edilmiş bina değildir.
        const contextHits = map.queryRenderedFeatures(e.point, {
          layers: OSM_BUILDING_INTERACTIVE_LAYERS.filter((id) => map.getLayer(id)),
        });
        const selectedTargetLabel = contextHits.length > 0
          ? 'OpenFreeMap bağlam binası (analiz için konum verisi yükleniyor)'
          : null;

        const coordinateOutput = {
          ...telemetry,
          coordinates: [longitude, latitude],
          target_label: selectedTargetLabel,
          pending_backend_data: true,
          map_zoom: map.getZoom(),
          timestamp: new Date().toISOString(),
        };

        if (onSelectLocation) {
          onSelectLocation(coordinateOutput);
        }

        window.dispatchEvent(
          new CustomEvent('ecotwin:coordinate-selected', {
            detail: coordinateOutput,
          })
        );
      });
    });

    mapRef.current = map;

    return () => {
      if (animationFrameId) cancelAnimationFrame(animationFrameId);
      map.remove();
      mapRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    updateInterventionLayerState(map, simulationMode, interventionFilter);
  }, [simulationMode, interventionFilter]);

  useEffect(() => {
    animationsPausedRef.current = animationsPaused;
    const control = animationControlRef.current;
    if (!control) return;
    if (animationsPaused) control.stop();
    else control.start();
  }, [animationsPaused]);

  useEffect(() => {
    scenarioOverlayRef.current = scenarioOverlay;
    const map = mapRef.current;
    if (!map || !mapLoadedRef.current) return;
    applyScenarioOverlay(map, scenarioOverlay);
  }, [scenarioOverlay]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    setWindFlowVisibility(map, showWindFlow);
  }, [showWindFlow]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    setAirPollutionVisibility(map, showAirPollution);
  }, [showAirPollution]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    setGreenAreaVisibility(map, showGreenAreas);
  }, [showGreenAreas]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    setSolarRaysVisibility(map, showSolarRays);
  }, [showSolarRays]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.getLayer('ecotwin-buildings-3d')) return;

    setSelectedBuildingHighlight(map, selectedBuildingId);
  }, [selectedBuildingId]);

  return (
    <div
      style={{
        position: 'relative',
        width: '100%',
        height: '100%',
        minHeight: '520px',
        background: '#020617',
      }}
      className="relative w-full h-full min-h-[500px] overflow-hidden bg-slate-950"
    >
      <div
        ref={mapContainerRef}
        style={{ width: '100%', height: '100%', minHeight: '520px' }}
        className="w-full h-full"
      />

      {/* Sağ Üst: Küçük 3D Dünya Küresi Butonu */}
      <button
        type="button"
        onClick={handleFlyToGlobe}
        title="Dünya Görünümü (3D Küre)"
        className="cityco-globe-button"
        aria-label="Dünya Görünümü"
        style={{
          position: 'absolute',
          top: '106px',
          right: '10px',
          zIndex: 10,
          width: '29px',
          height: '29px',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          borderRadius: '4px',
          background: '#ffffff',
          color: '#0f172a',
          border: 'none',
          boxShadow: '0 0 0 2px rgba(0, 0, 0, 0.14)',
          cursor: 'pointer',
          padding: 0,
        }}
      >
        <svg
          width="17"
          height="17"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          <circle cx="12" cy="12" r="10" />
          <line x1="2" y1="12" x2="22" y2="12" />
          <path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z" />
        </svg>
      </button>

      {/* Harita Üstü Tek Satır Kontrol Çubuğu */}
      <div
        style={{
          position: 'absolute',
          top: '12px',
          left: '12px',
          zIndex: 10,
          display: 'flex',
          flexDirection: 'column',
          gap: '8px',
          maxWidth: 'calc(100% - 60px)',
        }}
        className="cityco-map-controls absolute top-3 left-3 z-10 flex flex-col gap-2 max-w-[calc(100%-60px)]"
      >
        <div
          style={{
            display: 'flex',
            flexWrap: 'wrap',
            alignItems: 'center',
            gap: '6px',
            background: 'rgba(2, 6, 23, 0.92)',
            padding: '8px',
            borderRadius: '8px',
            border: '1px solid #334155',
          }}
          className="flex flex-wrap items-center gap-1.5 bg-slate-950/90 backdrop-blur-sm p-2 rounded-lg border border-slate-700"
        >
          <button
            type="button"
            onClick={() => setShowWindFlow((prev) => !prev)}
            style={{
              padding: '5px 11px',
              fontSize: '12px',
              fontWeight: 600,
              borderRadius: '6px',
              cursor: 'pointer',
              background: showWindFlow ? '#0369a1' : '#1e293b',
              color: showWindFlow ? '#e0f2fe' : '#94a3b8',
              border: showWindFlow ? '1px solid #38bdf8' : '1px solid #334155',
            }}
            className="px-2.5 py-1 text-xs font-semibold rounded border transition-colors"
          >
            Rüzgar Akışı: {showWindFlow ? 'Açık' : 'Kapalı'}
          </button>

          <button
            type="button"
            onClick={() => setShowAirPollution((prev) => !prev)}
            style={{
              padding: '5px 11px',
              fontSize: '12px',
              fontWeight: 600,
              borderRadius: '6px',
              cursor: 'pointer',
              background: showAirPollution ? '#991b1b' : '#1e293b',
              color: showAirPollution ? '#fecaca' : '#94a3b8',
              border: showAirPollution ? '1px solid #f87171' : '1px solid #334155',
            }}
            className="px-2.5 py-1 text-xs font-semibold rounded border transition-colors"
          >
            Hava Kirliliği: {showAirPollution ? 'Açık' : 'Kapalı'}
          </button>
          <button
            type="button"
            onClick={() => setShowGreenAreas((prev) => !prev)}
            style={{
              padding: '5px 11px',
              fontSize: '12px',
              fontWeight: 600,
              borderRadius: '6px',
              cursor: 'pointer',
              background: showGreenAreas ? '#14532d' : '#1e293b',
              color: showGreenAreas ? '#bbf7d0' : '#94a3b8',
              border: showGreenAreas ? '1px solid #4ade80' : '1px solid #334155',
            }}
            className="px-2.5 py-1 text-xs font-semibold rounded border transition-colors"
          >
            Yeşil Alan: {showGreenAreas ? 'Açık' : 'Kapalı'}
          </button>

          <button
            type="button"
            onClick={() => setShowSolarRays((prev) => !prev)}
            style={{
              padding: '5px 11px',
              fontSize: '12px',
              fontWeight: 600,
              borderRadius: '6px',
              cursor: 'pointer',
              background: showSolarRays ? '#b45309' : '#1e293b',
              color: showSolarRays ? '#fef08a' : '#94a3b8',
              border: showSolarRays ? '1px solid #facc15' : '1px solid #334155',
            }}
            className="px-2.5 py-1 text-xs font-semibold rounded border transition-colors"
          >
            Güneş Işıkları: {showSolarRays ? 'Açık' : 'Kapalı'}
          </button>

          <button
            type="button"
            onClick={handleToggleDayNight}
            style={{
              padding: '5px 11px',
              fontSize: '12px',
              fontWeight: 600,
              borderRadius: '6px',
              cursor: 'pointer',
              background: isNightMode ? '#312e81' : '#0f766e',
              color: '#f8fafc',
              border: isNightMode ? '1px solid #818cf8' : '1px solid #2dd4bf',
            }}
            className="px-2.5 py-1 text-xs font-semibold rounded border transition-colors"
          >
            {isNightMode ? 'Gece Görünümü' : 'Gündüz Görünümü'}
          </button>

          {showSimulationToggle && (
          <button
            type="button"
            onClick={handleToggleSimulation}
            style={{
              padding: '5px 11px',
              fontSize: '12px',
              fontWeight: 600,
              borderRadius: '6px',
              cursor: 'pointer',
              background: simulationMode ? '#4f46e5' : '#1e293b',
              color: '#ffffff',
              border: '1px solid #6366f1',
            }}
            className="px-2.5 py-1 text-xs font-semibold rounded border border-indigo-500 bg-indigo-600 text-white"
          >
            {simulationMode ? 'Mod: Simulated (Sonrası)' : 'Mod: Baseline (Mevcut)'}
          </button>
          )}
        </div>

        {simulationMode && interventionsGeoJson.features.length > 0 && (
          <div
            style={{
              display: 'flex',
              flexWrap: 'wrap',
              alignItems: 'center',
              gap: '6px',
              background: 'rgba(2, 6, 23, 0.9)',
              padding: '6px 8px',
              borderRadius: '8px',
              border: '1px solid rgba(67, 56, 202, 0.7)',
              width: 'fit-content',
            }}
            className="flex flex-wrap items-center gap-1.5 bg-slate-950/90 backdrop-blur-sm px-2 py-1.5 rounded-lg border border-indigo-700/70 w-fit"
          >
            {INTERVENTION_FILTER_OPTIONS.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => setInterventionFilter(item.id)}
                style={{
                  padding: '3px 8px',
                  fontSize: '12px',
                  borderRadius: '6px',
                  border: 'none',
                  cursor: 'pointer',
                  background: interventionFilter === item.id ? '#4f46e5' : '#1e293b',
                  color: '#f8fafc',
                }}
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

      {/* Sağ Alt: Koordinat Seçildiğinde Açılan Ufak Pop-up */}
      {showCoordinatePopup && selectedCoordPopup && (
        <div
          style={{
            position: 'absolute',
            bottom: '16px',
            right: '16px',
            zIndex: 15,
            minWidth: '195px',
            background: 'rgba(2, 6, 23, 0.92)',
            border: '1px solid rgba(56, 189, 248, 0.65)',
            borderRadius: '10px',
            padding: '9px 12px',
            color: '#f8fafc',
            boxShadow: '0 8px 20px rgba(0, 0, 0, 0.55)',
            backdropFilter: 'blur(6px)',
          }}
        >
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: '10px',
              marginBottom: '5px',
            }}
          >
            <span style={{ fontSize: '11px', fontWeight: 700, color: '#38bdf8' }}>
              Seçilen Koordinat
            </span>
            <div style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
              <button
                type="button"
                onClick={handleCopyPopupCoords}
                title="Koordinatı Kopyala"
                style={{
                  background: copiedPopup ? '#065f46' : '#1e293b',
                  color: copiedPopup ? '#a7f3d0' : '#cbd5e1',
                  border: 'none',
                  borderRadius: '4px',
                  padding: '1px 6px',
                  fontSize: '10px',
                  cursor: 'pointer',
                }}
              >
                {copiedPopup ? '✓' : 'Kopyala'}
              </button>
              <button
                type="button"
                onClick={() => setSelectedCoordPopup(null)}
                title="Kapat"
                style={{
                  background: 'transparent',
                  color: '#94a3b8',
                  border: 'none',
                  fontSize: '12px',
                  lineHeight: 1,
                  padding: '1px 4px',
                  cursor: 'pointer',
                }}
              >
                ✕
              </button>
            </div>
          </div>

          <div
            style={{
              display: 'flex',
              flexDirection: 'column',
              gap: '2px',
              fontSize: '11.5px',
              fontFamily: 'monospace',
            }}
          >
            <div style={{ display: 'flex', justifyContent: 'space-between', gap: '12px' }}>
              <span style={{ color: '#94a3b8' }}>Enlem:</span>
              <span style={{ color: '#f1f5f9', fontWeight: 600 }}>
                {selectedCoordPopup.latitude}
              </span>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', gap: '12px' }}>
              <span style={{ color: '#94a3b8' }}>Boylam:</span>
              <span style={{ color: '#f1f5f9', fontWeight: 600 }}>
                {selectedCoordPopup.longitude}
              </span>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}