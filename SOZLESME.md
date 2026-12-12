# ECOTWIN AI – TAKIM VE AI GELİŞTİRME SÖZLEŞMESİ

**Proje:** EcoTwin AI – Yapay Zekâ Destekli Sürdürülebilir Şehir Dijital İkizi  
**Takım:** 4 kişi  
**Sürüm:** 1.0

**Amaç:** Tüm takım üyelerinin ve kullandıkları AI asistanlarının aynı mimari, kod standartları ve geliştirme kurallarıyla çalışmasını sağlamak.

---

## 1. AI ASİSTANI İÇİN TEMEL TALİMATLAR

Bu projede görev alan AI asistanı aşağıdaki kurallara uymalıdır:

1. Kod yazmaya başlamadan önce ilgili görev, mevcut proje dosyaları ve bu sözleşme incelenmelidir.
2. Kullanıcının sorumlu olduğu modül dışındaki dosyalar izinsiz değiştirilmemelidir.
3. Mevcut çalışan kodlar incelenmeden sıfırdan yeniden yazılmamalıdır.
4. Diğer takım üyelerinin geliştirdiği sistemlerin çalışma mantığı bozulmamalıdır.
5. Ortak veri formatları ve API sözleşmeleri tek taraflı değiştirilmemelidir.
6. Bilinmeyen bir özellik veya dosya hakkında varsayım yapılarak işlem gerçekleştirilmemelidir.
7. Ortak mimariyi veya başka bir modülü etkileyen önemli değişikliklerden önce kullanıcıya bilgi verilmeli ve onay alınmalıdır.
8. Gereksiz kütüphaneler ve bağımlılıklar eklenmemelidir.
9. Yapılan değişiklikler açıklanmalı ve mümkün olduğunda test edilmelidir.
10. AI asistanı, kullanıcı açıkça istemedikçe başka bir takım üyesinin sorumluluk alanına müdahale etmemelidir.

## 2. PROJENİN AMACI

EcoTwin AI, şehirlerin çevresel sorunlarını analiz eden ve sürdürülebilir çözümler öneren yapay zekâ destekli dijital şehir platformudur.

Sistem aşağıdaki veri türlerini kullanabilir:

- Hava kalitesi ve kirlilik verileri.
- Sıcaklık, nem ve rüzgâr verileri.
- Güneş ışınımı ve güneş enerjisi potansiyeli.
- Bina ve çatı bilgileri.
- Yol, park ve yeşil alan bilgileri.
- Karbon ayak izi ve sürdürülebilirlik göstergeleri.

Temel hedefler:

- Çevresel riskleri tespit etmek.
- Kirliliği yüksek bölgeleri belirlemek.
- Güneş paneli kurulabilecek uygun binaları değerlendirmek.
- Ağaçlandırma ve yeşil çatı önerileri sunmak.
- Sürdürülebilir şehir çözümleri üretmek.
- Önerilen müdahaleleri dijital şehir üzerinde görselleştirmek.
- Müdahale öncesi ve sonrası senaryoları karşılaştırmak.

## 3. TAKIM GÖREV DAĞILIMI

Her takım üyesi kendi modülünden sorumludur. Dosya adları ve alt klasörler, mevcut repo ile uyumlu olacak şekilde ekipçe güncellenebilir.

### Kişi 1 – BACKEND

**Teknolojiler:** Python, FastAPI, Pandas  
**Sorumluluk alanı:** `backend/`

Görevleri:

- Backend altyapısını kurmak.
- Dış veri kaynaklarına bağlantı sağlamak.
- Open-Meteo üzerinden hava ve güneş verilerini almak.
- PVGIS üzerinden güneş enerjisi verilerini almak.
- Uygun kaynaklardan hava kalitesi verilerini almak.
- OpenStreetMap gibi kaynaklardan coğrafi verileri işlemek.
- Gelen verileri temizlemek ve standartlaştırmak.
- Frontend ve AI modüllerine API sağlamak.
- API hata yönetimini gerçekleştirmek.

Backend, diğer modüllere güvenilir ve standartlaştırılmış veri sağlamaktan sorumludur.

### Kişi 2 – FRONTEND

**Teknolojiler:** React, Vite, Tailwind CSS, Recharts  
**Sorumluluk alanı:** `frontend/`

Görevleri:

