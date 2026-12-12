# ECOTWIN AI – TAKIM VE AI GELİŞTİRME SÖZLEŞMESİ

**Proje:** EcoTwin AI – Yapay Zekâ Destekli Sürdürülebilir Şehir Dijital İkizi  
**Takım:** 4 Kişi (Backend, Frontend, DigitalTwin, AI)  
**Sürüm:** 1.1 (Entegrasyon ve Şema Uyumlu Güncelleme)

**Amaç:** Tüm takım üyelerinin ve kullandıkları AI asistanlarının aynı klasör mimarisi, kesin JSON veri sözleşmesi, güvenilirlik standartları ve GitHub kurallarıyla çakışma yaşamadan çalışmasını sağlamak.

---

## 1. AI ASİSTANI İÇİN TEMEL TALİMATLAR

Bu projede görev alan her AI asistanı aşağıdaki kurallara kesinlikle uymalıdır:

1. Kod yazmaya başlamadan önce ilgili görev, mevcut proje dosyaları ve bu sözleşme (`SOZLESME.md`) incelenmelidir.
2. Kullanıcının sorumlu olduğu modül dışındaki dosyalar izinsiz değiştirilmemelidir.
3. Mevcut çalışan kodlar incelenmeden sıfırdan yeniden yazılmamalıdır.
4. Diğer takım üyelerinin geliştirdiği sistemlerin çalışma mantığı bozulmamalıdır.
5. Ortak veri formatları ve API sözleşmeleri tek taraflı değiştirilmemelidir.
6. Bilinmeyen bir özellik veya dosya hakkında varsayım yapılarak işlem gerçekleştirilmemelidir.
7. Ortak mimariyi veya başka bir modülü etkileyen önemli değişikliklerden önce kullanıcıya bilgi verilmeli ve onay alınmalıdır.
8. Gereksiz kütüphaneler ve bağımlılıklar eklenmemelidir.
9. Yapılan değişiklikler açıklanmalı ve mümkün olduğunda test edilmelidir.
10. AI asistanı, kullanıcı açıkça istemedikçe başka bir takım üyesinin sorumluluk alanına müdahale etmemelidir.

---

## 2. PROJENİN AMACI VE KAPSAMI

EcoTwin AI, şehirlerin çevresel sorunlarını analiz eden, güneş enerjisi ve karbon azaltım potansiyelini hesaplayan ve sürdürülebilir çözümleri 3D dijital şehir ortamında simüle eden yapay zekâ destekli karar destek platformudur.

Sistem aşağıdaki veri türlerini kullanır:

- Hava kalitesi ve kirlilik verileri (`AQI`, `PM2.5`, `PM10`, `NO2`).
- Sıcaklık, nem ve rüzgâr hızı/yönü verileri.
- Güneş ışınımı (`solar_radiation`) ve çatı güneş enerjisi potansiyeli (`PVGIS`).
- Bina, çatı alanı ve kentsel yoğunluk bilgileri (`OpenStreetMap`).
- Yol, park, ağaçlandırma ve yeşil alan bilgileri.
- Karbon ayak izi ($\text{CO}_2$ azaltımı) ve sürdürülebilirlik göstergeleri.

Temel hedefler:

- Çevresel riskleri ve kirlilik sıcak noktalarını tespit etmek.
- Güneş paneli kurulabilecek uygun binaları ve çatı kapasitelerini değerlendirmek.
- Ağaçlandırma, düşük emisyonlu trafik bölgesi ve yeşil çatı önerileri sunmak.
- Önerilen müdahaleleri 3D dijital şehir üzerinde görselleştirmek.
- Müdahale öncesi (`baseline`) ve sonrası (`simulated`) senaryoları sayısal olarak karşılaştırmak.

---

## 3. TAKIM GÖREV DAĞILIMI

Her takım üyesi kendi klasöründen sorumludur.

### Kişi 1 – BACKEND
- **Teknolojiler:** Python, FastAPI, Pandas, HTTPX
- **Sorumluluk Alanı:** `backend/`
- **Görevleri:**
  - FastAPI altyapısını ve CORS/hata yönetimini kurmak.
  - **Open-Meteo** üzerinden hava durumu, rüzgâr ve güneş ışınımı verilerini çekmek.
  - **PVGIS** üzerinden güneş enerjisi üretim potansiyeli verilerini çekmek.
  - **OpenAQ** (veya yerel kalibre veri seti) üzerinden hava kalitesi verilerini standartlaştırmak.
  - **OpenStreetMap** bina/bölge verilerini temizlemek ve ortak JSON şemasına dönüştürmek.
  - Frontend, DigitalTwin ve AI modüllerine standart REST API sunmak.

