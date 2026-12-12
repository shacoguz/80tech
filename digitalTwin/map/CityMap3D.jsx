import React, { useEffect, useRef, useState } from 'react';
import { Map, NavigationControl, setWorkerUrl } from 'maplibre-gl';
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url';
import 'maplibre-gl/dist/maplibre-gl.css';
import {
  FALLBACK_BUILDINGS_GEOJSON,
  getBuildingColorExpression,
  registerBuildingLayer,
} from '../buildings/BuildingLayer';
import { registerBuildingTextures } from '../buildings/BuildingTextures';
import {
  calculateWindBearingDeg,
  ENVIRONMENT_LAYER_OPTIONS,
  FALLBACK_ENVIRONMENT_GEOJSON,
  FALLBACK_WIND_CORRIDORS_GEOJSON,
  getEnvironmentFillColorExpression,
  registerEnvironmentLayers,
} from '../environment/EnvironmentLayer';
import {
  createFootprintPolygon,
  FALLBACK_INTERVENTIONS_GEOJSON,
  FALLBACK_SIMULATED_ENVIRONMENT_GEOJSON,
  INTERVENTION_FILTER_OPTIONS,
  registerInterventionLayers,
  updateInterventionLayerState,
} from '../interventions/InterventionLayer';

setWorkerUrl(workerUrl);

const OSM_BUILDING_INTERACTIVE_LAYERS = [
  'osm-bldg-house-body',
  'osm-bldg-apt-body',
  'osm-bldg-tower-body',
  'osm-bldg-roof-terracotta',
  'osm-bldg-roof-slate',
];

