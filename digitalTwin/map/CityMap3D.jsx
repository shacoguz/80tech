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
  FALLBACK_ENVIRONMENT_GEOJSON,
  FALLBACK_WIND_CORRIDORS_GEOJSON,
  registerEnvironmentLayers,
  setAirPollutionVisibility,
  setSolarRaysVisibility,
  setWindFlowVisibility,
} from '../environment/EnvironmentLayer';
import {
  FALLBACK_POLLUTION_POINTS_GEOJSON,
  FALLBACK_SOLAR_RAYS_GEOJSON,
  normalizeExternalEnvironmentData,
} from '../environment/ExternalDataAdapter';
import {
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

const WIND_DASH_SEQUENCE = [
  [0, 2, 3, 1],
  [0.5, 2, 3, 0.5],
  [1, 2, 3, 0],
  [0, 0.5, 2, 3.5],
  [0, 1, 2, 3],
  [0, 1.5, 2, 2.5],
];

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
  pollutionPointsGeoJson = FALLBACK_POLLUTION_POINTS_GEOJSON,
  solarRaysGeoJson = FALLBACK_SOLAR_RAYS_GEOJSON,
  interventionsGeoJson = FALLBACK_INTERVENTIONS_GEOJSON,
  externalEnvData = null,
  dataEndpointUrl = null,
  initialCenter = [32.6380, 41.2065],
  initialZoom = 15.6,
  isSimulated,
  onSimulationModeChange,
  onSelectLocation,
  onSelectBuilding,
  onSelectIntervention,
}) {
  const mapContainerRef = useRef(null);
  const mapRef = useRef(null);
  const showWindFlowRef = useRef(true);

  const [selectedZoneId, setSelectedZoneId] = useState(null);
  const [selectedBuildingId, setSelectedBuildingId] = useState(null);
  const [inspectedTelemetry, setInspectedTelemetry] = useState(null);

  // Üst Kontrol Çubuğu 4 Ana Aç/Kapa Katmanı
  const [showWindFlow, setShowWindFlow] = useState(true);
  const [showAirPollution, setShowAirPollution] = useState(true);
  const [showSolarRays, setShowSolarRays] = useState(true);
  const [isNightMode, setIsNightMode] = useState(false);

  const [simulationMode, setSimulationMode] = useState(Boolean(isSimulated));
  const [interventionFilter, setInterventionFilter] = useState('all');
  const [mapError, setMapError] = useState(null);

  // Entegre edilen dış veri katmanları
  const [localZones, setLocalZones] = useState(zonesGeoJson);
  const [localPollutionPoints, setLocalPollutionPoints] = useState(pollutionPointsGeoJson);
  const [localWindCorridors, setLocalWindCorridors] = useState(windCorridorsGeoJson);
  const [localSolarRays, setLocalSolarRays] = useState(solarRaysGeoJson);
  const [localInterventions, setLocalInterventions] = useState(interventionsGeoJson);

  useEffect(() => {
    setLocalZones(zonesGeoJson);
  }, [zonesGeoJson]);

  useEffect(() => {
    setLocalPollutionPoints(pollutionPointsGeoJson);
  }, [pollutionPointsGeoJson]);

  useEffect(() => {
    setLocalWindCorridors(windCorridorsGeoJson);
  }, [windCorridorsGeoJson]);

  useEffect(() => {
    setLocalSolarRays(solarRaysGeoJson);
  }, [solarRaysGeoJson]);

  useEffect(() => {
    setLocalInterventions(interventionsGeoJson);
  }, [interventionsGeoJson]);

  // Data arkadaşının dış sitelerden çektiği veriyi (externalEnvData prop) haritaya uygula
  useEffect(() => {
    if (!externalEnvData) return;
    const normalized = normalizeExternalEnvironmentData(externalEnvData);
    if (!normalized) return;

    if (normalized.zonesGeoJson) setLocalZones(normalized.zonesGeoJson);
    if (normalized.pollutionPointsGeoJson) {
      setLocalPollutionPoints(normalized.pollutionPointsGeoJson);
    }
    if (normalized.windCorridorsGeoJson) {
      setLocalWindCorridors(normalized.windCorridorsGeoJson);
    }
    if (normalized.solarRaysGeoJson) {
      setLocalSolarRays(normalized.solarRaysGeoJson);
    }
  }, [externalEnvData]);

  // Opsiyonel API/JSON uç noktasından (dataEndpointUrl) dış veriyi otomatik çek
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
        const normalized = normalizeExternalEnvironmentData(payload);
        if (!normalized) return;
        if (normalized.zonesGeoJson) setLocalZones(normalized.zonesGeoJson);
        if (normalized.pollutionPointsGeoJson) {
          setLocalPollutionPoints(normalized.pollutionPointsGeoJson);
        }
        if (normalized.windCorridorsGeoJson) {
          setLocalWindCorridors(normalized.windCorridorsGeoJson);
        }
        if (normalized.solarRaysGeoJson) {
          setLocalSolarRays(normalized.solarRaysGeoJson);
        }
      })
      .catch((err) => {
        if (!isCancelled) {
          setMapError(`Dış veri bağlantısı uyarısı: ${err.message}`);
        }
      });

    return () => {
      isCancelled = true;
    };
  }, [dataEndpointUrl]);

  // Tarayıcı üzerinden özel event ile dış veri gönderilirse yakala
  useEffect(() => {
    const handleCustomExternalData = (event) => {
      const normalized = normalizeExternalEnvironmentData(event?.detail);
      if (!normalized) return;
      if (normalized.zonesGeoJson) setLocalZones(normalized.zonesGeoJson);
      if (normalized.pollutionPointsGeoJson) {
        setLocalPollutionPoints(normalized.pollutionPointsGeoJson);
      }
      if (normalized.windCorridorsGeoJson) {
        setLocalWindCorridors(normalized.windCorridorsGeoJson);
      }
      if (normalized.solarRaysGeoJson) {
        setLocalSolarRays(normalized.solarRaysGeoJson);
      }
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
    if (typeof isSimulated === 'boolean') {
      setSimulationMode(isSimulated);
    }
  }, [isSimulated]);

  // Gece / Gündüz Görünümü ve Güneş Işıkları 3D Aydınlatma Senkronizasyonu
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
      map.setPaintProperty('satellite-base', 'raster-brightness-max', isNightMode ? 0.32 : 0.94);
    }

    try {
      map.setSky({
        'sky-color': isNightMode ? '#020617' : '#0f172a',
        'sky-horizon-color': isNightMode ? '#0f172a' : showSolarRays ? '#92400e' : '#1e3a8a',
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
      zoom: 15.8,
      pitch: 54,
      bearing: -22,
      duration: 1600,
    });
  };

  useEffect(() => {
    if (!mapContainerRef.current || mapRef.current) return;

    const initialZones = simulationMode ? simulatedZonesGeoJson : localZones;
    let animationFrameId = null;
    let dashStepIndex = 0;
    let lastTick = 0;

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
          'sky-color': '#0f172a',
          'sky-horizon-color': '#92400e',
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
      setMapError(null);

      registerEnvironmentLayers(
        map,
        initialZones,
        localWindCorridors,
        localPollutionPoints,
        localSolarRays
      );

      registerBuildingLayer(map, buildingsGeoJson, (buildingData) => {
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
          if (onSelectIntervention) onSelectIntervention(item);
        }
      );

      // Rüzgâr akışı ileri yönlü animasyon döngüsü
      const animateWindStream = (timestamp) => {
        if (timestamp - lastTick > 140) {
          lastTick = timestamp;
          if (showWindFlowRef.current && map.getLayer('ecotwin-wind-lines')) {
            dashStepIndex = (dashStepIndex + 1) % WIND_DASH_SEQUENCE.length;
            try {
              map.setPaintProperty(
                'ecotwin-wind-lines',
                'line-dasharray',
                WIND_DASH_SEQUENCE[dashStepIndex]
              );
            } catch (_) {}
          }
        }
        animationFrameId = requestAnimationFrame(animateWindStream);
      };
      animationFrameId = requestAnimationFrame(animateWindStream);

      const interactiveLayers = [
        ...OSM_BUILDING_INTERACTIVE_LAYERS,
        'ecotwin-pollution-points',
        'ecotwin-wind-lines',
        'ecotwin-solar-beams',
      ];

      interactiveLayers.forEach((layerId) => {
        map.on('mouseenter', layerId, () => {
          map.getCanvas().style.cursor = 'pointer';
        });
        map.on('mouseleave', layerId, () => {
          map.getCanvas().style.cursor = '';
        });
      });

      map.on('click', (e) => {
        // 1. Hava Kirliliği İstasyonu / Rüzgâr / Güneş Işını Telemetri Kontrolü
        const envSensorHits = map.queryRenderedFeatures(e.point, {
          layers: [
            'ecotwin-pollution-points',
            'ecotwin-wind-lines',
            'ecotwin-solar-beams',
          ].filter((id) => map.getLayer(id)),
        });

        if (envSensorHits.length > 0) {
          const hit = envSensorHits[0];
          const props = hit.properties || {};
          const telemetryData = {
            id: props.id,
            name: props.name || 'Karabük Çevre Ölçüm Noktası',
            layer_type: hit.layer?.id,
            aqi: props.aqi != null ? Number(props.aqi) : null,
            pm25: props.pm25 != null ? Number(props.pm25) : null,
            pm10: props.pm10 != null ? Number(props.pm10) : null,
            no2: props.no2 != null ? Number(props.no2) : null,
            wind_speed_ms:
              props.wind_speed_ms != null ? Number(props.wind_speed_ms) : null,
            wind_direction_deg:
              props.wind_direction_deg != null
                ? Number(props.wind_direction_deg)
                : null,
            solar_radiation_wm2:
              props.solar_radiation_wm2 != null
                ? Number(props.solar_radiation_wm2)
                : null,
            uv_index: props.uv_index != null ? Number(props.uv_index) : null,
            source: props.source || 'Entegre Veri Kaynağı',
            latitude: Number(props.latitude || e.lngLat.lat.toFixed(6)),
            longitude: Number(props.longitude || e.lngLat.lng.toFixed(6)),
          };
          setInspectedTelemetry(telemetryData);
          if (onSelectLocation) {
            onSelectLocation({
              ...telemetryData,
              is_simulated: simulationMode,
            });
          }
          return;
        }

        // 2. Pilot ve OSM Binaları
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

        // 3. Bölge Poligonu İnceleme
        if (map.getLayer('ecotwin-env-fill')) {
          const zoneHits = map.queryRenderedFeatures(e.point, {
            layers: ['ecotwin-env-fill'],
          });
          const feature = zoneHits?.[0];
          if (feature) {
            const props = feature.properties;
            setSelectedZoneId(props.id);
            const locPayload = {
              id: props.id,
              name: props.name,
              latitude: Number(props.latitude),
              longitude: Number(props.longitude),
              aqi: Number(props.aqi),
              pm25: Number(props.pm25 || 28),
              temperature_c: Number(props.temperature_c),
              green_area_pct: Number(props.green_area_pct),
              solar_radiation_wm2: Number(props.solar_radiation_wm2),
              is_simulated: simulationMode,
            };
            setInspectedTelemetry(locPayload);
            if (onSelectLocation) {
              onSelectLocation(locPayload);
            }
          }
        }
      });
    });

    mapRef.current = map;

    return () => {
      if (animationFrameId) cancelAnimationFrame(animationFrameId);
      map.remove();
      mapRef.current = null;
    };
  }, []);

  // Veri kaynakları güncellendiğinde haritaya aktar
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.isStyleLoaded()) return;

    const envSource = map.getSource('ecotwin-env-zones');
    if (envSource) {
      envSource.setData(simulationMode ? simulatedZonesGeoJson : localZones);
    }
  }, [simulationMode, localZones, simulatedZonesGeoJson]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.isStyleLoaded()) return;

    const pollutionSource = map.getSource('ecotwin-pollution-points');
    if (pollutionSource) pollutionSource.setData(localPollutionPoints);
  }, [localPollutionPoints]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.isStyleLoaded()) return;

    const windSource = map.getSource('ecotwin-wind-corridors');
    if (windSource) windSource.setData(localWindCorridors);
  }, [localWindCorridors]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.isStyleLoaded()) return;

    const solarSource = map.getSource('ecotwin-solar-rays');
    if (solarSource) solarSource.setData(localSolarRays);
  }, [localSolarRays]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.isStyleLoaded()) return;

    const buildingSource = map.getSource('ecotwin-buildings');
    if (buildingSource) buildingSource.setData(buildingsGeoJson);
  }, [buildingsGeoJson]);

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

  // 3 Katman Aç/Kapa Görünürlük Kontrolleri
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.isStyleLoaded()) return;
    setWindFlowVisibility(map, showWindFlow);
  }, [showWindFlow]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.isStyleLoaded()) return;
    setAirPollutionVisibility(map, showAirPollution);
  }, [showAirPollution]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.isStyleLoaded()) return;
    setSolarRaysVisibility(map, showSolarRays);
  }, [showSolarRays]);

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

  const integratedSourceName =
    localPollutionPoints?.meta?.is_mock === false
      ? localPollutionPoints.meta.source
      : localWindCorridors?.meta?.is_mock === false
        ? localWindCorridors.meta.source
        : localSolarRays?.meta?.is_mock === false
          ? localSolarRays.meta.source
          : null;

  const isMockActive = !integratedSourceName;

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
        className="absolute top-3 left-3 z-10 flex flex-col gap-2 max-w-[calc(100%-60px)]"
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
          {/* 1. Rüzgar Akışı Aç/Kapa */}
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

          {/* 2. Hava Kirliliği Aç/Kapa */}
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

          {/* 3. Güneş Işıkları Aç/Kapa */}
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

          {/* 4. Gece / Gündüz Görünümü Aç/Kapa */}
          <button
            type="button"
            onClick={() => setIsNightMode((prev) => !prev)}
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

          {/* Simülasyon Modu Geçişi */}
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

          <span style={{ color: '#475569' }}>|</span>

          <button
            type="button"
            onClick={handleFlyToGlobe}
            style={{
              padding: '5px 10px',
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
              padding: '5px 10px',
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
        </div>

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

      {/* Sağ Alt: Tıklanan Hava Kirliliği / Rüzgâr / Güneş Noktası Canlı Veri Kartı */}
      {inspectedTelemetry && (
        <div
          style={{
            position: 'absolute',
            bottom: '48px',
            right: '12px',
            zIndex: 15,
            width: '275px',
            background: 'rgba(2, 6, 23, 0.94)',
            border: '1px solid #38bdf8',
            borderRadius: '10px',
            padding: '11px',
            color: '#f8fafc',
            boxShadow: '0 10px 25px rgba(0,0,0,0.6)',
          }}
        >
          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'flex-start',
              gap: '8px',
              marginBottom: '6px',
            }}
          >
            <div>
              <div style={{ fontSize: '10px', color: '#38bdf8', fontWeight: 600 }}>
                Entegre Çevre Verisi • {inspectedTelemetry.source || 'Harici Kaynak'}
              </div>
              <div style={{ fontSize: '13px', fontWeight: 700, marginTop: '2px' }}>
                {inspectedTelemetry.name}
              </div>
            </div>
            <button
              type="button"
              onClick={() => setInspectedTelemetry(null)}
              style={{
                background: '#1e293b',
                color: '#94a3b8',
                border: 'none',
                borderRadius: '4px',
                padding: '2px 7px',
                cursor: 'pointer',
                fontSize: '12px',
              }}
            >
              ✕
            </button>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: '4px', fontSize: '12px' }}>
            {inspectedTelemetry.aqi != null && (
              <div>
                Hava Kirliliği (AQI):{' '}
                <strong style={{ color: '#fca5a5' }}>{inspectedTelemetry.aqi}</strong>
                {inspectedTelemetry.pm25 != null && ` • PM2.5: ${inspectedTelemetry.pm25} µg/m³`}
              </div>
            )}
            {inspectedTelemetry.wind_speed_ms != null && (
              <div>
                Rüzgar Akışı:{' '}
                <strong style={{ color: '#7dd3fc' }}>
                  {inspectedTelemetry.wind_speed_ms} m/s
                </strong>
                {inspectedTelemetry.wind_direction_deg != null &&
                  ` • Yön: ${inspectedTelemetry.wind_direction_deg}°`}
              </div>
            )}
            {inspectedTelemetry.solar_radiation_wm2 != null && (
              <div>
                Güneş Işınımı:{' '}
                <strong style={{ color: '#fde047' }}>
                  {inspectedTelemetry.solar_radiation_wm2} W/m²
                </strong>
                {inspectedTelemetry.uv_index != null && ` • UV: ${inspectedTelemetry.uv_index}`}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Alt Bilgi ve Veri Entegrasyonu Etiketleri */}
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

        {integratedSourceName ? (
          <span
            style={{
              background: 'rgba(6, 78, 59, 0.94)',
              color: '#a7f3d0',
              fontSize: '12px',
              fontWeight: 600,
              padding: '4px 10px',
              borderRadius: '6px',
              border: '1px solid #10b981',
            }}
            className="bg-emerald-950/95 text-emerald-200 text-xs font-semibold px-2.5 py-1 rounded border border-emerald-500"
          >
            Dış Veri Entegre Edildi: {integratedSourceName}
          </span>
        ) : (
          isMockActive && (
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
              Örnek Veri Aktif (Data Modülü Bekleniyor)
            </span>
          )
        )}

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
      </div>
    </div>
  );
}