### Kişi 2 – FRONTEND
- **Teknolojiler:** React, Vite, Tailwind CSS, Recharts, Lucide Icons
- **Sorumluluk Alanı:** `frontend/`
- **Görevleri:**
  - Ana dashboard ekranını, KPI kartlarını ve müdahale simülasyon kontrol panelini geliştirmek.
  - Hava kalitesi (24 saatlik ve bölgesel) ve güneş enerjisi karşılaştırma grafiklerini (Recharts) hazırlamak.
  - AI öneri ve analiz kartları ile AI asistan sohbet arayüzünü oluşturmak.
  - Backend API bağlantılarını ve çevrimdışı yedek (fallback) akışını yönetmek.
  - `digitalTwin/` modülünü `@digitalTwin` alias'ı üzerinden ana arayüze entegre etmek.

### Kişi 3 – DIGITAL TWIN
- **Teknolojiler:** MapLibre GL JS, OpenStreetMap / OpenFreeMap, GeoJSON, React Bileşen Mimarisi
- **Sorumluluk Alanı:** `digitalTwin/`
- **Görevleri:**
  - 3D şehir haritasını ve bina ekstrüzyon modellerini oluşturmak.
  - Yol, park, yeşil alan ve rüzgâr koridorlarını görselleştirmek.
  - Haritadaki binaların ve mahalle poligonlarının tıklanabilir/seçilebilir olmasını sağlamak.
  - Hava kirliliği (`AQI`), kentsel ısı adası (`°C`), yeşil alan (`%`) ve güneş potansiyeli katmanlarını haritaya eklemek.
  - Bina çatılarındaki güneş paneli yerleşimi ile ağaçlandırma/yeşil çatı müdahalelerini haritada görsel olarak sunmak.

### Kişi 4 – AI
- **Teknolojiler:** Python, Pandas, NumPy, LLM API (Gemini / OpenAI)
- **Sorumluluk Alanı:** `ai/`
- **Görevleri:**
  - Çevresel verileri analiz ederek mahalle bazlı bileşik risk skoru (`EcoRisk Score: 0-100`) hesaplamak.
  - Güneş enerjisi potansiyelini değerlendirip güneş paneli kurulabilecek binaları sıralamak.
  - Ağaçlandırma, trafik düzenlemesi, yeşil çatı ve rüzgâr koridoru müdahalelerinin etkilerini simüle etmek.
  - Yıllık $\text{CO}_2$ azaltım senaryolarını doğrulanabilir formüllerle hesaplamak.
  - Sayısal analiz ve simülasyon çıktılarını yorumlayan hibrit (kural + LLM) AI öneri ve sohbet motorunu geliştirmek.

---

## 4. ORTAK PROJE KLASÖR VE ENTEGRASYON YAPISI

```text
ecotwin-ai/
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   └── services/
│   ├── vite.config.js       # @digitalTwin alias tanımı burada tutulur
│   └── package.json
├── backend/
│   ├── main.py
│   ├── routes/
│   ├── services/
│   └── requirements.txt
├── digitalTwin/             # React uyumlu .jsx/.js modüller olarak geliştirilir
│   ├── map/                 # CityMap3D.jsx vb.
│   ├── buildings/           # Bina seçim ve çatı katmanları
│   ├── environment/         # Kirlilik, ısı adası ve rüzgâr katmanları
│   └── interventions/       # Güneş paneli, ağaçlandırma ve yeşil çatı görselleştirmeleri
├── ai/
│   ├── analyzer.py          # Çevresel risk ve güneş potansiyeli analizi
│   ├── predictor.py         # Müdahale öncesi/sonrası simülasyon motoru
│   ├── recommendations.py   # LLM + kural tabanlı öneri motoru
│   └── assistant.py         # Kullanıcı sorularını yanıtlayan AI asistanı
├── data/
│   └── sample_data.json
├── docs/
│   ├── architecture.md
│   └── api-contract.md
├── .env.example
├── .gitignore
├── README.md
└── SOZLESME.md
```

