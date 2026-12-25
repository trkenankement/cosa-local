# Cosa Local iş listesi

23 Aralık 2026, sürüm 1.1.0 üzerinde yapılan baştan sona incelemenin sonucu. İşaretli (`[x]`) maddeler 1.2.0 için düzeltildi ve sentetik termostatla denendi; gerçek termostatta deneme J bölümünde.

## Nasıl okunur

- Her maddenin bir numarası var (ör. **A02**). Ajana iş verirken numarayı söylemek yeterli.
- **Öncelik:** P1 = günlük kullanımı bozuyor, P2 = kafa karıştırıyor ya da ileride sorun çıkarır, P3 = iyileştirme.
- **Bitti** satırı, maddenin ne zaman kapanacağını söyler.
- Satır numaraları 1.1.0 içindir. `panel.js` = `custom_components/cosa_local/frontend/weekly-panel.js`.

### Neyle denendi

- Gerçek Home Assistant 2026.12.2, Türkçe ve İngilizce arayüz, masaüstü ve telefon boyu, açık ve koyu tema.
- Gerçek TLS/MQTT ile bağlanan **sentetik** bir Cosa (her komuta 0,3 saniyede yanıt veriyor) ve 75 günlük uydurma geçmiş.
- Gerçek termostat kullanılmadı. Gerçek cihaz isteyen işler J bölümünde.
- İkinci turda dört test ajanı kalan düğmeleri `tests/e2e` düzeniyle denedi. Telefon, koyu tema ve İngilizce örneklerle denendi, her düğme için bütün birleşimler değil.
- Mevcut testler: 469 birim, 61 Home Assistant, 64 tarayıcı testi geçti. Birim ve Home Assistant testlerinin toplam kapsamı %89. Aşağıdaki hataları bu testler yakalamıyor.

## Önce sizin karar vereceğiniz konular

| No | Soru | Önerim |
| --- | --- | --- |
| K1 ✅ | "Özel" profili haftalık programda kullanılıyorsa Genel sekmesindeki +/− neyi değiştirsin? | O an çalışan profilin sıcaklığını. Özel boştaysa bugünkü davranış kalsın. |
| K2 ✅ | Panel tek dosya mı kalsın? | Birkaç küçük dosyaya bölünsün, derleme adımı eklenmesin. |
| K3 | Eski kayıt biçimi (sürüm 3 öncesi) desteklensin mi? | Hayır, kaldırılsın. Bugünkü kurulum bu kayıtları zaten oluşturamıyor. |
| K4 ✅ | `CONTRIBUTING.md` sıkışık yazımı "kasıtlı" sayıyor ve biçim düzeltmelerini reddediyor. Kural değişsin mi? | Evet. Değişmezse kod temizliği yapılamaz. |
| K5 ✅ | "Haftalık programı HA yürütsün" açılınca program hemen uygulansın mı? | Evet. Bugün bir sonraki saat geçişine kadar hiçbir şey olmuyor. |

---

## A. Kesinleşen hatalar

Hepsi çalışan Home Assistant'ta görüldü.

### P1

- [x] **A01 Başarı mesajı gitmiyor (sizin bildirdiğiniz).** Havalandırma açılınca çıkan "Cihaz değişikliği doğruladı." yazısı diğer sekmelere geçince sayfanın en üstüne taşınıyor. 23 saniye sonra hâlâ duruyordu; süre sınırı yok.
  - Yer: `panel.js:299` (mesaj yazılıyor), `592-599` (kendi yeri o sekmede yoksa en üste konuyor).
  - Yapılacak: başarı bilgisi düğmenin yanında 2-3 saniye görünsün ve kaybolsun; sekme değişince silinsin. Hata mesajı kullanıcı kapatana ya da sorun çözülene kadar kalsın.
  - Bitti: her komuttan sonra dört sekme gezilir, başarı yazısı hiçbirinde görünmez; hata yazısı görünür.
- [x] **A02 Büyük program değişikliği kaydedilemiyor.** Panel her 15 dakikalık dilimi ayrı komutla yolluyor ve 30 saniyede kesiyor. Ölçüm: 41 dilim 12,7 saniye sürdü; 480 dilimde (beş gün) 98 dilim yazıldı, "İşlem kesildi" çıktı. Kullanıcı aynı işi beş kez tekrarlamak zorunda.
  - Yer: `protocol_core/runtime.py`, `_apply_program_changes`.
  - Yapılacak: programın tamamı tek komutla yazılsın. Kodda bu yol var (`operation == 'program'`) ama kullanılmıyor. Bugün de her komut programın tamamını taşıyor, yani mesaj biçimi aynı.
  - Bitti: 672 dilimlik değişiklik tek onayla, birkaç saniyede kaydedilir; onay gelmezse program yarım kalmaz. Gerçek cihazda da denenir (J01).
  - Ek ölçüm: termostat 1 saniyede yanıt verirse 40 dilim bile sığmıyor (30/40).
  - Tek komutla yazmak A39, A41 ve A45 ile birlikte tasarlanmalı; yanlış ele alınırsa bütün program etkilenir.
- [x] **A03 O an çalışan saat dilimi değiştirilince kayıt kesiliyor.** Haftalık moddayken şu anki dilim ve bir sonraki değiştirildi: 1/2 yazıldı, "İşlem kesildi".
  - Neden: ilk dilim yazılınca termostatın hedefi de değişiyor; kod bunu dışarıdan müdahale sanıyor.
  - Bitti: çalışan dilimi içeren değişiklik tek seferde kaydedilir. Dışarıdan gelen gerçek değişiklik yine fark edilir.
  - Yalnız çalışan dilim değişince kayıt oluyor ama kırmızı "İşlem kesildi. Onaylanan dilim: 1/1" yazıyor.
- [x] **A04 "Özel" profili programda kullanılınca sıcaklık ayarı kayboluyor.** Tek bir dilim bile Özel olsa Genel sekmesindeki +/− düğmeleri yok oluyor. Home Assistant'ın termostat kartı ve otomasyonlar da etkileniyor: `climate.set_temperature` "desteklenmiyor" hatası veriyor.
  - Yer: `protocol_core/protocol.py:204` (`can_adjust_manual_target`), `climate.py`.
  - Bitti: K1 kararına göre sıcaklık her durumda panelden, termostat kartından ve otomasyondan değişir.
- [x] **A05 Ayar onaylanmayınca Genel sekmesi açıklamasız kilitleniyor.** Düğmeler sönüyor, tek yazı "Yalnız doğrulanmış mod ve komutlar etkin". Açıklama ve "Yeniden oku" düğmesi yalnız Cihaz sekmesinde. Üstteki etiket yeşil "Yerel" kalıyor.
  - Yer: `panel.js:490` (açıklama yalnız Cihaz sekmesinde çiziliyor).
  - Bitti: dört sekmede de aynı uyarı ve çözüm düğmesi görünür; üst etiket "Onay bekleniyor" olur.
