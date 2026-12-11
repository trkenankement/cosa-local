# Kurulum ve güncelleme

## Başlamadan

- Home Assistant'ın tam yedeğini alın.
- Home Assistant'a modemden sabit IP verin. Cihaz bu adresi hatırlar.
- Resmi uygulamadaki modu, profil sıcaklıklarını ve haftalık programı not edin.
- Isıtmanın kısa süre durması sorun olmayacak bir zaman seçin.

## Başlangıç dosyası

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

Depoda bu dosyayı üreten bir araç yoktur. Başkasının dosyası sizin cihazınızda çalışmaz.

## Entegrasyonu eklemek

1. `cosa_bootstrap.json` dosyasını Home Assistant yapılandırma klasörüne koyun.
2. **Ayarlar → Cihazlar ve hizmetler → Entegrasyon ekle → Cosa Local** yolunu açın ve **Cosa cihazımı bağla (başlangıç dosyası gerekir)** seçeneğini seçin. Önce cihazsız denemek isterseniz **Önce simülasyonla dene (cihaz gerekmez)** seçeneğini kullanın.
3. Home Assistant'ın yerel IP'sini girin. Cosa'nın IP adresini de girmeniz önerilir: girdiyseniz eşleştirme 10 dakika açık kalır ve yalnız o adres kabul edilir. Girmediyseniz eşleştirme kendiliğinden açılmaz; aşağıdaki **Cihazı Home Assistant'a yönlendir** adımı açar.
4. DNS ve saat hizmetlerini şimdilik kapalı bırakın.
5. Kurulum bitince `cosa_bootstrap.json` dosyasını silin. İçeriği Home Assistant'ın özel alanına alınmıştır.

## Cihazı yönlendirmek

1. Kombi kontrol ünitesinin Wi-Fi tuşunu, ışık sarı yanıp sönene kadar 5 saniye basılı tutun.
2. **Cosa Local → Yapılandır → Cihazı Home Assistant'a yönlendir** adımını açın.
3. 2,4 GHz Wi-Fi adını, parolasını ve modemin 2,4 GHz BSSID'sini girin. Parola saklanmaz. ESPTouch parolayı şifrelemeden, yayın paketlerinin boylarıyla iletir; kurulum sırasında havayı dinleyen biri parolayı çözebilir. Kurulumu güvendiğiniz bir ortamda yapın, gerekirse sonra Wi-Fi parolasını değiştirin.

Home Assistant kabloyla bağlıysa Wi-Fi bilgisi cihaza ulaşmayabilir. Bu durumda aynı Wi-Fi'daki bir bilgisayardan yardımcı aracı çalıştırın:

```sh
python3 tools/cosa_native_setup.py --ssid AGINIZ --bssid aa:bb:cc:dd:ee:ff \
    --local-ip BILGISAYARIN_IP --ha-ip HOME_ASSISTANT_IP --endpoint 24_HANELI_KIMLIK
```

İlk giriş 10 dakika açıktır ve seçeneklerde cihaz IP adresi girildiyse yalnız o adresten kabul edilir. Cihaz IP adresi girilmediyse pencere kendiliğinden açılmaz; **Yapılandır → Cihaz girişini yeniden eşleştir** ile siz açarsınız. Bu sürede bağlanan cihazın kimliği kaydedilir, sonraki girişlerde aynısı istenir. İlk eşleştirmeyi güvendiğiniz bir ağda yapın.

## Doğrulama

- `climate` varlığı sıcaklık ve hedef gösteriyor mu? Termostat pille çalıştığı için ilk oda ölçümü birkaç dakika gecikebilir.
- Küçük bir hedef değişikliği yapın, termostatın ekranında gördükten sonra geri alın.
- Ardından [cihazın internetini kapatın](tamamen-yerel.md).

## Güncelleme

HACS'ten güncelleyip Home Assistant'ı yeniden başlatın. Entegrasyon girişini silmeyin: eşleştirme, sertifika ve ayarlar o girişe bağlıdır. Panelin adresi sürümle değiştiği için güncellemeden sonra tarayıcı önbelleğini temizlemek genellikle gerekmez; mobil uygulamada eski görünüm kalırsa uygulamayı kapatıp açın.

## Yedekleme ve geri yükleme

Eşleşme özeti ve TLS anahtarı `.storage/cosa_local/` altındadır ve HA yedeğine girer. Yedeği **şifreli** alın (HA'nın varsayılanı) ve şifresiz kopyaları paylaşmayın. Yedeği IP adresi farklı bir makineye geri yüklerseniz cihaz eski adrese bağlanmaya çalışır: **Yapılandır → Cihazı yönlendir** adımını yeni IP ile tekrarlayın.

## Sorun giderme

| Belirti | Bakılacak yer | Çözüm |
| --- | --- | --- |
| Entegrasyon "yeniden denenecek" durumunda kalıyor | Günlükte 8883 bağlama hatası | 8883'ü başka bir MQTT aracısı (ör. Mosquitto eklentisinin SSL dinleyicisi) tutuyor; onu kapatın ya da başka porta alın. Kurulumdaki **Ağ ön kontrolü yap (kayıt oluşturmaz)** seçeneği portları önceden sınar. |
| Cihaz bağlanmıyor | Tanılamada `paired`, `pairing_open` | Cihazın IP'si değiştiyse **Cihazı yönlendir** adımını tekrarlayın. Ünite ve HA aynı ağda olmalı. |
| Saat HA'dan gelmiyor | Tanılamada `clock_served`, `clock_error`, `dns_error` | `clock_error: true` ise 80 portu dolu; `clock_served: false` ise cihaz adı HA'ya çözmüyor (DNS kaydını denetleyin). |
| Onarımlar'da "Cosa yerel servisi başlatılamadı" | Bildirimdeki port (DNS 53 / HTTP 80) | Portu başka bir program tutuyor (80'de çoğu zaman HA'nın kendi web arayüzü, 53'te AdGuard/Pi-hole). Portu boşaltın ya da Yapılandır → Yerel servisler'den o servisi kapatın; yeniden yüklemede bildirim kalkar. MQTT bu sırada çalışır. |
| Petek suyu kartı görünmüyor | Dış sıcaklık varlığı | Tek bir hava durumu varlığı olmalı ya da Yapılandır'da dış sıcaklık varlığı seçilmeli. Veri 3 saatten (sensörde 12 saatten) eskiyse kart son hesabı "bayat" notuyla gösterir. |
| Günlükte "device login refused" | Başka bir cihaz ya da eski giriş | Yeniden eşleme penceresi biterse eski eşleşme otomatik geri gelir; gerekirse **Yeniden eşle** ile 10 dakikalık pencere açın. |

## Resmi uygulamaya dönmek

Cihazı resmi Cosa uygulamasıyla yeniden kurarsanız sunucu adresi eski haline döner. Modemdeki internet engelini de kaldırın.
