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
2. **Cosa Local → Yapılandır → Yerel ad ve saat hizmeti** sayfasında **Yerel saat hizmeti**'ni açın. 80 portu boş olmalı. Home Assistant OS 2026.8 ve sonrasında yapılan yeni kurulumlarda web arayüzünün varsayılan portu 80'dir. Eski OS kurulumları mevcut portlarını korur (çoğunlukla 8123); Container kurulumunda varsayılan 8123'tür. Gerçek portu **Ayarlar → Sistem → Ağ → HTTP sunucusu** altında kontrol edin. Home Assistant 80'i kullanıyorsa ve yerel saat hizmetini açmak istiyorsanız web arayüzünü boş bir porta (örn. 8123) taşımanız gerekir. Bu durumda yer imlerini, mobil uygulamadaki sunucu adresini ve varsa ters proxy ayarını da güncelleyin. 80'i boşaltamıyorsanız saati termostattan almak (1. yol) ya da programı HA'ya yürütmek (3. yol) daha güvenlidir. Port doluysa form bunu söyler. Port sonradan dolarsa termostat çalışmaya devam eder ve Onarımlar'da bildirim çıkar.
3. Üniteyi yeniden başlatın. **Cihaz saat kaynağı** sensörü `nuvia` gösteriyorsa saat Home Assistant'tan gelmiştir.

Modeminiz yerel DNS kaydı desteklemiyorsa her şey HA içinde kalacak şekilde **AdGuard Home** eklentisi kullanılabilir:

1. AdGuard Home eklentisini kurun, üst DNS olarak bugün kullandığınız sunucuyu yazın.
2. **Filtreler → DNS yeniden yazımları**: `time.nuvia.com.tr` → Home Assistant IP'si. İsterseniz `kiwi-iot.cosa.com.tr` için de aynı kaydı ekleyin.
3. DNS'i mümkünse **yalnız Cosa ünitesine** Home Assistant IP'si olarak verin (modemde cihaza özel DHCP/DNS seçeneği ya da sabit IP + DNS). Bütün ağın DNS'ini HA'ya verirseniz HA güncellenirken ya da yeniden başlarken evdeki bütün cihazlarda ad çözümleme durur; ikinci bir DNS sunucusu eklemek ise yeniden yazımın rastgele atlanmasına yol açar. Modem bunu desteklemiyorsa DHCP'de DNS'i HA IP'si yapın ve bu riski bilerek kabul edin. Bu durumda da entegrasyonun kendi DNS hizmetini **kapalı** tutun (53 portunu AdGuard kullanır), yalnız saat hizmetini açın.
4. Tanılama dosyasında `clock_served: true` görünüyorsa cihaz saati HA'dan almıştır. `clock_name_resolved` yalnız entegrasyonun kendi DNS'i kullanıldığında anlamlıdır.

Bu yol gerçek cihazla henüz doğrulanmadı. Denerseniz sonucu bir issue olarak paylaşın.

### 3. Programı Home Assistant yürütsün

**Cosa Local → Yapılandır → Haftalık program ve manuel mod** altında iki seçenek vardır. İkisi de yalnız Home Assistant çalışırken işler.

- **Haftalık programı Home Assistant yürütsün:** programı Home Assistant'ın saatiyle uygular; Cosa'nın saati artık önemli değildir. Açtığınızda o an çalışması gereken profil hemen uygulanır. İki geçiş arasında elle seçtiğiniz profil ya da sıcaklık bir sonraki geçişe kadar kalır; hemen programa dönmek için "Haftalık program"ı seçin. "Özel" profili programda kullanılıyorsa sıcaklık değişikliği geçici değildir: o an çalışan profilin sıcaklığı değişir. Termostat bu sırada manuel modda görünür.
- **Elektrik kesilince manuel moda geri dön:** bazı kesintilerden sonra Cosa kendi istasyon moduna geçer. Açıksa Home Assistant onu son manuel ayara geri getirir. Yukarıdaki seçenek bunu da içerir.

Bilmeniz gerekenler:

- Home Assistant kapalıyken ya da bağlantı yokken program ilerlemez. Geri gelince, o arada bir program geçişi kaçtıysa yalnız o an geçerli profil uygulanır. Geçiş kaçmadıysa elle seçtiğiniz ayar bir sonraki geçişe kadar kalır.
- Cihazın kendi gece modunun manuel modda da devreye girip girmediği henüz bilinmiyor, ilk gece izleyin.

## Uygulama üzerinden başka bir yol var mı

Resmi uygulamanın ve aynı altyapıyı kullanan E.C.A. ile Airfel uygulamalarının paketleri (toplam sekiz sürüm) incelendi. Saat sunucusunu, DNS'i ya da cihaz saatini değiştiren bir alan bulunamadı. Kurulum isteği yalnız Wi-Fi bilgisini, cihaz kimliğini ve sunucu adresini (`apiUrl`) taşıyor. Saat sunucusunun adı cihaz yazılımının içinde görünüyor.