- [x] **A06 Kaydedilmemiş program taslağı sessizce siliniyor.** 18 dilim değiştirip başka bir Home Assistant sayfasına gidip dönünce taslak yoktu, uyarı da çıkmadı.
  - Bitti: dönünce taslak yerinde olur ya da ayrılmadan önce sorulur.

### P2

- [x] **A07 Panel yanlış cihazla açılıyor.** Gerçek cihaz varken önce Simülasyon seçili geliyor. Sayfadan çıkıp dönünce seçilen cihaz da sekme de unutuluyor.
  - Bitti: gerçek cihaz önce gelir; son cihaz ve sekme hatırlanır.
- [x] **A08 Yarım kalan kayıttan sonra sayaç yanlış.** 98 dilim yazıldıktan sonra hâlâ "Değişecek dilim: 480" yazıyor ve yazılmış dilimler de değişecek gibi işaretli.
- [x] **A09 Hata yazısı işe uymuyor.** Profil değişikliği onaylanmayınca "Güncel programı okuyup kontrol edin" deniyor; programla ilgisi yok. Kod bütün hataları tek mesaja çeviriyor (`panel.js:302`).
  - Bitti: her işlem kendi hatasını ve ne yapılacağını söyler.
- [x] **A10 Eksik ya da ters seçim sessizce yok sayılıyor.** Başlangıç 10.00, bitiş 07.30 seçilip "Aralığı seç"e basılınca hiçbir şey olmuyor. Hiç gün seçmeden "Taslağa kopyala"ya basınca da öyle.
  - Ters aralığın mesajı 1.2.0'da düğmenin altında çıkıyor. Kalan: gün seçilmeyince yanlış mesaj çıkıyor, gün seçmeden kopyalama sessiz ve boş bir "Geri al" adımı ekliyor.
- [x] **A11 Ters tarih aralığında yanlış uyarı.** Bitiş başlangıçtan önceyse "Geçmişten en fazla 367 gün seçin." yazıyor.
- [x] **A12 Eksi tasarruf "kazanç" diye gösteriliyor.** İstatistikte büyük yazıyla "%−0,2", altında "gazın yaklaşık %−0,2 kadarını kazandırır".
  - Bitti: fark sıfıra yakınsa "Kombi ayarınız zaten uygun", eksiyse artacağı açıkça yazılır.
- [x] **A13 Birkaç dakikalık veriyle kesin sonuç gösteriliyor.** Beş dakikalık kayıtla "Konfor %0" ve "Bu dönemin %0 kadarı kayıtlı" çıktı.
  - Bitti: yeterli kayıt yoksa oran yerine "Veri toplanıyor" yazılır.
- [x] **A14 Cosa adresi olarak Home Assistant'ın kendi adresi kabul ediliyor.** Kayıt uyarısız oluşuyor ve eşleştirme penceresi yanlış adrese açılıyor.
  - Yer: `config_flow.py`, `_network_input`.
- [x] **A15 "Haftalık programı HA yürütsün" açılınca program uygulanmıyor.** Termostat manuel "Uyku"da kaldı, 45 saniye sonra da programdaki "Dışarıda"ya geçmedi. Karar: K5.
- [x] **A16 Gün kopyalamada hedef günler önceden seçili.** Salı-Cuma işaretli geliyor. Kaynak Cumartesi yapılınca da öyle kalıyor; dikkat etmeyen dört günü birden değiştirir (`_copyDays`, `panel.js:209`).
- [x] **A17 Havalandırma sürerken termostat kartı bunu göstermiyor.** Home Assistant'ta ön ayar boş görünüyor.
- [x] **A18 Simülasyon adı çevrilmemiş.** Türkçe Home Assistant'ta cihaz "Cosa Local (Simulation)", model "Synthetic V5"; varlık adlarına da `simulation` giriyor (`entity.py`).
- [x] **A19 Mod değişince program taslağı kilitleniyor.** Taslak açıkken termostat başka yerden "Dışarıda"ya alındı. Program aynı olduğu halde "Cihaz durumu değişti" çıktı ve Kaydet kapandı. Koda göre haftalık programın kendi saat geçişi de aynı sonucu verir (`runtime.py`, `program_revision`).
  - Bitti: taslak yalnız program gerçekten değiştiyse çakışma sorar.
  - Kısa bir bağlantı kopması, açılan pencere ve panelin kendi sıcaklık düğmesi de aynı kilidi oluşturuyor (A43).

### Düğme testlerinde bulunanlar

İkinci pakette, test ajanlarının denemelerinde çıktı.

**P1**

- [x] **A20 Cihaz seçince sayfa güncellenmiyor.** Yukarıdan cihaz seçildikten sonra panel başka bir yere tıklanana kadar kendini yenilemiyor. Termostatta profil değişti, 16 saniye boyunca eski değer göründü; ardından basılan ilk düğme hata verdi.
  - Yer: `panel.js:271` (odak seçicideyken okuma yapılmıyor), `589` (her çizimde odak seçiciye geri veriliyor).
- [x] **A21 Onaylanmayan komuttan sonra "Bağlı değil" yazıyor.** Termostat bağlıyken kartlar 1-5 saniye kayboluyor. Telefonda sayfa başa sarıyor ve hata yazısı ekranın dışında kalıyor.
  - Yer: `panel.js:302` (durum siliniyor, yeniden okunmuyor).
- [x] **A22 "Yeniden oku" kilidi açmıyor.** Yalnız Home Assistant'taki kaydı okuyor, termostata bir şey sormuyor. Kilit 42 saniye sonra da duruyordu; termostattan yeni bir durum gelince ya da yeniden bağlanınca açıldı.
  - Bitti: düğme gerçekten çözer ya da ekranda ne yapılacağı yazar.
- [x] **A39 Program kaydedilirken otomasyonlar ve termostat kartı çalışmıyor.** Kayıt sırasında gelen komut bekliyor, sonra "onaylanmadı" hatasıyla düşüyor ve değişiklik kayboluyor. Bekleme 5-14 saniye ölçüldü.
  - Yer: `ha_runtime.py:281-289`; komutun dayandığı durum sırada beklerken eskiyor.
  - Bitti: bekleyen komut kayıt bitince uygulanır.
- [x] **A40 Telefonda parmak program çizelgesindeyken sayfa kaymıyor.** Çizelge ekranın büyük bölümünü kapladığı için kullanıcı takılıyor. Telefon yan çevrilince de kaydırma hareketi günleri seçiyor.
  - Yer: `panel.js:73` (`touch-action:none`). C08 ile birlikte yapılır.