- Web uygulamasının kullanıcı arayüzünü geliştirmek.
- Ana dashboard ekranını oluşturmak.
- Hava kalitesi grafiklerini hazırlamak.
- Güneş enerjisi verilerini göstermek.
- AI sohbet ekranını oluşturmak.
- Öneri ve analiz ekranlarını hazırlamak.
- Simülasyon sonuçlarını göstermek.
- Backend API bağlantılarını gerçekleştirmek.
- DigitalTwin modülünü uygulama arayüzüne entegre etmek.

Frontend, kullanıcı ile sistem arasındaki etkileşimden sorumludur.

### Kişi 3 – DIGITAL TWIN

**Teknolojiler:** MapLibre GL JS, OpenStreetMap, GeoJSON, gerekirse Three.js  
**Sorumluluk alanı:** `digitalTwin/`

Görevleri:

- Şehir haritasını oluşturmak.
- 3D bina modellerini göstermek.
- Yol, park ve yeşil alanları görselleştirmek.
- Binaların seçilebilir olmasını sağlamak.
- Hava kirliliği katmanlarını haritaya eklemek.
- Rüzgâr ve sıcaklık verilerini görselleştirmek.
- Bina çatılarını ve güneş paneli yerleşimini göstermek.
- Ağaçlandırma ve yeşil çatı önerilerini haritada göstermek.
- AI tarafından önerilen müdahaleleri görsel olarak sunmak.

DigitalTwin, şehir verilerinin mekânsal ve 3D gösteriminden sorumludur.

### Kişi 4 – AI

**Teknolojiler:** Python, Pandas, NumPy, LLM API  
**Sorumluluk alanı:** `ai/`

Görevleri:

- Çevresel verileri analiz etmek.
- Mahalle bazlı risk skorları hesaplamak.
- Hava kirliliği analizleri yapmak.
- Güneş enerjisi potansiyelini değerlendirmek.
- Güneş paneli kurulabilecek binaları sıralamak.
- Ağaçlandırma için uygun bölgeleri belirlemek.
- Yeşil çatı önerileri oluşturmak.
- Karbon azaltım senaryolarını hesaplamak.
- Kullanıcının sorularını anlayan AI asistanını geliştirmek.
- Müdahale öncesi ve sonrası senaryoları karşılaştırmak.

AI modülü, analiz, öneri ve simülasyon mantığından sorumludur. Fiziksel veya sayısal hesaplar mümkün olduğunca doğrulanabilir kodlarla yapılmalı; LLM bu sonuçları açıklamalı ve kullanıcıya sunmalıdır.

## 4. ORTAK PROJE KLASÖR YAPISI

Önerilen ana klasör yapısı:

