# Kullanım kılavuzu

Cosa Local kurulduktan sonra evde her gün kullanacağınız her şey bu sayfada. Henüz kurmadıysanız önce [kurulum rehberine](kurulum.md) bakın.

| Ne yapmak istiyorsunuz? | Nereye bakın? |
| --- | --- |
| Evi biraz ısıtmak ya da serinletmek | [Hedef sıcaklık](#hedef-sıcaklık) |
| Programı durdurup bir profil seçmek, sonra programa dönmek | [Program mı, elle mi?](#program-mı-elle-mi) |
| Pencereyi açmadan önce ısıtmayı durdurmak | [Havalandırma ve açık pencere](#havalandırma-ve-açık-pencere) |
| Isıtma saatlerini değiştirmek | [Haftalık program](#haftalık-program) |
| Ne kadar ısıttığını görmek, geçen yılla karşılaştırmak | [Geçmiş ve istatistikler](#geçmiş-ve-istatistikler) |
| Evin ısıyı nasıl tuttuğunu ve faturayı görmek | [Isı karnesi ve faturalar](#isı-karnesi-ve-faturalar) |
| Kombinin kalorifer suyunu ayarlamak | [Petek suyu sıcaklığı](#petek-suyu-sıcaklığı) |
| Termostatı ana ekrana koymak | [Ana ekran kartı](#ana-ekran-kartı) |
| Ekranda bir uyarı gördüm | [Bir mesaj görürseniz](#bir-mesaj-görürseniz) |

## Üç ekran

Üçü de aynı termostatı yönetir. Birinde yaptığınız değişiklik ötekilerde de görünür.

| Ekran | Nerede? | Ne için? |
| --- | --- | --- |
| Panel | Sol menüde **Cosa Local** | Her şey: program, istatistikler, ayarlar |
| [Termostat penceresi](#termostat-penceresi) | Home Assistant'ta termostata dokununca | Sıcaklık, profil, havalandırma |
| [Ana ekran kartı](#ana-ekran-kartı) | Panonuza siz eklerseniz | Aynı işler, tek bakışta |

Panelin üstünde dört sekme vardır: **Genel**, **Program**, **İstatistik** ve **Cihaz**. Sağ üstteki yeşil nokta termostatın bağlı olduğunu söyler. Yanındaki yenileme düğmesi bilgileri yeniden okur, ısıtmada hiçbir şeyi değiştirmez.

<p align="center">
  <img src="img/panel-genel.png" width="300" alt="Genel sekmesi: kadran, haftalık program ve profiller">
  <img src="img/panel-program.png" width="300" alt="Program sekmesi: haftanın günleri ve profil sıcaklıkları">
</p>

## Hedef sıcaklık

**Genel** sekmesindeki kadranın ortasında hedef, altında odanın şimdiki sıcaklığı yazar. Kadrandaki küçük çizgi odanın sıcaklığını gösterir.

1. **+** ya da **−** düğmesine basın ya da kadranı sürükleyip bırakın.
2. Kısa bir an bekleyin. Art arda basarsanız yalnız son değer gönderilir.
3. Termostat onaylayınca **Cihaz değişikliği doğruladı** yazar.

Hedef 5 ile 32 °C arasında seçilebilir. Hedefi değiştirince ne olacağı kadranın altında yazar. İki durum vardır:

- **Özel profili haftalık programda kullanılmıyorsa** (çoğu evde böyledir): haftalık program durur, termostat Özel profile ve seçtiğiniz sıcaklığa geçer. Programa dönmek için **Haftalık program**'ı seçin.
- **Özel profili haftalık programda kullanılıyorsa**: o an çalışan profilin sıcaklığı kalıcı olarak değişir. Bu profili kullanan bütün saatler etkilenir, program çalışmaya devam eder.

Termostat kartı, pencere ve otomasyonlar da aynı kurala uyar.

## Program mı, elle mi?

**Genel** sekmesindeki **Nasıl ısıtsın?** bölümünde beş seçenek vardır:

| Seçenek | Ne olur? |
| --- | --- |
| **Haftalık program** | Saatlere göre kendiliğinden profil değiştirir. Şimdiki ve sonraki profil altında yazar |
| **Evde**, **Uyku**, **Dışarıda**, **Özel** | Haftalık program durur, siz değiştirene kadar o profil kalır |

- Tatile çıkarken **Dışarıda**'yı, dönünce **Haftalık program**'ı seçin.
- Haftalık programı termostat kendisi yürütür. Home Assistant kapalıyken de çalışır.
- İsterseniz programı [Home Assistant yürütür](tamamen-yerel.md#3-programı-home-assistant-yürütsün). O zaman elle seçtiğiniz profil yalnız sıradaki program saatine kadar kalır; saat ekranda yazar.

## Havalandırma ve açık pencere

**Havalandırma**, ısıtmayı kısa süre durdurur. Pencereyi açmadan önce **Genel** sekmesindeki **15 dk aç** düğmesine basın. Süre dolunca termostat eski haline kendiliğinden döner. Erken bitirmek için **Kapat**'a basın.

- Süreyi **Cihaz** sekmesinden değiştirebilirsiniz: 15, 30, 45, 60, 75 ya da 90 dakika.
- Havalandırma sırasında sıcaklık, profil ve program değiştirilemez.
- Düğmeye basılamıyorsa nedeni yanında yazar. Çoğu zaman **Cihaz** sekmesinde **Açık pencere algılama**'yı açmak yeter.

**Açık pencere algılama** açıksa, pencereyi haber vermeden açtığınızda termostat bunu kendisi fark edip ısıtmayı durdurur. Pencere kapanınca ısıtma kaldığı yerden devam eder.

## Haftalık program

Program, haftanın her gününü 15 dakikalık adımlarla dört profile böler. Her renk bir profildir: **Evde**, **Uyku**, **Dışarıda**, **Özel**.

### Telefonda

1. **Program** sekmesinde değiştireceğiniz güne dokunun. O günün saatleri altta açılır.
2. Değiştireceğiniz satıra dokunup başlangıcı, bitişi ya da profili seçin.
3. Yeni bir saat eklemek için **+ Aralık ekle**'yi açın. Birden fazla günü birlikte seçebilirsiniz.
4. Günü çoğaltmak için **Başka günlere kopyala**'yı açın, günleri seçip **Kopyala**'ya basın.
5. Alttaki **Kaydet**'e basın.

### Bilgisayarda

Çizelgede fareyle saatleri sürükleyip seçin, sonra profili seçin. **Hafta içini seç** ve **Hafta sonunu seç** düğmeleri günleri topluca seçer. Telefondaki günlük liste burada da vardır.

### Kaydetmek

<p align="center">
  <img src="img/panel-kaydet.webp" width="300" alt="Kaydedilmemiş değişiklik: altta Geri al, Vazgeç ve Kaydet düğmeleri">
</p>

- Yaptığınız değişiklikler önce **taslaktır**. **Kaydet**'e basana kadar termostata hiçbir şey gitmez.
- Altta neyin değiştiği yazar. **Geri al** son adımı, **Vazgeç** bütün değişiklikleri geri alır.
- Taslak, başka sayfaya geçseniz ya da Home Assistant yeniden başlasa da durur.
- Kaydedince programın tamamı tek seferde gider. Ya hepsi kaydedilir ya da hiçbiri; yarım program kalmaz.
- Siz kaydederken program termostatta da değişmişse ekran uyarır ve hangisinin kalacağını sorar.

### Profil sıcaklıkları

**Program** sekmesinde çizelgenin altındaki profile dokunun, **+** ve **−** ile sıcaklığını değiştirin. O rengi kullanan bütün saatler etkilenir. Bu değişiklik **Kaydet** beklemez, doğrudan termostata gider.

### Hazır programlar

**Hazır programlar** bölümünde dört örnek vardır: **Mesai düzeni**, **Evden çalışma**, **Erken mesai**, **Akşam mesaisi**. **Uygula** yalnız taslağı değiştirir; sonra **Kaydet**'e basın.

Kendi programınızı da **Şu anki programı şablon olarak kaydet** ile saklayabilirsiniz, örneğin "Yaz" ve "Kış". En çok 20 tane saklanır. Şablonlar Home Assistant'ta durur; Cosa Local kaydını silerseniz onlar da silinir.

## Geçmiş ve istatistikler

<p align="center">
  <img src="img/panel-istatistik.webp" width="300" alt="İstatistik sekmesi: ısıtma süresi grafiği ve konfor (örnek veri)">
</p>

**İstatistik** sekmesinin üstünden dönemi seçin: **Bugün**, **Dün**, **7 gün**, **30 gün**, **365 gün**, **Bu yıl** ya da **Tarih seç**.

| Bölüm | Ne söyler? |
| --- | --- |
| **Isıtma süresi** | Termostatın ısı istediği süre. Brülörün yandığı süre ya da gaz tüketimi değildir |
| **Konfor** | Odanın yeterince sıcak olduğu süre: hedefte, üstünde ya da en çok seçtiğiniz fark kadar altında. Dışarıda profili ve havalandırma sayılmaz |
| **Verim ve tasarruf** | Kombinin tahmini verimi, odayı 1 °C düşürmenin ve programın kazancı. [Hesaptır](verim-ve-tasarruf.md), sayaç ölçümü değildir |
| **Ayrıntılar** | Sapma, çevrim süresi, kayıtlı süre |

- **Bu yıl**, bu yılı geçen yılla ay ay karşılaştırır: günde ortalama ısıtma, dış sıcaklık ve oda. Süren ay, geçen yılın aynı gününe kadar olan kısmıyla karşılaştırılır.
- **Tarih seç** bir seferde en çok 3 yılı gösterir. Daha eski kayıtlar silinmez, başka bir aralıkla açılır.
- Yeterli kayıt yoksa sayı yerine neyin eksik olduğu yazar. İlk günlerde bu normaldir.
- En altta seçili dönemi CSV olarak indirebilir ya da bütün kayıtları silebilirsiniz. Silmek geri alınamaz; petek suyu için öğrenilenler korunur.

### Isı karnesi ve faturalar

Aynı sekmenin altındaki iki bölüm yalnız bilgi verir, termostata komut göndermez.

![Isı karnesi, gaz ve faturalar (örnek veri)](img/isi-karnesi.webp)

| Ne yazar? | Ne demek? | Ne gerekir? |
| --- | --- | --- |
| **Isıyı tutma** | Isıtma kapalıyken odanın saatte kaç derece soğuduğu. Küçük olması iyidir | 12 saat ısıtmasız kayıt |
| **Isınma hızı** | 1 °C ısınmanın kaç dakika sürdüğü ve evin kaçta ısınacağı | 3 ısınma |
| **Soğuğun bedeli** | Dışarısı 1 °C soğudukça giden ek gaz | Gaz kaynağı ve dış sıcaklık kaydı |
| **Gaz ve faturalar** | Son dönemin öncekiyle farkı. **Havanın etkisi** soğuktan ya da ılıktan gelen kısımdır; **Kalan fark** oda sıcaklığı, program, misafir gibi geri kalan her şeydir | Gaz kaynağı |

Faturalarınız ya da sayacınız Home Assistant'ın **Enerji** sayfasındaysa buraya kendiliğinden gelir. m³ de kWh de olur. Ayrıntısı: [ısı karnesi](isi-karnesi.md).

### Kayıtların saklanması

Kayıtları Home Assistant kendi içinde saklar. Bir yıl yaklaşık 1,5 MB yer tutar. Ayarları **Yapılandır → İstatistik ve depolama** sayfasındadır:

| Ayar | Seçenekler | Başlangıçta |
| --- | --- | --- |
| İstatistik topla | Açık / kapalı | Açık |
| Dış sıcaklığı da kaydet | Açık / kapalı | Açık |
| Kayıt aralığı | 15, 30, 60, 120 dakika | 15 dakika |
| Saklama süresi | 7, 30, 90, 180 gün, sınırsız | Sınırsız |

- Kayıt aralığı uzadıkça elektrik kesintisinde kaybolabilecek son ölçümler artar.
- Saklama süresini kısaltırsanız eski kayıtlar silinir. Önce hangi tarihten öncesinin silineceği yazar ve onayınız istenir.
- Dış sıcaklık kaydını kapatırsanız tasarruf tahmini için kayıt birikmez.
- Kaydı Home Assistant'tan silerseniz istatistikler de silinir.

## Petek suyu sıcaklığı

Petek suyu sıcaklığı, kombinin panelinden ayarladığınız kalorifer suyu sıcaklığıdır. Hava ılıkken düşük tutmak yoğuşmalı kombide gaz kazandırır. Cosa Local havaya ve evinize göre bir değer önerir; öneri **Cihaz** sekmesindedir.

1. Kombinin panelinde ayarlı değere bakın ve **+** / **−** ile **Kombide** alanına yazın.
2. Panel ne yapacağınızı söyler: **çıkarın**, **düşürebilirsiniz** ya da **yeterli**.
3. Kombide değiştirdikten sonra **Öneriyi kombiye girdim** düğmesine basın. Bu yalnız not alır, kombiye bir şey göndermez.

Öneri haftalıktır, her gün bakmanız gerekmez. Kendi değerinizi kullanmak isterseniz **Sabit tut**'u seçin; panel o değerin yetip yetmediğini söyler.

Kombiniz Home Assistant'a ayrıca bağlıysa değer [kendiliğinden yazılabilir](otomatik-yazma.md). Öneri için bir dış sıcaklık kaynağı gerekir: **Yapılandır → Dış sıcaklık kaynağı**. Hesabın ayrıntısı: [petek suyu sıcaklığı](petek-suyu-sicakligi.md).

## Cihaz sekmesi

<p align="center">
  <img src="img/panel-cihaz.webp" width="300" alt="Cihaz sekmesi: ayarlar, durum ve petek suyu önerisi">
</p>

| Ayar | Ne yapar? |
| --- | --- |
| **Açık pencere algılama** | Pencere açılınca ısıtmayı durdurur. Havalandırma düğmesi için de açık olmalıdır |
| **Havalandırma süresi** | Havalandırma düğmesinin süresi |
| **Isıtma aralığı** (simülasyonda görünmez) | Oda hedefin ne kadar altına inince başlasın, ne kadar üstüne çıkınca dursun. Dar aralık odayı sabit tutar ama kombi sık çalışır |
| **+ ve − adımı** | Düğmelerin adımı: 0,1, 0,2, 0,5 ya da 1 °C. Yalnız kullandığınız tarayıcıda geçerlidir |

**Durum** bölümünde bağlantı, güç kaynağı, sinyal, açık pencere ve çocuk kilidi yazar. Çocuk kilidi yalnız termostatın kendi menüsünden (P04) değişir.

## Termostat penceresi

![Termostat penceresi](img/pencere.webp)

Home Assistant'ın herhangi bir yerinde Cosa termostatına dokununca açılır. Üstteki kapatma, geçmiş, ayar ve menü düğmeleri Home Assistant'ındır.

| Ne yaparsanız? | Ne olur? |
| --- | --- |
| Kadranı sürükleme | Bırakınca gönderilir |
| **−** ve **+** | 0,5 °C değiştirir; son basıştan yaklaşık 1 saniye sonra gönderilir |
| **Program** | Haftalık programa döner |
| **Evde**, **Uyku**, **Dışarıda**, **Özel** | O profil elle seçilir |
| **Havalandır** | Isıtmayı ayarlı süre kadar durdurur; düğme "bitir" olur |
| Program şeridi ya da "paneli aç" | Pencere kapanır, panel açılır |

Soluk görünen sayı, termostatın henüz onaylamadığı hedeftir. 15 saniyede onay gelmezse eski değer geri gelir; komut yeniden gönderilmez. Termostata ulaşılamıyorsa Home Assistant'ın kendi penceresi açılır.

## Ana ekran kartı

![Büyük ve küçük kart](img/kart.webp)

1. Panonuzda **Düzenle → Kart ekle** deyin.
2. Listeden **Cosa Local**'i seçin. Ayrıca bir şey kurmak gerekmez.
3. Boyunu seçin: **Büyük** kart programı, sıradaki değişimi, hedefi, profilleri ve havalandırmayı gösterir. **Küçük** kart tek satırdır.

Düğmeler penceredekiyle aynı çalışır. Sıcaklığa ya da program şeridine dokununca panel açılır. Kart kendiliğinden eklenmez ve öteki kartlarınıza dokunmaz.

## Kimler kullanabilir

| | Yönetici | Diğer kullanıcılar |
| --- | --- | --- |
| Panel | Evet | Hayır |
| Pencere ve kart | Evet | Evet, panoya ve termostata erişimleri varsa |
| Program şeridi ve bugünkü ısıtma süresi | Evet | Hayır |

Program evde olmadığınız saatleri ele verdiği için yalnız yöneticilere gösterilir.

## Kesintilerde ne olur?

| Ne kesildi? | Isıtma | Cosa Local |
| --- | --- | --- |
| Home Assistant kapalı | Termostat kendi programıyla sürdürür | Açılınca kendiliğinden bağlanır |
| İnternet | Etkilenmez | Çalışır. Hava durumu internetten geliyorsa öneri son hesapta kalır |
| Wi-Fi | Termostat kendi programıyla sürdürür | Bağlantı gelince kendiliğinden bağlanır |

Programı Home Assistant yürütüyorsa, o kapalıyken program ilerlemez ve son profil kalır. Kesinti sırasında geçen süre istatistiklere eklenmez.

## Bir mesaj görürseniz

| Mesaj | Ne yapmalı? |
| --- | --- |
| **Son ayar doğrulanmadı** | Termostattan onay gelmedi; ayarlar kısa süre kilitlenir. Bekleyin ya da **Termostattan doğrula**'ya basın. Komut kendiliğinden yeniden gönderilmez |
| **… uygulanmadı** | Ekrandaki değer termostatın şimdiki durumudur. İsterseniz yeniden deneyin |
| **Termostata ulaşılamıyor** | Kontrol ünitesinin elektriğini ve Wi-Fi'ı kontrol edin. Bağlanınca sayfa kendiliğinden açılır |
| **Termostat bağlandı, bilgileri bekleniyor** | Birkaç dakika bekleyin. Sürerse termostatın pilini kontrol edin |
| **Açık pencere algılandı, ısıtma durdu** | Pencereyi kapatın, ısıtma kendiliğinden sürer |
| **Kaydedilmemiş taslağınız geri yüklendi** | Program değişikliğiniz duruyor. **Kaydet**'e basın ya da **Vazgeç** deyin |
| **Öneri için dış sıcaklık gerekiyor** | **Yapılandır → Dış sıcaklık kaynağı** sayfasında bir kaynak seçin |
| Home Assistant'ın **Onarımlar** sayfasında bir bildirim | Bildirimi açın; nedeni ve yapılacaklar içinde yazar |

Pencere boş görünüyorsa ya da kart listede yoksa sayfayı yenileyin; mobil uygulamada uygulamayı kapatıp açın. Bağlantı ve kurulum sorunları: [sorun giderme](kurulum.md#sorun-giderme).

## Güncelleme ve yedek

Yeni sürüm **Ayarlar → Güncellemeler** altında görünür. Yükleyin, Home Assistant'ı yeniden başlatın, sonra sayfayı yenileyin. Panelin en altında çalışan sürüm yazar. Program, ayarlar ve istatistikler yerinde kalır.

Home Assistant yedeği Cosa Local'in ayarlarını ve istatistiklerini de içerir. Adım adım: [güncelleme](kurulum.md#güncelleme) ve [yedekleme](kurulum.md#yedekleme-geri-yükleme-ve-adres-değişikliği).

## Daha fazlası

- [Hazır otomasyonlar](ornekler.md): evde kimse yokken, iki saat daha ısıtmak, açık kalan pencere, kopan bağlantı.
- [Cosa'nın internetini kapatmak](tamamen-yerel.md) ve saat seçenekleri.
- [Bütün ayar sayfaları](kurulum.md#bağlantıdan-sonra).

Resimler simülasyondan alındı; sayılar uydurmadır.
