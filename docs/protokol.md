# Cihaz protokolü

Bu sayfa geliştiriciler içindir. Cosa v5'in (`KKU1_230V`, yazılım 3.4.0) yerel ağda konuştuğu dili anlatır. `<E>` uç nokta, `<R>` kontrol ünitesi, `<N>` termostat kimliğidir; her biri 24 onaltılık hanedir.

## Bağlantı

- MQTT 3.1.1, TLS 1.2, port 8883. Üreticinin sunucu adı `kiwi-iot.cosa.com.tr`.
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
| `/update/<E>` | `OTACheckUpdateState` | Gövdesiz. Bağlandıktan 300 saniye sonra, ardından her 1800 saniyede bir |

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

`config.endpoint` içinde sıcaklık ve mod alanlarının yanında `timeZone`, `timeZoneInfo`, `autoSleep`, `combiSettings` ve `openThermSettings` bulunur. Cihaz saatini MQTT üzerinden ayarlayan bir alan yoktur.

Çocuk kilidi uzaktan yazılamaz: cihaz `updates` içindeki `childLock` alanını dikkate almaz. Kilit yalnız termostatın menüsünden (P04) değişir.

## Komutlar ve onayları

- Haftalık program tek `updates` komutuyla, 672 dilimin tamamı olarak gönderilir.
- Bir komut, cihaz yeni değeri kendi bildiriminde yayınlayınca onaylanır. Onay gelmezse komut tekrarlanmaz.
- `config` cihazın son bildirdiği ayarları taşır. Onaylanmamış bir komuttan sonra bu ayarlar eski olabilir ve cihazın uyguladığı değişikliği geri alabilir. Bu yüzden komutun değiştirebileceği alanların adları, komut gönderilmeden önce son bildirilen ayarlarla birlikte diske yazılır (`state.json`, `unconfirmed`).
- Onaylanmamış komuttan sonraki bağlantıda Cosa Local cihazın kendi bildirimini en çok 3 saniye bekler, sonra `config` gönderir. Cihazın bu sürede bildirmediği alanlardan adı yazılı olanlar çıkarılır. Haftalık modda onaylanmamış bir programda etkin profil ve hedef sıcaklık da çıkarılır.
- Cihaz 15 saniye içinde tam durumunu bildirmezse ya da üç bağlantı üst üste koparsa `config` bir kez eksiksiz gönderilir. Bu durumda onaylanmamış değişiklik geri alınabilir; panel cihazın bildirdiği durumu gösterir.

## Kurulum modu

1. Wi-Fi bilgisi ESPTouch ile yayınlanır.
2. Cihaza `GET /configure?endpoint=<E>&apiUrl=https://<IP>` isteği gönderilir.

Cihaz 80 portunu yalnız kurulum modunda açar.

## Saat

Cihaz saatini `GET http://time.nuvia.com.tr/` isteğiyle alır. Yanıtın gövdesi `YYYY-MM-DDTHH:MM:SS.sssZ` biçiminde UTC zamandır (24 bayt, `Content-Type: text/html; charset=utf-8`, `Date` başlığı ile). Sunucu her yola ve her `Host` başlığına `GET`/`HEAD` için aynı yanıtı, `POST` için 404 verir; HTTPS yoktur. Cosa Local'in saat hizmeti aynı davranır ve ilk isteği günlüğe `Cosa Local clock request: GET / (host clock)` biçiminde yazar. İstek başka bir sunucu adına yapıldıysa `host other` görünür.

Cihazın saati çalışırken birkaç dakikalık basamaklar hâlinde değişebilir. Cihaz saatini yalnız bağlanışta bildirir; Cosa Local arada 1800 saniyelik güncelleme denetiminin gecikmesini izler ve sapmayı günlüğe `update check interval … s; device clock may have moved by …` olarak yazar. Bu bir tahmindir, sensöre eklenmez.

### Havalandırma saati

Cihaza gönderilen `rollbackAt` mutlak bir zamandır ve cihazın kendi saatine göre dolar. Cosa Local seçilen süreyi Home Assistant saatine ekler, komutu gönderirken cihaz saati ile Home Assistant saati arasındaki farkı da ekler. Örneğin 15.25.23'te 15 dakika seçildiğinde panel bitişi 15.40.23 olarak gösterir; saati 22 saniye ileride olan cihaza 15.40.45 gönderilir.

Fark yalnız `boot` kaynağından, aynı bağlantıda, en fazla altı saat önce ölçüldüyse ve 60 saniyeyi geçmiyorsa kullanılır. Süre dolunca durdurma komutu gönderilmez; gerçek durum cihazın bildiriminden gelir.
