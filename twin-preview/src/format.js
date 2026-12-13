export const NO_DATA_TEXT = 'Veri mevcut değil';

export function fmt(value, unit = '', digits = 1) {
  if (value === null || value === undefined || Number.isNaN(value)) return NO_DATA_TEXT;
  if (typeof value === 'number') {
    const text = Number.isInteger(value) ? String(value) : value.toFixed(digits);
    return unit ? `${text} ${unit}` : text;
  }
  return unit ? `${value} ${unit}` : String(value);
}

export function fmtPct(ratio) {
  return ratio === null || ratio === undefined ? NO_DATA_TEXT : `%${(ratio * 100).toFixed(0)}`;
}

const HEIGHT_SOURCES = {
  osm_height_tag: 'OSM kayıtlı yükseklik (ölçüm/kayıt)',
  osm_building_parts: 'OSM bina parçalarından',
  estimated_from_levels: 'OSM kat sayısından hesaplandı',
  estimated_from_nearby_levels: 'Komşu binaların katlarından TAHMİN',
  estimated_from_neighbours: 'Komşu binalardan TAHMİN',
  assumed_default_levels: 'Varsayılan kat senaryosu (TAHMİN)',
  default_assumption: 'Varsayılan senaryo (TAHMİN)',
  unknown: 'Bilinmiyor',
};

export function heightSourceText(source) {
  if (!source) return NO_DATA_TEXT;
  return HEIGHT_SOURCES[source] || source;
}

export const MODES = [
  { id: 'konut', label: 'Konut' },
  { id: 'tarim', label: 'Tarım' },
  { id: 'belediye', label: 'Belediye' },
];
