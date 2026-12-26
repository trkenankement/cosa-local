# Sürüm notları

0.13.6, 0.13.13 ve 1.2.1 ayrı sürümler olarak yayımlanmadı.

## 2.0.1

Güncelledikten sonra bir şey yapmanız gerekmez. Termostat kendiliğinden bağlanır; program, ayarlar ve istatistikler aynen kalır.

- **Daha güçlü saklama**: Termostatın giriş parolası hiçbir zaman saklanmaz, yalnız ondan üretilen bir doğrulama kaydı tutulur. Bu kayıt artık kırılması çok daha zor bir yöntemle (rastgele tuz, 600.000 yinelemeli PBKDF2) üretilir. Var olan kayıt, termostat ilk bağlandığında yenilenir.
- **Geri dönüş**: 2.0.0 ya da 1.x sürümüne dönerseniz termostat orada yeniden eşleşir. Cosa'nın IP adresi kayıtlıysa bu kendiliğinden olur; değilse **Yapılandır → Cosa'nın bağlanmasına izin ver** adımını bir kez yapın.

## 2.0.0

Sadeleşme ve sağlamlık sürümü. Panelin görünümü, düğmeleri ve ayarları aynıdır; güncelledikten sonra bir şey yapmanız gerekmez.

- **1.0 öncesinin kayıtları kaldırıldı**: 1.0'dan önce elle onaylanarak eklenmiş bir kayıt artık açılmaz; Home Assistant kaydı silip Cosa'yı yeniden eklemenizi söyler. 1.0 ve sonrasında eklenen kayıtlar etkilenmez.
- **Daha sade**: Artık kullanılmayan bağlantı yolu ve eski panel sürümleri için duran artıklar çıkarıldı.
- **Hata durumları denendi**: Dolu ya da bozuk disk, yarım kalan kapanış, kopan ağ, hasarlı kayıt gibi onlarca durum ilk kez otomatik olarak sınanıyor. Testler kodun %97'sine uğruyor.
- **İstatistik**: Okunamayan tek bir saat artık yalnız atlanmaz, ayının kaydından da temizlenir. Diğer saatler aynen kalır.
- **Örnekler**: Evde kimse yokken, iki saat daha ısıtmak, açık kalan pencere ve kopan bağlantı için [hazır otomasyonlar](https://github.com/trkenankement/cosa-local/blob/main/docs/ornekler.md).
- **Belgeler**: Programı Home Assistant yürütürken kapalı geçen sürede kaçan program geçişi açılışta uygulanır; belgeler tersini söylüyordu.
- Home Assistant 2026.12.0 ve 2026.12.3 ile denendi. Kayıtların biçimi değişmedi, gerekirse 1.3.4'e dönebilirsiniz.

## 1.3.4

- **Biten günler bir daha yazılmaz**: Önceki sürüm, her 15 dakikada bütün geçmişi baştan yazıyordu. Artık her ay kendi dosyasında durur, biten ay bir daha yazılmaz. 15 dakikada yalnız son bir iki günün küçük dosyası yenilenir. Eski kayıtlarınız ilk çalışmada kendiliğinden taşınır.
- **Saklama sınırı kalktı**: Varsayılan artık sınırsız. Daha kısa bir süre seçtiyseniz (7–180 gün) seçiminiz değişmez.
- **Bu yıl**: İstatistikteki yeni dönem, bu yılı geçen yılla ay ay karşılaştırır: günde ortalama ısıtma, dış sıcaklık ve oda.
- **Daha az düğme**: "Bu ay" ve "Geçen ay" kalktı. İstediğiniz ayı **Tarih seç** ile açabilirsiniz.
- **Tarih seç** artık bir seferde 3 yılı gösterebilir.
- 1.3.3 ve öncesine dönerseniz ayların dosyaları durur, ama o sürüm yalnız son bir iki günü gösterir. Yeniden yükseltince hepsi geri gelir.
- **Konfor**: Ev ısıtma olmadan hedefin üstünde kalınca konfor artık düşmez. Konfor, odanın yeterince sıcak olduğu süredir: hedefte, üstünde ya da seçtiğiniz fark kadar altında. Hedeften sıcak geçen süre ayrıca yazar. Eski kayıtlar da yeni hesapla gösterilir.
- **Verim ve tasarruf**: Neredeyse hiç ısıtma gerekmeyen dönemde tahmin gösterilmez. Kendiliğinden sıcak kalan oda, programın kazancını artık eksiye düşürmez.
- **Petek suyu önerisi**: Hedefi yarım saatten kısa süre yükseltmek, haftalık öneriyi artık yükseltmez. Daha önce kaydedilmiş kısa yükseltmelerin etkisi en geç bir haftada geçer.
- **Çevrim süresi**: Gece yarısını biraz geçen ısıtma, o günün ya da ayın ortalama çevrim süresini artık gizlemez.
- **Geçen yılla karşılaştırma**: Gaz ve ısıtma karşılaştırması bir yıl önceki ayı artık gerçekten kullanabilir. Karşılaştırılan dönemler farklı yıllardaysa yıl da yazar.
- **Yaz günleri**: Isıtma gerekmeyen günler tasarruf yüzdesini, soğuğun bedelini ve havanın etkisini artık bozmaz. Sonucu bilinen bir sanal evde yapılan [denetim](docs/dogrulama.md#hesapların-denetimi).
- Home Assistant'ın saati geri alınırsa petek suyu öğrenmesi en fazla üç saat bekler.

## 1.3.3

- Home Assistant kapanırken veya bağlantı kesilirken son geçerli ölçüme kadar geçen süre artık kaybolmaz. Önceki sürüm sabit durumlarda kesinti başına yaklaşık bir dakikaya kadar eksik sayabiliyordu. Geçmiş kayıtlar değiştirilmez ve bağlantısız süreye tahmini ısıtma eklenmez.
- Panel, 1 °C tasarruf hesabının oda sıcaklığına ve ısı ihtiyacına ait olduğunu örnekle açıklar.

## 1.3.2

- Az sayıda veya eksik çevrimden dönem geneline kayıp tahmini yapılmaz. Tahmini aç/kapa kaybı yüzde puan olarak gösterilir.
- Peteklerin verebildiği ısıdan dönüş sıcaklığı hesaplanır. Yoğuşma göstergesi ve verim hesabı aynı baca gazı modelini kullanır. Su buharının ısı dengesi düzeltildi.
- Öğrenme ve petek suyu yeterlilik hesabında ölçümler geçen süreye göre ağırlıklandırılır. Bağlantı boşluğu ilk ısınma beklemesini kısaltmaz.
- Sayaçta henüz bitmeyen günün tüketimi ve maliyeti dışarıda bırakılır. Sıcak su payı bilinmiyorsa hava etkisi ve soğuğun bedeli gösterilmez. Açıklanamayan fark kullanıcıya atfedilmez.
- Soğuma hesabı önceki saatin de yeterince kayıtlı olmasını gerektirir. Program hedefi değişecekse ısınma saati gösterilmez. Başka güne taşan tahminlere tarih eklenir.

## 1.3.1

- Havalandırma sırasında kart ve termostat penceresi artık program satırında “Havalandırma” yazar. Önceki profilin elle seçildiğini veya haftalık programın o anda çalıştığını göstermez.
- Panel ve termostat penceresi tahmini bitişi saniyesiyle gösterir. Örneğin 17:21:59 tahmini artık 17:21 olarak görünmez.

## 1.3.0

Isı karnesi, gaz ve faturalar, termostat penceresi ve ana ekran kartı. Bu sürüm ayrıca 1.2.1 için hazırlanan havalandırma saati düzeltmesini içerir.

### İstatistik

- **Evinizin ısı karnesi**: ısıtma kapalıyken evin ne kadar soğuduğu, 1 °C'yi ne kadar sürede ısındığı ve soğuk havanın günde ne kadar gaz istediği. Yeterli kayıt yoksa sayı yerine neyin eksik olduğu yazar. [Nasıl hesaplanır?](docs/isi-karnesi.md)
- **Bugün ev kaçta ısınır?** Haftalık programdaki sıradaki ısıtmayla evin yaklaşık kaçta hedefe varacağı yazar. Yalnız bilgidir, termostata komut gitmez.
- **Gaz ve faturalar**: Home Assistant'ın Enerji sayfasındaki faturalar ya da sayaç okunur; yeniden yazmak gerekmez. Hangi birimle tutuyorsanız (m³, kWh ya da başkası) o birimle gösterilir. Kaynak **Yapılandır → Gaz ve faturalar** bölümünden seçilir; tek kaynak varsa kendiliğinden kullanılır.
- **Önceki döneme göre karşılaştırma**: farkın ne kadarı havadan, ne kadarı sizin kullanımınızdan geliyor, ayrı yazar. Gaz verisi yoksa ısıtma süresi karşılaştırılır.
- **Petek suyu tasarrufu düzeltildi**: elle ayarlanan kombide dönüş suyu artık petek yasasıyla hesaplanıyor. Örnek bir evde 60 → 50 °C'nin kazancı 0-10 °C havada 0,5-2,4 puan fazla, 14 °C'de 0,4 puan az gösteriliyordu.

### Ana ekran

- **Termostata dokununca açılan pencere** artık Cosa Local'in tasarımıyla gelir: aynı kadran, bugünün programı, profiller ve havalandırma. Kendi kartınızdan ya da başka bir yerden açmanız fark etmez. Güncellemeden sonra pencere boş görünürse sayfayı yenileyin.
- Panolara eklenebilen **Cosa Local** kartı: bugünün programı, sıradaki değişim, + ve −, tek dokunuşla Program / Evde / Uyku / Dışarıda ve havalandırma. Büyük ve küçük boyu var. Ayrıca bir şey kurmak gerekmez. [Nasıl eklenir?](docs/kullanim.md#ana-ekran-kartı)

### Havalandırma

- **Gerçek cihaz testi** — Cosa v5'te 15 dakikalık havalandırma 14 dakika 59,4 saniyede kendiliğinden bitti. Termostat haftalık programa döndü. [Ölçüm kaydı](docs/dogrulama.md#v130)

- **Havalandırma süresi** — Cihazın saati ilerideyse havalandırma erken bitebiliyordu. Cosa Local artık bu bağlantıda son altı saat içinde ölçülen, en fazla 60 saniyelik `boot` saat farkını bitiş komutuna yansıtır. Cihazın saatini veya haftalık programını değiştirmez.
- **Panel** — Cihazın geri bildirdiği saat iki denemede de gerçek bitişten bir dakikadan fazla ilerideydi. Panel artık Home Assistant'tan başlatılan ve cihazın onayladığı havalandırmanın tahmini bitişini gösterir. Bağlantı yenilendiyse veya tahmin geçtiyse yalnızca durum gösterilir. Bitişi cihazın mod değişikliği doğrular.

## 1.2.0

Yeni panel ve yeni kurulum akışı. Bu sürüm `1.2.0b1` deneme sürümündeki tüm değişiklikleri içerir.

### Gerçek cihaz testi (25 Aralık 2026)

- Home Assistant 2026.12.3 üzerinde 1.1.0'dan 1.2.0'a güncelledik. Cosa v5 (yazılım 3.4.0) yeniden bağlandı. Yedi günlük program ve dört profil sıcaklığı korundu.
- Hedefi 17 °C'den 23 °C'ye yükselttiğimizde ısıtma talebi başladı. Haftalık programa döndüğümüzde hedef 17 °C'ye indi ve talep sona erdi. Home Assistant 15,8 saniyelik talebi kaydetti. Kombinin alev alıp almadığı bağımsız olarak ölçülmedi. [Doğrulama kaydı](docs/dogrulama.md#v120)
- Haftalık programın tamamını tek komutla kaydettik. Cosa v5 iki farklı gündeki değişikliği birlikte onayladı. Eski programı geri yüklediğimizde 672 zaman diliminin tamamı yedekle eşleşti.
- Etkin dilim dahil bir günlük ve yedi günlük program değişiklikleri ile etkin gün dışındaki beş günlük değişiklik onaylandı. Her denemeden sonra 672 dilimin tamamı yedekle eşleşti.
- 15 dakikaya ayarlanan havalandırma kendiliğinden sona erdi. Bu denemede Home Assistant 14 dakika 37 saniye ölçtü. Bitiş, cihazın bildirdiği saatten 2 dakika 4 saniye önce gerçekleşti.

### Panel

- **Yeni görünüm**: dört sekme de telefon ve bilgisayar için yeniden tasarlandı. Yazılar okunaklı, düğmeler parmakla rahat basılacak boyda; açık ve koyu tema, büyük yazı boyu ve yalnız klavyeyle kullanım denendi.
- **Genel**: oda ve hedef sıcaklık tek kadranda, kadran sürüklenebilir. Haftalık program mı çalışıyor, elle mi seçildi, hemen görünür. Pencere açıksa ya da termostata ulaşılamıyorsa nedeni ve yapılacak şey yazar.
- **Program**: telefonda güne ve saat aralığına dokunarak düzenlenir. Kendi haftalık programınızı şablon olarak saklayabilirsiniz. Aynı saat hem panelde hem termostatta değiştiyse hangisinin kalacağını siz seçersiniz.
- **İstatistik**: günlük ısıtma süresi, grafik ve tablo. Devam eden gün ve ay, önceki dönemin aynı kısmıyla karşılaştırılır. Konfor sınırı seçilebilir. CSV dosyası Türkçe Excel'de doğru açılır.
- **Cihaz**: günlük ayarlar üstte, teknik bilgiler kapalı bir bölümde. Kombi önerisi neden yoksa nedeni yazar.
- **Mesajlar**: başarı bilgisi kısa süre görünüp kaybolur; hata, neyin neden olmadığını söyler. "Yeniden dene" yalnız termostata hiçbir şey gitmediği kesinse çıkar.
- Panel son kullanılan cihazı, sekmeyi, dönemi ve sıcaklık adımını hatırlar.

### Termostat

- **Program tek adımda kaydedilir**: haftanın tamamı bir komutla gider; yarım kayıt kalmaz. O an çalışan saat dilimi de değiştirilebilir.
- **Aynı anda gelen Home Assistant komutları sırayla uygulanır**: + düğmesine art arda basmak ya da birkaç ayarı birden değiştiren bir sahne eksiksiz çalışır; program kaydı sürerken gelen komut da bekler. Arada termostat başka bir yerden değiştirilirse bekleyen komut gönderilmez.
- **"Özel" programda kullanılsa da sıcaklık ayarlanır**: o an çalışan profilin sıcaklığı değişir.
- **Onay gelmezse ekran açıklar**: "Termostattan doğrula" düğmesi gerçek durumu yeniden okur. Komut kendiliğinden tekrarlanmaz; onayı kaybolan bir değişiklik yeniden bağlanınca geri alınmaz.
- **"Haftalık programı Home Assistant yürütsün" açılınca** o anki saat dilimi hemen uygulanır; elle seçimden sonra "Haftalık program" sizi hemen programa döndürür.
- **Home Assistant kapalıyken kaçan program geçişi açılışta yapılır**: "Haftalık programı Home Assistant yürütsün" açıkken yeniden başlatma program saatine denk gelirse termostat sonraki geçişe kadar eski profilde kalıyordu. Elle yapılan seçim yine sonraki geçişe kadar korunur.
- Tek bir hatalı oda ya da nem ölçümü ısıtma düğmelerini kapatmaz.

### Kurulum ve Home Assistant

- **Kurulum tek pencerede**: kayıt, Wi-Fi bilgileri ve "Cosa bağlandı" onayı art arda gelir. Pencereyi kapatmak bağlanma iznini de kapatır.
- Ayar, onarım ve hata metinleri sadeleşti; Türkçe ve İngilizce aynı şeyi söyler. Hata, ilgili alanın yanında çıkar.
- Havalandırma termostat kartında görünür. Isıtma sensörü "Açık / Kapalı" yazar. Varlıkların kendi simgeleri var.
- Birden çok Cosa ayrı adlarla görünür. Cihaz adı artık kaydın adıdır; kaydı yeniden adlandırdıysanız cihazda o ad görünür.
- Home Assistant bir günden uzun kapalı kaldıktan sonra istatistik kaydı devam eder.
- **Önerilen petek suyu sıcaklığı** sensörü panelin önerdiği değeri gösterir. Kombi elle ayarlanıyorsa bu, günlerce yeten yuvarlak değerdir; o an için hesaplanan sıcaklık artık sensörün `calculated` özniteliğindedir. Bu sensörü otomasyonda kullanıyorsanız kontrol edin.
- **Simülasyon** ısınan, soğuyan ve programı izleyen bir ev gösterir; geçmişi örnek veridir.

### Kod

- Panel küçük dosyalara ayrıldı, kullanılmayan kod silindi, bütün Python kodu tek biçimde. Termostata giden mesajlar 1.1.0 ile karşılaştırılarak denendi.
- Gerçek Home Assistant ve sentetik termostatla çalışan uçtan uca testler depoda (`tests/e2e`).

## 1.1.0

- Entegrasyon kapanırken MQTT bağlantısı hata verse veya iptal edilse de yerel DNS/saat servisleri kapatılır ve son cihaz durumu kaydedilir. Yerel servis kapanışındaki hata da son kaydı engellemez.
- Yavaş disk kaydı sırasında gelen yeni cihaz durumu bir sonraki yazmaya alınır. Kapanış, devam eden eski yazmayı bekleyip son durumu ardından kaydeder; eski kayıt son durumu ezmez.
- Haftalık programda fareyle seçilen dilim klavye odağını alır; ok tuşları ve boşlukla seçime devam edilir.
- Panelin yönetici gereksinimi ve isteğe bağlı bilgisayar Wi-Fi aracı için eşleştirme adımları rehberlerde tamamlandı. Geliştirme/test yönergeleri CI ile eşleştirildi.
- Kapanış, kayıt yarışı ve fareden klavyeye geçiş için regresyon testleri eklendi. Mobil ve masaüstü panel kabul kontrolleri yenilendi.

## 1.0.2

- README'ler, kurulum rehberi, sürüm notları ve görünen paket doğrulama adları Marketplace terimleriyle güncellendi.
- Tasarruf tahmininin başlangıç koşulu belgelerde kodla eşleştirildi: en az 12 saat dış sıcaklık kaydı; 72 saatten azında ön tahmin.
- Dış sıcaklık kaynağının menü yolu, kurulumda yeniden başlatma açıklaması, port çakışması açıklaması ve güncelleme bilgileri düzeltildi. Termostat kontrol davranışı değişmedi.

## 1.0.1

- **Isıtma ve saat varlıkları güncel kalır**: yalnız ısıtma talebi, cihazın saat kaynağı veya saat farkı değiştiğinde de Home Assistant varlıklarına bildirim yapılır; başka bir sıcaklık ölçümünü beklemez.
- **Kullanılamayan dış sıcaklık gönderilmez**: `unknown` ve `unavailable` hava durumu varlıklarındaki eski sıcaklık alanları, cihaz yanıtında da öneri hesabında da yok sayılır.
- **CSV seçili döneme aittir**: dönem veya cihaz değiştiğinde önceki istatistik yeni dönem gibi gösterilmez. Yeni kayıtlar okunurken dışa aktarma kapalıdır; sorgu başarısızsa eski dönem indirilemez.
- HA Core testleri minimum desteklenen `2026.12.0` ve gereksinim dosyasında sabitlenen sürüm için ayrı çalışır. Pip test bağımlılıkları haftalık Dependabot denetimine alındı; hata şablonundaki sürüm ve Marketplace bilgileri güncellendi.

- **Kurulum Marketplace'ten**: README ve kurulum rehberi **Ayarlar → Marketplace** üzerinden eklemeyi ve **Ayarlar → Güncellemeler** üzerinden güncellemeyi anlatır.
- **Dış sıcaklık kaynağı her yerde aynı**: seçili bir kaynak yoksa cihazın hava durumu yanıtı da petek suyu önerisi gibi yalnız tek bir hava durumu varlığı olduğunda onu kullanır. Birden çok hava durumu varlığı varsa ve kaynak seçilmemişse cihaza dış sıcaklık gönderilmez; **Yapılandır → Dış sıcaklık kaynağı** altında birini seçin.
- **Dinleyici durursa haber verilir**: yerel MQTT sunucusu beklenmeyen bir ağ hatasıyla durursa entegrasyon kendini bir kez yeniden yükler. Kısa sürede yine durursa Onarımlar'da bildirim çıkar.
- **Dosyasız kurulumda sürüm bilgisi**: Home Assistant'ın cihaz bilgisi ve tanılama dökümü artık uydurulmuş `3.4.0` göstermez; termostatın yazılım sürümü cihazın kendi bildiriminden öğrenilir. Alıcının sürümü ve donanımı bu kurulumda bilinmediği için boş kalır.
- **Dosya izinleri onarılabilir**: özel dosyalar sağlam ama başka bir kullanıcıya ait ya da başkalarınca okunabilir durumdaysa (ör. yedek başka kullanıcıyla geri yüklendiğinde) kayıt artık "bozuk" denip bırakılmaz; Onarımlar'daki bildirim dosyaların sahibini ve izinlerini düzeltir, içeriğe dokunmaz.
- İstatistik dosyası da diğer depolar gibi elektrik kesintisine dayanıklı (`atomic_writes`) yazılır.
- Testler: Home Assistant testleri `habluetooth` 10 sürümüyle kırıldığı için `habluetooth==7.2.1` sabitlendi.

## 1.0.0

İlk kararlı sürüm. Doğrulanan cihaz: Cosa v5, `KKU1_230V`, yazılım 3.4.0 ([doğrulama kaydı](docs/dogrulama.md)).

- **Dosyasız kurulum**: yeni ya da sıfırlanmış Cosa için Home Assistant cihaz kimliklerini kendisi üretir, termostatın MAC ve seri numarasını ilk bağlantıda cihazdan öğrenir. Cosa hesabı, konum ya da başlangıç dosyası gerekmez (dosyayla kurulum isteğe bağlı olarak durur). 20 Aralık 2026'da gerçek cihazda doğrulandı.
- **Dış sıcaklık kaynağı ayrı adım**: **Yapılandır → Dış sıcaklık kaynağı** altında kendi sıcaklık sensörünüzü ya da bir hava durumu entegrasyonunu (ör. Met.no) seçersiniz; seçim **Yapılandır**'dan değiştirilir.
- **Tek dış sıcaklık okuması**: cihazın hava durumu yanıtı, petek suyu önerisi, istatistikler ve verimlilik tahmini aynı kaynağı aynı birim dönüşümü ve geçerlilik aralığıyla (-50 ile 45 °C) okur. Bilinmeyen birimli bir sensör cihaz yanıtında artık hata vermez, yok sayılır.
- **Kombiye yazma kuralı belgelendi**: [docs/otomatik-yazma.md](docs/otomatik-yazma.md) ne zaman, ne sıklıkta ve hangi koşullarda yazıldığını tek yerde anlatır. Davranış değişmedi.
- **Doğrulama kaydı** ([docs/dogrulama.md](docs/dogrulama.md)): gerçek cihazda doğrulananlar, doğrulanmayanlar ve desteklenmeyenler. Çocuk kilidi yalnız okunur; uzaktan yazma denendi ve desteklenmiyor.
- README'den "deneysel, yalnız deneyimli kullanıcılar" uyarısı kalktı; resmî olmayan proje bildirimi, bilinen sınırlar, `SECURITY.md` ve `CONTRIBUTING.md` eklendi.
- 0.14.5'teki değişiklikleri içerir.

## 0.14.5

- Oturum veya denetim ayarı değişirse bekleyen komutlar gönderilmez. Panel, eski PID ayarlarını ve geçersiz sıcaklık önerilerini uygulamaz.
- Petek suyu modu ve manuel profil kaydı yazıldıktan sonra tekrar okunur. Kayıt doğrulanamazsa Home Assistant onarım bildirimi gösterilir.
- Dış sıcaklık kaynağı veya ısıtma ayarları değişince eski öneri temizlenir. Kombi çıkışı cihazın sıcaklık adımına ve sınırlara uyar.
- Büyük saat farklarında geçmiş korunur. Tarihi kontrol edip gerekirse Home Assistant onarımlarından doğrulayın. Geçici ölçümler yeniden başlatmada kaybolabilir.

## 0.14.4

- Kombi ayarı okunamazsa veya otomatik çıkış tanımlıyken kayıtlı mod yoksa otomatik yazma durdurulur. Depolamayı kontrol edip petek suyu modunu tekrar seçin. Sabit seçim panelden yeniden doğrulanabilir.
- Entegrasyon yüklenince otomatik kombi sıcaklık çıkışı ilk komut için 10 dakika bekler. Röle ve profil komutları bu beklemeden etkilenmez.
- Manuel öneriler sıcaklık sınırlarına uyar. Hava verisi kesildiğinde son hesap ve kullanıcının güncel kombi değeri ayrı gösterilir.
- Düşürme önerisi için son haftada en az 72 ayrı tamamlanmış saat diliminde veri gerekir. Bir saati aşan ölçüm boşluğu 24 saatlik beklemeyi yeniden başlatır.
- Açılışta son kayıtla saat farkı bir günü aşıyorsa istatistik dosyası saat düzelene veya beş dakika kararlı kalana kadar korunur. Dolu saklama aralığı, saat düzeltmesinden sonra kayıtların devam etmesini engellemez.
- Sürüm kabul senaryoları, yıllık kayıt simülasyonu, yeniden başlatma ve kesinti testleri eklendi.

## 0.14.3

- Otomatik kombi çıkışı yalnızca yapılandırılan sıcaklık sınırlarıyla cihazın izin verdiği aralık kesişiyorsa çalışır. Yerden ısıtmada 45 °C üst sınırı korunur. Uygun olmayan çıkışta panel uyarı gösterir.
- Cosa Local tarafından oluşturulan sayı varlıkları kombi çıkışı olarak seçilemez. Önceden yapılandırılmış çıkışlar da yazmadan önce denetlenir.
- Dış sıcaklık verisi kesildiğinde sabit mod seçimi kaydedilir. Son hesap gösterilirken güncel mod korunur.
- Çalışma sırasında büyük saat sıçramaları tespit edildiğinde istatistik kaydı ve geçmiş temizliği bekletilir. Hatalı ileri tarihli tekil kayıtlar için toparlanma denetimi eklendi.
- Cihaz çevrim dışıyken HA programı etkinleştirildiğinde eski manuel tercih temizlenir.
- Panelde yanıtsız kalan okumalar 15 saniye sonra sonlandırılır. Eski bağlantı yeni sorguları engellemez ve geciken kombi ayarı yanıtları başka bir cihazın ekranını değiştirmez.
- Son otomatik müdahale, cihaz çevrim dışı olduğunda da Cihaz sekmesinde gösterilir.

## 0.14.2

- Manuel koruma açıkken son gözlenen manuel profil cihaz bazında saklanır. Program moduna geçildiğinde eski manuel tercih temizlenir.
- Home Assistant haftalık programı yürütürken cihaz bağlantısı kesilirse, bağlantı döndüğünde arada kaçırılan geçişleri de hesaba katar. Yalnızca güncel profil uygulanır.
- Cihaz sekmesi son doğrulanan otomatik profil müdahalesinin zamanını, nedenini ve profil değişimini gösterir. Bu bilgi bellekte tutulur.
- Petek suyu geçmişi istatistik kayıt aralığına göre toplu kaydedilir. Mod ve öğrenme ayarları değiştiğinde bekleyen geçmiş de kaydedilebilir.
- Saat eşitlenmeden başlayan sistemlerde geçerli son kayıtla doğrulanan istatistikler korunur. Süresi dolmuş kayıtlar, yeni ölçüm gelmese bile kayıt dosyasından temizlenir.
- Aynı yönetici ve cihaz için bağlantı yenilendiğinde program taslağı korunur. Cihaz durumu değiştiyse kaydetmeden önce inceleme gerekir.

## 0.14.1

- Dış sıcaklık geçmişi kapalıyken alınan ölçümler, kayıt yeniden açıldığında geçmişe veya kayıtlı ortalamalara eklenmez. Anlık petek suyu önerisi bellekte çalışmayı sürdürür.
- İstatistik sekmesinde cihaz değişince yeni kayıtlar hemen istenir. Eski cihaz veya dönemden geç gelen yanıtlar ve hatalar yok sayılır. Silme sırasında başlamış bir okuma eski istatistikleri geri getirmez.
- Sistem saati geri alındığında gelecekte kalan hava raporu kullanılmaz. Petek suyu komutlarının arasındaki bekleme süresi sistem saati düzeltmelerinden etkilenmez.
- Petek suyu geçmişindeki geçersiz sayısal değerler geçerli kayıtların yüklenmesini engellemez.

## 0.14.0

- İstatistik ve petek suyu kayıtları kaldırma öncesi tamamlanır. Sistem saati geri alındığında aynı ısıtma aralığı iki kez sayılmaz.
- Panel, bekleyen sıcaklık komutunu tamamlayana kadar cihaz seçimini kilitler. Bağlantı değişirse eski komut iptal edilir.
- İstatistik kaydını ve dış sıcaklık geçmişini ayrı yönetebilir, disk yazma aralığını ve saklama süresini seçebilirsiniz. Varsayılanlar 15 dakika ve 367 gün olarak korunur.
- Dün, bu ay, geçen ay ve özel tarih aralığı, önceki dönem özeti, CSV indirme ve onaylı istatistik silme eklendi. Gösterge termostatın ısı talebini ölçer.
- Cihaz sekmesinde bağlantı sağlığı, kesinti sayısı, komut doğrulama süresi ve yazılım bilgileri gösterilir.
- Sürüm yayını ana dalda elle başlatılır. Sürüm, etiket ve dört doğrulama işi kontrol edilir.

## 0.13.18

- **Cihazı Home Assistant'a yönlendir** adımında Cosa IP adresi girilmemişse ve Wi-Fi kurulumuna hiçbir cihaz yanıt vermezse (ya da birden fazla cihaz yanıt verirse) açılan eşleştirme penceresi hemen kapanır. Önceden pencere 10 dakika boyunca ağdaki herhangi bir adrese açık kalıyordu. Eşli bir cihaz eşleşmesini korur.
- **Yeniden eşleştir** metni koda uyduruldu: kayıtlı giriş unutulmaz; 10 dakika içinde yeni giriş gelmezse mevcut eşleşme korunur.
- **Yeniden yapılandır** aynı adresle onaylanırsa artık "adres değişti, yeni sertifika" yerine adresin aynı kaldığı yazılır.
- Kurulum rehberindeki tanılama dosyası açıklaması güncellendi (sürümler ve sayaçlar da var).
- Kısa bir Wi-Fi kesintisinden sonra cihaz yeniden bağlandığında, eski bağlantının zaman aşımını (yaklaşık 90 saniye) beklemesi gerekmez: aynı IP adresinden, TLS üzerinden ve eşli cihazın kayıtlı girişiyle bağlanan cihaz eski oturumun yerini alır, eski oturum kapatılır. Kimliği doğrulanmamış, farklı girişle ya da başka bir adresten gelen bağlantı canlı oturumu hiçbir zaman düşüremez; eşleştirme penceresi açıkken de oturum değiştirilmez.
- **Cosa cihazımı bağla** adımı artık DNS ve saat seçenekleri kapalıyken de Home Assistant adresinin bu makineye ait olduğunu ve 8883 (MQTT) portunun boş olduğunu denetler (**Yeniden yapılandır**'daki denetimin aynısı). Port başka bir MQTT aracısı ya da başka bir Cosa Local kaydı tarafından kullanılıyorsa kayıt oluşturulmadan anlaşılır bir hata gösterilir. Yeni kaldırılmış bir kaydın kapanmakta olan bağlantıları portu "kullanımda" göstermez.
- Kayıt yüklenemediğinde artık her durumda aynı İngilizce ileti görünmez: 8883 portu doluysa, kayıtlı HA adresi bu makinede değilse ya da başka bir neden varsa Türkçe/İngilizce ayrı bir açıklama gösterilir ve Home Assistant yeniden dener. Kaydın özel cihaz deposu bozuk ya da okunamıyorsa kayıt "hata" durumunda kalır ve boşuna yeniden denenmez.
- **Cihazı Home Assistant'a yönlendir** adımında Wi-Fi kurulumuna birden fazla cihaz yanıt verirse artık yalnız "Kurulum başarısız." yazmaz: hiçbir cihaza güvenilmediği, hiçbir şey gönderilmediği ve yalnız Cosa'yı kurulum moduna alıp (ya da IP adresini girip) tekrar denemeniz gerektiği yazılır.
- Panelde birden fazla kayıt varken seçici artık iki aynı "Yerel cihaz" satırı göstermez: her kayıt Home Assistant'taki adıyla görünür (ad **Ayarlar → Cihazlar ve hizmetler**'den değiştirilebilir); adlar aynıysa sonuna sıra numarası eklenir. Numaralandırma, “Salon (1)” gibi mevcut adları atlar.
- Gereken en düşük Home Assistant sürümü **2026.12.0** oldu (Marketplace paket bilgisi ve README). Önceden 2025.1 yazıyordu, ancak bu sürüm hiç denenmemişti. Home Assistant testleri artık 2026.12.2 üzerinde çalışıyor (önceden 2026.10.4); doğrulama şemaları Home Assistant'ın kendi kullandığı probatio ile kuruluyor.
- Bir Cosa Local varlığının kimliği (entity ID) **Ayarlar → Varlıklar**'dan değiştirildiğinde varlık artık kaldırılıp yeniden eklenmez, yeni kimliğe yerinde geçer (Home Assistant 2026.12'nin yeni yöntemi; eski yol 2027.11'de kalkıyor).
- GitHub Actions sürümleri için haftalık, tek pull request'te toplanan Dependabot güncellemeleri eklendi (yeni sürüm en az 5 gün beklenir).

## 0.13.17

- "Cosa başlangıç dosyasını silin" onarım bildirimi artık dosyayı sizin yerinize silebilir: **Ayarlar → Onarımlar**'da bildirimi açıp **Gönder**'i seçin. Yalnız kurulumda kullanılan dosya adı silinir; klasörlere ve başka dosyalara dokunulmaz. Dosya silinemezse bildirim açık kalır ve nedeni yazılır.

## 0.13.16

- Home Assistant yeniden başlatıldığında geçersiz bir saat anahtarı veya sınır dışı bir sayısal değer içeren istatistik satırı atlanır. Diğer saatlerin ısıtma geçmişi yüklenmeye devam eder.

## 0.13.15

### Kurulum

- Kurulum artık bir seçimle başlar: **Cosa cihazımı bağla**, **Önce simülasyonla dene** ya da **Ağ ön kontrolü yap**. Ağ ön kontrolünün sonucu okunur kelimelerle gösterilir; ardından kuruluma devam edebilir ya da kontrolü tekrarlayabilirsiniz.
- Cihaz adımı neyin gerektiğini baştan söyler. Başlangıç dosyası bulunamazsa ya da okunamazsa iki ayrı, dosya adını içeren hata görünür. Cosa IP adresi önerilir; girilmezse eşleştirmenin nereden açılacağı yazılır.
- Simülasyon kaydının başlığı Home Assistant diline göre "Simülasyon" ya da "Simulation" olur.

### Panel

- Program düzenlenemediğinde nedeni yazılır: havalandırma, açık pencere, desteklenmeyen mod ya da doğrulanmamış son ayar.
- Simülasyonda panelde "Simülasyon" etiketi ve kısa bir uyarı görünür.
- Sıcaklık oklarına arka arkaya basmak tek bir yazma gönderir; yeni değer hemen görünür, gönderilirken "Gönderiliyor…" yazar. Sekmeler bu sırada kilitlenmez.
- Başarı ve hata mesajları işlemin yapıldığı kartın yanında, Home Assistant temasının renkleriyle görünür. Dar ekranlarda dokunma ipucu çıkar.
- "Kadran adımı" Cihaz sekmesindeki **Panel ayarı** bölümüne taşındı. Boş durumda entegrasyonun nasıl ekleneceği yazılır. İstatistik birimleri düzeltildi.

### Adlar ve metinler

- Türkçe metinler baştan sona "siz" diliyle ve daha açık adlarla yazıldı: "Petek suyu sıcaklığı", "Açık pencere algılama", "Evde profili sıcaklığı", güç kaynağı için "Pille çalışıyor / Adaptöre bağlı / Adaptöre bağlı değil". İngilizce adlar da güncellendi.
- **Varlıkların görünen adları değişti, varlık kimlikleri (entity ID) değişmedi.** Otomasyonlarınız etkilenmez; yalnız adı elle değiştirmediğiniz varlıklar arayüzde yeni adla görünür.

### Belgeler

- README'ye "Ne değişir, ne değişmez" kutusu ve saat için kısa öneri eklendi.
- Kurulum rehberine cihazsız deneme (simülasyon), hata bildirme ve resmi uygulamaya dönüş adımları eklendi; menü adları arayüzle eşitlendi.
- Hata bildirimi için bir GitHub formu eklendi.

### Bakım ve güvenlik

- **Yeniden yapılandır** adımı eklendi: HA'nın IP adresi değişirse yeni adresi girersiniz, TLS sertifikası yeni adresle üretilir ve eşleşme korunur. Eski adreste dinlenemezse Onarımlar'da bildirim çıkar.
- Eşleştirme Cosa IP adresi olmadan açılırsa, pencere içinde bağlanan ilk cihaza güvenileceği yazılır. Başlangıç dosyası içe aktarıldıktan sonra yapılandırma klasöründe kalırsa Onarımlar'da silme hatırlatması çıkar.
- Cosa IP adresi girilmeden eklenen cihaz kaydı artık yüklenir (önceden "yeniden denenecek" durumunda kalıyordu); eşleştirme penceresi kapalı başlar ve **Yapılandır** adımından açılır.
- Cihazın saat dilimi bilinmiyorsa artık yanlış "saat kayması" bildirimi oluşmaz.
- IP adresi denetimi tek yerde toplandı; yalnız ev ağı adresleri (RFC 1918: 10.x, 172.16–31.x, 192.168.x) kabul edilir. Home Assistant'ı bu aralık dışındaki bir özel adreste (ör. 198.18.x) çalıştıran nadir kurulumlar yüklenmez; HA'ya ev ağı aralığında bir adres verip entegrasyonu yeniden ekleyin.
- **Yeniden yapılandır** adres değişmediyse TLS sertifikasını yeniden üretmez; adres denetlenemezse kabul etmek yerine hata gösterir.
- Tanılama dosyasına sürüm ve donanım/yazılım sürümü eklendi; kimlik, IP ya da seri numarası eklenmedi.
- Kaldırmada istatistikler önce kaydedilir. Panelde beklenmeyen bir girdi artık bilinmeyen hata yerine anlaşılır bir hata döner.
- Testler ve GitHub üzerinde otomatik denetimler (birim testleri, HA testleri, Hassfest, Marketplace paket doğrulaması) eklendi.

## 0.13.14

- **Verim ve tasarruf tahmini (İstatistik sekmesi)**: seçilen dönem için dört tahmin, hepsi bu evin ölçümlerinden ve kaynaklı formüllerden:
  - Petek suyunu öneriye göre ayarlamanın gaz kazancı ve yoğuşma verimi (doğalgaz yanma hesabı; BRE ve Salford/Nesta ölçümleriyle doğrulandı).
  - Odayı 1 °C düşürmenin kazancı (derece-saat yöntemi).
  - Haftalık programın sürekli konfora göre kazancı (ölçülen oda sıcaklığıyla, ısıl kütle hesaba katılır).
  - Aç/kapa çevrim kaybı (Orr vd. 2009 ölçümleri).
  Bedava ısı (güneş, insan, cihaz) yeterli veri olunca PRISM enerji imzasıyla bu evden ölçülür. Sayaç ölçümü değildir. Formüller ve kaynaklar: `docs/verim-ve-tasarruf.md`.
- İstatistiklere saatlik dış sıcaklık kaydı eklendi (eski kayıtlar korunur; tahmin en az 24 saatlik dış sıcaklık kaydı ister).
- Çocuk kilidi yazma denemesi kaldırıldı. İki biçim de (kilit kombi ayarlarının yanında ya da içinde) termostatta denendi; ikisi de kilidi değiştirmedi. Kilit yalnız termostatın menüsünden (P04) değişir; Home Assistant kilidin durumunu göstermeye devam eder. Denenen biçimler `docs/protokol.md` içinde yazılı.

## 0.13.12

### Değişti

- **Türkçe adlar**: termostatın önayarları (Evde, Uyku, Dışarıda, Özel, Haftalık program), "Çalışma modu" ve "Güç kaynağı" sensörlerinin değerleri artık HA'da çevrilmiş görünür. Bu iki sensör seçenek (enum) sensörü oldu; bilinmeyen bir değer gelirse "bilinmiyor" görünür.
- **Açık hata mesajları**: son ayar doğrulanmadan HA'nın kendi kontrolleriyle (sıcaklık, profil sıcaklığı, pencere koruması, havalandırma süresi…) değişiklik yapılırsa, panelde olduğu gibi "son ayar henüz doğrulanmadı" denir; hiçbir şey gönderilmez.
- Yeni kurulumların başlığı "Cosa Local".
- **Panel erişilebilirliği**: Genel'de çalışma modu gerçek bir seçim grubu (ekran okuyucu "Haftalık program, seçili değil" der); petek suyu "Öneriyi izle / Sabit tut" düğmeleri ok tuşlarıyla artık kendiliğinden yazmaz; hatalar ekran okuyucuya hemen (uyarı olarak) okunur; ekran yenilense de odak aynı düğmede kalır; programdaki gün satırları tam gün adıyla okunur. Profil sıcaklıkları her yerde "22,0 °C" biçiminde; "Manuel profil" notu mod kartının içinde; telefonda "Aralığı seç" belirgin bir düğme ve "Değişecek dilim" sayısı düğmelerin üstünde ayrı satırda.

### Düzeltildi

- Cihaz durumu ve eşleşme kayıtları HA'nın izlediği görevlerle yazılır; HA kapanırken yarıda kalmaz.

### Güvenlik

- Cihazın giriş bilgisinin özeti artık her kurulum için rastgele bir anahtarla (HMAC-SHA256) saklanır. Var olan eşleşmeler cihazın ilk başarılı girişinde kendiliğinden yeni biçime geçer; yeniden eşleştirme gerekmez.

## 0.13.11

### Değişti

- **Çocuk kilidi artık salt okunur**: 0.13.10'daki deneme anahtarı kaldırıldı. Gerçek cihazda denendi: alıcı uzaktan gelen `childLock` yazmasını yok sayıyor; resmi uygulamada da bu ayar yok. Kilit termostatın menüsünden açılıp kapanır (☰ 2 sn → P04 → 1/0). Termostat değişikliği hemen bildiriyor; Cihaz sekmesi "Kilitli / Kilitli değil" ve "Termostatta P04 menüsünden" notunu gösterir.
- **Cihaz sekmesi yeniden düzenlendi** (arayüz incelemesiyle): sıra **Termostat ayarları** → **Durum** → **Petek suyu** → katlı **Gelişmiş**. Ayarlar kilitliyse en üstte nedenini söyleyen tek bir uyarı çıkar ("Son ayar doğrulanmadı", "Termostata ulaşılamıyor", "Havalandırma açık"…); bağlantı yokken ayar kartları gizlenir. Isıtma aralığı tek satırda ("−0,3 / +0,5 °C · Değiştir"), düzenleyici altında iki etiketli seçimle açılır. Petek suyu kartı kısaldı; uzun açıklamalar "Hesap ayrıntıları"na taşındı. Bağlantı ve veri durumu tek satırda. Kadran adımı Genel sekmesine taşındı.
- **Erişilebilirlik ve tutarlılık**: kapalı düğmeler nedenini ekran okuyucuya söyler; sekmeler sekme paneline bağlı; +/− düğmeleri güncel değeri okur; dokunmatikte küçük düğmeler 44 px; eksi işareti her yerde "−". "İstatistikler" sekmesi "İstatistik" oldu, Genel'de adım "Adım 0,1 °C" yazar, Program altındaki geliştirici notu kaldırıldı.

### Düzeltildi

- **Yeniden başlatmadan sonra kontroller kilitli kalmıyor**: diskte kalan bekleyen yazma işareti, cihazdan güncel durum geldiği halde paneldeki tüm kontrolleri, iklim hedefini ve havalandırma düğmelerini kapatıyordu. Artık güncel durum varsa kontroller açık; işaret bir sonraki komutta temizlenir.
- **Doğrulanmamış yazmadan sonra eski veriyle yazılmıyor**: bir yazma doğrulanamazsa, alıcıdan yeni bir durum bildirimi (ya da yeni bağlantı) gelene kadar yeni yazma kabul edilmez. Önceden bir sonraki komut, cihazın uygulamış olabileceği değişikliği eski durumla geri alabiliyordu. "Yazma incelemesi gerekli" sensörü bu bekleme süresince açık kalır.
- Termostatın çocuk kilidi bildirimi, o sırada süren başka bir yazmayı artık bozmaz.
- Otomatik modda termostatın geç gelen kayıt isteği (pil takıldıktan sonra) bağlantıyı düşürmüyor.
- HA kapanırken istatistikler ve cihaz durumu kaydediliyor (önceden her yeniden başlatmada 15 dakikaya kadar istatistik kaybolabiliyordu).
- HA 2027.11'de kaldırılacak `temperature_unit` kullanımı düzeltildi; seçenek kaydı sonrası yeniden yükleme güncel HA yöntemiyle yapılıyor; eksik "kurulum zaten sürüyor" metni eklendi.
- Kurulum belgesinde yeniden eşleme penceresi 10 dakika olarak düzeltildi.

### Güvenlik

- Cihaz IP'si girilmemiş ve eşleşmemiş kurulumlarda eşleştirme penceresi açılışta kendiliğinden açılmaz; yalnız yönetici "Eşleştir" adımıyla açılır.
- Wi-Fi kurulumunda (ESPTouch) ayarlı cihaz IP'sinden farklı bir adres yanıt verirse kurulum durur ve o adrese hiçbir şey gönderilmez.
- Yapılandırılmış cihazın DNS sorguları, cihaz adresi taklit edilerek yapılan yoğun sorgularla da engellenemez.

## 0.13.10

### Eklendi

- **Çocuk kilidi (deneme)**: Cihaz → Cihaz ayarları'nda kilidi açıp kapatma anahtarı. Cihaza `{"childLock": true/false}` gönderilir ve termostatın bildirimiyle (en fazla 30 sn) doğrulanır; doğrulanmazsa yeniden denenmez, "Yazma incelemesi gerekli" işareti açılır. Gerçek cihazda henüz doğrulanmadığı için "deneme" olarak işaretli.

### Değişti (panel, arayüz tasarımı incelemesiyle)

- **İstatistikler**: en üstte "Kombi çalışma süresi"; ardından günlük çalışma (oda/hedef aynı satırda), tek kartlık "Konfor" ve katlı "Ayrıntılar". Konfor toleransı seçimi kaldırıldı (±0,5 °C sabit); veri kapsamı yalnız %90'ın altındaysa uyarı olarak çıkar. Yüzdeler Türkçe yazımla (%18).
- **Program**: profil sıcaklıkları ızgaranın üstünde renk etiketleri olarak görünür; etikete dokununca sıcaklık oradan değiştirilir. Metinler sadeleşti ("Sonraki değişim", "Her kare 15 dakika").
- **Cihaz**: kadran adımı "Bağlantı ve tanılama" içine taşındı.
- Kaydederken yanlış "Güncel cihaz durumu alınamadı" uyarısı ve hazır program açıklamasının titremesi giderildi; "Aralığı seç" her basışta ekran okuyucuya duyurulur.

### Güvenlik

- Eşleştirme penceresi 30 dakikadan 10 dakikaya indi ve seçeneklerde cihaz IP'si girildiyse yalnız o adresten giriş kabul edilir.
- Cihazın kendi bekleyen bağlantısı, ağdaki başka bir makinenin açtığı bağlantılar yüzünden düşürülmez.
- Yapılandırılmış cihazın DNS sorguları, sahte kaynaklı yoğun sorgularla ortak bütçe tükense bile yanıtlanır.
- ESPTouch kurulumunda ikinci bir yanıt için 5 sn beklenir (sahte erken yanıta karşı).

## 0.13.9

### Değişti (panel yerleşimi, UX incelemesiyle)

- **Genel**: "Çalışma modu" kadranın hemen altında; profil düğmeleri "Manuel profil · seçince haftalık program durur" notuyla ondan sonra.
- **Program**: önce haftalık program. Telefonda "Aralık seç" kartın içinde, profil düğmelerinin hemen üstünde; "Aralığı seç" sonrası odak profil düğmesine geçer ve seçilen dilim sayısı okunur. Ardından "Gün kopyala", "Profil sıcaklıkları" (Cihaz sekmesinden taşındı) ve katlı "Hazır programlar". Kaydederken yerleşim artık zıplamıyor.
- **İstatistikler**: konfor toleransı ve "Yenile" aralık seçimiyle aynı satırda.
- **Cihaz**: sıra petek suyu → **Cihaz ayarları** (pencere koruması, havalandırma süresi, aç/kapa aralığı, katlı "ne demek?" açıklaması) → **Cihaz durumu** (bağlantı, güç, sinyal, pencere algılandı Evet/Hayır, çocuk kilidi) → katlı panel tercihleri ve tanılama. Geniş ekranda petek suyu ve ayarlar yan yana, yalnız ikisi de varsa.
- Erişilebilirlik: pencere koruması anahtarının adı görünen etiketle aynı; bilinmeyen değerler "Cihaz bildirmedi".

## 0.13.8

### Yeni

- **Aç/kapa aralığı panelden ayarlanır**: Cihaz sekmesinde "Termostat aç/kapa aralığı" satırında "Hedefin altında" ve "Hedefin üstünde" seçimleri (0,1–1,0 °C). Seçimler yalnız taslağı değiştirir (ok tuşlarıyla gezinmek cihaza yazmaz); "Uygula" tek onayla ikisini birlikte yazar, "Vazgeç" geri alır. Yalnız cihaz yeni değeri geri bildirince onaylanır ve sonuç değerleriyle duyurulur. Cihaz normal modda değilse ya da değer 0,1–1,0 dışında/ara bir değerse satır salt okunur gösterilir. Gerçek cihazda denendi: 0,2 → 0,3 → 0,2 her iki adım da onaylandı, ısıtma ayarı değişmedi.

## 0.13.7

### Yeni

- **Termostat aç/kapa aralığı (PID bandı) yazma**: `combiSettings.pidWindowLow/High` cihaza yazılabilir (0,1–1,0 K, 0,1 adım). Isıtma/soğutma bayrakları cihazın bu oturumda bildirdiği değerlerle aynen gönderilir. Yazma yalnız cihaz yeni değeri geri bildirince "onaylandı" sayılır; bildirmezse "Yazma incelemesi gerekli" açılır ve tekrar denenmez. Cihaz bu oturumda ayarlarını bildirmediyse hiçbir şey gönderilmez.
- PID yazma güvenliği (iki ajanın incelemesi ve 40 düşmanca testle): onay için cihazın bildirdiği ısıtma/soğutma bayrakları da aynı kalmalı; gönderimden hemen önce bayrak değiştiyse komut gönderilmez; cihaz `cooling` bildirmiyorsa değer açılış ayarından alınır; onaylanmayan yazmadan sonra geri alma "zaten ayarlı" demeden gerçekten gönderilir; tam sayılar ondalık gönderilir; kayıtlı ayarlarda yanlış türde değerler açılışta yeniden gönderilmez.

## 0.13.5

### Yeni

- **Port kontrolü**: kurulumda ya da Yerel servisler seçeneğinde DNS (53) veya saat (80) servisi açılırken port HA adresinde doluysa (ör. HA'nın kendi web sunucusu, AdGuard, Pi-hole) form o alanda "port kullanılıyor" der ve kaydetmez. Seçeneklerde yalnız yeni açılan servis denetlenir.
- **Onarım bildirimi**: servis çalışırken portunu açamazsa HA Onarımlar'da "Cosa yerel servisi başlatılamadı: DNS 53 / HTTP 80" çıkar. MQTT çalışmaya devam eder; port boşaltılıp yeniden yüklenince bildirim kalkar.
- **Entegrasyon silinince temizlik**: kaydın gizli klasörü (TLS anahtarı, cihaz profili, durum) ile öneri ve istatistik kayıtları silinir. Yalnız kaydın kendi klasörü; elle hazırlanan `cosa_local_private` dosyalarına dokunulmaz.

### Düzeltildi

- HA açılışında "Detected blocking call to read_text … manifest.json" uyarısı artık çıkmıyor: panel modülü olay döngüsünün dışında yükleniyor.
- Kurulum yarıda hata verirse (istatistik, öneri ya da panel adımında) dinleyiciler kapatılıyor; HA'nın yeniden denemesi "port kullanımda" hatasına düşmüyor.
- Seçenekler: kayıt dosyası okunamaz ya da yazılamazsa "Bilinmeyen hata" yerine açık bir mesaj; akış sırasında entegrasyon yeniden yüklendiyse adım güvenle kapanıyor.
- Panel: yenilemeden sonra klavye odağı aynı düğmede kalıyor (kaydederken geçici olarak kapanan düğme dahil), istatistik listesi başa kaymıyor, durum mesajları ekran okuyucuya bir kez ve güvenilir biçimde okunuyor.

## 0.13.4

### Yeni

- **Petek suyu ayarı: "Öneriyi izle" / "Sabit tut"**. Kombiyi bilerek kendi değerinizde (ör. 45 °C) tutuyorsanız "Sabit tut" seçin. Seçim yeni bir seçim varlığında saklanır ve Cihaz sekmesindeki kartın üstünden değiştirilir. Sabit modda "yükseltin / düşürebilirsiniz" uyarıları gösterilmez, öneri yalnız bilgi olarak ayrıntılarda kalır. Çıkış varlığı tanımlıysa bile kombiye yazılmaz.
- Sabit modda yalnız **ölçüme dayalı** uyarı: son 3 saatte kombi neredeyse hep çalıştı (≥ %95) ve oda hedefin en az 0,5 K altında kaldıysa "bu değer bu havada yetmiyor" denir ve bir üst değer önerilir. Kart "Yetiyor / Bol geliyor / Yetmiyor" gösterir. Açık pencere, havalandırma ve hedef değişikliği sayımı baştan başlatır.

- **En az zahmetle öneri**: kombiye girilecek değer son 7 günün en soğuk saatine ve konfor hedefine göre hesaplanır. Kombideki değer haftanın ihtiyacını karşılıyor ve en fazla 5 K üstündeyse öneri "değiştirmeyin"dir; değişiklik gerekiyorsa yuvarlak bir basamak (40, 45, 50, 55…) önerilir. Örnek bir İstanbul kışı simülasyonunda kombiyi elle değiştirme sayısı sezonda 161'den 2'ye iner. Yükseltme önerisi gerçekten soğuk bir saat gelince hemen, düşürme önerisi ise en az 1 gün sürdükten ve en az 3 günlük hava bilgisi biriktikten sonra gelir. Saatlik hava geçmişi diske kaydedilir, HA yeniden başlayınca kaybolmaz.

- **Termostat aç/kapa aralığı (PID penceresi) okunur**: cihazın bildirdiği alt/üst aralık panelin ayarlar kartında gösterilir. Yazma henüz desteklenmez; cihazda doğrulanmadan termostat davranışını değiştirecek bir değer gönderilmez.

### Düzeltildi

- Fark işaret değiştirince (çok düşükten çok yükseğe) "düşürebilirsiniz" 2 saat beklemeden çıkıyordu.
- HA yeniden başladıktan sonra yalnız birkaç saatlik hava bilgisiyle "düşürebilirsiniz" denebiliyordu. Yeniden başlatmadan sonraki ilk 3 saat öğrenmede sayılmaz.
- Haftalık programda öneri eko hedefine göre her gün inip çıkıyordu; artık haftanın konfor hedefini karşılar.
- Dış hava verisi kısa süre kesilince kart kayboluyordu; artık son hesap 3 saate kadar "bayat" notuyla gösterilir.
- "Öneriyi kombiye girdim" düğmesi fark uygunken de görünüyordu. İngilizce "düşürebilirsiniz" metni düzeltildi.
- Panelde "Sabit tut" ya da kombi değeri değişince kart 1 dakika eski haliyle kalıyordu; artık hemen yenilenir (kombi varlığına yazmadan).
- Sabit mod ve "düşürebilirsiniz" bekleme süresi HA yeniden başlayınca kaybolmaz. Saat bir an ileri sıçrarsa oluşan gelecek tarihli kayıtlar atılır.
- Yerden ısıtmada sabit mod önerisi 45 °C'yi aşmaz; tavana dayalıyken "—" yerine açıklayıcı metin gösterilir. Çıkış varlığı kullananlar da mod seçicisini görür.
- Yalnız değişince bildiren dış sıcaklık sensörleri (template, MQTT, Zigbee) 3 saat sabit kalınca "yok" sayılıyordu; sensörlerde süre 12 saat.
- İstatistik dosyası yarı boyuta indi ve 5 yerine 15 dakikada bir yazılır (SD kart ömrü).
- Kurulumda geçersiz Cosa IP'si hatası doğru alanda gösterilir. Türkçe metinler düzeltildi (istasyon modu, "Manuelde tutma koruması", "Dışarıda profili sıcaklığı", "Veri kapsamı").
- Belgeler: sorun giderme tablosu, yedekleme/geri yükleme, 80 portunu taşımanın etkileri, DNS'i yalnız Cosa'ya verme önerisi, ESPTouch uyarısı.

### Güvenlik

- Yeniden eşleme penceresi yeni cihaz bağlanmadan biterse eşli cihaz artık kilitli kalmaz; eski giriş geri gelir, pencere açıkken de kabul edilir.
- Saat hizmetine istemci başına hız sınırı ve en fazla 8 eşzamanlı bağlantı; tek bir LAN cihazı gerçek cihazın saat isteğini engelleyemez (DNS'e de aynı istemci sınırı). İzin listesi yoksa yabancı istek yolları günlüğe yazılmaz.
- Bir MQTT paketine sığmayan başlangıç dosyası içe aktarılırken reddedilir (önceden her bağlanışta oturum düşerdi).

## 0.13.3

### Yeni

- **Kombide ayarlı petek suyu**: kombinin panelinde elle ayarladığınız su sıcaklığını girdiğiniz yeni sayı varlığı (30–80 °C). Panelin Cihaz sekmesinde "Petek suyu sıcaklığı" kartının içinden de girilir. Hiçbir cihaza yazılmaz.
- Röleli kombi için **kombiye girilecek öneri**: son 24 saatin en soğuk saatine göre, oda düzeltmesi olmadan, tam sayıya yuvarlanır ve 0,75 K'den küçük değişimlerde oynamaz. Fark 2 K'yi geçince panel "yükseltin" (hemen) ya da "düşürebilirsiniz" (2 saat sonra) der.
- Elle ayarlı kombide öğrenme: kombideki değere ve ısı talebi oranına göre sınır kestirimi (pencere başına en fazla 1 K). Kombideki değer önerinin altındayken soğuk kalan oda artık yanlış öğrenmeye yol açmaz; hedef yükseldikten sonraki 3 saat sayılmaz.

### Değişti

- Röleli kombide kısa çevrimi azaltmak için en düşük petek suyu varsayılanı 30 → 38 °C.
- Panel: masaüstünde iki sütun; mobilde "Aralık seç" açık ve ızgaranın üstünde; dokunma hedefleri 44 px; açık temada okunur vurgu rengi; farklar "K" ile; boş Pil/Firmware satırları kaldırıldı. Panel adresi sürümle değişir, güncellemeden sonra eski panel önbellekte kalmaz.
- Wi-Fi parolası gizli alanda girilir. Sinyal ve güç kaynağı tanılama kategorisinde. Öneri sensörünün açıklayıcı öznitelikleri kayıt veritabanına yazılmaz.

### Düzeltildi

- "Yerel DNS / saat hizmetleri" ayarı kaydedilince diğer bütün seçenekler (petek suyu, HA zamanlaması) siliniyordu.
- MQTT dinleyicisi tek bir `accept` hatasında kalıcı olarak kapanıyordu. Otomatik modda geç gelen ilk mesajlar oturumu düşürebiliyordu.
- Çıkış varlıklı kombide elle değiştirilen değer öneriyle buluşunca öğrenme yeniden başlamıyordu.
- HA yeniden başlayınca HA zamanlaması elle tutulan profili eziyordu.
- Saat farkı yaz saati geçişlerinde 1 saat yanlış hesaplanabiliyordu. Eğriyi bozan ayar kombinasyonları (iç kazanç + tasarım dış sıcaklığı) reddedilir. NaN değerler yok sayılır.

### Güvenlik

- ESPTouch kurulumunda eşleşme yalnız cevap veren cihazın IP'sinden kabul edilir; iki farklı cevap gelirse kurulum durur.
- MQTT bağlantı yuvaları doluyken en eski kimliksiz bağlantı kapatılır (boşta bekleyen sokets cihazı dışarıda bırakamaz). DNS-TCP en fazla 8 eşzamanlı bağlantı, istemci denetimi okumadan önce.
- Kaydedilen cihaz ayarları tür ve boyut denetiminden geçer. Saat isteği ve saat kaynağı günlüğe süzülerek yazılır.

## 0.13.2

- Saat hizmeti gerçek `time.nuvia.com.tr` sunucusu gibi her yola ve `Host` başlığına `GET`/`HEAD` yanıtı verir. Önceden yalnız `GET /` yanıtlanıyordu. Cihazın istek satırı günlüğe yazılır. Tanılamaya `clock_served` ve `clock_name_resolved` eklendi.
- Cihaz saati: güncelleme denetimi aralığındaki sapma muhtemel bir saat sıçraması olarak günlüğe yazılır. Kanıtlanmamış bir tahmin olduğu için sensörü ve onarım uyarısını değiştirmez.
- Güvenlik: saat portuna bağlantı yağdırmak artık DNS yanıtlarını kesmiyor (hizmet başına ayrı hız sınırı). Tek bir ağ adresi MQTT'nin dört bağlantı yuvasından en fazla ikisini tutabilir. Reddedilen giriş uyarısı ve saat isteği günlüğü dakikada bir / ilk istekle sınırlı.
- Petek suyu: yeni **İç ısı kazancı** ayarı (varsayılan 0). Yük oranı sınırı 1,2'den 1,5'e çıktı; tasarımdan soğuk havada eğri artık düzleşmiyor (−10 °C'de 4,7 K düşük kalıyordu).
- Petek suyu: öğrenen kaydırma yalnız bir çıkış varlığı seçiliyken uygulanır ve yalnız varlık son yazılan değeri tutarken öğrenir. Sonuç Cosa Local'in ya da kombi varlığının sınırındayken o yöne kaymaz. Sensöre `limit` özniteliği eklendi.

## 0.13.1

- Havalandırma Manuel veya Haftalık Program modunda başlatılabilir ve cihaz geçerli bir dönüş durumu bildirdiğinde erken kapatılabilir. Haftalık programa dönüşte aktif dilimi cihaz seçer; çizelge ve profil sıcaklıkları yazılmaz.

## 0.13.0

### Yeni

- Petek suyu sıcaklığı hesabı: dört ısıtma eğrisi, oda düzeltmesi, kendini ayarlayan kaydırma. İsteğe bağlı olarak bir kombi `number` varlığına yazar. Yeni **Önerilen petek suyu** sensörü ve ayar ekranı.

### Düzeltildi

- HA programı açıkken bir profil geçişinin yazımı başarısız olursa artık yeniden deneniyor. Önceden cihaz bir sonraki geçişe kadar eski sıcaklıkta kalıyordu.

### Kaldırıldı

- Belirli bir kuruluma özgü yardımcı varlıkları okuyan öneri kartı, Jinja şablonu ve salon soğuma gözlemi.
- Saat araştırması için eklenmiş deney anahtarı.

## 0.12.x

Yerel MQTT/TLS sunucusu, ESPTouch ile yönlendirme, dört sekmeli panel, haftalık program editörü, yerel istatistikler, saat izleme ve isteğe bağlı HA denetimli kontrol.