// Ultra detaylı prosedürel cephe + kiremit/arduvaz çatı + gölgeli 3D şehir stili
const GLOBE_SATELLITE_3D_STYLE = {
  version: 8,
  name: 'EcoTwin Ultra-Detailed 3D City',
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

    // KATMAN A: Bina Zemin Gölgeleri (Ambient Occlusion - Binaların yere oturmasını sağlar)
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

    // KATMAN B: Taş Subasman / Zemin Kaidesi (0 - 1.5m)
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

    // KATMAN C: Çok Katlı Binalar İçin Zemin Kat Ticari Vitrin / Kolon Bandı (1.5m - 4.2m)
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

    // KATMAN D1: Müstakil ve Alçak Evler (<= 11m) - Sıvalı & Ahşap Pervazlı Pencere Dokusu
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

    // KATMAN D2: Orta Katlı Apartmanlar (12m - 24m) - Balkonlu Beton & Pencere Izgarası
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

    // KATMAN D3: Yüksek Yapılar ve Ticari Bloklar (> 24m) - Cam Giydirme Cephe (Curtain Wall)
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

    // KATMAN E1: Ev ve Apartman Çatıları (<= 20m) - Oluklu Kiremit Çatı Dokusu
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

    // KATMAN E2: Yüksek Bina Çatıları (> 20m) - Kenetli Arduvaz / Teras Çatı Dokusu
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

    // Yerleşim ve mahalle etiketleri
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
    // Cadde ve sokak isimleri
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

const PLACEMENT_TOOLS = [
  { id: 'select', label: 'Seçim Modu' },
  { id: 'solar_panel', label: '+ Güneş Paneli' },
  { id: 'green_roof', label: '+ Yeşil Çatı' },
  { id: 'afforestation', label: '+ Ağaçlandırma' },
  { id: 'wind_corridor', label: '+ Rüzgâr Koridoru' },
];

function estimatePolygonAreaM2(ringCoords) {
  if (!Array.isArray(ringCoords) || ringCoords.length < 3) return 450;
  let minLng = Infinity;
  let maxLng = -Infinity;
  let minLat = Infinity;
  let maxLat = -Infinity;
  for (const [lng, lat] of ringCoords) {
    if (lng < minLng) minLng = lng;
    if (lng > maxLng) maxLng = lng;
    if (lat < minLat) minLat = lat;
    if (lat > maxLat) maxLat = lat;
  }
  const midLatRad = (((minLat + maxLat) / 2) * Math.PI) / 180;
  const widthM = (maxLng - minLng) * 111320 * Math.cos(midLatRad);
  const heightM = (maxLat - minLat) * 110540;
  return Math.max(120, Math.round(widthM * heightM * 0.72));
}

export function CityMap3D({
  zonesGeoJson = FALLBACK_ENVIRONMENT_GEOJSON,
  simulatedZonesGeoJson = FALLBACK_SIMULATED_ENVIRONMENT_GEOJSON,
  buildingsGeoJson = FALLBACK_BUILDINGS_GEOJSON,
  windCorridorsGeoJson = FALLBACK_WIND_CORRIDORS_GEOJSON,
  interventionsGeoJson = FALLBACK_INTERVENTIONS_GEOJSON,
  initialCenter = [32.6380, 41.2065],
  initialZoom = 15.6,
  defaultEnvMetric = 'aqi',
  isSimulated,
  onSimulationModeChange,
  onSelectLocation,
  onSelectBuilding,
  onSelectIntervention,
  onInterventionsChange,
  onWindCorridorsChange,
}) {
  const mapContainerRef = useRef(null);
  const mapRef = useRef(null);
  const activeToolRef = useRef('select');
  const windStartPointRef = useRef(null);

  const [selectedZoneId, setSelectedZoneId] = useState(null);
  const [selectedBuildingId, setSelectedBuildingId] = useState(null);
  const [activeEnvMetric, setActiveEnvMetric] = useState(defaultEnvMetric);
  const [showWind, setShowWind] = useState(true);
  const [terrainEnabled, setTerrainEnabled] = useState(false);
  const [isNightMode, setIsNightMode] = useState(false);
  const [simulationMode, setSimulationMode] = useState(Boolean(isSimulated));
  const [interventionFilter, setInterventionFilter] = useState('all');
  const [activeTool, setActiveTool] = useState('select');
  const [pendingWindStart, setPendingWindStart] = useState(null);
  const [mapError, setMapError] = useState(null);

  const [localInterventions, setLocalInterventions] = useState(interventionsGeoJson);
  const [localWindCorridors, setLocalWindCorridors] = useState(windCorridorsGeoJson);

  useEffect(() => {
    setLocalInterventions(interventionsGeoJson);
  }, [interventionsGeoJson]);

  useEffect(() => {
    setLocalWindCorridors(windCorridorsGeoJson);
  }, [windCorridorsGeoJson]);

  useEffect(() => {
    activeToolRef.current = activeTool;
    if (activeTool !== 'wind_corridor') {
      windStartPointRef.current = null;
      setPendingWindStart(null);
    }
    if (mapRef.current) {
      mapRef.current.getCanvas().style.cursor =
        activeTool === 'select' ? '' : 'crosshair';
    }
  }, [activeTool]);

  useEffect(() => {
    if (typeof isSimulated === 'boolean') {
      setSimulationMode(isSimulated);
    }
  }, [isSimulated]);

  // Gündüz / Gece Şehir Işıkları geçişi
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.isStyleLoaded()) return;

    const suffix = isNightMode ? 'night' : 'day';
    if (map.getLayer('osm-bldg-storefront')) {
      map.setPaintProperty('osm-bldg-storefront', 'fill-extrusion-pattern', `storefront-${suffix}`);
    }
    if (map.getLayer('osm-bldg-house-body')) {
      map.setPaintProperty('osm-bldg-house-body', 'fill-extrusion-pattern', `facade-house-${suffix}`);
    }
    if (map.getLayer('osm-bldg-apt-body')) {
      map.setPaintProperty('osm-bldg-apt-body', 'fill-extrusion-pattern', `facade-apt-${suffix}`);
    }
    if (map.getLayer('osm-bldg-tower-body')) {
      map.setPaintProperty('osm-bldg-tower-body', 'fill-extrusion-pattern', `facade-tower-${suffix}`);
    }
    if (map.getLayer('satellite-base')) {
      map.setPaintProperty('satellite-base', 'raster-brightness-max', isNightMode ? 0.34 : 0.94);
    }

    try {
      map.setLight({
        anchor: 'viewport',
        color: isNightMode ? '#93c5fd' : '#fff7ed',
        intensity: isNightMode ? 0.32 : 0.65,
        position: [1.4, 140, 35],
      });
    } catch (_) {}
  }, [isNightMode]);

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

  const handleFlyToKarabuk = () => {
    if (!mapRef.current) return;
    mapRef.current.flyTo({
      center: [32.6380, 41.2065],
      zoom: 16.2,
      pitch: 54,
      bearing: -22,
      duration: 1600,
    });
  };

  const handleUndoLastPlacement = () => {
    if (activeTool === 'wind_corridor' && localWindCorridors.features.length > 0) {
      const updatedWind = {
        ...localWindCorridors,
        meta: { ...localWindCorridors.meta, timestamp: new Date().toISOString() },
        features: localWindCorridors.features.slice(0, -1),
      };
      setLocalWindCorridors(updatedWind);
      if (onWindCorridorsChange) onWindCorridorsChange(updatedWind);
      return;
    }

    if (localInterventions.features.length > 0) {
      const updatedInt = {
        ...localInterventions,
        meta: { ...localInterventions.meta, timestamp: new Date().toISOString() },
        features: localInterventions.features.slice(0, -1),
      };
      setLocalInterventions(updatedInt);
      if (onInterventionsChange) onInterventionsChange(updatedInt);
    }
  };

  const handleClearPlacements = () => {
    const emptyInt = {
      ...localInterventions,
      meta: { ...localInterventions.meta, timestamp: new Date().toISOString() },
      features: [],
    };
    const emptyWind = {
      ...localWindCorridors,
      meta: { ...localWindCorridors.meta, timestamp: new Date().toISOString() },
      features: [],
    };
    setLocalInterventions(emptyInt);
    setLocalWindCorridors(emptyWind);
    windStartPointRef.current = null;
    setPendingWindStart(null);
    if (onInterventionsChange) onInterventionsChange(emptyInt);
    if (onWindCorridorsChange) onWindCorridorsChange(emptyWind);
  };

  useEffect(() => {
    if (!mapContainerRef.current || mapRef.current) return;

    const initialZones = simulationMode ? simulatedZonesGeoJson : zonesGeoJson;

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
        pitch: 54,
        bearing: -22,
        antialias: true,
      });
    } catch (err) {
      setMapError(err?.message || 'WebGL / Harita başlatılamadı.');
      return;
    }

    map.addControl(new NavigationControl({ visualizePitch: true }), 'top-right');

    // Prosedürel mimari dokuları stil yüklenmeden hemen önce kaydet
    registerBuildingTextures(map);

    map.on('styleimagemissing', () => {
      registerBuildingTextures(map);
    });

    map.on('error', (e) => {
      const msg = e?.error?.message;
      if (msg) setMapError(msg);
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
          'sky-color': '#020617',
          'sky-horizon-color': '#1e3a8a',
          'horizon-fog-blend': 0.45,
          'fog-color': '#0f172a',
          'fog-ground-blend': 0.2,
          'atmosphere-blend': ['interpolate', ['linear'], ['zoom'], 1, 1, 5, 0.35, 7, 0],
        });
      } catch (_) {}

      try {
        map.setLight({
          anchor: 'viewport',
          color: '#fff7ed',
          intensity: 0.65,
          position: [1.4, 140, 35],
        });
      } catch (_) {}
    });

    map.on('load', () => {
      setMapError(null);

      registerEnvironmentLayers(
        map,
        initialZones,
        localWindCorridors,
        activeEnvMetric
      );

      map.addLayer({
        id: 'ecotwin-zones-outline',
        type: 'line',
        source: 'ecotwin-env-zones',
        paint: {
          'line-color': '#10b981',
          'line-width': 2,
        },
      });

      registerBuildingLayer(map, buildingsGeoJson, (buildingData) => {
        if (activeToolRef.current !== 'select') return;
        setSelectedBuildingId(buildingData.id);
        if (onSelectBuilding) {
          onSelectBuilding(buildingData);
        }
      });

      registerInterventionLayers(
        map,
        localInterventions,
        simulationMode,
        (item) => {
          if (activeToolRef.current !== 'select') return;
          if (onSelectIntervention) onSelectIntervention(item);
        }
      );

      OSM_BUILDING_INTERACTIVE_LAYERS.forEach((layerId) => {
        map.on('mouseenter', layerId, () => {
          if (activeToolRef.current === 'select') {
            map.getCanvas().style.cursor = 'pointer';
          }
        });
        map.on('mouseleave', layerId, () => {
          if (activeToolRef.current === 'select') {
            map.getCanvas().style.cursor = '';
          }
        });
      });

      map.on('click', (e) => {
        const tool = activeToolRef.current;

        // 1. Manuel Rüzgâr Koridoru Çizimi
        if (tool === 'wind_corridor') {
          const clickedCoord = [
            Number(e.lngLat.lng.toFixed(6)),
            Number(e.lngLat.lat.toFixed(6)),
          ];

          if (!windStartPointRef.current) {
            windStartPointRef.current = clickedCoord;
            setPendingWindStart(clickedCoord);
            return;
          }

          const startCoord = windStartPointRef.current;
          const bearingDeg = calculateWindBearingDeg(startCoord, clickedCoord);
          const newWindFeature = {
            type: 'Feature',
            properties: {
              id: `wind-custom-${Date.now()}`,
              name: `Rüzgâr Koridoru (${bearingDeg}°)`,
              wind_speed_ms: 2.3,
              wind_direction_deg: bearingDeg,
            },
            geometry: {
              type: 'LineString',
              coordinates: [startCoord, clickedCoord],
            },
          };

          windStartPointRef.current = null;
          setPendingWindStart(null);
          setShowWind(true);

          setLocalWindCorridors((prev) => {
            const updated = {
              ...prev,
              meta: {
                source: 'UserManualPlacement',
                is_mock: false,
                is_simulated: true,
                timestamp: new Date().toISOString(),
              },
              features: [...prev.features, newWindFeature],
            };
            if (onWindCorridorsChange) onWindCorridorsChange(updated);
            return updated;
          });
          return;
        }

        // 2. Manuel Güneş Paneli, Yeşil Çatı veya Ağaçlandırma Yerleştirme
        if (
          tool === 'solar_panel' ||
          tool === 'green_roof' ||
          tool === 'afforestation'
        ) {
          const renderedFeatures = map.queryRenderedFeatures(e.point);
          const clickedBuilding = renderedFeatures.find(
            (f) =>
              (f.layer?.id === 'ecotwin-buildings-3d' ||
                OSM_BUILDING_INTERACTIVE_LAYERS.includes(f.layer?.id)) &&
              f.geometry?.type === 'Polygon'
          );

          const lng = Number(e.lngLat.lng.toFixed(6));
          const lat = Number(e.lngLat.lat.toFixed(6));

          const rawHeight = Number(
            clickedBuilding?.properties?.height_m ||
              clickedBuilding?.properties?.render_height ||
              8
          );

          const roofBaseHeight =
            tool === 'afforestation' ? 0 : Number((rawHeight + 0.95).toFixed(2));

          const polygonCoords =
            tool !== 'afforestation' && clickedBuilding?.geometry?.coordinates
              ? clickedBuilding.geometry.coordinates
              : createFootprintPolygon(lng, lat);

          const areaM2 = clickedBuilding?.properties?.rooftop_area_m2
            ? Number(clickedBuilding.properties.rooftop_area_m2)
            : estimatePolygonAreaM2(polygonCoords[0]);

          const estKwp = Math.round(areaM2 * 0.7 * 0.21);

          const titleMap = {
            solar_panel: clickedBuilding?.properties?.name
              ? `${clickedBuilding.properties.name} Çatı GES`
              : `3D Çatı Güneş Paneli (${estKwp} kWp)`,
            green_roof: clickedBuilding?.properties?.name
              ? `${clickedBuilding.properties.name} Yeşil Çatı`
              : `3D Yeşil Çatı Uygulaması (${areaM2} m²)`,
            afforestation: '3D Ağaçlandırma Alanı',
          };

          const newFeature = {
            type: 'Feature',
            properties: {
              id: `int-${tool}-${Date.now()}`,
              building_id:
                clickedBuilding?.properties?.parent_id ||
                clickedBuilding?.properties?.id ||
                `osm-bldg-${lng}-${lat}`,
              intervention_type: tool,
              title: titleMap[tool],
              base_height_m: roofBaseHeight,
              top_height_m:
                tool === 'afforestation'
                  ? 9
                  : Number((roofBaseHeight + 1.2).toFixed(2)),
              estimated_capacity_kwp: tool === 'solar_panel' ? estKwp : 0,
              annual_co2_offset_tons:
                tool === 'solar_panel'
                  ? Math.max(12, Math.round(estKwp * 0.62))
                  : tool === 'afforestation'
                    ? 35
                    : 16,
              latitude: lat,
              longitude: lng,
            },
            geometry: {
              type: 'Polygon',
              coordinates: polygonCoords,
            },
          };

          setSimulationMode(true);
          if (onSimulationModeChange) onSimulationModeChange(true);

          setLocalInterventions((prev) => {
            const updated = {
              ...prev,
              meta: {
                source: 'UserManualPlacement',
                is_mock: false,
                is_simulated: true,
                timestamp: new Date().toISOString(),
              },
              features: [...prev.features, newFeature],
            };
            if (onInterventionsChange) onInterventionsChange(updated);
            return updated;
          });
          return;
        }

        // 3. Seçim Modu
        const pilotHits = map.queryRenderedFeatures(e.point, {
          layers: ['ecotwin-buildings-3d'],
        });
        if (pilotHits.length > 0) return;

        const osmBuildingHits = map.queryRenderedFeatures(e.point, {
          layers: OSM_BUILDING_INTERACTIVE_LAYERS,
        });
        if (osmBuildingHits.length > 0) {
          const bFeature = osmBuildingHits[0];
          const bProps = bFeature.properties || {};
          const lng = Number(e.lngLat.lng.toFixed(6));
          const lat = Number(e.lngLat.lat.toFixed(6));
          const heightM = Number(bProps.render_height || 8);
          const ring =
            bFeature.geometry?.type === 'Polygon'
              ? bFeature.geometry.coordinates[0]
              : [];
          const estArea = estimatePolygonAreaM2(ring);
          const estCapacity = Math.round(estArea * 0.7 * 0.21);

          if (onSelectBuilding) {
            onSelectBuilding({
              id: `osm-bldg-${bFeature.id || `${lng}-${lat}`}`,
              name:
                bProps.name ||
                (heightM <= 11
                  ? 'Müstakil / Kiremit Çatılı Konut (3D)'
                  : heightM <= 24
                    ? 'Çok Katlı Apartman Bloğu (3D)'
                    : 'Cam Giydirme Yüksek Yapı (3D)'),
              height_m: heightM,
              rooftop_area_m2: estArea,
              solar_suitability_score: heightM <= 35 ? 86 : 74,
              estimated_capacity_kwp: estCapacity,
              latitude: lat,
              longitude: lng,
              is_mock: true,
            });
          }
          return;
        }

        const zoneHits = map.queryRenderedFeatures(e.point, {
          layers: ['ecotwin-env-fill'],
        });
        const feature = zoneHits?.[0];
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
    if (windSource) windSource.setData(localWindCorridors);
  }, [localWindCorridors]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.isStyleLoaded()) return;

    const interventionSource = map.getSource('ecotwin-interventions');
    if (interventionSource) interventionSource.setData(localInterventions);
  }, [localInterventions]);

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
    if (!map) return;

    try {
      if (terrainEnabled) {
        map.setTerrain({ source: 'ecotwin-terrain', exaggeration: 0.85 });
      } else {
        map.setTerrain(null);
      }
    } catch (_) {}
  }, [terrainEnabled]);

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
    activeZoneMeta?.is_mock || buildingsGeoJson?.meta?.is_mock;

  const totalPlacedCount =
    localInterventions.features.length + localWindCorridors.features.length;

  return (
    <div
      style={{
        position: 'relative',
        width: '100%',
        height: '100%',
        minHeight: '520px',
        background: '#020617',
      }}
      className="relative w-full h-full min-h-[500px] rounded-xl overflow-hidden border border-slate-700 bg-slate-950"
    >
      <div
        ref={mapContainerRef}
        style={{ width: '100%', height: '100%', minHeight: '520px' }}
        className="w-full h-full"
      />

      {/* Harita Üstü Kontrol Çubuğu */}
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
        className="absolute top-3 left-3 z-10 flex flex-col gap-2 max-w-[calc(100%-60px)]"
      >
        {/* 1. Satır: Çevre Katmanları, Atmosfer/Gece ve Mod Geçişi */}
        <div
          style={{
            display: 'flex',
            flexWrap: 'wrap',
            alignItems: 'center',
            gap: '6px',
            background: 'rgba(2, 6, 23, 0.88)',
            padding: '8px',
            borderRadius: '8px',
            border: '1px solid #334155',
          }}
          className="flex flex-wrap items-center gap-1.5 bg-slate-950/90 backdrop-blur-sm p-2 rounded-lg border border-slate-700"
        >
          {ENVIRONMENT_LAYER_OPTIONS.map((option) => (
            <button
              key={option.id}
              type="button"
              onClick={() => setActiveEnvMetric(option.id)}
              style={{
                padding: '4px 10px',
                fontSize: '12px',
                borderRadius: '6px',
                border: 'none',
                cursor: 'pointer',
                background: activeEnvMetric === option.id ? '#059669' : '#1e293b',
                color: '#f8fafc',
              }}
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
            style={{
              padding: '4px 10px',
              fontSize: '12px',
              borderRadius: '6px',
              cursor: 'pointer',
              background: showWind ? '#0c4a6e' : '#1e293b',
              color: showWind ? '#bae6fd' : '#94a3b8',
              border: '1px solid #0284c7',
            }}
            className="px-2.5 py-1 text-xs font-medium rounded border border-sky-600 bg-sky-900/80 text-sky-200"
          >
            Rüzgâr: {showWind ? 'Açık' : 'Kapalı'}
          </button>

          <button
            type="button"
            onClick={() => setTerrainEnabled((prev) => !prev)}
            style={{
              padding: '4px 10px',
              fontSize: '12px',
              borderRadius: '6px',
              cursor: 'pointer',
              background: terrainEnabled ? '#065f46' : '#1e293b',
              color: terrainEnabled ? '#a7f3d0' : '#94a3b8',
              border: '1px solid #10b981',
            }}
            className="px-2.5 py-1 text-xs font-medium rounded border border-emerald-600 bg-emerald-900/80 text-emerald-200"
          >
            3D Arazi: {terrainEnabled ? 'Açık' : 'Kapalı'}
          </button>

          <button
            type="button"
            onClick={() => setIsNightMode((prev) => !prev)}
            style={{
              padding: '4px 10px',
              fontSize: '12px',
              borderRadius: '6px',
              cursor: 'pointer',
              background: isNightMode ? '#78350f' : '#1e293b',
              color: isNightMode ? '#fde68a' : '#e2e8f0',
              border: '1px solid #f59e0b',
            }}
            className="px-2.5 py-1 text-xs font-medium rounded border border-amber-500 bg-amber-950 text-amber-200"
          >
            {isNightMode ? 'Gece Işıkları: Açık' : 'Gündüz Görünümü'}
          </button>

          <button
            type="button"
            onClick={handleToggleSimulation}
            style={{
              padding: '4px 10px',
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
        </div>

        {/* 2. Satır: Manuel Yerleştirme & Kamera Kısayolları */}
        <div
          style={{
            display: 'flex',
            flexWrap: 'wrap',
            alignItems: 'center',
            gap: '6px',
            background: 'rgba(2, 6, 23, 0.88)',
            padding: '7px 8px',
            borderRadius: '8px',
            border: '1px solid #0f766e',
            width: 'fit-content',
          }}
          className="flex flex-wrap items-center gap-1.5 bg-slate-950/90 backdrop-blur-sm px-2 py-1.5 rounded-lg border border-teal-700 w-fit"
        >
          {PLACEMENT_TOOLS.map((tool) => (
            <button
              key={tool.id}
              type="button"
              onClick={() => setActiveTool(tool.id)}
              style={{
                padding: '4px 9px',
                fontSize: '12px',
                borderRadius: '6px',
                border: 'none',
                cursor: 'pointer',
                background: activeTool === tool.id ? '#0d9488' : '#1e293b',
                color: '#f8fafc',
                fontWeight: activeTool === tool.id ? 600 : 400,
              }}
              className={`px-2.5 py-1 text-xs rounded transition-colors ${
                activeTool === tool.id
                  ? 'bg-teal-600 text-white font-semibold'
                  : 'bg-slate-800 text-slate-300 hover:bg-slate-700'
              }`}
            >
              {tool.label}
            </button>
          ))}

          <span style={{ color: '#475569' }}>|</span>

          <button
            type="button"
            onClick={handleFlyToGlobe}
            style={{
              padding: '4px 9px',
              fontSize: '12px',
              borderRadius: '6px',
              border: '1px solid #3b82f6',
              cursor: 'pointer',
              background: '#172554',
              color: '#bfdbfe',
            }}
            className="px-2.5 py-1 text-xs rounded border border-blue-500 bg-blue-950 text-blue-200"
          >
            Dünya Küresi (3D)
          </button>

          <button
            type="button"
            onClick={handleFlyToKarabuk}
            style={{
              padding: '4px 9px',
              fontSize: '12px',
              borderRadius: '6px',
              border: '1px solid #10b981',
              cursor: 'pointer',
              background: '#064e3b',
              color: '#a7f3d0',
            }}
            className="px-2.5 py-1 text-xs rounded border border-emerald-500 bg-emerald-950 text-emerald-200"
          >
            Karabük 3D Odak
          </button>

          {totalPlacedCount > 0 && (
            <>
              <button
                type="button"
                onClick={handleUndoLastPlacement}
                style={{
                  padding: '4px 9px',
                  fontSize: '12px',
                  borderRadius: '6px',
                  border: '1px solid #475569',
                  cursor: 'pointer',
                  background: '#334155',
                  color: '#f8fafc',
                }}
                className="px-2 py-1 text-xs rounded bg-slate-700 text-slate-100 hover:bg-slate-600"
              >
                Geri Al
              </button>
              <button
                type="button"
                onClick={handleClearPlacements}
                style={{
                  padding: '4px 9px',
                  fontSize: '12px',
                  borderRadius: '6px',
                  border: '1px solid #991b1b',
                  cursor: 'pointer',
                  background: '#7f1d1d',
                  color: '#fecaca',
                }}
                className="px-2 py-1 text-xs rounded bg-red-900 text-red-200 hover:bg-red-800"
              >
                Temizle ({totalPlacedCount})
              </button>
            </>
          )}
        </div>

        {/* Rüzgâr Koridoru Yönergesi */}
        {activeTool === 'wind_corridor' && (
          <div
            style={{
              background: 'rgba(12, 74, 110, 0.95)',
              color: '#e0f2fe',
              fontSize: '12px',
              padding: '5px 10px',
              borderRadius: '6px',
              border: '1px solid #0284c7',
              width: 'fit-content',
            }}
            className="bg-sky-950/95 text-sky-100 text-xs px-2.5 py-1 rounded border border-sky-600 w-fit"
          >
            {pendingWindStart
              ? 'Rüzgâr koridoru bitiş noktası için haritada ikinci bir yere tıkla.'
              : 'Rüzgâr koridoru başlangıç noktası için haritada ilk noktaya tıkla.'}
          </div>
        )}

        {/* Simülasyon Modu Aktifken Müdahale Filtreleri */}
        {simulationMode && localInterventions.features.length > 0 && (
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

      {/* Alt Bilgi ve Veri Etiketleri */}
      <div
        style={{
          position: 'absolute',
          bottom: '12px',
          left: '12px',
          zIndex: 10,
          display: 'flex',
          flexWrap: 'wrap',
          alignItems: 'center',
          gap: '8px',
        }}
        className="absolute bottom-3 left-3 z-10 flex flex-wrap items-center gap-2"
      >
        <span
          style={{
            background: 'rgba(2, 6, 23, 0.9)',
            color: '#93c5fd',
            fontSize: '12px',
            padding: '4px 10px',
            borderRadius: '6px',
            border: '1px solid #2563eb',
          }}
          className="bg-slate-950/90 text-blue-300 text-xs px-2.5 py-1 rounded border border-blue-600"
        >
          Prosedürel Cephe Dokulu 3D Mimari Şehir
        </span>
        {mapError && (
          <span
            style={{
              background: 'rgba(127, 29, 29, 0.95)',
              color: '#fecaca',
              fontSize: '12px',
              padding: '4px 10px',
              borderRadius: '6px',
              border: '1px solid #ef4444',
            }}
            className="bg-red-950/95 text-red-200 text-xs px-2.5 py-1 rounded border border-red-500"
          >
            Harita Uyarısı: {mapError}
          </span>
        )}
        {simulationMode && (
          <span
            style={{
              background: 'rgba(30, 27, 75, 0.9)',
              color: '#c7d2fe',
              fontSize: '12px',
              padding: '4px 10px',
              borderRadius: '6px',
              border: '1px solid #4f46e5',
            }}
            className="bg-indigo-950/90 text-indigo-200 text-xs px-2.5 py-1 rounded border border-indigo-600"
          >
            Simülasyon Projeksiyonu (is_simulated: true)
          </span>
        )}
        {isMockActive && (
          <span
            style={{
              background: 'rgba(69, 26, 3, 0.9)',
              color: '#fde68a',
              fontSize: '12px',
              padding: '4px 10px',
              borderRadius: '6px',
              border: '1px solid #b45309',
            }}
            className="bg-amber-950/90 text-amber-200 text-xs px-2.5 py-1 rounded border border-amber-700"
          >
            Mock Veri Aktif (SampleData)
          </span>
        )}
      </div>
    </div>
  );
}