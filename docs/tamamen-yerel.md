# Tamamen yerel kullanım

Hedef, cihazın hiçbir durumda internete çıkmaması.

## Cihaz dışarıda neyle konuşuyor

| Trafik | Yönlendirmeden sonra |
| --- | --- |
| MQTT (komutlar, durum) | Home Assistant'a gider |
| Güncelleme denetimi | MQTT içinden gelir, Home Assistant yanıtlamaz |
| Hava durumu isteği | MQTT içinden gelir, Home Assistant kendi hava varlığından yanıtlar |
| Saat (`http://time.nuvia.com.tr/`) | İnternete gitmeye çalışır |

Gözlenen tek dış istek saat isteğidir. Cihaz yazılımı elimizde olmadığı için başka bir istek hiç yok diyemiyoruz. Bu yüzden internet engeli şart.

Hava durumu varlığınız veriyi internetten alıyorsa o trafik Home Assistant'ındır, cihazın değil.

## İnterneti kapatmak

Modemde yalnız Cosa için internet erişimini kapatın (cihaz engelleme, ebeveyn denetimi ya da güvenlik duvarı kuralı). Yerel ağ erişimi açık kalmalı. Modeminiz IPv6 dağıtıyorsa kuralın IPv6'yı da kapsadığını kontrol edin. Port yönlendirmesi açmayın.

Sınamak için kontrol ünitesinin elektriğini kesip verin. Birkaç dakika içinde Home Assistant'a yeniden bağlanmalı.

## Saat

Haftalık program, gece modu ve süreli modlar cihazın kendi saatiyle çalışır. Elle (manuel) modda sıcaklık kontrolü saate bağlı değildir.

**Çoğu kullanıcı için:** 1. yol (termostatın saati) yeterlidir; saat sorunu yaşarsanız 3. yolu (programı Home Assistant yürütsün) seçin.

### 1. Termostatın saati

Hiçbir ayar gerektirmez. İnternet kapalıyken yapılan bir denemede ünite açılışta saatsiz kaldı, termostatla eşleşince yaklaşık 3,5 dakika içinde saati geri aldı. Fark 26 saniyeydi. Saatin termostattan geldiği güçlü bir tahmin, kanıtlanmış değil.

Zayıf yanı: termostatın pili değişir ve aynı sırada ünitenin elektriği de kesilirse iki taraf da saatsiz kalabilir.

### 2. Saati Home Assistant'tan vermek

Cihazın `time.nuvia.com.tr` adını Home Assistant'ın IP'sine çözmesi gerekir.

1. Modeminizde ya da yerel DNS sunucunuzda (AdGuard Home, Pi-hole, OpenWrt) `time.nuvia.com.tr` için Home Assistant IP'sine kayıt ekleyin. Entegrasyonun kendi DNS hizmeti yalnız Cosa'nın iki adını yanıtlar ve başka hiçbir sorguyu iletmez, bu yüzden bütün ağın DNS'i olarak kullanılmaz.
2. **Cosa Local → Yapılandır → Yerel DNS / saat servisleri** altında saat servisini açın. 80 portu boş olmalı. Home Assistant OS'ta arayüz varsayılan olarak 8123 portundadır; 80'i çoğu zaman bir eklenti ya da elle yapılmış bir ayar kullanır. Home Assistant arayüzü 80'de çalışıyorsa önce 8123'e taşıyın; bu yer imlerini, mobil uygulamadaki sunucu adresini ve varsa ters vekil (reverse proxy) ayarını değiştirir, hepsini yeni porta göre güncelleyin. 80'i boşaltamıyorsanız saati termostattan almak (1. yol) ya da programı HA'ya yürütmek (3. yol) daha güvenlidir. Port doluyken saat hizmeti açılırsa entegrasyon çalışmaya devam eder ama tanılamada `clock_error: true` görünür.
3. Üniteyi yeniden başlatın. **Cihaz saat kaynağı** sensörü `nuvia` gösteriyorsa saat Home Assistant'tan gelmiştir.

