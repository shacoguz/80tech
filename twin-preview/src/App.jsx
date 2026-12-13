import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { CityMap3D } from '@digitalTwin/map/CityMap3D';
import { normalizeLocationProfile, withSunScenario } from '@digitalTwin/environment/ExternalDataAdapter';
import {
  createLatestRequest,
  DEFAULT_API_BASE_URL,
  getLocationProfile,
  getRecommendations,
  postSimulation,
  SIMULATION_VARIABLES,
} from '@digitalTwin/services/CityCoApi';
import { fmt, fmtPct, heightSourceText, MODES, NO_DATA_TEXT } from './format.js';

const KARABUK = { latitude: 41.2049, longitude: 32.6277 };
const AGRI_LABELS = {
  frost_risk: 'Don riski',
  precipitation: 'Yağış',
  humidity: 'Nem',
  wind: 'Rüzgâr',
  solar_energy: 'Güneş enerjisi',
};

function initialApiBase() {
  const fromQuery = new URLSearchParams(window.location.search).get('api');
  return fromQuery || import.meta.env.VITE_CITYCO_API_URL || DEFAULT_API_BASE_URL;
}

const Row = ({ label, children, note }) => (
  <div className="row">
    <span className="label">{label}</span>
    <span className={children === NO_DATA_TEXT ? 'value missing' : 'value'}>{children}</span>
    {note ? <span className="note">{note}</span> : null}
  </div>
);

const Section = ({ title, tag, children }) => (
  <section className="section">
    <h3>
      {title} {tag ? <span className="tag">{tag}</span> : null}
    </h3>
    {children}
  </section>
);

function BuildingInfo({ building }) {
  if (!building) {
    return <p className="hint">Analiz alanındaki bir binaya tıklayın.</p>;
  }
  const estimated = building.is_estimated;
  return (
    <>
      <Row label="Bina kimliği">
        {building.osm_url ? <a href={building.osm_url} target="_blank" rel="noreferrer">{building.id}</a> : building.id}
      </Row>
      <Row label="Ad">{fmt(building.name)}</Row>
      <Row label="Bina türü (OSM)">{fmt(building.building_type)}</Row>
      <Row label="Kayıtlı yükseklik">{fmt(building.height_m, 'm')}</Row>
      <Row label="Tahmini yükseklik" note={estimated ? 'Ölçüm değil' : null}>
        {fmt(building.estimated_height_m, 'm')}
      </Row>
      <Row label="Kayıtlı kat">{fmt(building.levels)}</Row>
      <Row label="Tahmini kat">{fmt(building.estimated_levels)}</Row>
      <Row label="Yükseklik kaynağı">{heightSourceText(building.height_source)}</Row>
      <Row label="Taban alanı">{fmt(building.footprint_area_m2, 'm²')}</Row>
      <p className={estimated ? 'badge warn' : 'badge ok'}>
        {estimated ? 'Yükseklik TAHMİNİDİR' : building.height_known ? 'Yükseklik OSM kaydından' : 'Yükseklik bilinmiyor'}
      </p>
    </>
  );
}

function Recommendations({ state }) {
  if (state.loading) return <p className="hint">AI önerileri yükleniyor…</p>;
  if (state.error) return <p className="error">{state.error}</p>;
  const data = state.data;
  if (!data) return <p className="hint">{NO_DATA_TEXT}</p>;
  const risk = data.eco_risk || {};
  const recs = data.recommendations?.recommendations || [];
  const agri = data.recommendations?.agri_assessment;
  return (
    <>
      <Row label="EcoRisk" note="Sezgisel değerlendirme (doğrulanmış model değil)">
        {risk.eco_risk_score == null ? NO_DATA_TEXT : `${risk.eco_risk_score} / 100 (${risk.risk_level})`}
      </Row>
      <Row label="Veri kapsamı">{fmtPct(risk.data_coverage)}</Row>
      {risk.missing_components?.length ? <Row label="Eksik bileşenler">{risk.missing_components.join(', ')}</Row> : null}
      <Row label="Üretim yöntemi">{data.generation_method === 'llm' ? `LLM (${data.provider})` : 'Kural tabanlı (gerçek veri)'}</Row>
      {agri ? (
        <div className="sub">
          <strong>Tarım değerlendirmesi</strong>
          {Object.entries(agri).filter(([, v]) => v && typeof v === 'object' && 'level' in v).map(([k, v]) => (
            <Row key={k} label={AGRI_LABELS[k] || k}>{fmt(v.level)}</Row>
          ))}
        </div>
      ) : null}
      <ul className="recs">
        {recs.map((r) => (
          <li key={r.id}>
            <span className={`prio ${r.priority}`}>{r.priority}</span> <strong>{r.title}</strong>
            <div className="hint">{r.action}</div>
          </li>
        ))}
        {recs.length === 0 ? <li className="hint">Bu konum için öneri üretilmedi.</li> : null}
      </ul>
    </>
  );
}

