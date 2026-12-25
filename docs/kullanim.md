# Günlük kullanım

## Haftalık program

- Program haftanın yedi gününü 15 dakikalık dilimlerle, dört profille (Evde, Uyku, Dışarıda, Özel) tanımlar.
- Panelde yaptığınız değişiklikler önce **taslaktır**. **Kaydet**'i seçene kadar termostata hiçbir şey gitmez. Taslak başka sayfaya geçince, sayfa yenilenince ve Home Assistant yeniden başlayınca durur.
- Kaydedince programın **tamamı tek komutla** gider. Ya hepsi kaydedilir ya da hiçbiri; yarım program kalmaz.
- Kayıt, termostat aynı programı kendisi bildirince onaylanır. Onay gelmezse komut kendiliğinden tekrarlanmaz; ekran bunu söyler ve termostatın gerçek durumunu yeniden okutmanızı sağlar.
- O an çalışan dilimi de değiştirebilirsiniz. Termostat haftalık programdaysa yeni profile hemen geçer.
- Siz kaydederken termostattan da değişiklik yapılırsa ekran uyarır. Programı kontrol edip gerekirse yeniden kaydedin.
- Kayıt sırasında gelen bir otomasyon hata vermez, kayıttan sonra uygulanır.
- Sık kullandığınız programları **Hazır programlar** bölümünde kendi adınızla şablon olarak saklayabilirsiniz (en çok 20 tane). Bir şablonu uygulamak yalnız taslağı değiştirir; termostata yazmak için yine **Kaydet**'i seçin. Şablonları Home Assistant saklar; cihazın kaydını silerseniz onlar da silinir.

Tek komutla kayıt ve eski programı geri yükleme, Cosa Local 1.2.0 ile gerçek bir Cosa v5 üzerinde [doğrulandı](dogrulama.md#tek-komutla-kayıt).

## Hedef sıcaklık

**+** ve **−** düğmeleri, termostat kartı ve otomasyonlar aynı şeyi yapar:

- "Özel" profili haftalık programda kullanılmıyorsa sıcaklık Özel profile yazılır ve termostat manuel moda geçer.
- "Özel" programda kullanılıyorsa o an çalışan profilin sıcaklığı kalıcı olarak değişir; mod aynı kalır.

Bütün ekranların ne gösterdiği ve düğmelerin ne yaptığı: [ekranlar](ekranlar.md). Hazır otomasyonlar: [örnekler](ornekler.md).

## Termostata dokununca açılan pencere

Home Assistant'ın herhangi bir yerinde termostata dokununca Cosa Local'in kendi penceresi açılır: kadran, bugünün programı, profiller ve havalandırma. Üstteki geçmiş ve ayar düğmeleri Home Assistant'ındır. Güncellemeden sonra pencere boş görünürse sayfayı yenileyin; mobil uygulamada uygulamayı kapatıp açın.

## Ana ekran kartı

Panonuzda **Düzenle → Kart ekle** deyip listeden **Cosa Local**'i seçin. Ayrıca bir şey kurmak gerekmez. Listede yoksa sayfayı yenileyin, mobil uygulamada uygulamayı kapatıp açın.

- **Büyük** kart bugünün programını, sıradaki değişimi, hedefi, profilleri ve havalandırmayı gösterir. **Küçük** kart tek satırdır.
- + ve − hedefi 0,5 °C değiştirir. Art arda basarsanız yalnız son değer gönderilir. Onaylanmayan değer 15 saniye sonra kaybolur; komut yeniden gönderilmez.
- Sıcaklığa ya da program şeridine dokununca Cosa Local paneli açılır.
- Program evde olmadığınız saatleri gösterdiği için yalnız Home Assistant yöneticileri görür. Diğer kullanıcılarda kart programsız çalışır.

## Geçmiş ve istatistikler

Panel, termostatın ısı istediği süreyi gösterir. Bu, brülörün yandığı süre ya da gaz tüketimi değildir. Tasarruf rakamları [hesaptır](verim-ve-tasarruf.md), sayaç ölçümü değildir.

**Yapılandır → İstatistik ve depolama** ayarları:

| Ayar | Seçenekler | Varsayılan |
| --- | --- | --- |
| İstatistik topla | Açık / kapalı | Açık |
| Dış sıcaklığı da kaydet | Açık / kapalı | Açık |
| Kayıt aralığı | 15, 30, 60, 120 dakika | 15 dakika |
| Saklama süresi | 7, 30, 90, 180 gün, sınırsız | Sınırsız |

- Kayıt aralığı uzadıkça elektrik kesintisinde kaybolabilecek son ölçümler artar. Normal kapanışta bekleyen veriler diske yazılmaya çalışılır. Depolama hatasında veya yazma işlemi kesilirse son ölçümler kaydedilmeyebilir.
- Kayıtları Home Assistant kendi içinde saklar. Biten günler bir kez yazılır; kayıt aralığında yalnız son bir iki gün yenilenir. Bir yıl yaklaşık 1,5 MB yer tutar.
- **Bu yıl** dönemi, bu yılı geçen yılla ay ay karşılaştırır: günde ortalama ısıtma, dış sıcaklık ve oda. Süren ay, geçen yılın aynı gününe kadar olan kısmıyla karşılaştırılır.
- **Tarih seç** ile bir seferde en fazla 3 yıl gösterilir. Daha eski kayıtlar silinmez, başka bir aralıkla açılır.
- Saklama süresini kısaltınca eski kayıtlar silinir. Silinecek kayıt varsa önce tarih yazılır ve onayınız istenir.
- Dış sıcaklık kaydını kapatırsanız anlık öneriler çalışır, ama tasarruf tahmini için kayıt birikmez.
- [Isı karnesi ve gaz karşılaştırması](isi-karnesi.md) bütün kayıtları kullanır; yukarıda seçilen dönemden etkilenmez.
- Panelin **İstatistik** sekmesinden seçili dönemi CSV olarak indirebilir ya da bu cihazın bütün istatistiklerini silebilirsiniz. Silmek petek suyu öğrenmesini değiştirmez.
- Kaydı Home Assistant'tan silerseniz istatistikler de silinir.

## Kimler kullanabilir

Panel yalnız Home Assistant yöneticilerine açıktır. Diğer kullanıcılar, kendileriyle paylaşılan panolardaki Cosa varlıklarını Home Assistant izinleri kapsamında kullanabilir.
