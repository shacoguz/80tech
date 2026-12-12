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

Hatalar: `{"meta": {...}, "error": {"code", "message", "details"}}` —
`422 invalid_parameters`, `502 upstream_error`, `504 upstream_timeout`.

## Testler

```powershell
.venv\Scripts\python.exe -m pytest            # çevrimdışı (mock)
.venv\Scripts\python.exe -m pytest -m live    # canlı Open-Meteo
```

## Ortam değişkenleri

Bkz. `.env.example`. `ECOTWIN_CORS_ORIGINS` (virgülle ayrılmış), `ECOTWIN_HTTP_TIMEOUT_S`,
`OPEN_METEO_BASE_URL`, `OPENAQ_API_KEY` (sonraki görev). Değişkenler shell'den okunur:

```powershell
$env:ECOTWIN_CORS_ORIGINS = "http://localhost:5173"
```

## Veri notları

- Open-Meteo değerleri **model** çıktısıdır (grid hücresi, `details.model_grid`), sensör ölçümü değildir.
- `solar_radiation_wm2`: önceki `averaging_interval_s` (900 s) boyunca ortalama yatay kısa dalga ışınımı; elektrik üretimi değildir.
- Henüz bağlanmayan alanlar (`aqi`, `pm25`, `pm10`, `no2`, `solar.*`) `null` döner ve `details.field_status` içinde `not_implemented` olarak işaretlenir.
- Open-Meteo verisi CC BY 4.0 lisanslıdır; ücretsiz katman ticari olmayan kullanım içindir (10.000 çağrı/gün).
