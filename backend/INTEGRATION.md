# EcoTwin AI — Backend Entegrasyon Rehberi

Takım arkadaşlarının backend'i kendi bilgisayarında çalıştırması ve AI / Frontend / DigitalTwin
entegrasyonu için kısa rehber. Ayrıntılar: `README.md`, takım sözleşmesi: `sozlesmeson.md`.

## 1. Kurulum (Windows, PowerShell, `backend/` klasöründe)

`requirements.txt` AI modülünün ihtiyaçlarını da (pandas, python-dotenv) içerir. LLM istemcileri isteğe bağlıdır:
`.venv\Scripts\python.exe -m pip install google-genai openai` (anahtar yoksa gerek yok).

```powershell
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
copy .env.example .env        # isteğe bağlı; varsayılanlarla da çalışır
.venv\Scripts\python.exe -m uvicorn main:app --reload --port 8000
```

- API: `http://127.0.0.1:8000` — Swagger: `http://127.0.0.1:8000/docs`
- Testler: `.venv\Scripts\python.exe -m pytest` (çevrimdışı, internet gerekmez)

## 2. Ortam değişkenleri (hepsi isteğe bağlı)

| Değişken | Açıklama |
|---|---|
| `ECOTWIN_CORS_ORIGINS` | Virgülle ayrılmış frontend adresleri. Varsayılan: `http://localhost:5173`, `http://127.0.0.1:5173` (Vite). Farklı port kullanıyorsanız ekleyin. |
| `OPENAQ_API_KEY` | OpenAQ istasyon verisi için. Yoksa istasyon bloğu boş gelir, CAMS model verisi yine gelir. Anahtarı koda yazmayın. |
| `NOMINATIM_USER_AGENT`, `NOMINATIM_EMAIL` | Adres sorguları için tanımlayıcı (Nominatim kuralı, en fazla 1 istek/sn). |
| `OVERPASS_URLS`, `OVERPASS_TIMEOUT_S`, `OVERPASS_TOTAL_BUDGET_S` | Bina / yeşil alan sunucuları ve süre sınırları. |
| `BUILDINGS_DISK_CACHE_DIR`, `BUILDINGS_DISK_CACHE_TTL_S` | Kalıcı önbellek klasörü (varsayılan `backend/.cache/overpass`, 30 gün). |
| `BUILDINGS_FLOOR_HEIGHT_M`, `BUILDINGS_DEFAULT_LEVELS` | Yükseklik tahmini varsayımları (kat yüksekliği 3 m, varsayılan kat sayıları). |
| Diğerleri | `.env.example` içinde açıklamalı. |

**API base URL:** Frontend/AI tarafında tek ayar olarak tutun, ör. `VITE_API_BASE_URL=http://127.0.0.1:8000`.

## 3. Karabük önbelleği (önerilir, ilk çalıştırmada bir kez)

