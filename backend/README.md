# EcoTwin AI – Backend

FastAPI + HTTPX. Şema: `../sozlesmeson.md` bölüm 5.

## Kurulum (Windows / PowerShell, `backend/` klasöründe)

```powershell
py -3 -m venv .venv            # veya: python3.15 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

## Çalıştırma

```powershell
.venv\Scripts\python.exe -m uvicorn main:app --reload --port 8000
```

- Swagger: http://127.0.0.1:8000/docs
- OpenAPI JSON: http://127.0.0.1:8000/openapi.json

## Endpointler

| Yöntem | Yol | Açıklama |
| --- | --- | --- |
| GET | `/api/health` | Canlılık kontrolü (dış API çağırmaz) |
| GET | `/api/environment?latitude=..&longitude=..` | Open-Meteo canlı model verisi, ortak şemada |
| | `&include_forecast=true&forecast_days=1..16` | `details.forecast` altında saatlik + günlük seriler |
| GET | `/api/air-quality?latitude=..&longitude=..` | CAMS model hava kalitesi (EAQI, PM2.5, PM10, NO2, CO, SO2, O3, toz) + OpenAQ istasyonları |
| | `&past_hours=0..72&forecast_hours=0..96` | `details.history` / `details.forecast` saatlik seriler |
| | `&include_stations=true&station_radius_km=1..25` | OpenAQ istasyon araması (`OPENAQ_API_KEY` gerekir) |
| GET | `/api/solar?latitude=..&longitude=..` | **Güneşlenme analizi** (`solar_radiation`): anlık GHI/direkt/difüz/DNI, güneş konumu, gün doğumu/batımı, bugünkü yatay enerji (kWh/m²), güneşlenme vs gün uzunluğu, saatlik profil, günlük seri, 2005–2023 aylık/yıllık iklim, tipik gün profili |
| | `&days=1..16&profile_month=1..12` | Günlük seri uzunluğu; tipik gün profilinin ayı (varsayılan: içinde bulunulan ay) |
| | `&peak_power_kwp=5` | **İsteğe bağlı** PV tahmini (PVGIS PVcalc) → `pv_system` + `solar.estimated_capacity_kwp`, `annual_generation_mwh`, `annual_co2_offset_tons` |
| | `&tilt_deg=0..90&azimuth_deg=-180..180` | Yalnız PV: panel eğimi / yönü (0 = güney, -90 = doğu, 90 = batı); verilmezse PVGIS optimum |
| | `&system_loss_pct=14&mounting=free\|building&technology=crystSi\|CIS\|CdTe` | Yalnız PV: sistem kaybı, montaj, teknoloji |
| | `&emission_factor_t_per_mwh=..` | Yalnız PV: şebeke emisyon faktörü (varsayılan ETKB 2021 birleşik marj, güneş/rüzgâr: 0,6345 tCO2/MWh) |
| GET | `/api/buildings?latitude=..&longitude=..` | OSM bina geometrileri (GeoJSON), taban alanı, çevre, yükseklik (kayıtlı / kat sayısından tahmin / bilinmiyor), tıklanan noktadaki bina (`selected_building`) |
| | `&radius_m=10..500` (varsayılan 150) `&include_geometry=true\|false` `&limit=1..500` (varsayılan 200) | Arama yarıçapı, geometrilerin dahil edilmesi, `nearby_buildings` üst sınırı |
| | `&osm_type=way\|relation&osm_id=..` | Haritadan gelen OSM kimliğiyle bina seçimi (nokta-çokgen testi yerine) |
| | `&floor_height_m=2..6` | Kat başına yükseklik varsayımı (varsayılan 3 m, yalnız tahminlerde kullanılır) |
| GET | `/api/land-use?latitude=..&longitude=..` | OSM'de kayıtlı yeşil alanlar (park, bahçe, orman, çayır, çalılık; rekreasyon ve tarım ayrı) ve yapılaşma yoğunluğu |
| | `&radius_m=100..500` (varsayılan 500) `&include_geometry=false` | Analiz yarıçapı; `true` ile çembere kırpılmış yeşil alan GeoJSON'u |
| GET | `/api/shadow?latitude=..&longitude=..` | Tahmini bina gölgesi (simülasyon): anlık durum, günlük güneş/gölge süreleri ve aralıkları, 15 dk zaman serisi |
| | `&radius_m=50..500` (varsayılan 300) `&date=YYYY-MM-DD` `&datetime=ISO` `&analysis_height_m=0..500` | Bina yarıçapı, gün (Europe/Istanbul), anlık an (ofsetsiz = yerel saat), analiz yüksekliği |
| GET | `/api/location?latitude=..&longitude=..` | İl, ilçe, mahalle, yol, bina adı (varsa) — Nominatim; rakım — Copernicus DEM GLO-90 |

`/api/environment` içindeki `aqi`, `pm25`, `pm10`, `no2` alanları da CAMS modelinden dolar;
hava kalitesi servisi başarısız olursa meteoroloji verisi yine döner (`details.air_quality.status`).

Hatalar: `{"meta": {...}, "error": {"code", "message", "details"}}` —
`422 invalid_parameters`, `502 upstream_error`, `503 upstream_rate_limited`, `504 upstream_timeout`.

## Testler

```powershell
.venv\Scripts\python.exe -m pytest            # çevrimdışı (mock)
.venv\Scripts\python.exe -m pytest -m live    # canlı dış API testleri (Open-Meteo, PVGIS, Nominatim, Overpass)
```

## Ortam değişkenleri

Bkz. `.env.example`. `ECOTWIN_CORS_ORIGINS` (virgülle ayrılmış), `ECOTWIN_HTTP_TIMEOUT_S`,
`OPEN_METEO_BASE_URL`, `ECOTWIN_ENABLE_OPEN_METEO_AQ`, `OPENAQ_API_KEY`, `OPENAQ_STALE_AFTER_HOURS`. Değişkenler shell'den okunur:

```powershell
$env:ECOTWIN_CORS_ORIGINS = "http://localhost:5173"
```

## Veri notları

- Open-Meteo değerleri **model** çıktısıdır (grid hücresi, `details.model_grid`), sensör ölçümü değildir.
- `solar_radiation_wm2`: önceki `averaging_interval_s` (900 s) boyunca ortalama yatay kısa dalga ışınımı; elektrik üretimi değildir.
- Hava kalitesi değerleri CAMS European modelinden (0.1° ≈ 11 km, saatlik) gelir; ölçüm değildir. AQI = Avrupa Hava Kalitesi Endeksi (EEA 2024 bantları).
- OpenAQ istasyon ölçümleri yalnızca `details.stations` altında, mesafe ve ölçüm zamanıyla verilir; model değerleriyle birleştirilmez, birimleri dönüştürülmez, AQI üretilmez.
- `co` karbon monoksit konsantrasyonudur (µg/m³), CO2 emisyonu değildir.
- Henüz bağlanmayan alanlar (`solar.*`) `null` döner ve `details.field_status` içinde `not_implemented` olarak işaretlenir.
- Başarılı dış API yanıtları bellekte kısa süre önbelleklenir (CAMS 10 dk, OpenAQ istasyon listesi 6 sa, son ölçümler 10 dk).
- `/api/location` adres bilgisi Nominatim'in **en yakın uygun OSM nesnesinden** gelir (kesin bina eşleşmesi değildir);
  `details.address.matched_object.distance_m` ve `request_point_in_bounding_box` bu belirsizliği gösterir.
  Posta kodu, kapı ve daire numarası döndürülmez.
- Nominatim kullanım politikası: uygulama genelinde en fazla 1 istek/sn (backend 1,1 sn aralıkla sıraya koyar,
  8 sn'den uzun kuyrukta `rate_limited` döner), tanımlayıcı User-Agent, sonuçlar 24 sa önbelleklenir,
  toplu/ızgara tarama yapılmaz. Atıf: "© OpenStreetMap contributors" (ODbL 1.0).
- Rakım: Copernicus DEM GLO-90 (90 m, yüzey modeli, EGM2008 geoit). Bina yüksekliği değildir; tek değerden eğim/bakı
  hesaplanmaz. 30 gün önbelleklenir. `/api/environment` içindeki `model_grid.elevation_m` hava modeli içindir.
- `/api/environment` ve `/api/air-quality` Nominatim çağırmaz.
- `/api/solar` (güneşlenme analizi, her koordinat için: çatı, tarla, park, boş arazi):
  - Tüm ışınım değerleri **yatay düzlem** içindir; eğik düzlem değerleri yalnızca `pv_system` içinde yer alır.
  - W/m² = anlık güç (ışınım şiddeti); kWh/m² = bir süre boyunca alınan enerji. Open-Meteo MJ/m² ÷ 3,6 → kWh/m².
  - `now`: Open-Meteo hava modeli, anlık değerler. `hourly_today`: önceki saatin ortalaması. `today`/`daily`: yerel gün
    toplamı (geçmiş saatler + günün kalanı için tahmin).
  - `sunshine_duration_h` = doğrudan güneş alan süre (model, bulut etkili); `daylight_duration_h` = astronomik gün uzunluğu.
  - `sun`: güneş yüksekliği/azimutu NOAA denklemleriyle hesaplanır (astronomi; bulut, arazi, bina dikkate alınmaz).
  - `long_term` (PVGIS MRcalc) ve `typical_day` (PVGIS DRcalc, UTC saat) PVGIS-SARAH3 uydu tabanlı 2005–2023 ortalamasıdır
    (~0,05° ≈ 5 km); bugünün değeri değildir. 30 gün önbelleklenir; Open-Meteo güneş verisi 10 dk.
  - Arazi ufku gölgesi PVGIS'te dahildir; yakın bina/ağaç gölgesi hiçbir değerde dahil değildir.
  - Kaynaklar bağımsız çalışır: biri başarısız olursa diğerleri döner (`details.sources.*.status`); denizde PVGIS
    `location_not_supported` olur, hava modeli verisi yine döner. Hepsi başarısızsa 502.
  - PV tahmini yalnızca `peak_power_kwp` verildiğinde yapılır. Kapasite çatı alanından tahmin edilmez
    (`suitable_rooftop_m2` = null). CO2 = üretim × emisyon faktörü (tahmini, CO2 — CO değil).
  - PVGIS tarayıcıdan doğrudan çağrılamaz; frontend backend'i kullanmalıdır.
- `/api/buildings` (OpenStreetMap, Overpass API):
  - Yanıt: `selected_building` (nokta bir bina çokgeninin içindeyse, yoksa `null`), `nearby_buildings` (seçilen hariç,
    sınıra uzaklığa göre sıralı), `summary` (sayılar ve oranlar), `details.selection` (durum, adaylar, en yakın bina),
    `details.source` (Overpass sunucusu, OSM veri zamanı, önbellek, kısmi yanıt bilgisi).
  - Seçim Shapely ile gerçek nokta-çokgen testidir (sınır toleransı 1 m). Durumlar: `inside`, `on_boundary`,
    `multiple_matches` (örtüşen/bitişik binalar; bina seçilmez, `candidates` listelenir), `outside_near_buildings`
    (en yakın bina **otomatik seçilmez**), `no_buildings_recorded`, `selected_by_osm_id`, `osm_id_not_found`,
    `osm_id_not_a_building`. Overpass başarısızsa 502/503/504 hata döner; sahte bina üretilmez.
  - Geometri: GeoJSON `Polygon`/`MultiPolygon`, koordinatlar `[longitude, latitude]`, dış halka saat yönü tersine
    (RFC 7946). Multipolygon iç boşlukları (avlu) korunur; parçalı halkalar birleştirilir. Geçersiz geometriler
    döndürülmez, `summary.invalid_geometry` ve `details.invalid_geometries` (neden) ile bildirilir.
  - Alan ve çevre WGS84 üzerinde jeodezik hesaplanır (pyproj); mesafe/yön noktaya merkezli yerel azimutal eşit uzaklık
    projeksiyonunda (Shapely). `footprint_area_m2` taban alanıdır, çatı yüzey alanı değildir.
    `footprint_long_axis_bearing_deg` yalnızca geometrik uzun eksendir; gerçek çatı yönü yalnızca OSM'de
    `roof:direction` kayıtlıysa `roof.direction_deg` içindedir.
  - Yükseklik önceliği: (1) OSM `height` (çatı dahil; "OSM'de kayıtlı", tarafımızca doğrulanmamış; `m`, `ft`, `7'4"`
    biçimleri), (2) bina parçalarının (`building:part`) en yüksek değeri, (3) `building:levels` × `floor_height_m`
    (+ kayıtlıysa `roof:height`; `roof:levels` ayrıca eklenmez) — `is_estimated: true`, `assumptions` dolu,
    (4) hiçbiri yoksa `height_m = null`. DEM rakımından bina yüksekliği türetilmez; görselleştirme için varsayılan
    yükseklik üretilmez.
  - **Yükseklik tahmini** (yalnızca OSM'de `height`, `building:levels` ve parça yüksekliği olmayan binalar):
    `height_m` ve `levels` `null` kalır; tahmin `height.estimated_levels` ve `height.estimated_height_m`
    (= kat × 3 m) alanlarına yazılır, `is_estimated: true`, yöntem `height_method` ve `assumptions` içindedir.
    (a) `estimated_from_nearby_levels`: 300 m içinde kat sayısı OSM'de kayıtlı en az 3 aynı türde bina (türü bilinmeyen/genel konut/diğer
    binalar için yoksa 150 m içinde en az 5 herhangi türde bina) → en yakın 15'inin medyan kat sayısı. Yalnızca kayıtlı kat sayıları
    kullanılır; tahminler başka tahminlere girdi olmaz. (b) `assumed_default_levels`: senaryo varsayımı —
    kent merkezinde türü bilinmeyen 5, apartman 5, kent dışı konut 3, müstakil ev 2, kırsal konut 2, okul 3,
    ticari 3, garaj 1, bölge belirlenemezse / diğer türler 3 kat (`BUILDINGS_DEFAULT_LEVELS` ile değiştirilebilir,
    `details.default_levels`). Bölge (`details.area_context`): noktanın 150 m çevresindeki kayıtlı OSM bina
    yoğunluğu ve kaplama oranı (kentsel ≥ 3 bina/ha veya ≥ %15; kırsal < 0,5 bina/ha ve < %3; arada banliyö;
    yarıçap < 100 m ise belirsiz). OSM'de eksik bina olması bölgeyi olduğundan kırsal gösterebilir.
    Gölge/3D için kullanım: `height_m ?? estimated_height_m` (tahmin olduğu `is_estimated` ile gösterilmeli).
  - `building:part` nesneleri bina sayılmaz, dış hatlarına (`parts`) bağlanır. `building=construction/proposed/
    demolished/destroyed/razed/ruins/no` aktif bina sayılmaz (`summary.excluded_non_active`).
  - OSM gönüllü verisidir; kapsam, doğruluk ve güncellik bölgeye göre değişir. Tapu, kadastro veya belediye ölçümü
    değildir. Kayıtlı bina olmaması bölgede bina olmadığını kanıtlamaz (`summary.is_complete_inventory = false`).
  - Performans: sunucular sırayla denenir (`OVERPASS_URLS`), en fazla 2 tur, turlar arası 2 sn, toplam
    `OVERPASS_TOTAL_BUDGET_S` (55 sn). Sonuçlar 24 sa önbelleklenir; daha önce sorgulanan bir dairenin içinde kalan
    yeni tıklamalar yeni sorgu üretmez (sorgu yarıçapı +50 m tamponla alınır); eşzamanlı aynı sorgular birleştirilir.
    Public Overpass sunucuları sık sık kapasite sınırındadır: ilk sorgu 30–45 sn sürebilir veya 502/504 dönebilir.
  - Kalıcı disk önbelleği: başarılı Overpass sonuçları `backend/.cache/overpass/` altına yazılır (git'e girmez,
    30 gün geçerli, `BUILDINGS_DISK_CACHE_DIR=` boş bırakılırsa kapalı); sunucu yeniden başlasa da kullanılır.
  - Pilot bölge ön yükleme (tek Overpass sorgusu, ~40 sn, ~1 MB): bu dairenin içindeki tıklamalar milisaniyede yanıtlanır,
    Türkiye'nin geri kalanı normal Overpass sorgusuyla çalışır. `details.source.cache_layer` = `memory` / `disk`.
    ```powershell
    .venv\Scripts\python.exe scripts\preload_buildings.py                       # Karabük merkezi, 3000 m
    .venv\Scripts\python.exe scripts\preload_buildings.py 41.2508 32.6942 2000  # Safranbolu
    ```
  - Alternatif yükseklik kaynakları (Aralık 2026 kontrolü): GlobalBuildingAtlas yükseklik katmanı CC BY-NC 4.0
    (ticari olmayan) ve otomatik sorgu API'si yok; Overture Maps ODbL ama yalnızca S3/Azure GeoParquet, Türkiye için
    yükseklik kaynağı doğrulanamadı. Entegre edilmedi; bilinmeyen yükseklik `null` kalır.
  - Atıf: "© OpenStreetMap contributors" (ODbL 1.0).