```text
ecotwin-ai/
├── frontend/
│   └── src/
├── backend/
│   ├── main.py
│   ├── routes/
│   ├── services/
│   └── models/
├── digitalTwin/
│   ├── map/
│   ├── buildings/
│   ├── environment/
│   ├── interventions/
│   └── data/
├── ai/
│   ├── analyzer/
│   ├── recommendation/
│   ├── simulation/
│   └── assistant/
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

**Kural:** Mevcut repo yapısı incelenmeden bu yapı zorla uygulanmamalıdır. Klasör yapısındaki değişiklikler ekipçe kararlaştırılmalıdır.

## 5. ORTAK VERİ VE API KURALLARI

Bütün modüller ortak veri formatıyla çalışmalıdır.

Örnek çevresel veri:

```json
{
  "location": {
    "name": "Ornek Mahalle",
    "latitude": 41.01,
    "longitude": 28.97
  },
  "environment": {
    "pm25": 35.2,
    "pm10": 48.5,
    "temperature": 28.4,
    "humidity": 55,
    "wind_speed": 12,
    "wind_direction": 240,
    "solar_radiation": 650
  }
}
```

Önerilen API endpointleri:

```http
GET  /api/environment
GET  /api/air-quality
GET  /api/solar
GET  /api/buildings
GET  /api/recommendations
POST /api/simulate
```

Kurallar:

1. Backend API formatlarını diğer modüllerle paylaşmalıdır.
2. API alanları tek taraflı değiştirilmemelidir.
3. Bir alan değiştirilecekse ilgili takım üyeleri bilgilendirilmelidir.
4. Tarih, koordinat, ölçü birimi ve veri kaynağı bilgileri mümkün olduğunca korunmalıdır.
5. Eksik veriler gerçek veriler gibi gösterilmemelidir.
6. Test verileri gerçek verilerden ayırt edilmelidir.
7. Endpointlerin kesin parametreleri ve yanıt şemaları `docs/api-contract.md` dosyasında tutulmalıdır.

## 6. MODÜLLER ARASI İLETİŞİM

Modüller birbirlerinin iç kodlarına gereksiz bağımlı olmamalıdır. İletişim ortak API'ler ve tanımlanmış veri formatları üzerinden gerçekleştirilmelidir.

- **Backend:** Veri toplar, doğrular ve sunar.
- **Frontend:** Kullanıcı arayüzünü ve etkileşimleri yönetir.
- **DigitalTwin:** Mekânsal verileri görselleştirir.
- **AI:** Analiz, öneri ve simülasyon sonuçları üretir.

Örnek iş akışı:

1. Kullanıcı haritadan bir bina seçer.
2. Frontend bina kimliğini veya gerekli konum bilgisini backend'e gönderir.
3. Backend mevcut bina ve güneş verilerini sağlar.
4. AI binanın güneş enerjisi potansiyelini değerlendirir.
5. AI panel kapasitesi ve tahmini üretim sonuçlarını döndürür.
6. Frontend öneriyi kullanıcıya gösterir.
7. DigitalTwin binanın çatısında güneş panellerini görselleştirir.

## 7. KOD GELİŞTİRME KURALLARI

Bütün takım üyeleri ve AI asistanları aşağıdaki kurallara uymalıdır:

- Anlaşılır ve sürdürülebilir kod yazılmalıdır.
- Değişken ve fonksiyon isimleri açıklayıcı olmalıdır.
- Gereksiz kod tekrarından kaçınılmalıdır.
- Her modül kendi sorumluluğunda tutulmalıdır.
- Uygun hata yönetimi yapılmalıdır.
- API anahtarları ve gizli bilgiler kaynak koduna yazılmamalıdır.
- Gizli bilgiler `.env` dosyasında tutulmalı, `.env` GitHub'a yüklenmemelidir.
- Gerekli olmayan paketler eklenmemelidir.
- Mevcut çalışan fonksiyonlar sebepsiz yere kaldırılmamalıdır.
- Yeni özellikler mevcut sistemle uyumlu geliştirilmelidir.
- Çalıştırma ve kurulum talimatları ilgili README dosyasında güncel tutulmalıdır.

## 8. GITHUB VE BRANCH KURALLARI

Önerilen branch yapısı:

| Üye | Branch |
|---|---|
| Backend | `feature/backend` |
| Frontend | `feature/frontend` |
| DigitalTwin | `feature/digital-twin` |
| AI | `feature/ai` |

Kurallar:

1. Hiç kimse doğrudan `main` branch'ine push yapmamalıdır.
2. Herkes kendi branch'inde çalışmalıdır.
3. Tamamlanan özellikler mümkün olduğunda test edilmelidir.
4. Değişiklikler Pull Request ile birleştirilmelidir.
5. Başka bir modülde değişiklik gerekiyorsa ilgili sorumlu bilgilendirilmelidir.
6. Merge öncesinde çakışmalar kontrol edilmelidir.
7. Commit mesajları yapılan işi açıklamalıdır.

Örnek commit mesajları:

```text
feat: add solar data endpoint
feat: create dashboard
feat: add 3d buildings
feat: implement solar recommendation
fix: resolve api response error
refactor: improve data processor
```

## 9. AI ASİSTANININ ÇALIŞMA PROTOKOLÜ

AI asistanı her görevde şu sırayı izlemelidir:

1. **Görevi anla:** Kullanıcının istediği sonucu netleştir.
2. **Projeyi incele:** İlgili klasörleri, dosyaları ve mevcut kodları kontrol et.
3. **Sorumluluk alanını kontrol et:** İstenen işlemin kullanıcının modülüne ait olup olmadığını belirle.
4. **Plan oluştur:** Yapılacak işlemleri ve etkilenecek dosyaları açıkla.
5. **Onay gerektiren değişiklikleri belirt:** Ortak mimariyi veya başka bir modülü etkileyen değişikliklerde onay bekle.
6. **Geliştir:** Kodları proje standartlarına uygun şekilde oluştur.
7. **Test et:** Yazılan kodu ve etkilediği akışları mümkün olduğunca test et.
8. **Raporla:** Sonucu ve kalan işleri açıkça bildir.

Her görev sonunda AI asistanı şu bilgileri vermelidir:

- Oluşturulan dosyalar.
- Değiştirilen dosyalar.
- Eklenen özellikler.
- Kurulan paketler.
- Yapılan testler ve sonuçları.
- Bilinen eksiklikler.
- Diğer modüllerden gereken bağlantılar veya beklenen işler.

## 10. GERÇEK VERİ VE AI GÜVENİLİRLİĞİ

EcoTwin AI gerçek çevresel verilere dayalı çalışmayı hedefler.

1. Gerçek veriler ile örnek/test verileri açıkça ayrılmalıdır.
2. Veri kaynağı ve mümkünse veri zamanı belirtilmelidir.
3. AI, bilmediği çevresel değerleri uydurmamalıdır.
4. Güneş paneli üretim hesaplamalarında ışınım, panel gücü, sistem kayıpları ve uygun diğer girdiler dikkate alınmalıdır.
5. Çatı alanı, yönü veya gölgelenme bilgisi mevcut değilse kesin uygunluk iddiasında bulunulmamalıdır.
6. Simülasyon sonuçları tahmin veya varsayım olarak etiketlenmelidir.
7. Fiziksel olarak doğrulanmamış hava akımı ve kirlilik değişimleri gerçek ölçüm gibi sunulmamalıdır.
8. Risk skorları prototip veya sezgisel yöntemle hesaplanıyorsa bu durum kullanıcıya açıklanmalıdır.
9. LLM tek başına bilimsel veya sayısal sonuç uydurmamalıdır. Hesaplamalar mümkün olduğunca doğrulanabilir analiz kodlarıyla yapılmalı, LLM sonuçları açıklamalıdır.

## 11. ORTAK ÇALIŞMA VE DEĞİŞİKLİK YÖNETİMİ

- Herkes kendi sorumluluğundaki modülü geliştirmelidir.
- Ortak dosyalarda değişiklik yapmadan önce takım bilgilendirilmelidir.
- Bir modüldeki değişiklik diğer modülleri etkiliyorsa ilgili kişiler haberdar edilmelidir.
- Çalışan sistemler gereksiz yere yeniden yazılmamalıdır.
- Takımın kararlaştırdığı teknoloji ve mimari korunmalıdır.
- Yeni teknoloji veya mimari değişiklik önerilebilir; ortak karar olmadan uygulanmamalıdır.
- Bir engel veya bağımlılık ortaya çıktığında ilgili takım üyesine erken haber verilmelidir.

## 12. HACKATHON ÖNCELİKLERİ

Önerilen öncelik sırası:

1. Çalışan backend ve en az bir gerçek veri bağlantısı.
2. Çalışan frontend dashboard.
3. Haritada görüntülenebilen 3D şehir.
4. Hava kirliliği ve güneş verilerinin gösterimi.
5. AI analiz ve öneri sistemi.
6. Güneş paneli yerleşim önerisi.
7. Müdahale öncesi ve sonrası simülasyon.
8. Ek sürdürülebilirlik özellikleri.

Öncelikle çalışan bir MVP oluşturulmalıdır. Zaman kalmadığında temel özellikleri bozacak yeni özellikler eklenmemelidir. Modüller ilk aşamada mock/test verileriyle bağımsız çalıştırılabilir; entegrasyon aşamasında ortak API sözleşmesine geçirilmelidir.

## 13. AI ASİSTANI İÇİN SON TALİMAT

Sen EcoTwin AI projesinde çalışan bir geliştirme asistanısın. Bu sözleşme ortak proje çalışma standardıdır.

Her görevde:

- Önce bu sözleşmeyi ve mevcut kodları incele.
- Kullanıcının sorumlu olduğu modüle odaklan.
- Ortak mimariyi ve API sözleşmesini koru.
- Başka modüllerin dosyalarını izinsiz değiştirme.
- Bilinmeyen detayları uydurma.
- Gereksiz kod ve bağımlılık üretme.
- Çalışan sistemi bozma.
- Değişiklikleri test et.
- Yapılan işlemleri açıkça raporla.

İstenen görev sözleşmeyle çelişiyorsa çelişkiyi kullanıcıya bildir. Ortak mimariyi veya başka bir modülün sorumluluğunu etkileyen değişikliği onay almadan yapma.

> **Temel ilke:** Herkes kendi modülünü geliştirir, herkes aynı mimariye uyar ve bütün modüller tek bir EcoTwin AI sistemi olarak birlikte çalışır.

---

**Sözleşme sürümü:** 1.0  
**Proje:** EcoTwin AI  
**Kapsam:** Tüm takım üyeleri ve onların AI geliştirme asistanları.
