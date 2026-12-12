import React, { useEffect, useRef, useState } from 'react';
import maplibregl from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
import {
  FALLBACK_BUILDINGS_GEOJSON,
  getBuildingColorExpression,
  registerBuildingLayer,
} from '../buildings/BuildingLayer';

// Sözleşme Bölüm 5.1 & 5.4 uyumlu çevrimdışı bölge yedek verisi
const FALLBACK_ZONES_GEOJSON = {
  meta: {
    source: 'SampleData',
    is_mock: true,
    is_simulated: false,
    timestamp: '2026-12-12T17:30:00Z',
  },
  type: 'FeatureCollection',
  features: [
    {
      type: 'Feature',
      properties: {
        id: 'zone-sogutlucesme',
        name: 'Söğütlüçeşme Kavşak & E-5 Bağlantısı',
        latitude: 40.9912,
        longitude: 29.0375,
        aqi: 129,
        temperature_c: 30.4,
      },
      geometry: {
        type: 'Polygon',
        coordinates: [
          [
            [29.0355, 40.9898],
            [29.0395, 40.9898],
            [29.0395, 40.9926],
            [29.0355, 40.9926],
            [29.0355, 40.9898],
          ],
        ],
      },
    },
  ],
};

export function CityMap3D({
  zonesGeoJson = FALLBACK_ZONES_GEOJSON,
  buildingsGeoJson = FALLBACK_BUILDINGS_GEOJSON,
  initialCenter = [29.0375, 40.9912],
  initialZoom = 16.2,
  onSelectLocation,
  onSelectBuilding,
}) {
  const mapContainerRef = useRef(null);
  const mapRef = useRef(null);
  const [selectedZoneId, setSelectedZoneId] = useState(null);
  const [selectedBuildingId, setSelectedBuildingId] = useState(null);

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
      map.addSource('ecotwin-zones', {
        type: 'geojson',
        data: zonesGeoJson,
      });

      map.addLayer({
        id: 'ecotwin-zones-fill',
        type: 'fill',
        source: 'ecotwin-zones',
        paint: {
          'fill-color': '#f59e0b',
          'fill-opacity': 0.22,
        },
      });

      map.addLayer({
        id: 'ecotwin-zones-outline',
        type: 'line',
        source: 'ecotwin-zones',
        paint: {
          'line-color': '#059669',
          'line-width': 2.5,
        },
      });

      // 3D Bina katmanını ekle
      registerBuildingLayer(map, buildingsGeoJson, (buildingData) => {
        setSelectedBuildingId(buildingData.id);
        if (onSelectBuilding) {
          onSelectBuilding(buildingData);
        }
      });

      map.on('click', 'ecotwin-zones-fill', (e) => {
        // Kullanıcı 3D binaya tıkladıysa mahalle seçimini tetikleme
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
          });
        }
      });

      map.on('mouseenter', 'ecotwin-zones-fill', () => {
        map.getCanvas().style.cursor = 'pointer';
      });

      map.on('mouseleave', 'ecotwin-zones-fill', () => {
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

    const zoneSource = map.getSource('ecotwin-zones');
    if (zoneSource) zoneSource.setData(zonesGeoJson);
  }, [zonesGeoJson]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.isStyleLoaded()) return;

    const buildingSource = map.getSource('ecotwin-buildings');
    if (buildingSource) buildingSource.setData(buildingsGeoJson);
  }, [buildingsGeoJson]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.getLayer('ecotwin-zones-fill')) return;

    map.setPaintProperty('ecotwin-zones-fill', 'fill-color', [
      'case',
      ['==', ['get', 'id'], selectedZoneId || ''],
      '#10b981',
      '#f59e0b',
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
    zonesGeoJson?.meta?.is_mock || buildingsGeoJson?.meta?.is_mock;

  return (
    <div className="relative w-full h-full min-h-[500px] rounded-xl overflow-hidden border border-slate-700">
      <div ref={mapContainerRef} className="w-full h-full" />
      {isMockActive && (
        <span className="absolute bottom-3 left-3 bg-amber-950/90 text-amber-200 text-xs px-2.5 py-1 rounded border border-amber-700">
          Mock Veri Aktif (SampleData)
        </span>
      )}
    </div>
  );
}