Modeminiz yerel DNS kaydı desteklemiyorsa her şey HA içinde kalacak şekilde **AdGuard Home** eklentisi kullanılabilir:

1. AdGuard Home eklentisini kurun, üst DNS olarak bugün kullandığınız sunucuyu yazın.
2. **Filtreler → DNS yeniden yazımları**: `time.nuvia.com.tr` → Home Assistant IP'si. İsterseniz `kiwi-iot.cosa.com.tr` için de aynı kaydı ekleyin.
3. DNS'i mümkünse **yalnız Cosa ünitesine** Home Assistant IP'si olarak verin (modemde cihaza özel DHCP/DNS seçeneği ya da sabit IP + DNS). Bütün ağın DNS'ini HA'ya verirseniz HA güncellenirken ya da yeniden başlarken evdeki bütün cihazlarda ad çözümleme durur; ikinci bir DNS sunucusu eklemek ise yeniden yazımın rastgele atlanmasına yol açar. Modem bunu desteklemiyorsa DHCP'de DNS'i HA IP'si yapın ve bu riski bilerek kabul edin. Bu durumda da entegrasyonun kendi DNS hizmetini **kapalı** tutun (53 portunu AdGuard kullanır), yalnız saat hizmetini açın.
4. Tanılama dosyasında `clock_served: true` görünüyorsa cihaz saati HA'dan almıştır. `clock_name_resolved` yalnız entegrasyonun kendi DNS'i kullanıldığında anlamlıdır.

Saat hizmeti, gerçek sunucu gibi her yola ve her `Host` başlığına yanıt verir. Önceki sürümler yalnız `GET /` isteğini yanıtlıyordu, cihaz başka bir yol isterse 404 alıyordu.

Bu yol gerçek cihazla henüz doğrulanmadı. Denerseniz sonucu bir issue olarak paylaşın.

### 3. Programı Home Assistant yürütsün

**Cosa Local → Yapılandır → HA denetimli kontrol (manuel koruması / program)** altında iki seçenek vardır:

- **Manuelde tutma koruması:** cihazı manuelde tutar. Elektrik kesintisinden sonra kendiliğinden başka moda geçerse eski profili geri uygular.
- **Haftalık programı HA yürütsün (HA saati):** haftalık programı Home Assistant'ın saatiyle değerlendirir ve 15 dakikalık dilimin profilini manuel olarak uygular. Yazma başarısız olursa yeniden dener. İki geçiş arasında elle yaptığınız değişikliğe dokunmaz.

Manuel koruma, 20 saniyelik kontrolde görülen son manuel profili değiştiğinde yerel olarak kaydeder. Home Assistant da yeniden başlarsa bu profili yalnızca alıcı istasyon modundayken geri uygular. Koruma kapatıldığında veya cihaz program moduna geçtiğinde sonraki kontrolde tercih silinir. HA programı etkinse güncel program önceliklidir.

HA çalışırken cihaz bağlantısı kesilirse aradaki program geçişleri kontrol edilir. HA yeniden başlarken cihaz manuelde kaldıysa ilk görülen manuel seçim bir sonraki geçişe kadar korunur. **Cihaz** sekmesindeki son doğrulanmış otomatik müdahale bilgisi yeniden başlatmada sıfırlanır.

Bu durumda cihazın saati zamanlamada kullanılmaz. Karşılığında program Home Assistant çalışırken ilerler. Cihazın kendi gece modunun manuel modda da devreye girip girmediği henüz bilinmiyor, ilk gece izleyin.

## Uygulama üzerinden başka bir yol var mı

Resmi uygulamanın ve aynı altyapıyı kullanan E.C.A. ile Airfel uygulamalarının paketleri (toplam sekiz sürüm) incelendi. Saat sunucusunu, DNS'i ya da cihaz saatini değiştiren bir alan bulunamadı. Kurulum isteği yalnız Wi-Fi bilgisini, cihaz kimliğini ve sunucu adresini (`apiUrl`) taşıyor. Saat sunucusunun adı cihaz yazılımının içinde görünüyor.