**Entegrasyon Kuralı:** `digitalTwin/` klasörü ayrı bir modül olarak tutulur ancak içindeki bileşenler `frontend` içindeki Vite derleyicisi tarafından doğrudan import edilebilecek standart React/ES modülleri olarak yazılır. Harici paket (`maplibre-gl` vb.) bağımlılıkları `frontend/package.json` üzerinden yönetilir.

---

## 5. ORTAK VERİ ŞEMASI VE API SÖZLEŞMESİ

### 5.1. Zorunlu Üst Veri (Metadata) Standardı
Gerçek veriler ile örnek/simülasyon verilerinin karışmaması için **tüm API yanıtları** aşağıdaki `meta` bloğunu içermelidir:

```json
{
  "meta": {
    "source": "Open-Meteo | PVGIS | OpenAQ | SampleData",
    "is_mock": false,
    "is_simulated": false,
    "timestamp": "2026-12-12T16:50:00Z"
  }
}
```

### 5.2. Ortak Çevresel ve Güneş Verisi Formatı
```json
{
  "meta": {
    "source": "Open-Meteo + PVGIS + SampleData",
    "is_mock": false,
    "is_simulated": false,
    "timestamp": "2026-12-12T16:50:00Z"
  },
  "location": {
    "id": "zone-sogutlucesme",
    "name": "Söğütlüçeşme Kavşak & E-5 Bağlantısı",
    "latitude": 40.9912,
    "longitude": 29.0375
  },
  "environment": {
    "aqi": 129,
    "pm25": 49.8,
    "pm10": 84.5,
    "no2": 64.1,
    "temperature_c": 30.4,
    "humidity_pct": 54,
    "wind_speed_ms": 1.9,
    "wind_direction_deg": 50,
    "solar_radiation_wm2": 650
  },
  "solar": {
    "suitable_rooftop_m2": 18500,
    "estimated_capacity_kwp": 2775,
    "annual_generation_mwh": 3885,
    "annual_co2_offset_tons": 1710
  }
}
```

### 5.3. Standart API Endpointleri
Tüm modüller aşağıdaki uç noktalar üzerinden haberleşir (detaylı şemalar `docs/api-contract.md` dosyasında tutulur):

```http
GET  /api/environment        # Canlı meteoroloji (Open-Meteo) ve bölge özetleri
GET  /api/air-quality        # Mahalle bazlı AQI, PM2.5, PM10, NO2 verileri
GET  /api/solar              # PVGIS güneş ışınımı ve çatı GES potansiyeli
GET  /api/buildings          # 3D bina öznitelikleri ve çatı uygunluk skorları
GET  /api/recommendations    # AI tabanlı kentsel iyileştirme ve güneş paneli önerileri
POST /api/simulate           # Müdahale öncesi ve sonrası karşılaştırmalı simülasyon
POST /api/assistant/chat     # Kullanıcının şehir verileriyle ilgili sorularını yanıtlayan AI sohbeti
```

### 5.4. API Kuralları
1. Backend API şemalarını diğer modüllerle paylaşmadan değiştiremez.
2. Tarih, koordinat, ölçü birimi (`°C`, `m/s`, `W/m²`, `kWp`, `MWh`, `ton/yıl`) ve veri kaynağı bilgileri korunmalıdır.
3. Eksik veya çevrimdışı yedek veriler kesinlikle `"is_mock": true` olarak işaretlenmelidir.

---

## 6. MODÜLLER ARASI İŞ AKIŞI ÖRNEĞİ

1. **Seçim:** Kullanıcı 3D harita (`digitalTwin/`) üzerinden bir bina veya mahalle seçer.
2. **İstek:** Frontend seçilen kimliği/koordinatı Backend'e (`GET /api/solar` veya `POST /api/simulate`) gönderir.
3. **Veri Toplama:** Backend ilgili konumun hava, güneş (`PVGIS`) ve bina verilerini standartlaştırır.
4. **AI Hesaplama:** AI modülü (`ai/`) çatı panel kapasitesini, güneş üretimini veya ağaçlandırma/trafik müdahalesinin çevresel etkisini hesaplar ve LLM ile açıklar.
5. **Görselleştirme:** Frontend sayısal sonuçları grafik ve kartlarda gösterirken, DigitalTwin modülü 3D harita üzerinde güneş panellerini, yeşil çatıları veya iyileşen hava kalitesi katmanını günceller.

---

## 7. KOD GELİŞTİRME VE GÜVENLİK KURALLARI

