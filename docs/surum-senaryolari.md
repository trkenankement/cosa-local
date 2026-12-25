# Cosa Local sürüm kabul senaryoları

Her sürümde önce beklenen davranışı belirleyin. Bir değişiklik birden fazla satırı etkiliyorsa birlikte sınayın. Birim testlerinde zaman ve cihaz yanıtları taklit edilir. Home Assistant testlerinde gerçek kayıt katmanı, panel testlerinde Chromium kullanılır.

| Kimlik | Koşullar ve geçişler | Beklenen sonuç |
|---|---|---|
| A1 | İlk kurulum, eksik dosya, geçerli sabit veya otomatik mod, eski sürüm | İlk kurulum ile okuma hatası ayrılır. Kayıtlı tercih korunur. |
| A2 | Bozuk mod, okunamayan dosya, geri yüklenemeyen seçim, yeniden başlatma | Belirsiz durumda otomatik çıkış kapalı kalır. Kullanıcının açık seçimiyle yeniden etkinleşir. |
| A3 | Otomatik çıkış, yeniden yükleme, eski geri bildirim, saat düzeltmesi | İki komut arasında en az 600 saniye geçer. Başarısız komut hemen tekrarlanmaz. |
| A4 | Radyatör ve yerden ısıtma, farklı alt ve üst sınırlar, yanlış birim, kendi varlığı, çevrim dışı çıkış | Uyuşmayan aralıkta yazılmaz. Öneri yapılandırma sınırında kalır. Mevcut gerçek değer ayrı gösterilir. |
| A5 | Açık pencere, havalandırma, sabit mod, eksik cihaz verisi, bağlantının dönüşü | Engelleyici durum boyunca otomatik komut yoktur. |
| B1 | Sürekli, seyrek, kesintili ve eski dış hava verisi | Düşürme için en az 72 saatlik temsil ve 24 saatlik sürekli ihtiyaç gerekir. Uzun boşluk kanıt sayılmaz. |
| B2 | Hava verisi yokken manuel sıcaklık veya mod değişikliği | Son hesap eski olarak işaretlenir. Güncel kullanıcı ayarı eski hesapla değiştirilmez. |
| B3 | Dış kayıt açma, kapatma, yeniden açma, normal kapanış | Kapalı dönemin ölçümleri kalıcı ortalamalara sızmaz. |
| C1 | İlk açılışta 8 gün veya 400 gün ileri saat, düzeltmeden önce kapanış | Şüpheli saatte eski dosya korunur. Doğrulamadan önce budama yapılmaz. |
| C2 | Geç açılan saat eşitlemesi, geride açılış, dolu saklama aralığı ve ileri düzeltme | Saat düzelince veya kullanıcı tarihi doğrulayınca toplama devam eder. Eski kayıtlar sonsuza kadar toplamayı engellemez. |
| C3 | Küçük geri düzeltme, ileri sıçrama ve geri dönüş, gece yarısı, ay ve yıl sınırları | Çift sayım ve boşlukları doldurma yoktur. Geçerli geçmiş korunur. |
| C4 | 365 günlük akış, 7/30/90/180 gün ve sınırsız saklama, eski dosya biçimi, bozuk satır | Süreler tutarlıdır. Sadece saklama sınırını geçen veya geçersiz satırlar elenir. |
| C5 | 15/30/60/120 dakika kayıt, bekleyen yazma, silme, kapanış | Periyodik yazma istekleri sınırlıdır. Silinen geçmiş geri gelmez. |
| C6 | Bir ayın kaydında okunamayan satır, yeniden başlatma | Yalnız o saat atlanır ve kayıttan temizlenir. Ayın diğer saatleri ve öteki aylar kalır. |
| D1 | Manuel seçim, program, istasyon, koruma açma ve kapatma, tekrarlı yeniden başlatma | Yalnızca geçerli son manuel tercih geri gelir. |
| D2 | Rastgele haftalık program, gece ve hafta geçişleri, birden çok kaçırılan geçiş, başarısız yazma | Geçiş yoksa manuel seçim korunur. Geçiş varsa yalnız güncel hedef uygulanır. |
| E1 | Bağlantı yenileme, geciken yanıt, kullanıcı veya cihaz değişikliği | Eski yanıt yeni ekranı değiştirmez. Taslak yalnız aynı yetkili kullanıcı ve cihaz için korunur. |
| E2 | Program çakışması, istatistik silme, CSV, tarih aralığı, son müdahale | Çakışma onaysız yazılmaz. Silme sonrası eski veri gösterilmez. |
| F1 | Kurulum, eşleştirme, oturum kaybı, yetkisiz panel isteği, kaldırma | Kimlik ve oturum denetimleri korunur. Kaldırılan aygıtın kayıtları yeniden oluşmaz. |
| F3 | 1.0 öncesinde elle onaylanmış kayıtla açılış | Kayıt açılmaz, nedeni ve çözümü yazar. Bağlantı kabul edilmez; diğer kayıtlar çalışır. |
| F2 | Sürüm, değişiklik günlüğü, çeviri, Marketplace, Hassfest | Manifest sürümü ve sürüm notları eşleşir. Marketplace ve Hassfest kontrolleri geçer. Sürüm etiketi doğrulanan ana dal commit'ini gösterir. |
| G1 | Salt okunur depolama, dolu disk, hatalı seçim sonrası yeniden yükleme | Yazma geri okunamazsa uyarı oluşur. Kayıt hatası sürerken otomatik çıkış başlamaz. |
| G2 | Dış sensör, ısıtma tipi veya çıkış değişimi | Eski öneri geçersizleşir. Çıkış, cihaz adımına ve ortak sınırlara uyar. |
| G3 | Saat 8 veya 400 gün ileri, 5 dakikadan uzun bekleme | Tarih doğrulanana veya saat düzelene dek yeni örnekler bellekte tutulur. |
| G4 | Komut beklerken denetim kapanması, cihaz değişimi veya PID güncellemesi | Geçersiz komut cihaza gönderilmez. |
| G5 | Son manuel seçimin ardından zamanlayıcı çalışmadan kapanış | Geçerli profil kaydedilir veya program moduna dönüldüyse temizlenir. |
| G6 | Başka ölçüm değişmeden ısıtma açılması/kapanması, saat kaynağı veya farkının değişmesi | HA varlıkları yeni durumu alır. Aynı veri tekrarında gereksiz bildirim yoktur. |
| G7 | Hava durumu `unknown` veya `unavailable`, attributes içinde önceki sıcaklık | Önceki değer cihaz yanıtına veya öneriye güncel veri olarak girmez. |
| G8 | CSV öncesi dönem/cihaz değişimi, geciken yanıt, yenileme ve sorgu hatası | Yalnız seçili sorgunun sonucu indirilir. Okuma sürerken indirme kapalıdır; başarısız okumada eski dönem indirilemez. |
| G9 | MQTT kapanış hatası/iptali veya yerel servis kapanış hatası | Kalan servis temizliği ve son cihaz kaydı denenir; hata çağırana iletilir. |
| G10 | Yavaş cihaz kaydı sürerken yeni ölçüm ve kapanış | Yeni durum kaybolmaz; devam eden eski yazma son kayıttan önce tamamlanır. |
| E3 | Programda fareyle dilim seçimi ardından ok tuşu ve boşluk | Klavye odağı seçilen dilime taşınır; kaydetmeden cihaza yazılmaz. |

## Yayın kapsamı

Yerel otomasyon ve GitHub Actions sonuçlarını fiziksel doğrulamadan ayrı değerlendirin. Gerçek elektrik kesintisi, SD kartın fiziksel yazma sayısı, kombi geri bildirimi ve üretici yazılımı farklılıkları donanım gerektirir. Matris tüm donanım ve ağ koşullarını kanıtlamaz.
