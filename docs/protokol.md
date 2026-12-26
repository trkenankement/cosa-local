# Cihaz protokolü

Cosa v5 (`KKU1_230V`, yazılım 3.4.0) üzerinde gözlendi. Aşağıda `<E>` uç nokta, `<R>` kontrol ünitesi, `<N>` termostat kimliğidir. Her biri 24 onaltılık hanedir.

## Bağlantı

- MQTT 3.1.1, TLS 1.2, port 8883. Normal sunucu adı `kiwi-iot.cosa.com.tr`.
- Kurulumda `apiUrl` olarak IP verilirse cihaz o IP'ye bağlanır ve kendinden imzalı sertifikayı kabul eder.
- Kullanıcı adı `<E>`, parola cihaza özgüdür. Keepalive 60 saniye, QoS 0, retain yok.
- Cihazın abonelikleri: `/endpoint/<E>`, `/remote/<E>`, `/device/<R>`, `/subscription/<R>`.
- Cihaz bağlanınca önce kendi durumunu yayınlar, sonra sunucudan `config` bekler.

## Cihazdan sunucuya

| Kanal | `action` | İçerik |
| --- | --- | --- |
| `/telemetry/<E>` | `telemetries` | Bağlanışta tam durum, sonra yalnız değişenler |
| `/telemetry/<E>` | `telemetries` | Termostat: `temperature, humidity, powerSource, batteryVoltage, batteryChargeRatio` |
| `/telemetry/<E>` | `telemetries` | Termostat çocuk kilidi (P04) değişince: yalnız `{endpoint, childLock}` |
| `/telemetry/<E>` | `deviceSetTemp` | Profil sıcaklıklarının onayı |
| `/node/<E>` | `nodeSetup` | Termostat kayıt isteği: `device, macAddress, serialNo, version, name` |
| `/event/<E>` | `event` | `boot` ve `reconnect` olayları |
| `/event/<E>` | `WeatherInfoRequest` | Gövdesiz |
| `/update/<E>` | `OTACheckUpdateState` | Gövdesiz. Bağlandıktan 300 s sonra, sonra her 1800 s'de bir (10 ms hassasiyetle) |

Tam durumdaki başlıca alanlar: `mode, option, targetTemperature, operationMode, combiState, pairState, failState, hasTime, time, openWindowEnable, openWindowDuration, openWindowState, rollback, rollbackAt, rssi, combiSettings`.

| Alan | Değerler |
| --- | --- |
| `mode` | `manual`, `schedule`, `station`, `auto`, `ventilation` |
| `option` | `home`, `sleep`, `away`, `custom` |
| `hasTime` | `na` saat yok, `nuvia` saat sunucusundan, `boot` geçerli (kaynağı muhtemelen termostat) |
| `time` | Yerel saat, epoch saniye. Yalnız bağlanışta gelen tam durumda bulunur |

## Sunucudan cihaza

| `action` | Alanlar |
| --- | --- |
| `config` | `device{id, macAddress, version, hardwareVersion}`, `endpoint{…}` |
| `configRelaySchedule` | `relaySchedule` |
| `configSchedule` | `schedule`, 7 × 96 hane. Gönderilmese de cihaz kendi programını korur |
| `subscription` | `updates.combi{subscriptionLength, startsAt}` |
| `nodeSetup` | `node{id, endpoint, device, macAddress, serialNo, name, version}` |
| `updates` | Komutlar: mod, profil sıcaklıkları, program, pencere algılama, havalandırma |
| `WeatherInfoResponse` | `updates.temperature` (dış sıcaklık, °C) |

### Onaylanmayan yazmadan sonra `config`

- Haftalık program tek `updates` komutuyla, 672 dilimin tamamı olarak gönderilir. Yazma, cihaz aynı programı kendi bildiriminde yayınlayınca onaylanır.
- `config` cihazın son bildirdiği ayarları taşır. Onaylanmayan bir yazmadan sonra bu ayarlar eski olabilir ve cihazın uyguladığı değişikliği geri alabilir.
- Bu yüzden komutun değiştirebileceği alanların adları, komut gönderilmeden önce son bildirilen ayarlarla birlikte diske yazılır (`state.json`, `unconfirmed`). Onaydan sonra önce onaylanan ayar yazılır, sonra bekleyen yazma işareti kaldırılır.
- Böyle bir yazmadan sonraki bağlantıda Cosa Local cihazın kendi bildirimini en çok 3 saniye bekler, sonra `config` gönderir. Cihazın bu sürede bildirmediği alanlardan yalnız adı yazılı olanlar çıkarılır. Haftalık modda onaylanmayan bir programda etkin profil ve hedef sıcaklık da çıkarılır. Bu sırada gelen istekler `config` sonrasında yanıtlanır.
- Eksik `config` sonrasında cihaz 15 saniye içinde tam durumunu bildirmezse ya da üç bağlantı üst üste bu bildirim gelmeden koparsa `config` bir kez eksiksiz gönderilir. İlk bağlantıdan sonrakilerde 3 saniye beklenmez, çünkü cihaz `config` beklerken bağlantıyı kapatabilir. Bu durumda onaylanmayan değişiklik geri alınabilir; panel cihazın bildirdiği durumu gösterir.
- Bekleyen yazma işareti var ama alan adı yoksa (ör. ilk eşleştirme) `config` hemen ve eksiksiz gönderilir. Onaylanmayan yazma yoksa beklenmez ve hiçbir alan çıkarılmaz.
- `deviceSetTemp` mesajının yalnız `config` içindeki sıcaklıklara yanıt olarak gelip gelmediği bilinmiyor. Bu sıra her iki olasılıkla da sahte cihazda sınandı. Gerçek termostatın eksik alanlı `config` mesajına nasıl davrandığı henüz denenmedi.

