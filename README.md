# Cosa Local

Cosa akıllı termostatı Home Assistant'a bağlayan, üreticinin bulutuna ihtiyaç duymayan özel entegrasyon.

[English README](README.en.md)

> [!NOTE]
> **Resmî olmayan bir projedir.** Cosa Local, Cosa'nın üreticisiyle bağlantılı, onun tarafından onaylanmış ya da desteklenen bir ürün değildir. "Cosa" ve ilgili adlar sahiplerinindir. Cihazınızın yönlendirmesini değiştirirsiniz; bunu kendi sorumluluğunuzda yaparsınız ve garanti verilmez. Isıtma güvenliği her zaman kontrol ünitesinde ve kombide kalır. Geri dönüş adımları [kurulum rehberinde](docs/kurulum.md#resmi-uygulamaya-dönmek).
>
> **Doğrulanan cihaz:** Cosa v5, `KKU1_230V`, yazılım 3.4.0, Home Assistant 2026.12. Diğer sürümler ve modeller doğrulanmadı; [doğrulama kaydına](docs/dogrulama.md) bakın.

[![Marketplace](https://img.shields.io/badge/Marketplace-%C3%96zel%20depo-41BDF5.svg)](https://www.home-assistant.io/integrations/marketplace/)
[![Lisans: MIT](https://img.shields.io/badge/Lisans-MIT-green.svg)](LICENSE)

Kombi kontrol ünitesi normalde `kiwi-iot.cosa.com.tr` adresine bağlanır. Cosa Local bu sunucunun yerini Home Assistant'ın içinde alır. Cihaza sunucu adresi olarak Home Assistant'ın yerel IP'sini verirsiniz, sonrası ev ağınızda kalır.

<p align="center">
  <img src="docs/img/panel-genel.png" width="380" alt="Cosa Local paneli, genel görünüm (simülasyon verisi)">
  <img src="docs/img/panel-program.png" width="380" alt="Haftalık program editörü (simülasyon verisi)">
</p>

## Neler yapıyor

- Termostatı `climate` varlığı olarak ekler. Hedef sıcaklığı 0,1 °C adımla 5 ile 32 °C arasında ayarlayabilirsiniz.
- Evde, Uyku, Dışarıda ve Özel profilleri ile haftalık programı yönetir.
- Kendi paneli vardır: haftalık program editörü, hazır şablonlar, ısıtma istatistikleri.
- Hava durumuna ve oda sıcaklığına göre [petek suyu sıcaklığı](docs/petek-suyu-sicakligi.md) hesaplar. İsterseniz bu değeri kombinize de yazar.
- Cihaz saatini izler, saat kaybolur ya da kayarsa Home Assistant'ın Onarımlar ekranında uyarır.
- Termostatın çocuk kilidi durumunu gösterir. Kilit yalnız termostatın menüsünden (P04) değişir; uzaktan değiştirilemez ([ayrıntı](docs/dogrulama.md)).

## Nasıl çalışıyor

```mermaid
flowchart LR
    T[Oda termostatı] <-- radyo --> U[Kombi kontrol ünitesi]
    U <-- "MQTT / TLS 8883" --> HA[Home Assistant<br/>Cosa Local]
    U --> K[Kombi]
    U -. "internet kapalı" .-x B[(Cosa bulutu)]
```

Home Assistant kombiyi doğrudan sürmez. Hedefi ve modu cihaza bildirir, ısıtma kararını ve güvenliği yine kontrol ünitesiyle kombi yürütür.

> [!NOTE]
> **Ne değişir, ne değişmez**
> - Resmi Cosa uygulaması cihazı çevrimdışı gösterir. Uzaktan erişim yalnız Home Assistant üzerinden olur.
> - Cihaza firmware yüklenmez; yalnız bağlandığı sunucu adresi Home Assistant olur.
> - Isıtma güvenliği kontrol ünitesinde ve kombide kalır.
> - Geri dönüşlüdür: cihazı resmi uygulamayla yeniden kurarsınız ([adımlar](docs/kurulum.md#resmi-uygulamaya-dönmek)).

## Gerekenler

- Isıtma modunda çalışan bir Cosa v5 kombi kontrol ünitesi ve termostatı
- Sabit IP'li bir Home Assistant (2026.12 veya üstü)
- Cihaz için 2,4 GHz Wi-Fi
- Cihazın internetini kapatabileceğiniz bir modem ya da router
- Cosa hesabı ya da başlangıç dosyası gerekmez: yeni ya da sıfırlanmış cihazın kimliğini Home Assistant kendisi üretir. (Mevcut bir başlangıç dosyanız varsa onu da kullanabilirsiniz, [ayrıntı](docs/kurulum.md#b-başlangıç-dosyasıyla-ileri-düzey).)
- Dış sıcaklık kaynağı: kendi sıcaklık sensörünüz ya da bir hava durumu entegrasyonu (ör. Met.no); kurulumda ya da sonra **Yapılandır → Dış sıcaklık kaynağı** altında seçersiniz

## Kurulum

1. **Ayarlar → Marketplace** sayfasında sağ üstteki bağlantıdan ekleme düğmesini (İngilizce arayüzde *Add from link*) seçin ve `https://github.com/trkenankement/cosa-local` adresini girin. Tür sorulursa "Entegrasyon"u seçin. Marketplace bunun için GitHub bağlantısı ister.
2. **Cosa Local**'i yükleyin ve Marketplace yeniden başlatma isterse bu adımı tamamlayın.
3. **Ayarlar → Cihazlar ve hizmetler → Entegrasyon ekle → Cosa Local** yolunu izleyin ve **Yeni ya da sıfırlanmış Cosa kur (dosya gerekmez)** seçeneğini seçin. Önce cihazsız denemek isterseniz **Önce simülasyonla dene (cihaz gerekmez)** seçeneğini kullanın ([simülasyon](docs/kurulum.md#cihazsız-denemek-simülasyon)).

Kurulum ve güncellemeler Home Assistant'ın yerleşik [Marketplace](https://www.home-assistant.io/integrations/marketplace/) bölümünden yönetilir. Yeni sürümler **Ayarlar → Güncellemeler** altında görünür.

Cihazı Home Assistant'a yönlendirme adımları [kurulum rehberinde](docs/kurulum.md).

Sol menüdeki **Cosa Local** paneli yalnız Home Assistant yöneticilerine açıktır. Yönetici olmayan kullanıcılar, kendileriyle paylaşılan panolardaki Cosa varlıklarını Home Assistant izinleri kapsamında kullanabilir.

## Tamamen yerel kullanım

Cihazı Home Assistant'a yönlendirmek tek başına yetmez. Modemden cihazın internetini de kapatmanız gerekir.

İnternet kapanınca geriye saat sorunu kalır. Cihaz saatini normalde `time.nuvia.com.tr` adresinden alır. Üç yoldan birini seçebilirsiniz:

| Yöntem | Ne gerekir | Sınırı |
| --- | --- | --- |
| Termostatın saati | Hiçbir şey | Ünite ve termostat aynı anda saatini kaybederse geri gelmez |
| Saati Home Assistant'tan vermek | DNS yönlendirmesi ve boş 80 portu (Home Assistant OS arayüzü varsayılan olarak 8123'tedir) | Güncel sürümde gerçek cihazla henüz doğrulanmadı |
| Programı Home Assistant'ın yürütmesi | Tek bir seçenek | Home Assistant kapalıyken program ilerlemez |

Çoğu kullanıcı için **termostatın saati** yeterlidir. Saat sorunu yaşarsanız **Yapılandır → HA denetimli kontrol (manuel koruması / program)** içindeki **Haftalık programı HA yürütsün (HA saati)** seçeneğini açın.

Ayrıntılar [tamamen yerel kullanım](docs/tamamen-yerel.md) sayfasında.

## Petek suyu sıcaklığı

Dışarısı ılıkken peteklere 70 °C su göndermek gereksizdir. Yoğuşmalı kombi, dönüş suyu yaklaşık 54 °C'nin altında kaldığında daha verimli çalışır. Cosa Local dış sıcaklığa göre bir ısıtma eğrisi hesaplar, oda hedefin altında ya da üstünde kaldıkça bunu düzeltir.

Cosa kontrol ünitesi röleyle bağlıysa su sıcaklığını değiştiremez. O durumda öneriyi kombinin üzerinden elle uygularsınız. Kombinizi Home Assistant'a başka bir yoldan (OpenTherm ağ geçidi, eBUS, ESPHome) bağladıysanız o `number` varlığını seçin, değer otomatik yazılsın.

## İstatistik ve depolama

**Ayarlar → Cihazlar ve hizmetler → Cosa Local → Yapılandır → İstatistik ve depolama** menüsünden fiziksel cihazın kayıtlarını yönetebilirsiniz. Bu menü otomatik kurulan cihazlarda bulunur.

| Ayar | Seçenekler | Varsayılan |
|---|---|---|
| İstatistik toplama | Açık / kapalı | Açık |
| Dış sıcaklık geçmişi | Açık / kapalı | Açık |
| İstatistik kayıt aralığı | 15, 30, 60, 120 dakika | 15 dakika |
| Geçmiş | 7, 30, 90, 180, 367 gün | 367 gün |

Kayıt aralığı uzadıkça elektrik kesintisinde kaybolabilecek son ölçümlerin süresi artar. Normal kapanışta bekleyen kayıtlar tamamlanır. Saklama süresini kısaltmadan önce gerekirse CSV indirin. Dış sıcaklık kaydını kapatırsanız yeni ölçümler istatistiklere ve petek suyu geçmiş dosyasına eklenmez. Anlık öneriler bellekte çalışmayı sürdürür. Kaydı yeniden açtığınızda kapalı dönemdeki dış ölçümler kayıtlı ortalamalara veya geçmişe eklenmez. Eski istatistikler saklama süresi dolana veya siz silene kadar kalır. Tasarruf tahmini için en az 12 saatlik dış sıcaklık kaydı gerekir; 72 saatten az kayıt varsa sonuç ön tahmin olarak gösterilir.

**İstatistik → Geçmişi yönet** bölümünden seçili dönemi CSV olarak indirebilir veya onay vererek bu cihazın tüm istatistiklerini silebilirsiniz. Silme işlemi petek suyu öğrenme ayarlarını değiştirmez. Özel tarih aralığı iki uç dahil en fazla 367 gündür. Dönemler Home Assistant saat dilimine göre belirlenir. Önceki gün ve önceki ay rakamları tamamlanmış dönemi kapsar.

Panel, termostatın ısı talebi süresini gösterir. Brülör süresi ve doğal gaz tüketimi ayrı ölçülmelidir. Cihaz sekmesindeki bağlantı sayaçları entegrasyon yüklenirken sıfırlanır. Kesinti sayısı en fazla son 24 saati kapsar.

## Cihaz uyumluluğu

| Cihaz | Donanım | Yazılım | Doğrulama |
|---|---|---|---|
| Cosa v5 | KKU1_230V | 3.4.0 | Önceki fiziksel deneme, Home Assistant 2026.12.0 |
| Diğer sürümler ve modeller | — | — | Doğrulanmadı |

Simülasyon ve CI testleri gerçek cihaz doğrulamasının yerini tutmaz.

## Belgeler

- [Kurulum ve güncelleme](docs/kurulum.md)
- [Tamamen yerel kullanım ve saat](docs/tamamen-yerel.md)
- [Petek suyu sıcaklığı: formüller ve kaynaklar](docs/petek-suyu-sicakligi.md)
- [Verim ve tasarruf tahmini](docs/verim-ve-tasarruf.md)
- [Kombiye otomatik yazma kuralı](docs/otomatik-yazma.md)
- [Doğrulama kaydı](docs/dogrulama.md)
- [Cihaz protokolü](docs/protokol.md)
- [Güvenlik](SECURITY.md) · [Katkı](CONTRIBUTING.md)
- [Sürüm notları](CHANGELOG.md)

## Bilinen sınırlar

- Çocuk kilidi uzaktan değiştirilemez; resmî uygulamada da böyle bir seçenek yoktur.
- Yerel saat hizmeti (DNS + 80 portu) gerçek cihazda doğrulanmadı. Saat için termostatın saati yeterlidir.
- Uzun süreli kopmalar doğrulanmadı. Havalandırmanın başlatılıp durdurulması doğrulandı; süre dolumunda kendiliğinden bitişi denenmedi.
- OpenTherm ile bağlı Cosa'larda su sıcaklığı alanları denenmedi.
- Farklı donanım ve yazılım sürümleri doğrulanmadı.
- Yeni cihaz kurulumu tek cihazda (Cosa v5, `KKU1_230V`, yazılım 3.4.0) Wi-Fi düğmesiyle kurulum moduna alınarak denendi. Cihaz, sahibi tarafından sıfırlandıktan sonra kuruldu. Başlangıç dosyası hesaptan üretilemez, ama artık gerekmez.

Ayrıntı: [doğrulama kaydı](docs/dogrulama.md).

Farklı bir cihazınız varsa deneyiminizi [issue](https://github.com/trkenankement/cosa-local/issues) olarak yazın. Hata bildirirken tanılama dosyasını ekleyin; nasıl indirileceği [Hata bildirmek](docs/kurulum.md#hata-bildirmek) bölümünde. Paylaşmadan önce seri numarası, MAC adresi, kimlik ve Wi-Fi bilgilerini silin.

## Geliştirme

```sh
python3 -m pip install -r requirements_test.txt
ruff check .
python3 -m pytest -q tests --ignore=tests/ha --ignore=tests/browser

# Home Assistant Core içinde uçtan uca test (Python 3.14.2 veya üstü)
pip install --no-deps -r requirements_test_ha_harness.txt
pip install -r requirements_test_ha.txt
python -m pytest tests/ha

# Panelin tarayıcı testleri
python3 -m pip install -r requirements_test_browser.txt
python3 -m playwright install chromium
python3 -m pytest -q tests/browser
```

Testler Linux/macOS dosya izinleri ve FIFO desteğini kullanır; Windows'ta tam test grubu için WSL kullanın. Testler gerçek cihaza ya da buluta bağlanmaz.

CI, Home Assistant Core testlerini minimum desteklenen `2026.12.0` ve `requirements_test_ha.txt` dosyasında sabitlenen güncel sürüm için ayrı çalıştırır. Fiziksel doğrulama gerektiren senaryolar [doğrulama kaydında](docs/dogrulama.md) ayrıca tutulur.

## Sürüm yayımlama

Normal gönderimler ve çekme istekleri yalnızca testleri çalıştırır. Yayın için GitHub Actions altında **Tests → Run workflow** ile `main` dalını seçin ve manifestteki sürümü `v` öneki olmadan girin. İlk sürüm notu başlığı sürümle eşleşmeli ve beş zorunlu kontrol (birim/lint, panel, iki HA sürümü ve Marketplace) geçmelidir. İş akışı ana dal ilerlediyse veya etiket zaten varsa durur.

## Sorumluluk reddi

Bu proje Cosa ya da Nuvia ile bağlantılı değildir ve onlar tarafından desteklenmez. Isıtma sisteminde yaptığınız değişikliklerin sorumluluğu size aittir. Kombinin kendi güvenlik düzenekleri devre dışı bırakılmaz.

- Resmi değildir. Cosa, yerel çalışmayı desteklemediğini ve protokolünü paylaşmadığını yazılı olarak bildirdi; bu proje onların belgelerine değil, kendi cihazımızla yapılan birlikte çalışabilirlik çalışmasına dayanır.
- "Cosa" ve "Nuvia" sahiplerinin markalarıdır; burada yalnızca cihazı tanımlamak için kullanılır.
- Depoda üreticiye ait yazılım, firmware dökümü, sertifika, anahtar ya da logo yoktur ve eklenmemelidir.
- Üreticinin garanti koşullarını etkileyebilir. Yazılım "olduğu gibi", hiçbir garanti olmadan sunulur (bkz. lisans).

## Lisans

[MIT](LICENSE)
