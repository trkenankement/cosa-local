# Cosa Local

Cosa akıllı termostatı Home Assistant'a bağlayan, üreticinin bulutuna ihtiyaç duymayan özel entegrasyon.

[English README](README.en.md)

> [!NOTE]
> **Resmî olmayan bir projedir.** Cosa Local, Cosa'nın üreticisiyle bağlantılı, onun tarafından onaylanmış ya da desteklenen bir ürün değildir. "Cosa" ve ilgili adlar sahiplerinindir. Cihazınızın yönlendirmesini değiştirirsiniz; bunu kendi sorumluluğunuzda yaparsınız ve garanti verilmez. Isıtma güvenliği her zaman kontrol ünitesinde ve kombide kalır. Geri dönüş adımları [kurulum rehberinde](docs/kurulum.md#resmi-uygulamaya-dönmek).
>
> **Doğrulanan cihaz:** Cosa v5, `KKU1_230V`, yazılım 3.4.0, Home Assistant 2026.12. Diğer sürümler ve modeller doğrulanmadı; [doğrulama kaydına](docs/dogrulama.md) bakın.

[![Marketplace](https://img.shields.io/badge/Marketplace-%C3%96zel%20depo-41BDF5.svg)](https://www.home-assistant.io/integrations/marketplace/)
[![Lisans: MIT](https://img.shields.io/badge/Lisans-MIT-green.svg)](LICENSE)

Kombi kontrol ünitesi normalde `kiwi-iot.cosa.com.tr` adresine bağlanır. Cosa Local bu bağlantıyı Home Assistant'ın yerel adresine taşır. Cosa'nın üretici sunucularına başka istek göndermesini önlemek için [cihazın internet erişimini modemden kapatın](docs/tamamen-yerel.md). Home Assistant'ın Marketplace, uzak erişim veya hava durumu bağlantıları kendi ayarlarına tabidir.

<p align="center">
  <img src="docs/img/panel-genel.png" width="380" alt="Cosa Local paneli, genel görünüm (simülasyon verisi)">
  <img src="docs/img/panel-program.png" width="380" alt="Haftalık program editörü (simülasyon verisi)">
</p>

## Neler yapıyor

- Termostatı `climate` varlığı olarak ekler. Hedef sıcaklığı 0,1 °C adımla 5 ile 32 °C arasında ayarlayabilirsiniz.
- Evde, Uyku, Dışarıda ve Özel profilleri ile haftalık programı yönetir.
- Kendi paneli vardır: haftalık program editörü, hazır şablonlar, ısıtma istatistikleri.
- Hava durumuna ve oda sıcaklığına göre [petek suyu sıcaklığı](docs/petek-suyu-sicakligi.md) önerir. Kombiniz Home Assistant'a ayrıca bağlıysa, isterseniz bu değeri [kombinize de yazar](docs/otomatik-yazma.md).
- Evinizin [ısı karnesini](docs/isi-karnesi.md) çıkarır; Enerji sayfasındaki gaz faturalarını havanın etkisinden arındırarak karşılaştırır.
- Panolar için kendi [kartı](docs/kullanim.md#ana-ekran-kartı) vardır.
- Aynı dış sıcaklıkla [verim ve tasarruf](docs/verim-ve-tasarruf.md) tahmini yapar. Gidiş ayarlarını aynı ısı ihtiyacı için karşılaştırır. Tahminler gerçek gaz ölçümü yerine geçmez. [Isıtma süresi ve 1 °C örneği](docs/verim-ve-tasarruf.md) ölçüm boşluklarının ve oda sıcaklığının hesaba etkisini açıklar.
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
- Sabit IP'li bir Home Assistant (2026.12 veya üstü). Marketplace alt sınırı 2026.12.0'dır.
- Cihaz için 2,4 GHz Wi-Fi
- Cihazın internetini kapatabileceğiniz bir modem ya da router
- Dış sıcaklık için bir hava durumu entegrasyonu (ör. Met.no) ya da kendi sensörünüz. Yalnız petek suyu önerisi ve tasarruf tahmini için gerekir

Yeni veya sıfırlanmış cihazı kurmak için Cosa hesabı ya da başlangıç dosyası gerekmez. Home Assistant cihaz kimliğini üretir.

## Kurulum

1. **Ayarlar → Marketplace** sayfasında sağ üstteki bağlantıdan ekleme düğmesini (İngilizce arayüzde *Add from link*) seçin ve `https://github.com/trkenankement/cosa-local` adresini girin. Tür sorulursa "Entegrasyon"u seçin. Marketplace bunun için GitHub bağlantısı ister.
2. **Cosa Local**'i yükleyin ve Marketplace yeniden başlatma isterse bu adımı tamamlayın.
3. **Ayarlar → Cihazlar ve hizmetler → Entegrasyon ekle → Cosa Local** yolunu izleyin ve **Yeni ya da sıfırlanmış Cosa kur (dosya gerekmez)** seçeneğini seçin. Cihazsız denemek isterseniz **Önce simülasyonla dene (cihaz gerekmez)** seçeneğini kullanın.
4. Aynı pencerede **Cosa'ya Wi-Fi bilgilerini gönder** adımını yapın. Pencere, Cosa bağlanınca haber verir.

Ayrıntılı adımlar, sorun giderme ve geri dönüş: [kurulum rehberi](docs/kurulum.md). Yeni sürümler **Ayarlar → Güncellemeler** altında görünür.

Sol menüdeki **Cosa Local** paneli yalnız Home Assistant yöneticilerine açıktır. Programı kaydetme, hedef sıcaklık ve istatistik ayarları [günlük kullanım](docs/kullanim.md) sayfasında.

## Tamamen yerel kullanım

Cihazı Home Assistant'a yönlendirmek tek başına yetmez. Modemden cihazın internetini de kapatmanız gerekir.

İnternet kapanınca geriye saat sorunu kalır. Cihaz saatini normalde `time.nuvia.com.tr` adresinden alır. Üç yoldan birini seçebilirsiniz:

| Yöntem | Ne gerekir | Sınırı |
| --- | --- | --- |
| Termostatın saati | Hiçbir şey | Ünite ve termostat aynı anda saatini kaybederse geri gelmez |
| Saati Home Assistant'tan vermek | DNS yönlendirmesi ve boş TCP 80. Yeni Home Assistant OS kurulumları 2026.8'den beri bu portu web arayüzü için de kullanır | Güncel sürümde gerçek cihazla henüz doğrulanmadı |
| Programı Home Assistant'ın yürütmesi | Tek bir seçenek | Home Assistant kapalıyken program ilerlemez |

Çoğu kullanıcı için **termostatın saati** yeterlidir. Saat sorunu yaşarsanız **Yapılandır → Haftalık program ve manuel mod** sayfasında **Haftalık programı Home Assistant yürütsün** seçeneğini açın. Ayrıntılar [tamamen yerel kullanım](docs/tamamen-yerel.md) sayfasında.

## Belgeler

- [Kurulum ve güncelleme](docs/kurulum.md)
- [Günlük kullanım: program, sıcaklık, istatistikler](docs/kullanim.md)
- [Örnekler ve otomasyonlar](docs/ornekler.md)
- [Tamamen yerel kullanım ve saat](docs/tamamen-yerel.md)
- [Petek suyu sıcaklığı: formüller ve kaynaklar](docs/petek-suyu-sicakligi.md)
- [Ekranlar: ne nerede, hangi düğme ne yapar?](docs/ekranlar.md)
- [Isı karnesi, gaz ve faturalar](docs/isi-karnesi.md)
- [Verim ve tasarruf tahmini](docs/verim-ve-tasarruf.md)
- [Kombiye otomatik yazma kuralı](docs/otomatik-yazma.md)
- [Doğrulama kaydı](docs/dogrulama.md)
- [Cihaz protokolü](docs/protokol.md)
- [Yapılacaklar ve kararlar](docs/is-listesi.md)
- [Güvenlik](SECURITY.md) · [Katkı](CONTRIBUTING.md)
- [Sürüm notları](CHANGELOG.md)

## Gerçek cihazda denenenler

**2.0.0 güncellemesi:** 26 Aralık 2026'da Home Assistant 2026.12.3 üzerinde 1.3.3'ten yükseltildi. Yeniden başlatmadan sonra bağlantı, oda ve hedef sıcaklığı, haftalık programın görüntülenmesi ve geçmiş ısıtma grafiği kontrol edildi. Bu kontrolde termostata ayar yazılmadı. [Doğrulama kaydı](docs/dogrulama.md#v200)

25 Aralık 2026'da aynı modelde Cosa Local 1.2.0–1.3.3 ile yapılan denemeler:

- **Güncelleme:** Home Assistant yeniden başlayınca termostat kendiliğinden bağlandı; yedi günlük program ve dört profil sıcaklığı korundu.
- **Isıtma:** Hedef 17 °C'den 23 °C'ye çıkınca termostat ısı istedi, haftalık programa dönünce istek bitti.
- **Program:** Bir, iki, beş ve yedi günlük değişiklikler tek komutla kaydedildi; 672 zaman diliminin tamamı geri okundu.
- **Havalandırma:** 15 dakikalık süre 14 dakika 59,4 saniyede kendiliğinden bitti.
- **Isıtma süresi:** Isıtma sürerken yeniden başlatıldığında, gözlenen 35,48 saniye 35 saniye olarak kaydedildi.

Ölçümler ve sınırları: [doğrulama kaydı](docs/dogrulama.md).

## Bilinen sınırlar

- Gerçek cihaz denemeleri tek bir cihazla yapıldı: Cosa v5, `KKU1_230V`, yazılım 3.4.0. Diğer donanım ve yazılımlar doğrulanmadı.
- Çocuk kilidi uzaktan değiştirilemez; resmî uygulamada da böyle bir seçenek yoktur.
- Yerel saat hizmeti (DNS + 80 portu) ve uzun süreli kopmalar gerçek cihazda doğrulanmadı.
- Havalandırmanın kendiliğinden bitişini yalnız 15 dakika ayarında denedik.
- OpenTherm ile bağlı Cosa'larda su sıcaklığı alanları denenmedi.
- Panel, termostatın ısı istediği süreyi gösterir; brülör süresini ya da gaz tüketimini ölçmez.

Simülasyon ve otomatik testler gerçek cihaz doğrulamasının yerini tutmaz. Ayrıntı: [doğrulama kaydı](docs/dogrulama.md).

Farklı bir cihazınız varsa deneyiminizi [issue](https://github.com/trkenankement/cosa-local/issues) olarak yazabilirsiniz. Tanılama ve günlük paylaşmadan önce [kişisel verileri temizleyin](docs/kurulum.md#hata-bildirmek). Güvenlik sorunlarını [özel olarak bildirin](SECURITY.md).

## Geliştirme

Testler, kod kuralları ve sürüm yayımlama: [CONTRIBUTING.md](CONTRIBUTING.md).

## Sorumluluk reddi

Bu proje Cosa ya da Nuvia ile bağlantılı değildir ve onlar tarafından desteklenmez. Isıtma sisteminde yaptığınız değişikliklerin sorumluluğu size aittir. Kombinin kendi güvenlik düzenekleri devre dışı bırakılmaz.

- Resmi değildir. Cosa, yerel çalışmayı desteklemediğini ve protokolünü paylaşmadığını yazılı olarak bildirdi; bu proje onların belgelerine değil, kendi cihazımızla yapılan birlikte çalışabilirlik çalışmasına dayanır.
- "Cosa" ve "Nuvia" sahiplerinin markalarıdır; burada yalnızca cihazı tanımlamak için kullanılır.
- Depoda üreticiye ait yazılım, firmware dökümü, sertifika, anahtar ya da logo yoktur ve eklenmemelidir.
- Üreticinin garanti koşullarını etkileyebilir. Yazılım "olduğu gibi", hiçbir garanti olmadan sunulur (bkz. lisans).

## Lisans

[MIT](LICENSE)
