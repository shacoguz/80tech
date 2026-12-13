
# CityCo

**Bugünün verileriyle yarının sürdürülebilir yaşam alanlarını planlamak.**

> Sizin için en iyisi.

**EightyTech | GENÇLİK 2053 Yapay Zekâ ve İnovasyon Hackathonu | 12–13 Aralık 2026**

CityCo; belediyeler, kamu kurumları, çiftçiler ve bireysel kullanıcılar için geliştirilen, yapay zekâ destekli bir dijital ikiz ve çevresel karar destek platformudur. Meteoroloji, hava kalitesi, güneş enerjisi potansiyeli, bina geometrileri ve yeşil alan bilgilerini tek bir etkileşimli haritada bir araya getirir.

Kullanıcı, haritadan bir konum seçerek bölgenin çevresel koşullarını inceleyebilir, doğal dilde sorular sorabilir ve ağaçlandırma veya güneş paneli kurulumu gibi müdahalelerin hesaplanabilir etkilerini grafikler üzerinden değerlendirebilir.

## 1. Problem ve çözüm

Şehir planlaması, tarımsal faaliyetler ve konut seçiminde ihtiyaç duyulan çevresel veriler farklı sistemlerde bulunmaktadır. Bu verilerin birlikte yorumlanması zaman ve teknik bilgi gerektirir.

CityCo, farklı veri kaynaklarını ortak bir coğrafi bağlamda birleştirir. Dijital ikiz çevresel koşulları görselleştirir; yapay zekâ asistanı ise verileri anlaşılır bir dille yorumlar. Senaryo motoru, belirli müdahalelerin hesaplanabilir etkilerini açık varsayımlarla değerlendirir.

## 2. Kimler kullanabilir?

| Kullanıcı grubu | Kullanım alanları |
| --- | --- |
| Belediyeler ve kamu kurumları | İmar ve yeni yerleşim alanlarının çevresel açıdan ön değerlendirmesi, güneşlenme ve rüzgâr koşulları, yeşil alan planlaması, ağaçlandırma ve güneş enerjisi senaryoları. |
| Çiftçiler | Arazilerin meteorolojik koşullarını inceleme; sıcaklık, nem, rüzgâr, yağış ve güneşlenme bilgileriyle ekim ve tarımsal faaliyetlerin planlanmasına destek. |
| Bireysel kullanıcılar | Konut veya yaşam alanı tercihlerinde hava kalitesi, güneşlenme, gölgelenme ve çevredeki yeşil alanları değerlendirme. |

CityCo nihai imar kararı veren, kesin tarımsal verim öngören veya sağlık riski teşhis eden bir sistem değildir. Uzman değerlendirmesini ve kullanıcı kararlarını destekleyen bir prototiptir. Tarımsal toprak analizi mevcut sürümün kapsamında değildir.

## 3. Başlıca özellikler

- Konum arama ve harita üzerinden koordinat seçimi.
- Etkileşimli 3D şehir haritası ve OpenStreetMap bina geometrileri.
- Sıcaklık, hissedilen sıcaklık, nem, yağış, rüzgâr ve güneş ışınımı bilgileri.
- Hava kalitesi, Avrupa AQI ve PM2.5 model verileri (sağlayıcı kapsama alanında).
- Güneşlenme, uzun dönem güneş enerjisi potansiyeli ve geometrik bina gölgesi analizi.
- Kayıtlı yeşil alanlar, parklar ve yapılaşmaya ilişkin çevresel göstergeler.
- Detaylı zaman grafikleri ve sezgisel (heuristic) EcoRisk puanı.
- Google Gemini destekli doğal dil asistanı ve anahtarsız kural tabanlı alternatif.
- Ağaçlandırma, yeşil alan artırma, güneş paneli ve kullanıcı tanımlı çevresel değişim senaryoları.
- Hesaplanabilir etkiler için karşılaştırma grafikleri, varsayımlar ve temsili harita katmanları.
- Windows üzerinde tek tıklamayla başlatma ve masaüstü kısayolu.

## 4. İndirme ve kurulum (Windows)

Bu bölüm jüri üyeleri ve CityCo'yu kendi bilgisayarında denemek isteyen kullanıcılar içindir.

### 4.1. Gereksinimler