- `/api/land-use`:
  - `green_ratio`, OSM'de kayıtlı yeşil alan çokgenlerinin çember içindeki kapsama oranıdır; uydu/NDVI bitki örtüsü
    ölçümü değildir. Geometriler çembere kırpılır, örtüşmeler birleştirilir (aynı alan iki kez sayılmaz, oran ≤ 1).
    Kategori alanlarının toplamı örtüşme kadar (`category_overlap_m2`) toplamı aşabilir.
  - `recreation_ground` ve tarım alanları (`farmland`, `orchard`, `vineyard`, sera, fidanlık) ayrı kategoridir, yeşil
    toplama girmez. Tekil ağaç noktaları kullanılmaz.
  - Yapılaşma: kesişen OSM binaları; taban alanları birleştirilip kırpılır. `average_height_m` kayıtlı + tahmini
    yükseklikleri karıştırır (`height_distribution`, `average_height_osm_only_m`). `classification` analiz yarıçapına,
    `area_context_150m` yükseklik tahmininde kullanılan 150 m bağlamına aittir.
  - Yeşil alan ve bina sorguları ayrı önbelleklenir (`.cache/overpass/green/` ve `.cache/overpass/`). Biri başarısız
    olursa diğeri döner; başarısız blok `status: "unavailable"` ve `null` değerlerle gelir (sıfır gösterilmez).
  - Karabük yeşil alan ön yükleme: `.venv\Scripts\python.exe scripts\preload_buildings.py --layer green`
