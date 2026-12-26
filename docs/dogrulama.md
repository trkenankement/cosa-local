# Doğrulama kaydı

Hangi özelliğin hangi cihazda, ne zaman ve nasıl doğrulandığı. Simülasyon ve CI testleri gerçek cihaz yerine geçmez; bu sayfa, [hesapların denetimi](#hesapların-denetimi) dışında yalnız gerçek cihaz gözlemlerini içerir. Denemeler yanlarında yazan tarihte, o günkü sürümle yapıldı; 2.0.1 gerçek cihazda henüz denenmedi.

**Doğrulanan donanım:** Cosa v5, kontrol ünitesi `KKU1_230V`, alıcı ve termostat yazılımı 3.4.0. Home Assistant OS 18.5 (Raspberry Pi), Home Assistant 2026.12.x.

| Özellik | Sonuç | Dayanak |
| --- | --- | --- |
| Bağlantı ve eşleşme (MQTT / TLS 8883) | Doğrulandı | Cihaz bağlı ve eşli; 11 Aralık 2026'dan beri çalışıyor |
| Mod ve profil değişimi, hedef sıcaklık | Doğrulandı | Aynı kurulum, `climate` varlığı |
| Haftalık program yazımı | Doğrulandı | İlk yazım 20 Aralık 2026'da doğrulandı. 25 Aralık'ta [tek komutla kayıt ve geri yükleme](#haftalık-program) denendi. |
| Pencere algılama ve havalandırma süresi ayarı | Doğrulandı (ayar) | Ayar değerleri cihazdan geri okunuyor |
| Termostat aç/kapa aralığı (PID) yazımı | Doğrulandı | 0,2 → 0,3 → 0,2 yazıldı, ısıtma ayarı değişmedi |
| Cihaz saati ve sıçramalar | Gözlendi, açıklanmadı | [Protokol](protokol.md#saat-sıçramaları-2026-12-0708-gözlemi-hastime-boot): saat bazen yaklaşık 174-198 s basamak atlıyor |
| Çocuk kilidi okuma | Doğrulandı | Termostat menüsünden (P04) değişince bildirim geliyor |
| Dosyasız kurulum (yeni kimlik üretimi, Wi-Fi düğmesiyle kurulum modu) | Doğrulandı | 20 Aralık 2026: HA üretilmiş kimliklerle kuruldu, cihaz bağlandı, termostatın MAC ve seri numarası ilk bağlantıda öğrenildi, program/profil/sıcaklık okundu, hedef sıcaklık yazımı (23,5 → 23) onaylandı. Cihaz kurulumdan önce sıfırlanmıştı; hangi düğme kombinasyonunun kullanıldığı kaydedilmedi |
| Başlangıç dosyasını hesaptan üretmek | **Desteklenmiyor** | 20 Aralık 2026'da denenen hesap yanıtlarında termostatın kendi `node` kimliği bulunamadı. Bunun yerine dosyasız kurulum kullanılır: Home Assistant bağlantı kimliğini üretir, termostatın bilgilerini cihazdan öğrenir. |
| Çocuk kilidi yazma | **Desteklenmiyor** | Üç farklı biçim denendi, hiçbiri termostata ulaşmadı ([protokol](protokol.md#çocuk-kilidi-uzaktan-değiştirilemiyor-2026-12-10-denemesi)). Resmî uygulamada da uzaktan kilit seçeneği yok |
| Yerel saat hizmeti (DNS + 80 portu) | **Doğrulanmadı** | Güncel sürümde gerçek cihazla denenmedi |
| Güncellemeden sonra bağlantı ve ayarlar | Doğrulandı | 25 ve 26 Aralık 2026: [güncelleme](#güncelleme) |
| Uzun süreli kopma ve geri dönüş | Doğrulanmadı | Kısa Wi-Fi kesintisinden sonra yeniden bağlanma gözlendi; uzun kopmalar denenmedi |
| Havalandırma başlatma ve durdurma | Doğrulandı | 20 Aralık 2026'da panelden başlatma ve durdurma doğrulandı. 25 Aralık'ta [kendiliğinden bitiş](#havalandırma) ölçüldü. |
| OpenTherm ile bağlı Cosa'da su sıcaklığı alanları | **Doğrulanmadı** | Cihaz yok |
| Başka donanım veya yazılım sürümleri | **Doğrulanmadı** | Cihaz yok |

## Güncelleme

25 ve 26 Aralık 2026'da Cosa v5 ve Home Assistant 2026.12.3 üzerinde Marketplace ile yeni sürüme geçtik. Kurulumdan sonra panel, Home Assistant Core yeniden başlatılana kadar eski sürümü gösterdi. Yeniden başlatmadan sonra:

- Termostat kendiliğinden bağlandı, panelde yeni sürüm ve **Bağlı** göründü.
- 29 varlığın kimlikleri, 672 program dilimi, dört profil sıcaklığı ve açma-kapama aralığı aynı kaldı.
- İstatistik kaydı sürdü, daha önce kaydedilmiş ısıtma grafiği açıldı.

26 Aralık'taki kontrolde termostata ayar yazılmadı.

## Isıtma

25 Aralık 2026'da hedefi yükseltip haftalık programa döndük.

| Adım | Cihazdan okunan durum | Home Assistant |
| --- | --- | --- |
| Başlangıç | Oda 22,1 °C, haftalık program, Dışarıda profili, hedef 17 °C | `idle`, ısıtma kapalı |
| `climate.set_temperature` ile 23 °C seçimi | Elle kontrol, Özel profili, hedef 23 °C, komut onayı 661 ms | `heating`, ısıtma açık |
| `climate.set_preset_mode` ile `schedule` seçimi | Haftalık program, Dışarıda profili, hedef 17 °C, komut onayı 615 ms | `idle`, ısıtma kapalı |

Home Assistant geçmişinde ısıtma talebi **15,8 saniye** sürdü. Günlük sayaç da aynı süreyi kaydetti. Bu süre termostatın ısıtma talebini gösterir. Kombinin alev alıp almadığını bağımsız bir sensörle ölçmedik.

## Haftalık program

### Tek komutla kayıt

25 Aralık 2026'da panelin kullandığı `cosa_local/program/draft` çağrısıyla haftalık programı gerçek termostata yazdık. Önce yedi günü yedekledik. Cumartesi ve pazar için birer 15 dakikalık dilimi Uyku'dan Dışarıda'ya çevirdik. Her kayıtta 672 dilimin tamamını tek komutla gönderdik.

| İşlem | Onaylanan değişiklik | Cihaz onay süresi | Geri okuma |
| --- | --- | --- | --- |
| İki günü birlikte değiştirme | 2/2 | 344 ms | 672 dilim taslakla eşleşti |
| Yedekteki haftayı geri yükleme | 2/2 | 42 ms | 672 dilim yedekle eşleşti |

Son okumada programın sürüm kimliği ve dört profil sıcaklığı da başlangıç değerleriyle eşleşti. İki kayıtta da çakışma veya bekleyen yazma yoktu. Etkin dilimi değiştirmedik. Hedef 17 °C'de kaldı ve ısıtma talebi oluşmadı.

### Büyük değişiklikler ve etkin dilim

Aynı gün üç ayrı taslağı tek tek kaydettik. Her kayıttan sonra termostatın bildirdiği haftayı taslakla karşılaştırdık ve bir sonraki denemeden önce yedeği geri yükledik. Süreler cihazın komut onayına aittir.

| Değiştirilen günler | Onaylanan dilim | Kayıt | Geri yükleme | Etkin hedef |
| --- | ---: | ---: | ---: | --- |
| Beş gün, etkin gün hariç | 480/480 | 345 ms | 363 ms | 17 °C'de kaldı |
| Yalnız etkin gün | 96/96 | 379 ms | 344 ms | 17 → 19 → 17 °C |
| Yedi gün | 672/672 | 350 ms | 345 ms | 17 → 19 → 17 °C |

Etkin dilim değişince haftalık modda profil Dışarıda'dan Uyku'ya geçti. Oda 21,8 °C idi ve ısıtma açılmadı. Her geri yüklemede 672 dilim, program sürüm kimliği ve dört profil sıcaklığı başlangıç kaydıyla eşleşti. Çakışma veya bekleyen yazma görülmedi. Aynı haftayı yeniden kaydetmek `already_set` döndürdü. İstenen değişiklik sayısı sıfırdı ve son onay zamanı değişmedi.

Karşılaştırmalar Cosa Local ve Home Assistant üzerinden yapıldı. Fiziksel ekranı kontrol etmedik. Onay için tam program ve program türü aynı cihaz iletisinde görüldü. Cihazın ayrıca kaç ileti gönderdiğini ölçmedik.

## Havalandırma

25 Aralık 2026'da 15 dakika ayarıyla başlattık ve durdurma komutu göndermedik. Alıcının saat kaynağı `boot`, ölçülen saat farkı +22 saniyeydi. Süreyi Home Assistant havalandırma sensörünün iki durum değişikliği arasından hesapladık.

| Ayar | Ölçülen süre | Fark |
| ---: | ---: | ---: |
| 15 dk | 14 dk 59,4 sn | −0,6 sn |

Isıtma talebi havalandırma sırasında kapandı, panelde program düzenleme kilitlendi. Bitişte haftalık program ve önceki profil geri geldi, kilit açıldı. Bağlantı kopmadı ve bekleyen yazma kalmadı. Bu tek ölçüm diğer süreler veya farklı saat kaynakları için doğruluk garantisi vermez. [Saatlerin nasıl ele alındığı](protokol.md#havalandırma-saati)

## Isıtma süresi

25 Aralık 2026'da Cosa v5 (termostat yazılımı 3.4.0) ve Home Assistant 2026.12.3 ile ısıtma talebi açıkken yeniden başlatmayı sınadık. Günlük sayaçların yalnızca bu testteki artışlarını karşılaştırdık.

1. Haftalık programda ısıtma kapalıyken ayarları ve sayaçları kaydettik. Mevcut bir profili seçerek ısı talebi oluşturduk. Termostat, ısıtma sensörü ve iklim varlığı talebi doğruladı.
2. İlk açık kaydından Home Assistant duruş olayına kadar **23,353 saniye** geçti. Duruştan sonra geçmişteki açık durumu **35,364 saniye** daha sürdü. Ardından sensör **16,249 saniye** kullanılamadı.
3. Termostat kendiliğinden bağlandığında ısıtma talebi açıktı. İlk geçerli açık kaydından talebin kapanmasına kadar **12,126 saniye** geçti.
4. Rölenin kapandığını doğruladık ve haftalık programa döndük. Programın 672 dilimi, program sürümü, dört profil, etkin hedef ve PID ayarları başlangıç kaydıyla eşleşti. Bir başlangıç kaydedildi. Kesintiyle bölünen talep tam çevrim sayılmadı.

| Ölçüm | Testteki süre |
| --- | ---: |
| Duruş öncesi ve yeniden bağlantı sonrası gözlenebilir talep | 35,48 sn |
| Cosa Local saatlik ve günlük sayaç artışı | 35 sn |
| Home Assistant History Stats yardımcısının ilk okumasındaki artış | 70,40 sn |
| Aynı yardımcının bir dakika sonraki güncellemesinde kesinleşen artış | 70,84 sn |
| Geçmişteki açık durum aralıklarının doğrudan toplamı | 70,84 sn |

Cosa Local ile gözlenebilir süre arasındaki 0,48 saniye fark, saniyelik örnekleme ve tam saniyeye yuvarlamayla uyumlu.

Röle kapandıktan 60,12 saniye sonra yardımcı yeniden güncellendi. İlk okumadaki 0,44 saniyelik fark kapandı ve yardımcı doğrudan geçmiş toplamıyla eşleşti. Benzer bir testte yardımcının sonraki güncellemesini beklemek gerekir.

Sonuçta Home Assistant yardımcısı Cosa Local'dan **35,84 saniye** fazla saydı. Bunun 35,36 saniyesi duruştan sonra geçmişte açık görünmeye devam eden süre, kalan 0,48 saniyesi de gözlenebilir süre ile Cosa Local'ın gösterdiği tam saniye arasındaki farktır.

Duruş ile ilk geçerli röle kaydı arasındaki 51,61 saniyede bağımsız ölçüm yoktu. İki uçta talep açık olsa da arada kesintisiz sürdüğü doğrulanamaz. Bu test termostatın ısı talebini inceler. Brülörün alev süresini veya gaz tüketimini ölçmez.

**Öneriye etkisi.** Sabit petek suyu ayarı değişmedi. Ancak testteki kısa süreli yüksek oda hedefi, [son haftanın en yüksek hedefini kullanan öneri hesabına](petek-suyu-sicakligi.md) girdi. Testten sonra paneldeki öneri bir basamak (5 °C) yükseldi. Bu yüzden yarım saatten kısa yükseltmeler artık hesaba katılmaz.

## Hesapların denetimi

Hesaplar, ısı kaybı ve gazı bilinen bir sanal evde sınandı: Kasım 2026 – Şubat 2028, dakikalık adım, hava, güneş ve ağır duvar. "Gerçek" sütunu, aynı evin değiştirilmiş ayarla yeniden çalıştırılmasıdır. Bu bir benzetimdir; gerçek bir evin ölçümü değildir.

| Hesap | Cosa Local | Gerçek |
| --- | ---: | ---: |
| Isıtma süresi, 2027 | 643,4 sa | 643,4 sa |
| Odayı 1 °C düşürmek, 2027 | %11,9 | %11,3 |
| Odayı 1 °C düşürmek, Ocak 2027 | %8,8 | %8,6 |
| Programın kazancı, 2027 | %13,0 | %14,7 |
| Soğuğun bedeli (°C ve gün başına) | 3,95 kWh | 4,09 kWh |
| Aralık 2027, geçen aralığa göre havanın açıklamadığı fark | −%1,9 | %0 |

Tek aylık tahminlerde sapma daha büyüktür: programın kazancı Aralık 2026 için %12,0, gerçek %15,4. Bedava ısı aralıkta 1,4 K, gerçek 3,0 K çıktı. 31 Aralık – 1 Ocak geçişinde bütün dönemlerin ısıtma süreleri gerçekle aynıydı.

## Yeni bir doğrulama eklemek

Bir cihaz ve yazılım için bir özelliği denediyseniz [issue](https://github.com/trkenankement/cosa-local/issues) açın: donanım, yazılım, Home Assistant sürümü, ne yaptığınız, ne gördüğünüz. Seri numarası, MAC adresi ve kimlikleri silin.

## Geliştirici notları

Home Assistant yeniden başlarken `climate` varlığı kısa süre "kullanılamıyor" göründü, sonra kendiliğinden döndü.
