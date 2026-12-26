# Yapılacaklar ve kararlar

2.0.1 itibarıyla durum. Biten işler [sürüm notlarında](../CHANGELOG.md), gerçek cihazda görülenler [doğrulama kaydında](dogrulama.md) yazar.

1.1.0 incelemesinin 200'den fazla maddelik listesi kapandı; testlerdeki A15, H04 gibi numaralar [o listeye](https://github.com/trkenankement/cosa-local/blob/v1.3.4/docs/is-listesi.md) aittir. Açık kalan maddeleri aşağıdadır.

## Yalnız gerçek cihazla anlaşılacaklar

Bunlar yapay termostatla denendi ya da hiç denenemedi. Sonucu bilinen satırı doğrulama kaydına taşıyın.

| Ne denenecek? | Neden önemli? |
| --- | --- |
| 2.0.1'e güncelledikten sonra termostatın kendiliğinden bağlanması | Giriş kaydı ilk bağlantıda yenilenir. Geçiş ve geri dönüş yalnız yapay termostatla denendi |
| Home Assistant kapalıyken termostattan bir ayar değiştirip açmak | Bağlantı gelince eski ayar geri yazılabiliyor. Gerçek termostatın değişikliği koruyup korumadığı bilinmiyor |
| Bir saatlik modem kesintisi ve elektrik kesintisi | Kısa kopmalar görüldü, uzunları denenmedi |
| İnternet kapalıyken bir hafta kullanım | Cihaz saatinin ne kadar kaydığı bilinmiyor |
| [Saati Home Assistant'tan vermek](tamamen-yerel.md#2-saati-home-assistanttan-vermek) | Güncel sürümde denenmedi |
| Kaydedilen programı termostatın kendi ekranında görmek | Program geri okundu, ekranla karşılaştırılmadı |
| **Termostattan doğrula** | Yeniden bağlanma süresi, mod ve programın aynı kaldığı ölçülmedi |
| Bağlantı kurulurken termostatın hangi ayarları kendiliğinden bildirdiği | Eksik alanlı ilk yanıta tepkisi bilinmiyor |
| Kaydedilen program için kaç ileti geldiği ve termostatın ne sıklıkta durum bildirdiği | Ekranın ne kadar güncel olduğunu belirler |
| İstasyon ya da otomatik moddayken pencere açılması | Yapay termostatla çalışıyor; gerçek cihazın bu sırada ne bildirdiği görülmedi |
| Havalandırmanın 15 dakika dışındaki süreleri | Yalnız 15 dakika ölçüldü |
| Fabrika ayarından Wi-Fi ile kurulum | Son haliyle baştan sona denenmedi |
| OpenTherm ile bağlı Cosa ve başka modeller | Cihaz yok |
| 24 saat boyunca bellek ve disk ölçümü | Yapay termostatla en uzun ölçüm 21 dakika. Gerçek kurulum 11 Aralık 2026'dan beri çalışıyor |

## Kararlar

| Konu | Karar |
| --- | --- |
| Çocuk kilidini uzaktan değiştirmek | Yapılmayacak. Üç yol denendi, termostat hiçbirini kabul etmedi ([ayrıntı](protokol.md#çocuk-kilidi-uzaktan-değiştirilemiyor-2026-12-10-denemesi)) |
| Kombiyi kendiliğinden erken yakmak | Eklenmedi. Yapılırsa önce ayrıntısı konuşulacak; bugün panel yalnız evin kaçta ısınacağını söyler |
| Panelin 5 saniyede bir sorması | Kalıyor. Sorgu küçük ve yalnız panel açıkken çalışıyor |
| Cosa'yı ağda kendiliğinden bulmak | Yapılmayacak. Cihaz kendini duyurmuyor |
| Panelin tasarımı | Değişmeyecek. Yeni düğme ve alan yalnız gerçekten gerekiyorsa eklenir |
| 1.0 öncesinde elle onaylanan kayıtlar | 2.0.0'da kaldırıldı |

## İleride

- Testleri yeni Home Assistant sürümleriyle her ay çalıştırmak. Test araçlarının güncellemesini GitHub her hafta kendisi önerir.
- Kodun tamamında tür denetimi. Bugün yalnız cihazla konuşan bölüm denetleniyor.