### Çocuk kilidi uzaktan değiştirilemiyor (2026-12-10 denemesi)

Kilit yalnız termostatın menüsünden (P04) değişir; termostat değişikliği `{endpoint, childLock}` ile bildirir. `updates` ile denenen üç biçimin hiçbiri termostata ulaşmadı (P04 `0` kaldı, kilit bildirimi gelmedi):

- `{"childLock": true}`
- `{"combiSettings": {…güncel…}, "childLock": true}` (Cosa bulutunun `setCombiSettings` isteğindeki biçim)
- `{"combiSettings": {…güncel…, "childLock": true}}`

`config.endpoint` içinde sıcaklık ve mod alanlarının yanında `timeZone`, `timeZoneInfo`, `autoSleep`, `combiSettings` ve `openThermSettings` bulunur. Güncel saati taşıyan bir alan yoktur. MQTT üzerinden saat ayarlamak için denenen yöntemlerin hiçbiri sonuç vermedi.

## Kurulum modu

1. Wi-Fi bilgisi ESPTouch ile yayınlanır.
2. Cihaza `GET /configure?endpoint=<E>&apiUrl=https://<IP>` isteği gönderilir.

Cihaz 80 portunu yalnız kurulum modunda açar.

## Saat

`GET http://time.nuvia.com.tr/` isteğine gövdede `YYYY-MM-DDTHH:MM:SS.sssZ` biçiminde UTC zamanı döner (24 bayt, `Content-Type: text/html; charset=utf-8`, `Date` başlığı ile).

Sunucu (2026-12-08 yoklaması) Express'tir ve **her yola ve her `Host` başlığına** `GET`/`HEAD` için aynı yanıtı verir, `POST` için 404 döner. HTTPS (443) yanıt vermez. Cosa Local'in saat hizmeti bu davranışı birebir taklit eder. Cihazın gönderdiği ilk istek satırı HA günlüğüne `Cosa Local clock request: GET / (host clock)` biçiminde yazılır. İstek başka bir sunucu adına yapıldıysa `host other` görünür; sonraki farklı istekler yalnızca hata ayıklama günlüğüne yazılır.

### Havalandırma saati

Alıcıya gönderilen `rollbackAt` mutlak bir zamandır. Cosa v5 üzerinde saat farkı +22 saniyeyken, aşağıdaki düzeltme olmadan 15 dakikalık iki deneme yaklaşık 22–23 saniye erken bitti; düzeltmeyle fark [0,6 saniye](dogrulama.md#havalandırma) oldu. Buna karşılık alıcının geri gönderdiği iki zaman da Unix saniyesi cinsinden 128'in katıydı. Bu, düşük zaman çözünürlüğüyle uyumlu bir gözlem. Üretici yazılımının nasıl yuvarladığını ve internet engelinin saat farkına neden olup olmadığını bilmiyoruz.

Cosa Local, Home Assistant saatine seçilen süreyi ekler. Yalnızca komutu gönderirken bu bitişe cihaz saati eksi Home Assistant saati farkını ekler. Örneğin 15.25.23'te 15 dakika seçildiğinde panelin tahmini 15.40.23, +22 saniye ilerideki alıcıya gönderilen bitiş 15.40.45 olur. Fark yalnız `boot` kaynağından, aynı bağlantıda, en fazla altı saat önce ölçüldüyse ve mutlak değeri 60 saniyeyi geçmiyorsa kullanılır. Diğer durumlarda komut düzeltme yapılmadan gönderilir.

Ham `rollback_at` korunur. Panelin `ventilation_estimate` alanı yalnız onaylanan başlatmaya aittir. Oturum, mod veya zamanlayıcı değişince tahmin silinir. Tahmin dolunca otomatik durdurma komutu gönderilmez. Gerçek durum alıcının mod bildiriminden gelir.

### Saat sıçramaları (2026-12-07/08 gözlemi, `hasTime: boot`)

- HA saatine göre fark 7 Aralık'ta 26 s idi, 7 Aralık 18:48'deki yeniden bağlanışta 198 s oldu ve 16 saat boyunca, 9 yeniden bağlanışta 198-199 s'de sabit kaldı. Yani saat sürekli kaymıyor, arada bir kez basamak atlıyor.
- 8 Aralık'ta güncelleme denetimi aralığı bir kez 1800 s yerine 1973,7 s sürdü. Denetim zamanlayıcısı cihazın kendi duvar saatine göre çalıştığından bu, saatin o aralıkta yaklaşık 174 s geri alındığını gösterir. Bu da farkı yeniden yaklaşık 25 s'ye indirir. Saat, aralarında yaklaşık 173 s fark olan iki kaynak arasında gidip geliyor gibi görünüyor (biri muhtemelen termostat).
- Cosa Local bu aralığı izler ve sapmayı günlüğe `update check interval … s; device clock may have moved by …` olarak yazar. Zamanlayıcının duvar saatine bağlı olduğu kanıtlanmadığı için tahmin sensöre eklenmez. Bir sonraki yeniden bağlanışta gelen `time` değeri bu tahmini doğrular ya da çürütür.