Önbellek **GitHub üzerinden gelmez** (`.cache/` git'e eklenmez). Her bilgisayarda bir kez oluşturun
(her biri tek bir Overpass sorgusu, ~45 sn; sunucu meşgulse birkaç dakika sonra tekrar deneyin):

```powershell
.venv\Scripts\python.exe scripts\preload_buildings.py                  # binalar, Karabük merkezi 3 km
.venv\Scripts\python.exe scripts\preload_buildings.py --layer green    # yeşil alanlar, aynı bölge
```

Önbellek yoksa her şey yine çalışır; yalnızca Karabük'teki ilk bina/yeşil alan isteği 30–60 sn sürer.
Türkiye'nin başka yerleri her zaman canlı Overpass ile sorgulanır (sonra önbelleğe yazılır).

## 4. Endpointler

| Endpoint | Önemli parametreler | İçerik |
|---|---|---|
| `GET /api/health` | — | Sağlık kontrolü |
| `GET /api/environment` | `latitude, longitude, include_forecast, forecast_days` | Sözleşme `environment` + `solar` blokları |
| `GET /api/air-quality` | `past_hours (0-72), forecast_hours (0-96), include_stations` | CAMS hava kalitesi, saatlik seriler |
| `GET /api/location` | `latitude, longitude` | Adres (`address`), rakım (`terrain`) |
| `GET /api/solar` | `days, profile_month`, PV için isteğe bağlı `peak_power_kwp, tilt_deg, azimuth_deg …` | Güneş ışınımı (anlık/günlük/uzun dönem), güneş konumu |
| `GET /api/buildings` | `radius_m (10-500), include_geometry, limit, osm_type+osm_id` | Bina geometrisi, alanlar, yükseklikler |
| `GET /api/shadow` | `radius_m (50-500), date, datetime, analysis_height_m` | Bina gölgesi simülasyonu |
| `GET /api/land-use` | `radius_m (100-500), include_geometry` | Yeşil alan ve yapılaşma yoğunluğu |
| **`GET /api/location-profile`** | `latitude, longitude, radius_m (100-500, vars. 300), include_geometry (false), include_forecast (true), date, analysis_height_m` | **Hepsi tek yanıtta** |
| `GET /api/recommendations` | `latitude, longitude, mode (konut/tarim/belediye), max_items (1-10)` | AI: EcoRisk, puanlar, öneriler |
| `POST /api/assistant/chat` | JSON: `latitude, longitude, mode, message, history[]` | AI sohbet asistanı |
| `POST /api/simulate` | JSON: `latitude, longitude, mode, changes{}` | EcoRisk öncesi/sonrası senaryo |

Tüm koordinatlar WGS84 (`latitude`, `longitude`). Türkiye genelinde çalışır; Karabük'e özel sabit yoktur.

## 5. Birleşik profil: `GET /api/location-profile`

Örnek: `http://127.0.0.1:8000/api/location-profile?latitude=41.2049&longitude=32.6277`

Tüm servisler aynı koordinatla **paralel** çalışır. Bina verisi bir kez alınır ve buildings, shadow,
land-use arasında paylaşılır. Bir sağlayıcı başarısız olursa yalnızca o blok `null` olur.

```json
{
  "meta": {"source": "EcoTwin unified profile: …", "is_mock": false, "is_simulated": true, "timestamp": "…Z"},
  "location": {"id": null, "name": "…", "latitude": 41.2049, "longitude": 32.6277},
  "address": {"province": "Karabük", "district": "Karabük Merkez", "neighbourhood": "Yeşil Mahallesi", "…": "…"},
  "terrain": {"elevation_m": 315.0},
  "environment": {"aqi": 64.0, "pm25": 58.0, "pm10": 59.5, "no2": 9.5, "temperature_c": 3.2,
                  "humidity_pct": 100.0, "wind_speed_ms": 0.63, "wind_direction_deg": 72.0, "solar_radiation_wm2": 0.0},
  "forecast": {"hourly": {"time_local": ["…"], "…": ["…"]}, "daily": {"date_local": ["2026-12-12", "…"], "temperature_max_c": [8.5, "…"], "precipitation_sum_mm": [1.7, "…"]}},
  "air_quality": {"aqi": 64.0, "aqi_category": "poor", "pm25": 58.0, "pm10": 59.5, "no2": 9.5, "co": 526.0,
                  "so2": 4.2, "o3": 47.0, "dust": 0.0, "…": "saatlik geçmiş/tahmin serileri"},
  "solar": {"suitable_rooftop_m2": null, "estimated_capacity_kwp": null, "annual_generation_mwh": null, "annual_co2_offset_tons": null},
  "solar_radiation": {"now": {}, "sun": {}, "today": {}, "hourly_today": [], "daily": [], "long_term": {}, "typical_day": []},
  "buildings": {"selected_building": {}, "nearby_buildings": [], "summary": {}},
  "shadow": {"analysis_point": {}, "instant": {}, "daily": {}, "timeline": [], "data_quality": {}},
  "green_spaces": {"status": "ok", "green_ratio_percent": 2.84, "park_area_m2": 4509.4, "nearest_park_distance_m": 421.9, "…": "…"},
  "urban_density": {"status": "ok", "building_count": 160, "built_up_ratio_percent": 5.87, "buildings_per_ha": 2.04,
                    "average_height_m": 14.78, "classification": "suburban", "…": "…"},
  "details": {
    "status": "ok | partial | unavailable", "is_partial": false,
    "blocks": {"air_quality": {"status": "ok", "data_kind": "…", "source": "…", "is_mock": false,
                               "is_simulated": false, "elapsed_s": 0.4, "error": null}, "…": {}},
    "request": {}, "elapsed_s": 0.23, "notes": [], "source_details": {"environment": {}, "…": {}}
  }
}
```

**Kural:** Bir bloğu kullanmadan önce `details.blocks.<blok>.status` değerine bakın.
`unavailable` → blok `null` (asla 0 değil); `partial` → değerler eksik veriye dayanır (alt sınır).
`error.code`: `upstream_error`, `upstream_timeout`, `upstream_rate_limited`, `timeout`, `not_requested`.

### Veri türleri (karıştırmayın)

| Blok | Tür |
|---|---|
| `environment`, `air_quality` (anlık) | Güncel **model** değeri (istasyon gözlemi değil) |
| `air_quality` geçmiş saatler | Geçmiş **model** değerleri |
| `forecast`, `air_quality` tahmin saatleri, `solar_radiation.daily` | **Gelecek tahmini** — gözlem olarak sunmayın |
| `solar_radiation.long_term`, `typical_day` | **Uzun dönem ortalaması** (PVGIS) |
| `shadow` | **Geometrik simülasyon** (`meta.is_simulated = true`) |
| Bina yükseklikleri `is_estimated = true` | **Tahmini / varsayımsal** |
| `green_spaces` | OSM'de kayıtlı alan kapsamı (uydu/NDVI değil) |

Güneşlenme süresi (`solar_radiation`, bulutluluğa bağlı) ≠ `shadow.daily.sun_access_h` (yalnızca bina geometrisi).

## 6. AI ekibinin kullanacağı alanlar

| Bilgi | Alan | Birim |
|---|---|---|
| Sıcaklık, nem | `environment.temperature_c`, `environment.humidity_pct` | °C, % |
| Rüzgâr | `environment.wind_speed_ms`, `environment.wind_direction_deg` | m/s, derece (geldiği yön) |
| Yağış (tahmin) | `forecast.daily.precipitation_sum_mm[]` (`forecast.daily.date_local[]` ile eşli), `forecast.hourly` | mm |
| AQI, kirleticiler | `air_quality.aqi`, `pm25`, `pm10`, `no2`, `o3`, `so2`, `co`, `dust` | AQI (Avrupa), µg/m³ |
| Anlık ışınım | `environment.solar_radiation_wm2` | W/m² |
| Günlük / yıllık güneş enerjisi | `solar_radiation.daily[]`, `solar_radiation.long_term` | kWh/m² (birimler `details.source_details.solar.units`) |
| Güneşlenme süresi | `solar_radiation.today` / `daily[]` | saat (bulutluluğa bağlı) |
| Güneş açısı ve yönü | `solar_radiation.sun`, `shadow.instant.sun_elevation_deg`, `sun_azimuth_deg` | derece |
| Rakım | `terrain.elevation_m` | m |
| Bina yüksekliği / kat | `buildings.selected_building.height.height_m ?? estimated_height_m`, `levels ?? height.estimated_levels` | m, kat |
| Bina yoğunluğu | `urban_density.buildings_per_ha`, `building_count`, `classification` | bina/ha |
| Yapılaşma oranı | `urban_density.built_up_ratio` (0-1) / `built_up_ratio_percent` | oran / % |
| Gölgelenme | `shadow.daily.building_shade_h`, `sun_access_h`, `shade_ratio` | saat, 0-1 |
| Yeşil alan | `green_spaces.green_ratio` / `green_ratio_percent` | oran / % |
| Park mesafesi | `green_spaces.nearest_park_distance_m` | m (kuş uçuşu; `null` = yarıçapta kayıt yok) |

Güvenilirlik için: `details.blocks.*.status`, `urban_density.height_distribution`,
`shadow.daily.shade_h_only_estimated_heights`, `buildings.selected_building.height.is_estimated`.

**Kullanım modları** (aynı profil kullanılır, ayrı endpoint yok):
- Konut: `solar_radiation`, `shadow`, `environment` (rüzgâr, nem), `air_quality`, `green_spaces`, `urban_density`
- Tarım: `solar_radiation`, `forecast` (yağış), `environment` (sıcaklık, nem, rüzgâr)
- Belediye: `urban_density`, `buildings`, `air_quality`, `green_spaces`, `solar_radiation`, `shadow`

## 7. Frontend

- Özet kartları: `environment`, `air_quality.aqi_category`, `green_spaces.*_percent`, `urban_density.*`,
  `shadow.daily.sun_access_h / building_shade_h`.
- Grafikler: `shadow.timeline[]` (15 dk, `state`: `sun|shade|night`), `shadow.daily.intervals[]`,
  `forecast.hourly` / `forecast.daily` (sütun dizileri), `solar_radiation.hourly_today[]`, `solar_radiation.daily[]`.
- Uyarı metinleri: `details.notes`, blok durumları `details.blocks`.
- Zaman: `*_local` (Europe/Istanbul, +03:00) ve `*_utc` birlikte verilir.

## 8. DigitalTwin (3D)

`include_geometry=true` ile çağırın (veya ayrı ayrı `/api/buildings?include_geometry=true`, `/api/land-use?include_geometry=true`).

- Bina tabanı: `buildings.selected_building.geometry`, `buildings.nearby_buildings[].geometry`
  (GeoJSON Polygon/MultiPolygon, `[lon, lat]`, dış halka saat yönü tersine).
- Ekstrüzyon yüksekliği: `height.height_m ?? height.estimated_height_m`; taban: `min_height_m` (varsa).
  `height.is_estimated` / `height.height_source` ile tahmini binaları farklı gösterin
  (`osm_height_tag`, `estimated_from_levels`, `estimated_from_nearby_levels`, `assumed_default_levels`).
- Bina parçaları: `parts[]` (her biri kendi `geometry` ve `height_m` değeriyle).
- Gölge eşleştirme: `shadow.instant.blocking[].osm_id`, `shadow.daily.shading_buildings[].osm_id` ↔ `buildings.*.osm_id`.
- Yeşil alanlar: `green_spaces.features[].geometry` (analiz çemberine kırpılmış), renk için `categories`.
- `nearby_buildings` en fazla 200 bina listeler (`summary.nearby_truncated`); yoğunluk ve gölge hesabı bu sınırdan etkilenmez.

## 9. Kaynaklar ve sınırlamalar

- Open-Meteo (hava, CAMS hava kalitesi, rakım, ışınım) — model verisidir; PVGIS 5.3 (uzun dönem ışınım);
  NOAA güneş konumu (hesaplama); OpenStreetMap / Overpass (binalar, yeşil alan; © OpenStreetMap contributors, ODbL);
  Nominatim (adres).
- Karabük'te bina yüksekliklerinin büyük çoğunluğu varsayımsaldır (5 kat, 15 m); gölge sonuçları simülasyondur.
- OSM kaydı eksik olabilir: bina veya yeşil alan yokluğu, gerçekte olmadığı anlamına gelmez.
- Gölge modeli: düz arazi; ağaç, eğim, çatı biçimi, balkon ve yarıçap dışındaki binalar yoktur.
- Overpass meşgul olabilir; o durumda bina/gölge/yeşil alan blokları `unavailable` gelir, diğer bloklar çalışır.
- Birleşik profilde hava ve güneş servisleri kendi Open-Meteo isteklerini yapar (aynı istekte birkaç Open-Meteo çağrısı olabilir).
- Süre sınırları: hava/güneş/adres blokları 30 sn, Overpass'a bağlı bloklar 70 sn.

## 10. AI endpointleri (backend + `ai/` entegrasyonu)

Üç endpoint de seçilen koordinatın `/api/location-profile` verisini **Python fonksiyonu olarak** alır
(`services/ai_adapter.py`, 10 dk bellek önbelleği; sohbetin her mesajında dış API'ye gidilmez) ve `ai/`
klasöründeki mevcut algoritmaları çalıştırır. `ai/` modülleri çalışma klasöründen bağımsız yüklenir.

**LLM:** `GEMINI_API_KEY` (model `GEMINI_MODEL`, vars. `gemini-3.5-flash-lite`) veya `OPENAI_API_KEY`
(`OPENAI_MODEL`, vars. `gpt-4o-mini`) `.env` içinde tanımlıysa kullanılır. Anahtar yoksa AI, **gerçek veriye
dayalı kural tabanlı** modda çalışır. Yanıtlarda:
- `generation_method`: `llm` | `rule_based` (öneriyi kim üretti)
- `meta.is_mock`: yalnızca örnek/yedek **veri** kullanıldıysa `true` (kural tabanlı mod mock değildir)

### `GET /api/recommendations?latitude=41.2049&longitude=32.6277&mode=konut`

| Alan | Açıklama |
|---|---|
| `mode`, `mode_focus` | konut: güneş/gölge, hava kalitesi, nem/rüzgâr, yeşil alan, yapılaşma · tarim: güneş enerjisi, sıcaklık, yağış, nem, rüzgâr (toprak yok) · belediye: yapılaşma, yeşil alan, hava kalitesi, güneş, bina yükseklikleri, gölge |
| `eco_risk` | `eco_risk_score` (0-100 veya **null**), `risk_level`, `data_coverage` (0-1), `missing_components`, `components` |
| `health_checks` | Her metrik için `healthy / elevated / critical / unknown` (eksik veri = `unknown`, sağlıklı sayılmaz) |
| `solar_potential` | Uzun dönem yıllık ışınım (PVGIS) tabanlı uygunluk; çatı alanı bilinmiyorsa kurulum kapasitesi `null` (panel zorunlu değil) |
| `air_quality_trend.experimental_trend` | Son ~24 saatlik CAMS model geçmişinden kısa vadeli **deneysel** PM2.5 trendi; veri < 12 nokta ise `insufficient_data` |
| `air_quality_trend.cams_model_forecast` | CAMS model tahmini (gelecek; geçmiş olarak kullanılmaz) |
| `recommendations` | `topic_scores[]` (`score_0_100` null olabilir, `scoring_basis`, `data_kind`), `architectural_guidance` (tarımda null), `recommendations[]` (`id, topic, title, action, priority, based_on{gerçek değerler}`) |
| `ai_input` | AI'ya verilen düz kayıt (alan adları ve birimler aşağıda) |
| `data_reliability` | Blok durumları, eksik alanlar, veri türü notları |

`ai_input` alanları: `temperature_c` (°C), `humidity_pct` (%), `wind_speed_ms` (m/s), `wind_direction_deg`,
`aqi`, `pm25`/`pm10`/`no2`/`so2`/`o3`/`dust_density` (µg/m³), **`co` (mg/m³; backend µg/m³ değeri /1000)**,
`solar_radiation_wm2` (W/m², gece 0 gerçek sıfır), `sunshine_duration_hours` (bulutluluğa bağlı),
`annual_solar_irradiance` (kWh/m²/yıl, PVGIS), `daily_ghi_kwh_m2`, `sun_azimuth_deg`, `sun_elevation_deg`,
`altitude_m`, `building_height_m` / `floor_count` (yalnızca nokta bir binanın içindeyse; `building_height_is_estimated`),
`building_count`, `building_density` (bina/ha), `built_up_ratio_pct` (%), `average_building_height_m`,
`green_area_ratio_pct` (%), `nearest_park_m`, `sun_access_hours` / `building_shade_hours` / `shade_ratio` (geometrik simülasyon),
tahmin alanları `*_forecast_*` (gelecek: `precipitation_forecast_7d_mm`, `temperature_min_forecast_c`, `wind_gust_max_forecast_ms`).

### `POST /api/assistant/chat`

```json
{"latitude": 41.2049, "longitude": 32.6277, "mode": "konut",
 "message": "Balkonuma ne ekleyebilirim?",
 "history": [{"role": "assistant", "content": "..."}]}
```
Boş `message` → açılış özeti. Yanıt: `reply`, `generation_method`, `provider`, `suggested_intents`, `context_used`, `data_reliability`.

### `POST /api/simulate`

```json
{"latitude": 41.2049, "longitude": 32.6277, "mode": "belediye",
 "changes": {"pm25": {"delta": -20}, "green_area_ratio_pct": {"value": 25}}}
```
Değişkenler (her biri için `delta` **veya** `value`): `aqi` (0-500), `pm25`, `no2`, `pm10` (0-1000 µg/m³),
`temperature_c` (-50..60), `wind_speed_ms` (0-60), `green_area_ratio_pct` (0-100). EcoRisk'i yalnızca
`aqi, pm25, no2, temperature_c, wind_speed_ms` etkiler; `pm10` ve yeşil alan yalnızca sağlık kıyasını değiştirir
(doğrulanmamış katsayıyla AQI/sıcaklık etkisi uydurulmaz). Yanıt: `baseline`, `simulated`, `changes[]`,
`eco_risk_score_change`, `assumptions`, `limitations`, `meta.is_simulated = true`. Backend verisi ve önbellek değişmez.

PowerShell örneği:
```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/simulate -ContentType 'application/json' -Body '{"latitude":41.2049,"longitude":32.6277,"changes":{"pm25":{"delta":-20}}}'
```

### 10.1 Etiketlerin anlamı ve puanlar (CityCo AI)

- **`meta.is_simulated`**: `/api/location-profile` içinde `true`'dur çünkü profil, geometrik gölge simülasyonunu içerir
  (sözleşme değişmedi). `/api/recommendations` ve `/api/assistant/chat` çıktısında `false`: çıktı bir senaryo değildir,
  yalnızca girdiler arasında gölge simülasyonu vardır (`details.uses_simulated_inputs`). `/api/simulate` her zaman `true`.
- **EcoRisk ve konu puanları** (`score_type: "heuristic"`) proje kapsamında geliştirilmiş **sezgisel** değerlendirme
  algoritmalarıdır; doğrulanmış sağlık veya risk modeli değildir. EcoRisk adı değişmedi.
- **AQI ölçeği**: Avrupa AQI (0-20 iyi, 20-40 makul, 40-60 orta, 60-80 kötü, 80-100 çok kötü, >100 aşırı kötü).
  EcoRisk'te AQI 100 = 100 risk. `health_checks` anlık saatlik CAMS model değerini, farklı ortalama süreli WHO 2021
  kılavuz değerleriyle (PM2.5/PM10/NO2/SO2/CO 24 saat, O3 8 saat) karşılaştırır: `indicative_only: true`, kesin sağlık
  sınıflandırması değildir.
- **Kapsam dışı**: toprak, NDVI, trafik, sanayi analiz edilmez; `health_checks` içinde bu alanlar döndürülmez.
- **Yeşil alan**: OSM'de kaydı olmayan yeşil alanlar puanı olduğundan düşük gösterebilir.

### 10.2 Deneysel PM2.5 trendi ve CAMS

`air_quality_trend.experimental_trend`: `horizon_steps` (adım), `step_hours`, **`horizon_hours`** (gerçek süre, ör. 6) ve
`horizon_days` (gerçek süre gün olarak, ör. 0.25). `comparison_with_cams` deneysel trendi CAMS tahminiyle karşılaştırır;
çelişki varsa `conflicts: true` ve **CAMS esas alınır** (`preferred_source`). Deneysel trend kesin sonuç değildir.

### 10.3 Tarım modu

`recommendations.agri_assessment`: `frost_risk`, `precipitation`, `humidity`, `wind`, `solar_energy` (her biri
`level`, `values`, `basis`). Rüzgâr değerlendirmesi kentsel bina yoğunluğunu kullanmaz. Bitki türü ve toprak bilgisi
olmadığından ürün uygunluğu ve sulama miktarı hesaplanmaz.

### 10.4 Sohbet

Asistan önce soruyu cevaplar (ör. "Bu konumda ev almak mantıklı mı?"), ardından konum verilerinden avantaj,
dezavantaj ve sınırlamaları (fiyat, ulaşım, deprem/yapı güvenliği değerlendirilmez) yazar. Cephe/kat önerileri yalnızca
inşaat sorulursa ve ön değerlendirme olarak verilir. Koordinat, mod ve `history` (son 8 mesaj) kullanılır.

### 10.5 Gemini / OpenAI bağlantısı

1. Kütüphane (biri yeterli), `backend/` klasöründe:
   `.venv\Scripts\python.exe -m pip install google-genai` veya `.venv\Scripts\python.exe -m pip install openai`
2. `backend/.env` dosyasına (git'e girmez) yalnızca birini yazın:
   `GEMINI_API_KEY=...` (isteğe bağlı `GEMINI_MODEL=gemini-3.5-flash-lite`) veya
   `OPENAI_API_KEY=...` (isteğe bağlı `OPENAI_MODEL=gpt-4o-mini`). İkisi de varsa Gemini kullanılır.
3. Sunucuyu yeniden başlatıp `GET /api/recommendations?...` çağırın: `generation_method` `llm`, `provider`
   `gemini`/`openai` olmalı. Anahtar geçersizse veya kütüphane yoksa sistem `rule_based` moda düşer.
