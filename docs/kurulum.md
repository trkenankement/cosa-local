# Kurulum ve güncelleme

## Başlamadan

- Home Assistant'ın tam yedeğini alın.
- Home Assistant'a modemden sabit IP verin. Cihaz bu adresi hatırlar.
- Resmi uygulamadaki modu, profil sıcaklıklarını ve haftalık programı not edin.
- Isıtmanın kısa süre durması sorun olmayacak bir zaman seçin.

## Cihazsız denemek (simülasyon)

Başlangıç dosyanız ya da cihazınız yoksa entegrasyonu ve paneli simülasyonla deneyebilirsiniz.

1. **Ayarlar → Cihazlar ve hizmetler → Entegrasyon ekle → Cosa Local** yolunu açın.
2. **Önce simülasyonla dene (cihaz gerekmez)** seçeneğini seçin.

"Cosa Local (Simülasyon)" adlı bir kayıt oluşur. Panelin başında uyarı renginde **Simülasyon** etiketi görünür. Simülasyonda gerçek cihaz yoktur; yaptığınız değişiklikler kombiye gitmez ve istatistikler gerçek değildir. İşiniz bitince kaydı **Ayarlar → Cihazlar ve hizmetler → Cosa Local → ⋮ → Sil** ile silin.

## Entegrasyonu eklemek

İki yol var. Çoğu kullanıcı için **A** yeterlidir.

### A. Yeni ya da sıfırlanmış cihaz (önerilen, dosya gerekmez)

1. **Ayarlar → Cihazlar ve hizmetler → Entegrasyon ekle → Cosa Local** yolunu açın ve **Yeni ya da sıfırlanmış Cosa kur (dosya gerekmez)** seçeneğini seçin.
2. Home Assistant'ın yerel IP'sini onaylayın. DNS ve saat hizmetlerini kapalı bırakın. Cosa'nın IP adresini bilmiyorsanız boş bırakın: eşleştirme, Wi-Fi kurulumuna yanıt veren cihaza bağlanır. Dış sıcaklık kaynağını burada ya da sonra **Yapılandır → Dış sıcaklık kaynağı** altında seçebilirsiniz.
3. Aşağıdaki **Cihazı yönlendirmek** adımını yapın.

Home Assistant cihaz kimliklerini kendisi üretir. Termostatın MAC ve seri numarasını ilk bağlantıda cihazdan öğrenip kaydeder. Cihaz kendi programını ve ayarlarını korur, konumunuz ya da hesabınız gerekmez. Termostat ile kontrol ünitesinin birbirine eşli olması gerekir (üniteyi kurduğunuzda eşlidir); eşleştirme fiziksel bir adımdır, yazılımla yapılamaz. Bu yol 20 Aralık 2026'da gerçek bir cihazda Wi-Fi düğmesiyle kurulum moduna alınarak doğrulandı ([doğrulama kaydı](dogrulama.md)).

### B. Başlangıç dosyasıyla (ileri düzey)

1. `cosa_bootstrap.json` dosyasını Home Assistant yapılandırma klasörüne koyun.
2. **Ayarlar → Cihazlar ve hizmetler → Entegrasyon ekle → Cosa Local** yolunu açın ve **Cosa cihazımı başlangıç dosyasıyla bağla** seçeneğini seçin. Önce cihazsız denemek isterseniz **Önce simülasyonla dene (cihaz gerekmez)** seçeneğini kullanın.
3. Home Assistant'ın yerel IP'sini girin. Cosa'nın IP adresini de girmeniz önerilir: girdiyseniz eşleştirme 10 dakika açık kalır ve yalnız o adres kabul edilir. Girmediyseniz eşleştirme kendiliğinden açılmaz; aşağıdaki **Cihazı Home Assistant'a yönlendir** adımı açar.
4. DNS ve saat hizmetlerini şimdilik kapalı bırakın.
5. Kurulum bitince `cosa_bootstrap.json` dosyasını silin. İçeriği Home Assistant'ın özel alanına alınmıştır. Dosya yerinde kaldıkça **Ayarlar → Onarımlar**'da "Cosa başlangıç dosyasını silin" bildirimi görünür; bildirimi açıp **Gönder**'i seçerseniz Cosa Local dosyayı sizin yerinize siler. Cihazı ileride yeniden kurmak için bir kopya saklamak isterseniz önce dosyayı indirin.

