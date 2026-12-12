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

`/api/environment` içindeki `aqi`, `pm25`, `pm10`, `no2` alanları da CAMS modelinden dolar;
hava kalitesi servisi başarısız olursa meteoroloji verisi yine döner (`details.air_quality.status`).

Hatalar: `{"meta": {...}, "error": {"code", "message", "details"}}` —
`422 invalid_parameters`, `502 upstream_error`, `503 upstream_rate_limited`, `504 upstream_timeout`.

## Testler

```powershell
.venv\Scripts\python.exe -m pytest            # çevrimdışı (mock)
.venv\Scripts\python.exe -m pytest -m live    # canlı Open-Meteo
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
- Open-Meteo verisi CC BY 4.0 lisanslıdır; ücretsiz katman ticari olmayan kullanım içindir (10.000 çağrı/gün).