- `/api/shadow` (geometrik gölge simülasyonu, `meta.is_simulated = true`):
  - Güneş yönü NOAA hesabından; noktadan güneşe doğru yerel metrik projeksiyonda bir ışın çizilir. Işın bir
    binanın gerçek taban çokgenine (Shapely) bina tepesinin altında girerse güneş engellenir:
    `z0 + d·tan(yükseklik) < bina yüksekliği`. Gölge uzunluğu `(H − z0) / tan(yükseklik)`, yönü `azimut + 180°`.
  - Bina yüksekliği: `height_m`, yoksa `estimated_height_m`; her engelleyen binada `height_reliability`
    (`recorded`, `from_recorded_levels`, `estimated_from_neighbours`, `scenario_assumption`).
  - Analiz noktası: bina dışı → yer (0 m); bina içi → o binanın çatı seviyesi, bina kendisi engel sayılmaz;
    `analysis_height_m` ile değiştirilebilir (çatı altında kalırsa `inside_building_volume: true`, dış mekân değildir).
  - Günlük: yerel gün, 15 dk adım (96 adım), aynı bina verisiyle; `sun_access_h + building_shade_h = sampled_daylight_h`.
    Gün doğumu/batımı astronomiktir (−0,833°). Gece bina gölgesi sayılmaz (`is_shaded: null`).
  - `sun_access_h` yalnızca bina geometrisine dayanır; `/api/solar` içindeki bulutluluğa bağlı güneşlenme süresi
    değildir. Işınım değerleri değiştirilmez; gölgede de dağınık ışınım vardır.
  - Modellenmeyenler: ağaçlar, arazi eğimi, gerçek çatı biçimi, balkonlar, yarıçap dışındaki binalar
    (düşük güneşte `ray_exceeds_radius`). Kayıtlı bina yoksa `result_status = no_recorded_buildings` (engel yok
    anlamına gelmez). Overpass başarısızsa hata döner, "gölge yok" denmez.
  - Saat: Europe/Istanbul; IANA veritabanı yoksa sabit UTC+3 (Türkiye 2016'dan beri kalıcı UTC+3). UTC de verilir.
- Open-Meteo verisi CC BY 4.0 lisanslıdır; ücretsiz katman ticari olmayan kullanım içindir (10.000 çağrı/gün).
