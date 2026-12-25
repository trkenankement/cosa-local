# Güvenlik

Güvenlik açığı bulduğunuzu düşünüyorsanız depodaki [özel güvenlik bildirimi](https://github.com/trkenankement/cosa-local/security/advisories/new) yolunu kullanın. Özel bildirim kapalıysa herkese açık bir issue'da yalnızca özel iletişim isteyin. Teknik ayrıntıları, günlükleri ve yeniden üretim adımlarını herkese açık paylaşmayın.

Bildirirken:

- Etkilenen sürüm ve nasıl yeniden üretileceği.
- Etki: kimin ne yapabildiği (ör. ağdaki başka bir cihaz oturum düşürebiliyor).
- Gerekirse ilgili tanılama alanları ve kısa günlük alıntısı. Seri numarası, ağ adresi, kimlik, parola, erişim anahtarı, Wi-Fi ve ev bilgilerini çıkarın. Tam yedek, kurulum dosyası veya özel anahtar göndermeyin.

Elinizden geldiğince birkaç gün içinde yanıt verilir. Bu kişisel bir projedir; süre taahhüdü yoktur.

## Bilinen ve belgelenmiş sınırlar

- **Yerel ağ.** Cosa Local MQTT/TLS için TCP 8883'ü, isteğe bağlı yerel DNS için 53'ü ve saat hizmeti için TCP 80'i kullanır. Bu hizmetleri yönlendiriciden internete açmayın. Uzaktan erişim gerekiyorsa Cosa portlarını açmak yerine [Home Assistant'ın desteklediği uzak erişim yöntemlerini](https://www.home-assistant.io/docs/configuration/remote/) kullanın.
- **İlk bağlantı.** Cihaz kendinden imzalı MQTT/TLS sertifikasını kabul eder. Eşleştirme 10 dakikalık bir pencereyle sınırlıdır. Cihaz IP'si belirlenmişse kabul o adresle sınırlanır. Kurulumu yalnız güvenilir bir yerel ağda ve cihaz bağlanmaya hazırken açın.
- **Cihaz girişi.** MQTT parolası diske yazılmaz. 2.0.1 ve sonrasında cihaz kaydı, rastgele tuzla güçlendirilmiş bir PBKDF2 doğrulayıcısı saklar. Eski doğrulayıcı yeni sürümün ilk açılışında kaldırılır ve cihaz bir kez yeniden eşleştirilir. Bu tarihten önce alınmış yedekler eski kaydı içerebilir.
- **Wi-Fi kurulumu.** ESPTouch kablosuz yayındaki Wi-Fi parolasını şifrelemez. Kurulum uyarıları [kurulum rehberinde](docs/kurulum.md) yer alır.
- **Tarayıcı bağlantısı.** Cosa'nın MQTT/TLS bağlantısı, tarayıcı ile Home Assistant arasındaki HTTP trafiğini şifrelemez. Web arayüzünün HTTPS ayarı Home Assistant'a aittir. [Home Assistant HTTP ve TLS ayarları](https://www.home-assistant.io/integrations/http/)
- **Özel dosyalar.** `cosa_bootstrap.json`, cihaz kayıtları, özel anahtarlar ve yedekler kişisel veya kimlik doğrulama bilgileri içerebilir. Bunları paylaşmayın. Başlangıç dosyasını kurulumdan sonra Home Assistant'ın gösterdiği Onarım üzerinden kaldırın.
