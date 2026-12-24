# Doğrulama kaydı

Hangi özelliğin hangi cihazda, ne zaman ve nasıl doğrulandığı. Simülasyon ve CI testleri gerçek cihaz yerine geçmez; bu sayfa yalnız gerçek cihaz gözlemlerini içerir.

**Doğrulanan donanım:** Cosa v5, kontrol ünitesi `KKU1_230V`, alıcı ve termostat yazılımı 3.4.0. Home Assistant OS 18.5 (Raspberry Pi), Home Assistant 2026.12.x.

| Özellik | Sonuç | Dayanak |
| --- | --- | --- |
| Bağlantı ve eşleşme (MQTT / TLS 8883) | Doğrulandı | Cihaz bağlı ve eşli; 11 Aralık 2026'dan beri çalışıyor |
| Mod ve profil değişimi, hedef sıcaklık | Doğrulandı | Aynı kurulum, `climate` varlığı |
| Haftalık program yazımı | Doğrulandı | Programlar cihaza doğru yazıldı (20 Aralık 2026). 1.2.0b1 ile gelen tek komutla kayıt gerçek cihazda **denenmedi** |
| Pencere algılama ve havalandırma süresi ayarı | Doğrulandı (ayar) | Ayar değerleri cihazdan geri okunuyor |
| Termostat aç/kapa aralığı (PID) yazımı | Doğrulandı | 0,2 → 0,3 → 0,2 yazıldı, ısıtma ayarı değişmedi |
| Cihaz saati ve sıçramalar | Gözlendi, açıklanmadı | [Protokol](protokol.md#saat-sıçramaları-2026-12-0708-gözlemi-hastime-boot): saat bazen yaklaşık 174-198 s basamak atlıyor |
| Çocuk kilidi okuma | Doğrulandı | Termostat menüsünden (P04) değişince bildirim geliyor |
| Dosyasız kurulum (yeni kimlik üretimi, Wi-Fi düğmesiyle kurulum modu) | Doğrulandı | 20 Aralık 2026: HA üretilmiş kimliklerle kuruldu, cihaz bağlandı, termostatın MAC ve seri numarası ilk bağlantıda öğrenildi, program/profil/sıcaklık okundu, hedef sıcaklık yazımı (23,5 → 23) onaylandı. Cihaz kurulumdan önce sıfırlanmıştı; hangi düğme kombinasyonunun kullanıldığı kaydedilmedi |
| Başlangıç dosyasını hesaptan üretmek | **Mümkün değil** | 20 Aralık 2026: gerçek hesapla giriş çalıştı; cihaz kaydı, bağlantı kimliği, MAC ve seri numarası geldi, ama termostatın kendi kimliği (`node`) hiçbir yanıtta yok. Telemetri bu kimlikle eşleştirildiği için uydurulamaz. Bunun yerine dosyasız kurulum eklendi (üstteki satır): kimlikleri HA üretir, termostatın MAC ve seri numarasını cihazdan öğrenir |
| Çocuk kilidi yazma | **Desteklenmiyor** | Üç farklı biçim denendi, hiçbiri termostata ulaşmadı ([protokol](protokol.md#çocuk-kilidi-uzaktan-değiştirilemiyor-2026-12-10-denemesi)). Resmî uygulamada da uzaktan kilit seçeneği yok |
| Yerel saat hizmeti (DNS + 80 portu) | **Doğrulanmadı** | Güncel sürümde gerçek cihazla denenmedi |
| Uzun süreli kopma ve geri dönüş | Doğrulanmadı | Kısa Wi-Fi kesintisinden sonra yeniden bağlanma gözlendi; uzun kopmalar denenmedi |
| Havalandırma başlatma ve durdurma | Doğrulandı | 20 Aralık 2026: başlatma cihazdan onaylandı (mod `ventilation`, `havalandirma_aktif` açık); panel komutuyla durdurma onaylandı, mod `schedule`'a döndü, "yazma incelemesi gerekli" açılmadı. Süre dolumunda kendiliğinden bitişi denenmedi |
| OpenTherm ile bağlı Cosa'da su sıcaklığı alanları | **Doğrulanmadı** | Cihaz yok |
| Başka donanım veya yazılım sürümleri | **Doğrulanmadı** | Cihaz yok |

## Yeni bir doğrulama eklemek

Bir cihaz ve yazılım için bir özelliği denediyseniz [issue](https://github.com/trkenankement/cosa-local/issues) açın: donanım, yazılım, Home Assistant sürümü, ne yaptığınız, ne gördüğünüz. Seri numarası, MAC adresi ve kimlikleri silin.

## Geliştirici notları

Yukarıdaki gözlemlerin çoğu 1.0'dan önceki geliştirme sürümleriyle yapıldı: aç/kapa aralığı 0.13.8, kısa Wi-Fi kesintisi 0.13.18, havalandırma 0.14.4, sürekli çalışma 0.14.x. Aynı kurulumda Home Assistant yeniden başlarken `climate` varlığı kısa süre "kullanılamıyor" göründü, sonra kendiliğinden döndü.
