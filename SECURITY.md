# Güvenlik

Cosa Local ev ağınızda bir MQTT/TLS sunucusu (8883), isteğe bağlı olarak DNS (53) ve saat (80) hizmeti çalıştırır. Güvenlik açığı bulduğunuzu düşünüyorsanız **herkese açık issue açmayın**. Önce GitHub'ın özel güvenlik bildirimini kullanın: bu depoda **Security → Report a vulnerability**. Özel bildirim kapalıysa bir issue açıp yalnız "güvenlik bildirimi var, özel iletişim istiyorum" yazın, ayrıntı yazmayın.

Bildirirken:

- Etkilenen sürüm ve nasıl yeniden üretileceği.
- Etki: kimin ne yapabildiği (ör. ağdaki başka bir cihaz oturum düşürebiliyor).
- Günlükte varsa tanılama dosyası. Seri numarası, MAC adresi, kimlikler ve Wi-Fi bilgisini silin.

Elinizden geldiğince birkaç gün içinde yanıt verilir. Bu kişisel bir projedir; süre taahhüdü yoktur.

## Bilinen ve belgelenmiş sınırlar

- Wi-Fi kurulumunda ESPTouch parolayı şifrelemeden iletir; kurulum sırasında havayı dinleyen biri parolayı çözebilir ([kurulum](docs/kurulum.md)).
- Cihaz kendinden imzalı sertifikayı kabul eder. Bu yüzden eşleştirme penceresi 10 dakika açıktır ve yalnız tanımlı cihaz adresinden kabul edilir.
- Başlangıç dosyası (`cosa_bootstrap.json`) cihaz kimliğinizi ve konumunuzu içerir. Paylaşmayın; kurulumdan sonra silin.