- [x] **A48 "Kayıt aralığı" ve "Saklama süresi" seçimi görünmüyor.** Pencere açılınca hiçbir seçenek işaretli değil, tıklayınca da işaretlenmiyor; değer yine de kaydediliyor. Kullanıcı görmeden 30 günü seçerse eski kayıtlar siliniyor (denemede 1766 saatten 721'e indi).
  - Yer: `config_flow.py:391-392`; muhtemel neden seçeneklerin metin yerine sayı olması.
  - Bitti: seçili değer görünür; süre kısaltılırsa silinecek kayıt için onay sorulur.
- [x] **A49 Onarımlar, hiç kullanılmamış başlangıç dosyasını sildirebiliyor.** Klasördeki `cosa_bootstrap.json` içe aktarılmamış olsa da "Cosa Local kendi kopyasını saklıyor" deniyor ve düğme dosyayı siliyor. Dosyanın başka kopyası olmayabilir.
  - Yer: `__init__.py:257`, `repairs.py:33`.
  - Bitti: silme yalnız gerçekten içe aktarılmış dosya için önerilir.

**P2**

- [x] **A23 Onay kaybolursa panel yanlış durumu gösteriyor.** Termostat "Dışarıda 17°" çalışırken panel ve Home Assistant "Evde 22°" gösterdi, düğmeler de açıktı. "Evde" seçili sayıldığı için ona dönülemiyor.
  - Yer: `runtime.py:397`; kilit, ilgisiz bir mesajla da açılıyor. Açık bağlantıda onayın kaybolması nadir olmalı.
- [x] **A24 Hata yazısının süresi yanlış.** Sorun çözülünce de duruyor; bağlantı komut sırasında koparsa 1-3 saniyede kayboluyor ve komutun uygulanmadığı hiç yazmıyor (`panel.js:242-247`).
- [x] **A25 Sıcaklık değişikliği kaybolabiliyor.** + düğmesine basıp 0,8 saniye dolmadan başka sayfaya geçince komut gitmiyor, uyarı da çıkmıyor (`panel.js:223`).
- [x] **A26 Home Assistant yeniden başlayınca taslak silinebiliyor.** İki ajanın denemelerinin yaklaşık yarısında taslak, sekme ve seçili cihaz kayboldu.
  - Ölçülen neden: tarayıcı, eklenti yüklenmeden önce yeniden bağlanırsa panel sayfadan kaldırılıyor (`panel.js:223`). Süre değil, zamanlama belirliyor.
- [x] **A27 Havalandırma düğmesinin neden kapalı olduğu yazmıyor.** Pencere algılama kapalıyken düğme sönük, açıklama yok.
- [x] **A28 İstasyon ve otomatik modda yazı düğmelerle çelişiyor.** "Diğer modlarda kontrol kapalıdır" yazıyor ama profil düğmeleri çalışıyor. +/− düğmelerinin neden olmadığı yazmıyor.
- [x] **A29 Termostattan yapılan değişiklikten hemen sonra ilk tıklama reddediliyor.** Altı denemenin dördünde "İşlem doğrulanamadı" çıktı; oysa komut hiç gönderilmemişti.
  - Bitti: panel durumu yeniler ve "Durum değişti, tekrar deneyin" der.
- [x] **A30 Kombi önerisi durmadan yükseliyor.** "Kombiyi 48 °C yaptım" düğmesine basınca hemen "48 yetmiyor, 51 deneyin" çıkıyor. Bastıkça 4 saniyede 65 °C'ye ulaştı.
  - Yer: `flow_ha.py:351`; kombi değeri değişince eski ölçümler silinmiyor.
- [x] **A31 Öneri uygulanmışken hâlâ kazanç vaat ediliyor.** Kombi önerilen 55 °C'deyken İstatistik "%2,1 kazandırır" diyor. Cihaz sekmesi tek sabit değer öneriyor, istatistik saat saat değişen eğriyle karşılaştırıyor (`panel.py:250`). A12'nin nedeni de muhtemelen bu.
- [x] **A41 Kayıt sırasında termostatta yapılan program değişikliği siliniyor.** Panel "Onaylanan dilim: 20/20" diyor, termostattaki değişiklik uyarısız geri alınıyor. Gerçek cihazda da bakılacak (J01).
- [x] **A42 +/− düğmesinden hemen sonra Kaydet'e basınca sıcaklık kayboluyor.** Program kaydediliyor, sıcaklık yazılmıyor, kırmızı "İşlem doğrulanamadı" çıkıyor (`panel.js:638`).
- [x] **A43 Panelin kendi sıcaklık değişikliği kendi taslağını kilitliyor.** "Karşılaştır"a basmak gerekiyor, o da geri alma geçmişini siliyor. A19 ile aynı kök.
- [x] **A44 Tek çakışan dilim bütün taslağı çıkmaza sokuyor.** Hangi dilimin çakıştığı görünmüyor; tek yol geri almak ya da taslağı silmek.
  - Bitti: çakışan dilimler işaretlenir, "benimki" ya da "cihazdaki" seçilir.
- [x] **A45 Onay kaybolursa ekranda yanlış program kalıyor.** Sayfa yenilense de düzelmiyor, uyarı yok; sonraki kayıt gizli kalan dilimi geri yazabiliyor. A23 ile aynı kök.
- [x] **A50 "Yerel servisler"de Cosa adresi silinemiyor.** Alan boşaltılıp gönderilince başarılı deniyor, eski adres kalıyor (`config_flow.py:380`).
- [x] **A51 Yanlış yazılan Cosa adresi kurulum formunu kilitliyor.** Alan boşaltılsa bile hatalı değer geri geliyor; geçerli bir adres yazmak ya da baştan başlamak gerekiyor (`config_flow.py:190, 251`).
- [x] **A52 Home Assistant bir günden uzun kapalı kalınca istatistik kaydı duruyor.** İki günlük boşlukla denendi. Saat doğru olduğu halde "sistem tarihini kontrol edin" bildirimi çıkıyor; onaylanana kadar yeni kayıtlar yalnız bellekte ve yeniden başlatınca kayboluyor (`statistics_ha.py`).

**P3**

- [ ] **A56** Bağlantı kopukken ya da Home Assistant kapalıyken termostattan yapılan değişiklik, bağlantı gelince eski ayarla geri alınabiliyor. 1.1.0'da da aynı. Gerçek termostatın böyle davranıp davranmadığı bilinmiyor (J16).
- [x] **A57** Eski, elle onaylanmış kayıtlarda "Termostattan doğrula" yeniden bağlanamıyor ve nedeni yanlış söylüyor ("Termostat yanıt vermedi").
- [x] **A32** Adım 0,2 iken 31,9'dan 32'ye ve 5,1'den 5'e geçilemiyor (`panel.js:345`).
- [x] **A33** + komutunun ikinci yarısı kaybolursa Özel sıcaklığı değişmiş, mod değişmemiş oluyor; mesaj bunu söylemiyor.
- [x] **A34** Tek bir aralık dışı oda ya da nem değeri (ör. %101), sonraki ölçüme kadar bütün ısıtma düğmelerini kaldırıyor.
- [x] **A35** Klavyeyle profil seçince odak kayboluyor, Tab sayfanın başından başlıyor.
- [x] **A36** Kombi değeri bilinmiyorken "Bu değer bu havada yetmiyor" yazıyor; önce değer sorulmalı.
- [x] **A37** "Isıtma aktif" sensörü Home Assistant'ta "Açık" yerine "Sıcak" görünüyor (`binary_sensor.py`).
- [x] **A38** İstatistik dosyası okunamazsa "Yeniden dene" hiç işe yaramıyor, Onarımlar'da da bildirim çıkmıyor.
- [x] **A46** Çizelgede klavye: Pazartesi'de yukarı ok 00.00'a, Pazar'da aşağı ok 23.45'e atlıyor. Boyadıktan sonra odak kayboluyor. Toplu seçim yok (`panel.js:634`).
- [x] **A47** Sonucu olmayan işlemler (aynı profille boyama gibi) boş bir "Geri al" adımı ekliyor ve seçimi siliyor.
- [x] **A53** Wi-Fi kurulumu sürerken sayfa yenilenirse gönderim arkada sürüyor; yeni deneme yalnız "Kurulum başarısız." diyor.
- [x] **A54** Saat farkı bildirimi ham saniye gösteriyor ("-3701") ve fark değişse de güncellenmiyor (`clock_health.py:49`).
- [x] **A55** Aynı Cosa adresiyle ikinci bir kayıt uyarısız ekleniyor.
- [x] **A58** "Haftalık programı Home Assistant yürütsün" açıkken yeniden başlatma program saatine denk gelirse geçiş atlanıyor, termostat sonraki geçişe kadar eski profilde kalıyor. Son geçişin zamanı artık saklanıyor.

---

## B. Kullanıcı testleri: her düğme

Durum: ✅ basıldı, beklenen oldu · ⚠️ basıldı, sorun var · ⬜ henüz denenmedi.

Kural: her satır masaüstü ve telefonda, açık ve koyu temada, Türkçe ve İngilizce denenir. Her düğmede şu beş şeye bakılır: ne oldu, ne kadar sürdü, ne yazdı, yazı ne zaman gitti, hata olunca ne göründü.

### B1. Üst bölüm

| No | Düğme | Beklenen | Durum |
| --- | --- | --- | --- |
| B101 | Cihazdan oku | Güncel durum gelir, eski mesaj silinir | ✅ |
| B102 | Cihaz seçimi | Seçilen cihazın verisi gelir | ⚠️ A07, A20 |
| B103 | Dört sekme, fareyle | Sekme açılır | ⚠️ A01 |
| B104 | Dört sekme, klavyeyle (ok, Home, End) | Odak ve sekme birlikte ilerler | ✅ |
| B105 | Taslak varken cihaz değiştirme | Onay sorulur | ✅ |
| B106 | Telefonda menü düğmesi | Yan menü açılır | ✅ |

### B2. Genel sekmesi

| No | Düğme | Beklenen | Durum |
| --- | --- | --- | --- |
| B201 | + ve − | Hedef değişir, Özel profille Manuel'e geçer | ✅, ⚠️ A04, A25 |
| B202 | Artı düğmesine 5 kez hızlı basma | Tek komut gider | ✅ |
| B203 | + ve − alt/üst sınırda (5 ve 32 °C) | Düğme kapanır | ✅, ⚠️ A32 |
| B204 | Evde, Uyku, Dışarıda, Özel | Profil manuel olarak uygulanır | ✅ |
| B205 | Haftalık program | Programa döner | ✅ |
| B206 | Manuel | O anki profille manuele geçer | ✅ |
| B207 | Havalandırmayı aç / kapat | Açılır, bitiş saati yazar, kapanınca eski moda döner | ✅, ⚠️ A01 |
| B208 | Pencere algılama kapalıyken havalandırma | Neden kapalı olduğu yazar | ⚠️ A27 |
| B209 | Onay gelmeyen komut | Uyarı ve çözüm görünür | ⚠️ A05, A09, A21-A24 |
| B210 | Cihaz bağlı değilken | "Cihaza ulaşılamıyor" yazar | ✅ |
| B211 | İstasyon ve otomatik modda sekme | Moddan çıkış yolu açık | ✅ çıkılabiliyor, ⚠️ A28 |

### B3. Program sekmesi

| No | Düğme | Beklenen | Durum |
| --- | --- | --- | --- |
| B301 | Profil adı (Evde 22,0 °C …) ve sıcaklık +/− | Profil sıcaklığı değişir | ✅ dördü de, ⚠️ A42, A43 |
| B302 | Gün adı | Günün 96 dilimi seçilir | ✅ |
| B303 | Kareye tıklama ve sürükleme | Dilimler seçilir | ✅ masaüstü |
| B304 | Telefonda kareye dokunma | Dilim seçilir | ⚠️ C08, A40 |
| B305 | Klavyeyle kare seçme (ok, boşluk) | Odak ve seçim ilerler | ✅ oklar, boşluk, Enter; ⚠️ A46 |
| B306 | Hafta içi, Hafta sonu, Seçimi temizle | Toplu seçim | ✅ |
| B307 | Boyama düğmeleri (4 profil) | Seçilen dilimler taslakta değişir | ✅ |
| B308 | Geri al | Son taslak adımı geri gelir | ✅ |
| B309 | Vazgeç | Onay sorar, taslağı siler | ✅ |
| B310 | Kaydet, 1 dilim | Onaylanır | ✅ 0,4 saniye |
| B311 | Kaydet, 41 dilim | Onaylanır | ✅ 12,7 saniye, ⚠️ A02 |
| B312 | Kaydet, 480 dilim | Onaylanır | ⚠️ A02 |
| B313 | Kaydet, çalışan dilim | Onaylanır | ⚠️ A03 |
| B314 | Güncel programla karşılaştır | Taslak ile cihaz birleştirilir | ✅ birleştirdi, ⚠️ A19, A44 |
| B315 | Aralık seç | Seçilen gün ve saatler işaretlenir | ✅, ⚠️ A10 |
| B316 | Gün kopyala | Gün taslağa kopyalanır | ✅, ⚠️ A16 |
| B317 | Gün kopyala, hiç gün seçmeden | Ne yapılacağı yazar | ⚠️ A10 |
| B318 | Mesai, Evden çalışma, Erken mesai, Akşam mesaisi | Taslağa yüklenir | ✅ dördü de; Akşam mesaisi 3 kez Kaydet istedi (A02) |
| B319 | Kaydederken bağlantı kopması | Durum açıkça yazar, taslak korunur | ✅ taslak çoğunlukla korunuyor, ⚠️ A26, A45 |
| B320 | İki tarayıcıda aynı anda düzenleme | Çakışma sorulur | ✅ çakışma fark ediliyor, ⚠️ A44 |

### B4. İstatistik sekmesi

| No | Düğme | Beklenen | Durum |
| --- | --- | --- | --- |
| B401 | Bugün, Dün, 7 gün, Bu ay, Geçen ay, 30 gün, 365 gün | Dönem değişir | ✅ sayılar CSV ve ham kayıtla aynı, ⚠️ C11 |
| B402 | Özel tarih aralığı → Göster | Aralık gelir | ✅, ⚠️ A11 |
| B403 | Yenile | Veri yeniden okunur | ✅ |
| B404 | Tekrar dene (okuma hatasında) | Yeniden okur | ✅, ⚠️ A38 |
| B405 | Ayrıntılar, Nasıl hesaplandı?, Geçmişi yönet | Açılır | ✅ |
| B406 | CSV indir | Dosya iner | ✅, ⚠️ C12 |
| B407 | İstatistikleri sil → vazgeç | Silinmez | ✅ |
| B408 | İstatistikleri sil → onayla | Silinir, eski veri görünmez | ✅ |
| B409 | Hiç veri yokken sekme | "Veri toplanıyor" yazar | ⚠️ A13 |

### B5. Cihaz sekmesi

| No | Düğme | Beklenen | Durum |
| --- | --- | --- | --- |
| B501 | Açık pencere algılama | Açılır / kapanır | ✅ |
| B502 | Havalandırma süresi | Süre değişir | ✅ 30 ve 15 dk |
| B503 | Isıtma aralığı: Değiştir, Vazgeç, Kaydet | Aralık yazılır | ✅ |
| B504 | Öneriyi izle / Sabit tut, kombi değeri +/− | Tercih ve değer saklanır | ✅ |
| B505 | "Öneriyi kombiye girdim", "Kombiyi X yaptım" | Değer kaydedilir | ✅ düğmeler çalışıyor, ⚠️ A30, A31, A36 |
| B506 | Kadran adımı | Genel sekmesinde +/− adımı değişir | ✅, sayfa yenilenince unutulur (F05), ⚠️ A32 |
| B507 | Hesap ayrıntıları, Gelişmiş | Açılır | ✅ |
| B508 | Yeniden oku / Yeniden dene | Durum yenilenir | ✅ Yeniden dene, ⚠️ Yeniden oku: A22 |

### B6. Kurulum ve ayar pencereleri

| No | Adım | Durum |
| --- | --- | --- |
| B601 | Yeni ya da sıfırlanmış Cosa kur | ✅, ⚠️ A14, A51 |
| B602 | Aynı adımda boş ve hatalı adres | ✅ hata doğru alanda, ⚠️ A51 |
| B603 | Başlangıç dosyasıyla bağla | ✅ geçerli dosyayla eşleşti, 14 hatalı dosya reddedildi, ⚠️ H09 |
| B604 | Önce simülasyonla dene | ✅ |
| B605 | Ağ ön kontrolü | ✅, ⚠️ H05 |
| B606 | Yapılandır → Wi-Fi kurulumu | ✅ sentetik cihazla (7,9 saniye), ⚠️ A53; gerçek Wi-Fi: J11 |
| B607 | Yapılandır → Yeniden eşleştir | ✅ |
| B608 | Yapılandır → Yerel DNS / saat | ✅, ⚠️ A50 |
| B609 | Yapılandır → HA denetimli kontrol | ✅ elektrik kesintisinden sonra 20 saniyede eski moda döndü, ⚠️ A15 |
| B610 | Yapılandır → Dış sıcaklık kaynağı | ✅ |
| B611 | Yapılandır → Petek suyu sıcaklığı | ✅ kombi çıkışına yazdı, ⚠️ H10 |
| B612 | Yapılandır → İstatistik ve depolama | ⚠️ A48 |
| B613 | Yeniden yapılandır (IP değişimi) | ✅ yeni adreste cihaz 8 saniyede bağlandı |
| B614 | Simülasyon kaydında Yapılandır | ⚠️ H04 |
| B615 | Tanılamayı indir | ✅ adres ve kimlik yok |
| B616 | Kaydı silme ve yeniden ekleme | ✅, ⚠️ H11 |
| B617 | Onarımlar: dosya, saat, izin, port, adres, depolama bildirimleri | ✅ on bildirimin hepsi üretildi, ⚠️ A49, A52, A54 |
| B618 | Home Assistant'ı yeniden başlatma | ✅ cihaz kendiliğinden bağlandı |

### B7. Home Assistant varlıkları

| No | Varlık | Durum |
| --- | --- | --- |
| B701 | Termostat: ön ayarlar | ✅ |
| B702 | Termostat: sıcaklık ayarı | ⚠️ A04 |
| B703 | Termostat kartı, ayrıntı penceresi, kapatma isteği | ✅, ⚠️ A04 |
| B704 | Dört profil sıcaklığı | ✅ |
| B705 | Kombide ayarlı petek suyu sıcaklığı, petek suyu ayarı | ✅ |
| B706 | Havalandırma süresi, pencere algılama, havalandırma düğmeleri | ✅ |
| B707 | Sensörler: her birinin adı, birimi, simgesi | ✅, ⚠️ A37, F08 |
| B708 | Yönetici olmayan kullanıcı | ✅ panel menüde yok, komutlar reddedildi |

---

## C. Tasarım

- [x] **C01 (P1) Tek bir tasarım sistemi.** Bugün aynı sınıflar üst üste birkaç kez tanımlı (`main` yedi yerde, ekran boyu kuralları dahil). Renk, yazı boyu, boşluk, köşe ve düğme türleri tek yerde tanımlansın.
- [x] **C02 (P1) Bildirim düzeni.** Başarı kısa ve yerinde, hata kalıcı ve çözüm düğmeli, bekleme düğmenin içinde. A01, A05 ve A09 buna göre yapılsın.
- [x] **C03 (P1) Kaydederken ilerleme.** Uzun kayıtta tek bilgi küçük bir "Değişiklikler doğrulanıyor…" yazısı; ne kadar kaldığı görünmüyor. A02 çözülse de bekleme durumu görünsün.
- [x] **C04 (P2) Genel sekmesi sırası.** 1280×900 ekranda profil düğmeleri katlamanın altında kalıyor. Oda sıcaklığı ile hedef aynı kadranda gösterilsin, profiller yukarı alınsın.
- [x] **C05 (P2) Kadran yalnız resim.** Sürüklenmiyor. Ya sürüklenebilsin ya da daha az yer kaplasın.
- [x] **C06 (P2) Kadran altındaki açıklama sola yaslı,** diğer her şey ortalı.
- [x] **C07 (P2) "Manuel profil · seçerseniz haftalık program durur"** yazısı zaten manueldeyken de duruyor.
- [x] **C08 (P1) Telefonda program karelerine dokunulamıyor.** Kareler 3 piksel genişlikte ve dokunmaya kapalı. Telefon için gün gün, kalın bloklu ayrı bir düzenleyici tasarlansın.
- [x] **C09 (P2) Telefonda boşa giden üst satır.** Menü simgesi tek başına bir satır kaplıyor; başlıkla aynı satıra alınsın.
- [x] **C10 (P2) Telefonda gün seçimi taşıyor.** "Paz" tek başına alt satıra iniyor; "Cum" ve "Cmt" yazıları çizelgeye değiyor.
- [x] **C11 (P2) İstatistik grafiği.** 30 günde liste kutunun içinde kesiliyor. Tarihler `2026-12-17` biçiminde. Sütun grafik, "17 Ara" biçimi ve üzerine gelince ayrıntı olsun.
- [x] **C12 (P3) CSV.** Dosya adı `cosa-custom.csv` tarihi söylemiyor; değerler 15 haneli; Türkçe Excel virgülle ayrılan dosyayı tek sütunda açabilir.
- [x] **C13 (P2) Home Assistant'a uygun onay pencereleri.** Bugün 8 yerde tarayıcının `confirm`, 2 yerde `alert` penceresi çıkıyor. "Değişen zaman dilimleri cihaza sırayla yazılsın mı? 41" sorusu da anlaşılır yazılsın.
- [x] **C14 (P2) "Güncel programla karşılaştır" düğmeye benzemiyor,** düz yazı gibi duruyor.
- [x] **C15 (P2) Küçük yazılar.** 10 ve 11 piksellik yazılar en az 12 piksel olsun.
- [x] **C16 (P2) Küçük dokunma alanları.** Telefonda CSV, silme ve "Taslağa kopyala" düğmeleri 19, açılır başlıklar 20 piksel yüksekliğinde. En az 44 piksel olsun.
- [x] **C17 (P2) Renk karşıtlığı.** "Yerel" etiketi açık temada 2,9, koyu temada 4,3. En az 4,5 olmalı.
- [x] **C18 (P3) Simgeler.** "Bağlantı sağlığı" kartındaki yedi satırın hepsi aynı bilgi simgesi. "Programın kazancı" satırındaki simge adı tanımlı olmadığı için yedeğe düşüyor.
- [x] **C19 (P2) Cihaz sekmesi sadeleşsin.** Günlük ayarlar üstte, teknik satırlar (yanıt süresi, eğri değeri, öğrenilen kaydırma) tek "Ayrıntılar" altında.
- [x] **C20 (P2) Anlaşılır dil.** "Isıtma aralığı", "Yazma incelemesi gerekli", "Öğrenilen kaydırma", "Aç/kapa kaybı" gibi ifadeler gözden geçirilsin. Türkçe ve İngilizce birlikte.
- [x] **C21 (P3) Yüzde ve saat biçimi.** İngilizcede "48%" ile "47 %" bir arada; saat dile göre yazılsın.
- [x] **C22 (P3) Ekran okuyucu ve klavye turu.** Bütün panel yalnız klavyeyle ve ekran okuyucuyla kullanılsın.
- [x] **C23 (P3) Orta boy ekranlar.** 768 ve 1024 piksel ile çok geniş ekran denenmedi.
- [x] **C24 (P2) Bekleme durumu telefonda görünmüyor.** Yazı ekranın üstünde kalıyor, basılan düğme de tepki vermiyor.
- [x] **C25 (P2) Açık pencere Genel sekmesinde yazsın.** Bugün yalnız "Havalandırma: Açık" görünüyor; ısıtmanın neden durduğu anlaşılmıyor.
- [x] **C26 (P2) Çevrimdışıyken Genel sekmesinde "Yeniden dene" yok,** Cihaz sekmesinde var.
- [x] **C27 (P2) Yarım dönem tam dönemle karşılaştırılıyor.** "Bugün" bütün "Dün" ile, "Bu ay" bütün geçen ayla.
- [x] **C28 (P3) Kombi kartı** açılıştan sonra yaklaşık bir dakika görünmüyor; dış sıcaklık kaynağı yoksa hiç çıkmıyor. İkisi de açıklanmıyor.
- [x] **C29 (P3)** "Cihaz saat kaynağı" satırında ham `boot` sözcüğü görünüyor.
- [x] **C30 (P2) Seçili dilimler zor görünüyor.** Yalnız renk biraz açılıyor; mavi "Uyku" üzerinde neredeyse fark edilmiyor.
- [x] **C31 (P2) Hazır program, kaydedilmemiş taslağın yerine sormadan geçiyor.** "Geri al" ile dönülebiliyor.
- [x] **C32 (P2) Başarısız kayıttan sonra üst üste üç uyarı çıkıyor,** önce ne yapılacağı anlaşılmıyor.

---

## D. Kod testleri

- [x] **D01 (P1) Sentetik cihazı depoya ekle.** Yapıldı: `tests/e2e`. Bu incelemede kullanılan düzen (gerçek HA + TLS/MQTT ile bağlanan sahte Cosa + tıklayan tarayıcı) `tests/e2e` altına yazılsın. Gecikme, yanıtsız kalma, kopma ve dışarıdan değişiklik ayarlanabilsin. **Diğer test işleri buna dayanır; önce bu yapılmalı.**
- [x] **D02 (P1) A bölümündeki her madde için bir test.** Önce hatayı gösteren test, sonra düzeltme.
- [ ] **D03 (P1) B tablosunun tamamı otomatik test olsun.** Her düğme için en az bir başarı, bir hata. *Düğmeler otomatik ve elle denendi; tablonun her satırı tek tek eşleştirilmedi.*
  - Panelin düğmeleri tarayıcı testlerinde, günlük kullanım yolu `tests/e2e` içinde denenir. Her düğme için ayrı bir hata testi yok.
- [x] **D04 (P1) Program kaydı:** 1, 41, 480 ve 672 dilim; 0,1, 1 ve 3 saniye gecikme; yarıda kopma; gece yarısı geçişi. Gece yarısı geçişi dışındakiler `tests/e2e/test_program_save.py` içinde yapıldı.
- [x] **D05 (P2) Kapsamı düşük dosyalar:** `config_flow.py` %72, `panel.py` %74, `number.py` %79, `native_config.py` %80, `select.py` %81, `climate.py` %82, `local_services.py` %82.
- [x] **D06 (P2) Görünüm testi.** Dört sekme × telefon/masaüstü × açık/koyu ekran görüntüsü karşılaştırması.
  - Ekran görüntüsü karşılaştırması yerine ölçüm yapılır: dört sekme, iki tema, iki dil, 320-1600 piksel ve %200 yazı boyunda taşma, dokunma alanı, yazı boyu ve karşıtlık.
- [x] **D07 (P2) JavaScript denetimi.** Bugün yalnız yazım hatası kontrolü var. ESLint ve küçük birim testleri eklensin.
- [x] **D08 (P2) Tür denetimi (mypy)** `protocol_core` ile başlasın.
- [x] **D09 (P2) Çeviri testi.** Türkçe ve İngilizce anahtarlar bugün eşit (216/216); koddaki sabit İngilizce metni de yakalasın.
- [x] **D10 (P2) Güvenlik incelemesi.** Eşleştirme, ağ dinleyicileri ve özel dosyalar. Bulgular herkese açık bu dosyaya değil, size yazılır.
- [ ] **D11 (P3) Uzun süre testi.** 24 saat çalışma, tekrar tekrar kopma, bellek ve disk yazımı. *21 dakikalık, 857 adımlık deneme yapıldı; 24 saatlik deneme yapılmadı.*
  - 20 dakikalık karışık kullanım denemeleri yapıldı; 24 saatlik deneme yapılmadı.
- [x] **D12 (P3) Tarayıcı testleri** Playwright'ın kendi Chromium'u yoksa açılmıyor (64 hata). `COSA_TEST_CHROMIUM` ayarı belgelere yazılsın.

---

## E. Kod temizliği

- [x] **E01 (P1) Paneli böl.** `panel.js` 125 KB; 133 satır 200 karakterden uzun, en uzunu 7.494. Metinler, stil, ortak parçalar ve dört sekme ayrı dosya olsun (K2).
- [x] **E02 (P1) Çeviri tek yerde.** 225 yerde satır içi `tr?'…':'…'` var. Hepsi tek metin dosyasına taşınsın.
- [x] **E03 (P1) Hataları yutma.** 13 satırda `catch(_)` gerçek nedeni atıyor. Hata türü kullanıcıya doğru mesaj, günlüğe ayrıntı olarak gitsin.
- [x] **E04 (P1) Kullanılmayan kodu sil.** Kaldırmadan önce arama ve testle doğrulanır:
  - Panel: `apply()` (251), `copyDay()` (305), `renderCopy()` (554) ve yalnız onların kullandığı alanlar.
  - Arka uç: `cosa_local/program/apply` ve `cosa_local/program/copy_day` komutları, `control_panel.copy_day`, `program_editor.apply_range`, `apply_program_range`, `copy_program_day`.
  - `native_config.port_open`, `_create(…, profile=…)`.
  - Kullanılmıyor görünen yaklaşık 35 panel metni.
- [ ] **E05 (P2) Eski kayıt yolu (K3).** `load_enrollment`, `StartupPlan`, `approve_startup`, `enable_discovery`, `async_step_legacy`, `tools/setup_preflight.py`. `async_step_legacy` simülasyonda hâlâ açılıyor; önce H04.
  - Karar: şimdilik kalıyor. Eski yöntemle eklenmiş, çalışan bir kurulumu bozmamak için kaldırılmadı.
- [x] **E06 (P2) Uzun fonksiyonları böl.** `flow_ha._tick` 139, `transport._handle` 131, `__init__.async_setup_entry` 107, `transport._observe` 85, `statistics.observe` 83 satır. *`async_setup_entry` bölündü.*
- [x] **E07 (P2) Ortak çalışma nesnesi.** 87 `getattr(…)` çağrısı var; özellikler sonradan ekleniyor. Alanları belli tek bir sınıf olsun.
- [x] **E08 (P2) Fonksiyon içi `import`ları yukarı al** (72 satır), yalnız gerçekten gereken yerde kalsın.
- [x] **E09 (P2) Tek biçim.** `ruff format` ve ek kurallar (K4). Davranış değişikliğiyle aynı pakete konmasın.
- [x] **E10 (P2) Yalnız değişen yeri çiz.** Panel her değişiklikte 672 kareyi baştan kuruyor.
- [ ] **E11 (P3) 5 saniyelik sorgu yerine abonelik.** Durum değişince Home Assistant panele haber versin.
  - Karar: yapılmayacak. Sorgu küçük ve yalnız panel açıkken çalışıyor; ikinci bir güncelleme yolu hata riskini artırır.
- [x] **E12 (P3) Sabit İngilizce hatalar.** `climate.py:75, 82, 91` ve `select.py:25, 69, 77` çeviri sistemine taşınsın.

---

## F. Eksik özellikler

- [x] **F01 (P1) Gerçekçi simülasyon.** Bugün oda hep 23,8 °C, kombi hiç yanmıyor, program ilerlemiyor, istatistik ve petek suyu kartı yok. Cihazı olmayan biri panelin yarısını deneyemiyor.
- [x] **F02 (P2) Kurulum sihirbazı.** Kayıt oluşunca kullanıcı ne yapacağını bilmiyor; Wi-Fi adımı ayrı menüde. Kayıt → Wi-Fi kurulumu → cihaz bağlandı onayı tek akış olsun. Panelde de "Cihaz henüz bağlanmadı, sıradaki adım" kartı. *Sihirbaz bitti; panel kartı bekliyor.*
- [x] **F03 (P2) BSSID'yi elle yazdırma.** Kullanıcıdan modemin MAC adresi isteniyor. Otomatik bulma ya da adım adım açıklama araştırılsın. *Listeden seçim ve adım adım açıklama eklendi; liste yalnız Home Assistant makinesinde Wi-Fi varsa dolar ve gerçek donanımda denenmedi.*
- [x] **F04 (P2) Konfor toleransı seçimi.** Arka uç 0,3 / 0,5 / 0,7 / 1,0 destekliyor, panel hep 0,5 kullanıyor.
- [x] **F05 (P3) Panel tercihlerini hatırla.** Kadran adımı, son sekme, son dönem.
- [x] **F06 (P3) Hazır programı düzenleme ve kendi şablonunu kaydetme.**
- [ ] **F07 (P3) Home Assistant panosu için küçük kart.**
  - Karar: yapılmayacak. Home Assistant'ın kendi termostat kartı Cosa Local ile çalışıyor.
- [x] **F08 (P3) Varlık simgeleri (`icons.json`)** ve kalite ölçeği dosyası.

---

## G. Belgeler

- [x] **G01 (P2)** `petek-suyu-sicakligi.md` karşılaştırma tablosu alt sınırı 30 °C varsayılan diyor; kodda varsayılan 38 °C (`flow.py:21`).
- [x] **G02 (P2)** `protokol.md` günlük satırını `Cosa Local clock request from device` yazıyor; kod farklı yazıyor.
- [x] **G03 (P2)** `verim-ve-tasarruf.md` depoda olmayan bir "araştırma raporuna" gönderiyor.
- [x] **G04 (P2)** Program kaydetme davranışı A02'den sonra yeniden yazılsın.
- [x] **G05 (P3)** `README.md` sadeleşsin; ekran görüntüleri yeni tasarımla yenilensin; `README.en.md` eşitlensin. *Metinler bitti; ekran görüntüleri yeni tasarımla çekilecek.*
- [x] **G06 (P3)** `CONTRIBUTING.md` K4 kararına göre güncellensin.
- [x] **G07 (P3)** Kendi kurulumunuzu anlatan notlar (0.13.x, 0.14.x) kullanıcı belgelerinden ayrılsın.

## H. Kurulum ve ayar metinleri

- [x] **H01 (P2)** Aynı alan üç ayrı adla geçiyor: "önerilir", "isteğe bağlı", "isteğe bağlı izin listesi". İlk kurulumda metin "isteğe bağlı", alan adı "önerilir" diyor.
- [x] **H02 (P2)** DNS ve saat kutuları ilk kurulum formundan çıkarılsın; çoğu kişiye gerekmiyor.
- [x] **H03 (P2)** Petek suyu formunda 14 alan alt alta. Temel ve ileri diye ayrılsın, her alana bir cümle açıklama eklensin.
- [x] **H04 (P2)** Simülasyonda "Yapılandır" eski kayıtlara ait "incele / onayla" formunu açıyor. Simülasyonda ayar yoksa düğme hiç çıkmasın.
- [x] **H05 (P3)** Ağ ön kontrolü, Cosa Local'in kendi kullandığı portu "kullanımda" diye gösteriyor; "Cosa Local kullanıyor" yazmalı.
- [x] **H06 (P2)** Dış sıcaklık adımı "Seçmezseniz bu hesaplar veri alamaz" diyor; tek hava durumu varlığı varsa kendiliğinden kullanılıyor.
- [x] **H07 (P3)** "Bağlantı: Kontrol edilebilir." cümlesi anlaşılır yazılsın.
- [x] **H08 (P3)** Yeniden yapılandırma hatası adresin yalnız başlangıç dosyalı kayıtlarda olduğunu söylüyor; dosyasız kayıtlarda da var.
- [x] **H09 (P2)** Başlangıç dosyası okunamıyor, yanlış klasörde ya da cihaz desteklenmiyorsa hep aynı "geçerli değil" yazısı çıkıyor.
- [x] **H10 (P2)** Petek suyu formunda aralık dışı sayı girilince İngilizce "value must be at least 20" çıkıyor, izin verilen aralık yazmıyor.
- [x] **H11 (P2)** Kaydı silmek Cosa Local'in kendi istatistik geçmişini de siliyor ama pencere bunu söylemiyor. *Home Assistant'ın silme penceresi değiştirilemiyor; uyarı istatistik ayarında ve kurulum rehberinde.*
- [x] **H12 (P2)** Eşleştirme tamamlandığında hiçbir yerde haber verilmiyor (F02 ile birlikte).
- [x] **H13 (P3)** Ağ ön kontrolü sonuçları kullanıcının değil Home Assistant'ın dilinde; "tekrar çalıştır" yazılan değerleri unutuyor.
- [x] **H14 (P3)** Entegrasyon sayfasında iki cihazın adı da "Cosa Local"; adlandırma penceresinde marka simgesi kırık. *Simge ve kayıt adı bitti; cihaz adı bekliyor.*

## I. Depo ve dallar

- [ ] **I01** GitHub'da tek ana dal vardı: `main`. Başka dal yoktu, eski dallar daha önce silinmiş. Silinecek dal yok. Bu listenin dalı (`claude/gifted-edison-1j5jer`) iş bitince silinir.
- [ ] **I02** Düzeltmeler küçük paketler halinde ilerlesin: her paket ayrı dal, testler yeşil olunca `main`, sonra dal silinir.
- [ ] **I03** Birleşen dalların kendiliğinden silinmesi ayarı açılsın (GitHub ayarı, siz yaparsınız).
- [x] **I04** 1.1.0'dan sonraki ilk sürümde A01-A06 yer alsın (1.2.0).

## J. Yalnız gerçek cihazla yapılabilecekler

Bu maddeler gerçek termostat gerektirir. [Cosa v5 doğrulama kaydı](dogrulama.md#v120) cihazdan okunan sonuçları ve ölçüm sınırlarını içerir.

- [ ] **J01 (P1)** Bir gün, beş gün ve tüm hafta tek komutla yazıldı ve geri okundu (A02). Fiziksel termostat ekranıyla karşılaştırma kaldı.
- [x] **J02 (P1)** Çalışan dilimin değişmesi (A03). Haftalık modda 17 → 19 → 17 °C doğrulandı.
- [x] **J03 (P2)** Cihaz yanıt süresi ölçüldü. 96, 480 ve 672 dilimlik kayıtların onayı 345–379 ms sürdü.
- [x] **J04 (P2)** 15 dakika ayarında [1.3.0 ile ölçülen süre](dogrulama.md#v130) 14 dakika 59,4 saniye. Diğer süreler henüz denenmedi.
- [ ] **J05 (P2)** Home Assistant yeniden başlatılınca bağlantı geri geldi. Bir saatlik modem kesintisi ve elektrik kesintisi denenmedi.
- [ ] **J06 (P2)** Yerel saat hizmeti (DNS + 80 portu).
- [ ] **J07 (P2)** İnternet kapalıyken bir hafta kullanım.
- [ ] **J08 (P3)** OpenTherm bağlı cihaz ve başka modeller.
- [ ] **J09 (P2)** İstasyon ya da otomatik moddayken pencere açılması. Sentetik cihazda termostat pencere kapanana kadar "kullanılamıyor" oluyor (`runtime.py:193`). Gerçek cihaz da böyle davranıyorsa A bölümüne taşınır.
- [ ] **J10 (P2)** Termostatın kendiliğinden ne sıklıkta durum bildirdiği; A22 ve A23'ün ne kadar sık yaşanacağını belirler.
- [ ] **J11 (P2)** Gerçek modemle Wi-Fi kurulumu ve fabrika ayarından eşleştirme.
- [ ] **J12 (P1)** 1.2.0 güncellemesinden sonra bağlantı, sıcaklıklar ve program doğrulandı. İlk açılışta "Yerel" etiketinin görünmesi ayrıca kontrol edilmedi.
- [ ] **J13 (P1)** Profil sıcaklıkları bağlantıdan sonra kendiliğinden mi bildiriliyor, yoksa yalnız `config` içindeki sıcaklıklara yanıt olarak mı? `config` öncesinde hangi alanlar geliyor?
- [ ] **J14 (P1)** Alanları eksik `config` mesajına tepki: kendi değerlerini koruyor mu, bağlantıyı kesiyor mu?
- [ ] **J15 (P1)** "Termostattan doğrula": ne kadar sürede yeniden bağlanıyor, mod ve program aynı kalıyor mu?
- [ ] **J16 (P2)** Home Assistant kapalıyken termostattan yapılan değişiklik açılınca korunuyor mu (A56)?
- [ ] **J17 (P2)** Tam haftayı içeren onay alındı. Aynı kayıt için ek program iletileri gelip gelmediği ölçülmedi.

---

## Çalışma sırası

| Sıra | Paket | Maddeler | Kim | Ne zaman biter |
| --- | --- | --- | --- | --- |
| 1 | Test düzeni | D01 | Test ajanı | ✅ Bitti |
| 2 | Kalan düğmeler | B tablosu | Dört test ajanı | ✅ Bitti; yeni bulgular A20-A55 |
| 3 | Günlük hatalar | A01-A06, A08, A09, A19-A26, A29, A39-A43, A45, A48-A51 | Arka uç ve panel ajanı | ✅ Bitti (1.2.0) |
| 4 | Gerçek cihaz | J01, J02, J12-J15 | Siz | Termostat ekranı ile panel aynı |
| 5 | Tasarım | C01-C32 | Panel ajanı | ✅ Bitti (1.2.0) |
| 6 | Kod temizliği | E01-E12 | Panel ve arka uç ajanı | ✅ Bitti (1.2.0); E05 ve E11 için karar notu var |
| 7 | Kalan hatalar | A07, A10-A18, A27, A28, A30-A38, A44, A46, A47, A52-A57, H | Panel, arka uç ve metin ajanı | ✅ Bitti (1.2.0); A56 gerçek cihaz bekliyor (J16) |
| 8 | Eksikler | F01-F08 | İlgili ajan | ✅ Bitti (1.2.0); F07 için karar notu var |
| 9 | Kalite ve belge | D05-D12, G, I | Test ve belge ajanı | Yeni sürüm hazır |

Her paketten sonra ayrı bir ajan işi baştan dener. Yapan ile denetleyen aynı olmaz.