### Başlangıç dosyası (ileri düzey, isteğe bağlı)

Cihaz her bağlandığında sunucudan birkaç mesaj bekler. Cosa Local bunları `cosa_bootstrap.json` adlı, cihazınıza özel bir dosyadan üretir.

```json
{
  "format": "cosa-local-v11-bootstrap-v1",
  "messages": {
    "config":              { "topic": "/endpoint/<E>",     "payload": { "action": "config" } },
    "nodeSetup":           { "topic": "/endpoint/<E>",     "payload": { "action": "nodeSetup" } },
    "configRelaySchedule": { "topic": "/endpoint/<E>",     "payload": { "action": "configRelaySchedule" } },
    "subscription":        { "topic": "/subscription/<R>", "payload": { "action": "subscription" } }
  }
}
```

Yukarıdaki yalnızca iskelettir. Mesajların alanları [protokol sayfasında](protokol.md) anlatılır. `config` ve `nodeSetup` zorunlu, diğer ikisi isteğe bağlıdır. Dosyada parola ya da belirteç benzeri bir alan varsa entegrasyon dosyayı reddeder.

Depoda bu dosyayı üreten bir araç yoktur: Cosa hesabı termostatın kendi kimliğini vermediği için dosya hesaptan kurulamaz (denendi, [doğrulama kaydı](dogrulama.md)). Başkasının dosyası sizin cihazınızda çalışmaz.

## Cihazı yönlendirmek