- Windows işletim sistemi.
- Projeyle uyumlu Python 3 ve Node.js/npm kurulumu. Kurulum betiği bu araçların varlığını kontrol eder; eksikse önce ilgili aracı yükleyin.
- İnternet bağlantısı (bağımlılıkların indirilmesi ve çevresel veri servislerine erişim için).
- Uygulama penceresi için Google Chrome veya Microsoft Edge önerilir. Bulunmazsa varsayılan tarayıcı kullanılır.
- Gemini API anahtarı isteğe bağlıdır; doğal dilde Gemini yanıtları için gereklidir.

Python ve Node.js için resmi indirme sayfaları: [Python](https://www.python.org/downloads/) · [Node.js](https://nodejs.org/en/download)

### 4.2. Projeyi indirin

1. [CityCo GitHub deposunu](https://github.com/shacoguz/80tech) açın.
2. Teslim edilen sürümün bulunduğu dalı seçin (nihai teslimde `main`).
3. Yeşil **Code** düğmesine basın ve **Download ZIP** seçeneğini seçin.
4. ZIP dosyasını tamamen bir klasöre çıkarın. Dosyaları ZIP arşivinin içinden çalıştırmayın.
5. Çıkardığınız klasörde `Install.bat` ve `CityCo.bat` dosyalarının bulunduğu proje kökünü açın.

Git kullananlar, nihai sürüm `main` dalına birleştirildikten sonra alternatif olarak aşağıdaki komutla indirebilir:

```bash
git clone https://github.com/shacoguz/80tech.git
cd 80tech
```

### 4.3. İlk kurulumu yapın

1. **`Install.bat`** dosyasına çift tıklayın.
2. Betik Python sanal ortamını oluşturur, backend bağımlılıklarını ve frontend npm paketlerini yükler.
3. Kurulum başarıyla tamamlandığında pencerenin yönergelerini izleyin.

Bu işlem normalde yalnızca ilk kullanımda veya bağımlılıklar değiştiğinde gereklidir. Kurulum hata verirse ekrandaki mesajı kontrol edin; eksik Python/Node.js kurulumu veya bağlantı sorunu giderildikten sonra betiği yeniden çalıştırın.

### 4.4. İsteğe bağlı: Gemini AI kurulumu

Gemini olmadan da çevresel veri panelleri, harita, hesaplama motoru ve kural tabanlı analiz kullanılabilir. Gemini ile doğal dilde sohbet için:

1. [Google AI Studio](https://aistudio.google.com/) üzerinden kendi Gemini API anahtarınızı edinin.
2. `backend/.env` dosyasını metin düzenleyicide açın. Kurulumun oluşturduğu örnekte belirtilen Gemini anahtarı alanına kendi anahtarınızı girin. Dosya yoksa `backend/.env.example` dosyasını `.env` adıyla kopyalayıp örnekteki yönergeleri izleyin.
3. Gerekli sağlayıcı/model ayarlarını örnek yapılandırmaya göre kontrol edin.
4. CityCo backend'i önceden çalışıyorsa yeni ayarların yüklenmesi için kapatıp yeniden başlatın.

**Güvenlik:** API anahtarınızı GitHub'a yüklemeyin, paylaşmayın veya frontend dosyalarına eklemeyin. API sağlayıcısının kullanım sınırları ve ücretlendirmesi geçerli olabilir.

### 4.5. CityCo'yu çalıştırın

**`CityCo.bat` dosyasına çift tıklayın.**

Başlatıcı gerekli ortamı kontrol eder, backend ve frontend sunucularını hazırlar ve CityCo'yu Chrome/Edge uygulama modunda açar. Uyumlu tarayıcı bulunursa sekmeler ve adres çubuğu olmadan ayrı bir pencere kullanılır.

Sunucular hazır olduğunda normal tarayıcıdan da şu yerel adreslere erişebilirsiniz:

| Servis | Varsayılan adres |
| --- | --- |
| CityCo uygulaması | http://localhost:5173/ |
| Backend sağlık kontrolü | http://127.0.0.1:8000/api/health |
| FastAPI dokümantasyonu | http://127.0.0.1:8000/docs |

Bu adresler **uygulamanın çalıştırıldığı bilgisayara özeldir**; internet üzerinden yayınlanmış bir demo adresi değildir.

### 4.6. Masaüstü kısayolu (isteğe bağlı)

`Masaustu-Kisayolu-Olustur.bat` dosyasına çift tıklayın. Masaüstünde CityCo simgesi oluşturulur. Sonraki kullanımlarda VS Code veya terminal açmadan bu simgeye çift tıklayabilirsiniz.

Kısayolun çalışmaya devam etmesi için proje klasörünü silmeyin veya taşımayın. Taşırsanız kısayolu yeni konumdan tekrar oluşturun.

### 4.7. Kapatma

Uygulama penceresini kapatın ve arka plandaki sunucuları durdurmak için `Stop.bat` dosyasını çalıştırın. Bu betik yalnızca CityCo başlatıcısının kendi başlattığı sunucuları durdurur. Önceden VS Code veya başka bir terminalden elle başlatılmış sunucuların ilgili terminalden ayrıca durdurulması gerekebilir.

| Dosya | Görevi |
| --- | --- |
| `Install.bat` | İlk kurulum ve bağımlılıkların yüklenmesi. |
| `CityCo.bat` | Uygulamayı ve gerekli yerel servisleri başlatma. |
| `Masaustu-Kisayolu-Olustur.bat` | Masaüstü simgesini oluşturma. |
| `Stop.bat` | Başlatıcının oluşturduğu sunucuları durdurma. |

## 5. Jüri için kısa demo rehberi

1. CityCo'yu açın ve açılış ekranından haritaya geçin.
2. Arama alanına **Karabük** yazın veya haritadan bir konum seçin.
3. Sağdaki panelde hava durumu, güneşlenme, rüzgâr ve hava kalitesi bilgilerini inceleyin. Veriler aşamalı olarak yüklenebilir.
4. Harita katmanlarını ve **Detaylı Analiz** ekranını deneyin.
5. Sağ alttaki CityCo AI asistanını açın. Aşağıdaki örnek sorulardan birini sorun.
6. Senaryo sonuçlarında grafiklere, varsayımlara ve varsa **Haritada temsili olarak göster** seçeneğine bakın.

### Örnek sorular

| Kullanım | Sorulabilecek soru |
| --- | --- |
| Belediye / yeşil alan | Bu bölgeye 300 ağaç dikersek ne olur? |
| Yenilenebilir enerji | 20 binaya güneş paneli kurarsak ne olur? |
| Çevresel senaryo | PM2.5 değerini 5 µg/m³ azaltırsak ne olur? |
| Tarım | Bu bölgenin sıcaklık, rüzgâr ve güneşlenme koşulları tarımsal planlamada nasıl değerlendirilebilir? |
| Konut | Bu bölgenin hava kalitesi ve güneşlenme açısından avantajları nelerdir? |

Gemini anahtarı olmayan kurulumda doğal dil yorumları sınırlı olabilir; özellikle ağaçlandırma ve güneş paneli gibi yapılandırılmış senaryolar denenebilir.

## 6. Sistem nasıl çalışır?

```mermaid
flowchart TD
    U[Konum seçimi ve kullanıcı sorusu] --> F[React arayüzü]
    F --> B[FastAPI backend]
    B --> D[Çevresel veri kaynakları]
    D --> B
    B --> T[3D DigitalTwin ve çevresel grafikler]
    B --> C[CityCo hesaplama ve senaryo motoru]
    C --> A[Gemini veya kural tabanlı açıklama]
    T --> F
    A --> F
```

Kullanıcı bir konum seçtiğinde backend ilgili coğrafi verileri toplar. Hızlı meteorolojik bilgiler, daha yavaş bina ve yeşil alan analizlerini beklemeden gösterilir. Veriler harita ve grafikler üzerinde görselleştirilir. Kullanıcı bir müdahale senaryosu istediğinde hesaplama motoru sayısal sonuçları üretir; Gemini bu sonuçları doğal dilde açıklayabilir. Model yanıtı doğrulanamadığında kural tabanlı açıklamaya dönülebilir.

## 7. Teknolojiler ve veri kaynakları

| Bileşen | Teknoloji / kaynak | Görevi |
| --- | --- | --- |
| Frontend | React, Vite | Kullanıcı arayüzü, grafikler ve sohbet. |
| Backend | Python, FastAPI | API yönetimi, veri toplama ve çevresel hesaplamalar. |
| DigitalTwin | MapLibre | Etkileşimli 3D harita ve temsili katmanlar. |
| Yapay zekâ | Google Gemini, CityCo hesaplama motoru | Doğal dil yorumları ve müdahale senaryoları. |
| Meteoroloji | [Open-Meteo](https://open-meteo.com/) | Hava durumu, rüzgâr, yağış, güneş ışınımı ve tahminler. |
| Hava kalitesi | [CAMS](https://atmosphere.copernicus.eu/) / Open-Meteo | Atmosferik model verileri ve tahminleri. |
| Coğrafi veriler | [OpenStreetMap](https://www.openstreetmap.org/), Overpass | Bina geometrileri ve kayıtlı yeşil alanlar. |
| Konum arama | [Nominatim](https://nominatim.org/) | Coğrafi arama ve adres bilgileri. |
| Güneş enerjisi | [PVGIS](https://joint-research-centre.ec.europa.eu/photovoltaic-geographical-information-system-pvgis_en) | Uzun dönem güneş ışınımı ve enerji potansiyeli. |

## 8. Proje yapısı

```text
80tech/
├── ai/                              # AI asistanı ve senaryo hesaplamaları
├── backend/                         # FastAPI ve veri servisleri
├── digitalTwin/                     # 3D harita ve simülasyon katmanları
├── frontend/                        # React kullanıcı arayüzü
├── scripts/windows/                 # Windows kurulum ve başlatma betikleri
├── assets/                          # Uygulama simgesi
├── Install.bat
├── CityCo.bat
├── Masaustu-Kisayolu-Olustur.bat
├── Stop.bat
└── README.md
```

## 9. Veri güvenilirliği ve mevcut sınırlar

- Meteoroloji ve hava kalitesi değerleri dış sağlayıcılardan alınan model verileri ve tahminlerdir; her noktada yerinde sensör ölçümü anlamına gelmez.
- OpenStreetMap bina yükseklikleri ve yeşil alan kayıtları eksik olabilir. Gerekli durumlarda tahmini yükseklikler açıkça ayırt edilir. Dış servis zaman aşımına uğrarsa ilgili veri sunulamayabilir.
- Gölge analizi geometrik bir yaklaşımdır; rüzgâr katmanı temsili görselleştirmedir, bina düzeyinde akışkanlar dinamiği simülasyonu değildir.
- Ağaçlandırma, karbon tutumu ve güneş enerjisi senaryoları belirtilen varsayımlara dayalı tahminlerdir. Haritadaki müdahale işaretleri gerçek dikim noktaları veya doğrulanmış çatı uygunluğu anlamına gelmez.
- Hava kalitesi veya sıcaklık üzerindeki müdahale etkileri doğrulanmış bir model olmadığında kesin sayılarla sunulmaz. Hesaplanamayan etki sıfır etki demek değildir.
- EcoRisk bir çevresel değerlendirme göstergesidir; resmî bir risk sınıflandırması veya tıbbi değerlendirme değildir.
- Mevcut Windows başlatıcısı yerel Python ve Vite servislerini çalıştırır; bağımsız bir EXE veya herkese açık internet hizmeti değildir. Dış veri kaynakları için internet gerekir.

## 10. Sorun giderme

| Sorun | Çözüm |
| --- | --- |
| Python veya Node.js bulunamadı | Gerekli araçları kurun ve `Install.bat` dosyasını tekrar çalıştırın. |
| Sayfa açılmıyor | `CityCo.bat` çıktısını kontrol edin. Gerekirse yerel backend sağlık adresini ve frontend adresini açarak servisleri kontrol edin. |
| Port kullanımda | İlgili portta çalışan başka uygulamayı güvenli şekilde kapatın veya başlatıcı için farklı port yapılandırın. Başka uygulamalara ait süreçleri rastgele sonlandırmayın. |
| Gemini yanıtı gelmiyor | `backend/.env` yapılandırmasını, interneti ve API kota durumunu kontrol edin. Anahtar olmadan kural tabanlı mod kullanılabilir. |
| Bazı çevresel değerler eksik | Sağlayıcı kapsama alanı, ağ bağlantısı veya geçici dış servis hatası nedeniyle veri mevcut olmayabilir. Farklı bir konum seçin veya yeniden deneyin. |

## 11. Gelecek vizyonu

CityCo'nun uzun vadeli hedefi, sürdürülebilir şehir planlamasında ve günlük çevresel kararlarda erişilebilir bir veri altyapısı sunmaktır. Gelecekte daha ayrıntılı mikroiklim modelleri, toprak ve tarımsal veri entegrasyonu, bölgesel uzmanlık ve mobil erişim değerlendirilebilir. Bunlar mevcut prototipin tamamlanmış özellikleri değildir.

## 12. Takım — EightyTech

| Takım üyeleri |
| --- |
| Oğuz Kaan GÜL |
| Arda ÜNAL |
| Muhammet Emir BAŞAR |
| Oğuzhan ÜNAL |

GENÇLİK 2053 Yapay Zekâ ve İnovasyon Hackathonu kapsamında geliştirilmiştir.

**CityCo — Sizin için en iyisi.**