- Değişken ve fonksiyon isimleri açıklayıcı ve tutarlı olmalıdır.
- API anahtarları (`GEMINI_API_KEY`, `OPENAQ_API_KEY` vb.) kesinlikle kaynak koda yazılmamalı; `.env` dosyasında tutulmalı ve `.gitignore` ile korunmalıdır.
- Örnek anahtar şablonu `.env.example` dosyasında güncel tutulmalıdır.
- Gereksiz bağımlılık eklenmemeli, çalışan fonksiyonlar sebepsiz yere silinmemelidir.
- Çalıştırma ve kurulum adımları `README.md` dosyasında güncel tutulmalıdır.

---

## 8. GITHUB VE BRANCH KURALLARI

| Üye | Branch |
| :--- | :--- |
| **Kişi 1 – Backend** | `feature/backend` |
| **Kişi 2 – Frontend** | `feature/frontend` |
| **Kişi 3 – DigitalTwin** | `feature/digital-twin` |
| **Kişi 4 – AI** | `feature/ai` |

1. Hiç kimse doğrudan `main` branch'ine push yapmamalıdır.
2. Herkes kendi `feature/*` branch'inde çalışmalı ve test ettikten sonra Pull Request (PR) açmalıdır.
3. Ortak dosyaları (`SOZLESME.md`, `docs/api-contract.md`, `data/sample_data.json`) etkileyen değişikliklerde ilgili ekip üyelerine bilgi verilmelidir.
4. Standart commit ön ekleri kullanılmalıdır: `feat:`, `fix:`, `refactor:`, `docs:`.

---

## 9. AI ASİSTANININ ÇALIŞMA PROTOKOLÜ VE RAPORLAMA

Her takım üyesi kendi AI asistanına göreve başlarken şu standart komutu vermelidir:

> *"Önce `SOZLESME.md` ve `docs/api-contract.md` dosyalarını incele. Ben **[Backend / Frontend / DigitalTwin / AI]** modülü sorumlusuyum. Sadece benim sorumluluk klasörümde değişiklik yap, ortak JSON şemasını bozma, gerçek ve simüle verileri `meta` alanında etiketle ve işlem sonunda standart raporu sun."*

AI asistanı her görev sonunda şu 7 maddeyi raporlamalıdır:
1. Oluşturulan ve değiştirilen dosyalar.
2. Eklenen özellikler.
3. Kurulan paketler (varsa).
4. Yapılan testler ve sonuçları.
5. Bilinen eksiklikler veya varsayımlar.
6. Diğer modüllerden beklenen bağlantılar.

---

## 10. VERİ VE AI GÜVENİLİRLİĞİ İLKELERİ

1. Gerçek veriler (`Open-Meteo`, `PVGIS`, `OpenAQ`) ile test/simülasyon verileri açıkça ayrılmalıdır.
2. AI, bilmediği çevresel değerleri veya ölçüm sonuçlarını uydurmamalıdır.
3. Güneş paneli üretim hesaplamalarında ışınım, panel verimliliği, sistem kayıpları ($\approx \%14$) ve çatı alanı girdileri açıkça belirtilmelidir.
4. Simülasyon sonuçları tahmin/projeksiyon olarak etiketlenmelidir.
5. Sayısal ve fiziksel hesaplamalar Python (`Pandas`/`NumPy`) kodlarıyla doğrulanabilir biçimde yapılmalı; LLM yalnızca bu hesaplanan verileri yorumlayıp kullanıcıya anlaşılır şekilde açıklamalıdır.

---

## 11. HACKATHON MVP ÖNCELİK SIRASI

1. Çalışan FastAPI backend ve en az bir canlı veri bağlantısı (`Open-Meteo`).
2. Çalışan React + Tailwind dashboard arayüzü.
3. Haritada görüntülenebilen 3D şehir ve seçilebilir binalar/bölgeler (`MapLibre GL JS`).
4. Hava kirliliği ve güneş enerjisi verilerinin görselleştirilmesi.
5. AI risk analizi, güneş paneli uygunluk sıralaması ve öneri sistemi.
6. Müdahale öncesi ve sonrası karşılaştırmalı simülasyon.
7. AI sohbet asistanı ve ek sürdürülebilirlik özellikleri.

> **Temel İlke:** Herkes kendi modülünü geliştirir, herkes aynı veri sözleşmesine uyar ve bütün modüller tek bir **EcoTwin AI** sistemi olarak sorunsuz birleşir.