1. Kombi kontrol ünitesinin **Wi-Fi tuşuna** basın. Ünitede dört tuş var (alev, reset, Wi-Fi, eşleşme); Wi-Fi tuşu cihazı internet ayarına hazır hale getirir ve ışık hızlı yanıp söner ([resmî Cosa v5 kılavuzu](https://web-files.nuvia.com.tr/Cosa_v5_Kurulum_Kullanim_Kilavuzu.pdf), s. 26-27). Kılavuz kısa mı uzun mu basılacağını metinde belirtmiyor; ışık yanıp sönmüyorsa tuşu birkaç saniye basılı tutmayı deneyin.
2. **Cosa Local → Yapılandır → Cihazı Home Assistant'a yönlendir (Wi-Fi kurulumu)** adımını açın.
3. 2,4 GHz Wi-Fi adını, parolasını ve modemin 2,4 GHz BSSID'sini girin. Parola saklanmaz. ESPTouch parolayı şifrelemeden, yayın paketlerinin boylarıyla iletir; kurulum sırasında havayı dinleyen biri parolayı çözebilir. Kurulumu güvendiğiniz bir ortamda yapın, gerekirse sonra Wi-Fi parolasını değiştirin.

Home Assistant kabloyla bağlıysa Wi-Fi bilgisi cihaza ulaşmayabilir. Bu durumda aynı Wi-Fi'daki bir bilgisayardan yardımcı aracı çalıştırabilirsiniz. Bu ileri düzey yol için mevcut Cosa Local kaydının 24 haneli `endpoint` kimliği gerekir: dosyasız kurulumda HA yapılandırma klasöründeki `.storage/cosa_local/<kayıt-klasörü>/device.json` dosyasının `template → identity → endpoint` alanıdır. Birden fazla kayıt varsa doğru cihazın dosyasını kullandığınızdan emin olun. Dosyayı değiştirmeyin veya paylaşmayın; yalnız bu değeri yerelde kullanın. Önce **Yapılandır → Cihaz girişini yeniden eşleştir** ile eşleştirme penceresini açıp onaylayın; ardından 10 dakika içinde aracı çalıştırın. Araç Wi-Fi parolasını etkileşimli sorar:

```sh
python3 tools/cosa_native_setup.py --ssid AGINIZ --bssid aa:bb:cc:dd:ee:ff \
    --local-ip BILGISAYARIN_IP --ha-ip HOME_ASSISTANT_IP --endpoint 24_HANELI_KIMLIK
```

İlk giriş 10 dakika açıktır ve seçeneklerde cihaz IP adresi girildiyse yalnız o adresten kabul edilir. Cihaz IP adresi girilmediyse pencere kendiliğinden açılmaz; **Yapılandır → Cihaz girişini yeniden eşleştir** ile siz açarsınız. Bu sürede bağlanan cihazın kimliği kaydedilir, sonraki girişlerde aynısı istenir. İlk eşleştirmeyi güvendiğiniz bir ağda yapın.

Panel sol menüde **Cosa Local** adıyla görünür ve yalnız Home Assistant yöneticilerine açıktır. Yönetici hesabınızla görünmüyorsa entegrasyonun yüklü olduğunu kontrol edin ve sayfayı yenileyin.

## Doğrulama

- `climate` varlığı sıcaklık ve hedef gösteriyor mu? Termostat pille çalıştığı için ilk oda ölçümü birkaç dakika gecikebilir.
- Küçük bir hedef değişikliği yapın, termostatın ekranında gördükten sonra geri alın.
- Ardından [cihazın internetini kapatın](tamamen-yerel.md).

## Güncelleme

Yeni sürüm, Marketplace güncellemeyi denetledikten sonra **Ayarlar → Güncellemeler** altında görünür. Güncellemeyi yükleyip Home Assistant'ı yeniden başlatın. Entegrasyon girişini silmeyin: eşleştirme, sertifika ve ayarlar o girişe bağlıdır. Panelin adresi sürümle değiştiği için güncellemeden sonra tarayıcı önbelleğini temizlemek genellikle gerekmez; mobil uygulamada eski görünüm kalırsa uygulamayı kapatıp açın.

## Yedekleme ve geri yükleme

Eşleşme özeti ve TLS anahtarı `.storage/cosa_local/` altındadır ve HA yedeğine girer. Yedeği **şifreli** alın (HA'nın varsayılanı) ve şifresiz kopyaları paylaşmayın. Yedeği IP adresi farklı bir makineye geri yüklerseniz (ya da HA'nın IP adresi değişirse) Cosa Local eski adreste dinleyemez ve Onarımlar'da bir bildirim çıkar. **Ayarlar → Cihazlar ve hizmetler → Cosa Local → ⋮ → Yeniden yapılandır** adımında HA'nın yeni IP adresini girin: TLS sertifikası yeni adresle yeniden üretilir, eşleşme korunur ve entegrasyon yeniden yüklenir. Cihaz hâlâ eski adrese bağlanmaya çalışır: ardından **Yapılandır → Cihazı Home Assistant'a yönlendir (Wi-Fi kurulumu)** adımını tekrarlayın.

## Sorun giderme

| Belirti | Bakılacak yer | Çözüm |
| --- | --- | --- |
| Entegrasyon "yeniden denenecek" durumunda kalıyor | Günlükte 8883 bağlama hatası | 8883'ü başka bir MQTT aracısı (ör. Mosquitto eklentisinin SSL dinleyicisi) tutuyor; onu kapatın ya da başka porta alın. Kurulumdaki **Ağ ön kontrolü yap (kayıt oluşturmaz)** seçeneği portları önceden sınar. |
| Cihaz bağlanmıyor | Tanılamada `paired`, `pairing_open` | Cihazın IP'si değiştiyse önce **Yapılandır → Yerel DNS / saat servisleri** içinde Cosa IP adresini güncelleyin, sonra **Cihazı Home Assistant'a yönlendir (Wi-Fi kurulumu)** adımını tekrarlayın. Ünite ve HA aynı ağda olmalı. |
| Saat HA'dan gelmiyor | Tanılamada `clock_served`, `clock_error`, `dns_error` | `clock_error: true` ise 80 portu dolu; `clock_served: false` ise cihaz adı HA'ya çözmüyor (DNS kaydını denetleyin). |
| Onarımlar'da "Cosa yerel servisi başlatılamadı" | Bildirimdeki port (DNS 53 / HTTP 80) | Portu başka bir program tutuyor olabilir: 80'de web sunucusu veya ters vekil, 53'te AdGuard/Pi-hole. HA web arayüzünün varsayılan portu 8123'tür. Portu boşaltın ya da **Yapılandır → Yerel DNS / saat servisleri** altında o servisi kapatın; yeniden yüklemede bildirim kalkar. MQTT bu sırada çalışır. |
| Petek suyu sıcaklığı kartı görünmüyor | Dış sıcaklık varlığı | Tek bir hava durumu varlığı olmalı ya da **Yapılandır → Dış sıcaklık kaynağı** altında kaynak seçilmeli. Veri 3 saatten (sensörde 12 saatten) eskiyse kart son hesabı "bayat" notuyla gösterir. |
| Günlükte "device login refused" | Başka bir cihaz ya da eski giriş | Yeniden eşleme penceresi biterse eski eşleşme otomatik geri gelir; gerekirse **Yapılandır → Cihaz girişini yeniden eşleştir** ile 10 dakikalık pencere açın. |
| **Yazma incelemesi gerekli** sensörü açık, panelde "Son ayar doğrulanmadı" | **Bağlantı** sensörü, termostatın ekranı | Son ayar termostattan onay almadı; Cosa Local kendiliğinden tekrar denemez. Cihazdan yeni bir durum bildirimi ya da yeni bağlantı gelince kapanır; panelde **Cihazdan oku** ile yenileyin. Önce termostatın ekranında ayarın uygulanıp uygulanmadığına bakın. Uzun sürerse bağlantıyı ve termostatın pilini kontrol edin. |
| Onarımlar'da "Cosa cihaz saati … sn kaymış" | **Cihaz saat farkı** sensörü | Cihaz saati HA saatinden 5 dakikadan fazla farklı; haftalık program yanlış saatte geçer. Termostatın saatini düzeltin ya da termostatı ve kontrol ünitesini yeniden başlatın. Fark düzelince bildirim kendiliğinden kalkar. Kalıcı çözüm için [saat seçeneklerine](tamamen-yerel.md#saat) bakın. |

## Hata bildirmek

1. Tanılama dosyasını indirin: **Ayarlar → Cihazlar ve hizmetler → Cosa Local → ⋮ → Tanılamayı indir**. Cosa Local'in bu dosyaya eklediği bölüm evet/hayır alanlarından, sürüm numaralarından (entegrasyon, cihaz yazılımı, donanım), kayıt türünden ve DNS/saat sayaçlarından oluşur; cihaz kimliği, IP adresi ya da seri numarası yoktur. Home Assistant dosyaya kendi sürüm bilgilerini de ekler.
2. Gerekirse ayrıntılı günlüğü açın. `configuration.yaml` dosyasına ekleyip Home Assistant'ı yeniden başlatın:

   ```yaml
   logger:
     default: warning
     logs:
       custom_components.cosa_local: debug
   ```

   Sorunu yeniden oluşturun, sonra **Ayarlar → Sistem → Günlükler** ekranından ilgili satırları alın. İş bitince bu ayarı kaldırın.
3. [Yeni bir issue](https://github.com/trkenankement/cosa-local/issues/new/choose) açın: cihaz modeli, cihaz yazılımı sürümü, Home Assistant sürümü, Cosa Local sürümü ve tanılama dosyası. Paylaşmadan önce günlükteki seri numarası, MAC adresi, kimlik ve Wi-Fi bilgilerini silin.

## Resmi uygulamaya dönmek

1. **Cosa Local → Yapılandır → Yerel DNS / saat servisleri** altında yerel DNS ve saat servislerini kapatın.
2. AdGuard Home, Pi-hole ya da modeminizde `time.nuvia.com.tr` ve `kiwi-iot.cosa.com.tr` için eklediğiniz kayıtları silin. DHCP'de DNS sunucusunu Home Assistant yaptıysanız eski haline getirin.
3. Modemde cihaz için koyduğunuz internet engelini kaldırın; IPv6 için ayrı bir kural eklediyseniz onu da.
4. Cihazı Wi-Fi kurulum moduna alın (Wi-Fi tuşuna basın) ve resmi Cosa uygulamasıyla yeniden kurun. Sunucu adresi eski haline döner.
5. Cihazın resmi uygulamada çevrimiçi göründüğünü doğrulayın, sonra entegrasyonu **Ayarlar → Cihazlar ve hizmetler → Cosa Local → ⋮ → Sil** ile silin.