function SimulationPanel({ apiBase, coord, mode }) {
  const [variable, setVariable] = useState('pm25');
  const [kind, setKind] = useState('delta');
  const [amount, setAmount] = useState('-10');
  const [changes, setChanges] = useState({});
  const [state, setState] = useState({ loading: false, error: null, data: null });

  useEffect(() => {
    setState({ loading: false, error: null, data: null }); // konum/mod değişince eski sonuç gösterilmez
  }, [coord.latitude, coord.longitude, mode]);

  const addChange = () => {
    const n = Number(amount);
    if (amount === '' || !Number.isFinite(n)) return;
    setChanges((prev) => ({ ...prev, [variable]: { [kind]: n } }));
  };

  const run = async () => {
    setState({ loading: true, error: null, data: null });
    try {
      const data = await postSimulation(apiBase, { ...coord, mode, changes });
      setState({ loading: false, error: null, data });
    } catch (err) {
      setState({ loading: false, error: err.message, data: null });
    }
  };

  const data = state.data;
  return (
    <>
      <p className="hint">Varsayımsal senaryo; gerçek müdahale etkisi tahmini değildir.</p>
      <div className="form">
        <select value={variable} onChange={(e) => setVariable(e.target.value)}>
          {SIMULATION_VARIABLES.map((v) => (
            <option key={v.id} value={v.id}>{v.label}{v.unit ? ` (${v.unit})` : ''}{v.affectsEcoRisk ? '' : ' – EcoRisk dışı'}</option>
          ))}
        </select>
        <select value={kind} onChange={(e) => setKind(e.target.value)}>
          <option value="delta">değişim (±)</option>
          <option value="value">yeni değer</option>
        </select>
        <input value={amount} onChange={(e) => setAmount(e.target.value)} inputMode="decimal" />
        <button type="button" onClick={addChange}>Ekle</button>
      </div>
      <div className="chips">
        {Object.entries(changes).map(([k, v]) => (
          <span key={k} className="chip">
            {k}: {v.delta !== undefined ? `${v.delta > 0 ? '+' : ''}${v.delta}` : `= ${v.value}`}
            <button type="button" onClick={() => setChanges(({ [k]: _, ...rest }) => rest)}>×</button>
          </span>
        ))}
      </div>
      <button type="button" className="primary" disabled={!Object.keys(changes).length || state.loading} onClick={run}>
        {state.loading ? 'Hesaplanıyor…' : 'Senaryoyu çalıştır (POST /api/simulate)'}
      </button>
      {state.error ? <p className="error">{state.error}</p> : null}
      {data ? (
        <div className="sub">
          <Row label="EcoRisk (öncesi)">{fmt(data.baseline?.eco_risk_score)}</Row>
          <Row label="EcoRisk (senaryo)">{fmt(data.simulated?.eco_risk_score)}</Row>
          <Row label="Puan farkı">{fmt(data.eco_risk_score_change)}</Row>
          <table>
            <thead><tr><th>Değişken</th><th>Öncesi</th><th>Senaryo</th><th>EcoRisk'e etki</th></tr></thead>
            <tbody>
              {(data.changes || []).map((c) => (
                <tr key={c.variable}>
                  <td>{c.variable} {c.unit ? `(${c.unit})` : ''}</td>
                  <td>{fmt(c.baseline, '', 2)}</td>
                  <td>{fmt(c.simulated, '', 2)}</td>
                  <td>{c.affects_eco_risk ? 'Evet' : 'Hayır'}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <strong>Varsayımlar</strong>
          <ul>{(data.assumptions || []).map((a) => <li key={a}>{a}</li>)}</ul>
          <strong>Sınırlamalar</strong>
          <ul>{(data.limitations || []).map((a) => <li key={a}>{a}</li>)}</ul>
          <p className="badge warn">is_simulated: {String(data.meta?.is_simulated)} — senaryo verisi, gerçek veriyle karıştırılmaz</p>
        </div>
      ) : null}
    </>
  );
}

function SummaryCard({ building, t, loading, error, sunScenario }) {
  if (building) {
    return (
      <div className="card">
        <strong>{building.name || 'Bina'} <span className="muted">{building.id}</span></strong>
        <div>
          Yükseklik: {building.height_m != null ? `${fmt(building.height_m, 'm')} (OSM kayıtlı)`
            : building.estimated_height_m != null ? `${fmt(building.estimated_height_m, 'm')} — TAHMİNİ`
              : NO_DATA_TEXT}
        </div>
        <div>Kat: {building.levels != null ? fmt(building.levels) : building.estimated_levels != null
          ? `${fmt(building.estimated_levels)} (tahmini)` : NO_DATA_TEXT} · Taban: {fmt(building.footprint_area_m2, 'm²', 0)}</div>
        {building.is_estimated ? <div className="muted">Kaynak: {heightSourceText(building.height_source)}. Dokular görseldir.</div> : null}
      </div>
    );
  }
  if (error) return <div className="card error">{error}</div>;
  if (loading || !t) return <div className="card">Konum verisi yükleniyor…</div>;
  return (
    <div className="card">
      <div>AQI {fmt(t.aqi, '', 0)} · PM2.5 {fmt(t.pm25, 'µg/m³')} <span className="muted">(CAMS model, temsili)</span></div>
      <div>{fmt(t.temperature_c, '°C')} · Nem {fmt(t.humidity_pct, '%', 0)} · Rüzgâr {fmt(t.wind_speed_ms, 'm/s')} ({fmt(t.wind_direction_deg, '°', 0)} yönünden)</div>
      <div>
        Güneş: {t.sun_above_horizon == null ? NO_DATA_TEXT : t.sun_above_horizon ? `${fmt(t.sun_elevation_deg, '°')} yükseklik` : 'ufkun altında'}
        {' · '}Gölge oranı {fmtPct(t.shade_ratio)} <span className="muted">(simülasyon)</span>
      </div>
      {sunScenario ? <div className="badge warn">Güneş: SENARYO ZAMANI {t.sun_scenario_time?.slice(11, 16)} — canlı değil</div> : null}
    </div>
  );
}

export default function App() {
  const [apiBase, setApiBase] = useState(initialApiBase);
  const [apiInput, setApiInput] = useState(apiBase);
  const [coord, setCoord] = useState(KARABUK);
  const [mode, setMode] = useState('konut');
  const [profileState, setProfileState] = useState({ loading: true, error: null, profile: null });
  const [recState, setRecState] = useState({ loading: false, error: null, data: null });
  const [building, setBuilding] = useState(null);
  const [simOpen, setSimOpen] = useState(false);
  const [panelOpen, setPanelOpen] = useState(false);
  const [devOpen, setDevOpen] = useState(false);
  const [sunScenario, setSunScenario] = useState(false);
  const [flyTo, setFlyTo] = useState({ ...KARABUK, key: 0 });
  const profileRequest = useRef(createLatestRequest());
  const recRequest = useRef(createLatestRequest());

  // Konum profili: yalnızca son seçilen konumun yanıtı kabul edilir.
  useEffect(() => {
    setProfileState((prev) => ({ loading: true, error: null, profile: prev.profile }));
    setBuilding(null);
    profileRequest.current((signal) => getLocationProfile(apiBase, coord.latitude, coord.longitude, { signal }))
      .then(({ stale, value }) => {
        if (stale) return;
        setProfileState({ loading: false, error: null, profile: value });
      })
      .catch((err) => setProfileState({ loading: false, error: err.message, profile: null }));
  }, [apiBase, coord.latitude, coord.longitude]);

  // AI önerileri (mod bağımlı) — profil ile aynı konum için.
  useEffect(() => {
    setRecState({ loading: true, error: null, data: null });
    recRequest.current((signal) => getRecommendations(apiBase, coord.latitude, coord.longitude, mode, { signal }))
      .then(({ stale, value }) => {
        if (!stale) setRecState({ loading: false, error: null, data: value });
      })
      .catch((err) => setRecState({ loading: false, error: err.message, data: null }));
  }, [apiBase, coord.latitude, coord.longitude, mode]);

  const profileMatchesCoord = Boolean(
    profileState.profile?.location &&
      Math.abs(profileState.profile.location.latitude - coord.latitude) < 1e-5 &&
      Math.abs(profileState.profile.location.longitude - coord.longitude) < 1e-5,
  );
  // Haritaya giden veri: canlı profil veya (geliştirici ayarı) etiketli güneş senaryo zamanı.
  const mapProfile = useMemo(() => {
    if (!profileMatchesCoord) return null;
    return sunScenario ? withSunScenario(profileState.profile, 12) : profileState.profile;
  }, [profileState.profile, profileMatchesCoord, sunScenario]);
  const normalized = useMemo(() => (mapProfile ? normalizeLocationProfile(mapProfile) : null), [mapProfile]);
  const t = normalized?.telemetry;

  // Profil yüklendiğinde nokta bir binanın içindeyse o bina seçili gösterilir.
  useEffect(() => {
    if (!normalized?.selectedBuildingId) return;
    const f = normalized.buildingsGeoJson.features.find((x) => x.properties.id === normalized.selectedBuildingId);
    if (f) setBuilding({ ...f.properties });
  }, [normalized?.selectedBuildingId, profileState.profile]);

  const onSelectLocation = useCallback((out) => {
    if (out?.latitude == null || out?.longitude == null) return;
    setCoord({ latitude: out.latitude, longitude: out.longitude });
  }, []);

  const goKarabuk = () => {
    setCoord({ ...KARABUK });
    setFlyTo({ ...KARABUK, key: Date.now() });
  };

  const showData = Boolean(t);

  return (
    <div className="app">
      <CityMap3D
        externalEnvData={mapProfile}
        flyToTarget={flyTo}
        onSelectLocation={onSelectLocation}
        onSelectBuilding={setBuilding}
        onSimulationModeChange={setSimOpen}
      />

      <div className="topbar">
        <span className="brand">CityCo</span>
        <button type="button" onClick={goKarabuk}>Karabük</button>
        <button type="button" className={panelOpen ? 'on' : ''} onClick={() => setPanelOpen((v) => !v)}>Veri paneli</button>
        <button type="button" className={devOpen ? 'on' : ''} title="Geliştirici ayarları" onClick={() => setDevOpen((v) => !v)}>⚙</button>
        {profileState.loading ? <span className="muted">yükleniyor…</span> : null}
      </div>

      {devOpen ? (
        <div className="dev">
          <div className="muted">Geliştirici test ayarları (nihai arayüz değildir)</div>
          <label>Mod
            <select value={mode} onChange={(e) => setMode(e.target.value)}>
              {MODES.map((m) => <option key={m.id} value={m.id}>{m.label}</option>)}
            </select>
          </label>
          <label>Backend
            <input value={apiInput} onChange={(e) => setApiInput(e.target.value)} size={24} />
            <button type="button" onClick={() => setApiBase(apiInput.trim() || DEFAULT_API_BASE_URL)}>Bağlan</button>
          </label>
          <label>
            <input type="checkbox" checked={sunScenario} onChange={(e) => setSunScenario(e.target.checked)} />
            Güneş görsel testi: bugün 12:00 senaryo zamanı (canlı değil)
          </label>
        </div>
      ) : null}

      <div className="summary">
        <SummaryCard building={building} t={t} loading={profileState.loading} error={profileState.error}
          sunScenario={Boolean(t?.sun_scenario_time)} />
      </div>

      {panelOpen ? (
        <aside>
          <button type="button" className="close" onClick={() => setPanelOpen(false)}>×</button>
          <Section title="Konum">
            <Row label="Koordinat">{`${coord.latitude.toFixed(6)}, ${coord.longitude.toFixed(6)}`}</Row>
            {profileState.error ? <p className="error">{profileState.error}</p> : null}
            {showData ? (
              <>
                <Row label="Adres">
                  {[mapProfile.address?.neighbourhood, mapProfile.address?.district, mapProfile.address?.province]
                    .filter(Boolean).join(', ') || NO_DATA_TEXT}
                </Row>
                <Row label="Rakım">{fmt(mapProfile.terrain?.elevation_m, 'm', 0)}</Row>
                <Row label="Profil durumu">{fmt(t.profile_status)}</Row>
              </>
            ) : null}
          </Section>

          {showData ? (
            <>
              <Section title="Hava kalitesi" tag="CAMS model, temsili">
                <Row label="Avrupa AQI">{t.aqi == null ? NO_DATA_TEXT : `${fmt(t.aqi, '', 0)} (${t.aqi_category ?? '—'})`}</Row>
                <Row label="PM2.5">{fmt(t.pm25, 'µg/m³')}</Row>
                <Row label="PM10">{fmt(t.pm10, 'µg/m³')}</Row>
                <Row label="NO2">{fmt(t.no2, 'µg/m³')}</Row>
                <Row label="O3">{fmt(t.o3, 'µg/m³')}</Row>
                <Row label="SO2">{fmt(t.so2, 'µg/m³')}</Row>
                <Row label="CO">{fmt(t.co_ugm3, 'µg/m³', 0)}</Row>
              </Section>
              <Section title="Hava ve rüzgâr" tag="model">
                <Row label="Sıcaklık">{fmt(t.temperature_c, '°C')}</Row>
                <Row label="Nem">{fmt(t.humidity_pct, '%', 0)}</Row>
                <Row label="Rüzgâr">{fmt(t.wind_speed_ms, 'm/s', 2)}</Row>
                <Row label="Yön (geldiği / akış)">{`${fmt(t.wind_direction_deg, '°', 0)} / ${fmt(t.wind_flow_bearing_deg, '°', 0)}`}</Row>
              </Section>
              <Section title="Güneş" tag={t.sun_scenario_time ? 'SENARYO 12:00' : 'canlı'}>
                <Row label="Yükseklik / azimut">{`${fmt(t.sun_elevation_deg, '°')} / ${fmt(t.sun_azimuth_deg, '°')}`}</Row>
                <Row label="Anlık ışınım">{fmt(t.solar_radiation_wm2, 'W/m²', 0)}</Row>
                <Row label="Bugünkü enerji">{fmt(t.daily_ghi_kwh_m2, 'kWh/m²', 2)}</Row>
                <Row label="Yıllık (PVGIS)">{fmt(t.annual_ghi_kwh_m2, 'kWh/m²', 0)}</Row>
              </Section>
              <Section title="Gölge" tag="geometrik simülasyon">
                <Row label="Güneş erişimi">{fmt(t.sun_access_h, 'saat', 2)}</Row>
                <Row label="Bina gölgesi">{fmt(t.building_shade_h, 'saat', 2)}</Row>
                <Row label="Gölge oranı">{fmtPct(t.shade_ratio)}</Row>
              </Section>
              <Section title="Yeşil alan ve yapılaşma" tag="OSM kayıtlı">
                <Row label="Yeşil alan oranı">{fmt(t.green_ratio_pct, '%', 2)}</Row>
                <Row label="En yakın park">{fmt(t.nearest_park_m, 'm', 0)}</Row>
                <Row label="Bina / yoğunluk">{`${fmt(t.building_count)} / ${fmt(t.buildings_per_ha, 'bina/ha', 2)}`}</Row>
                <Row label="Yapılaşma oranı">{fmt(t.built_up_ratio_pct, '%', 2)}</Row>
              </Section>
            </>
          ) : null}

          <Section title="Seçili bina">
            <BuildingInfo building={building} />
          </Section>
          <Section title={`EcoRisk ve AI önerileri (${MODES.find((m) => m.id === mode)?.label})`}>
            <Recommendations state={recState} />
          </Section>
          <Section title="Simülasyon" tag={simOpen ? 'harita simülasyon modu açık' : null}>
            <SimulationPanel apiBase={apiBase} coord={coord} mode={mode} />
          </Section>
        </aside>
      ) : null}
    </div>
  );
}
