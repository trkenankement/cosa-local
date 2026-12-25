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

## Geçmiş ve istatistikler

Panel, termostatın ısı istediği süreyi gösterir. Bu, brülörün yandığı süre ya da gaz tüketimi değildir. Tasarruf rakamları [hesaptır](verim-ve-tasarruf.md), sayaç ölçümü değildir.

**Yapılandır → İstatistik ve depolama** ayarları:

| Ayar | Seçenekler | Varsayılan |
| --- | --- | --- |
| İstatistik topla | Açık / kapalı | Açık |
| Dış sıcaklığı da kaydet | Açık / kapalı | Açık |
| Kayıt aralığı | 15, 30, 60, 120 dakika | 15 dakika |
| Saklama süresi | 7, 30, 90, 180, 367 gün | 367 gün |

- Kayıt aralığı uzadıkça elektrik kesintisinde kaybolabilecek son ölçümler artar. Normal kapanışta hiçbir şey kaybolmaz.
- Saklama süresini kısaltınca eski kayıtlar silinir. Silinecek kayıt varsa önce tarih yazılır ve onayınız istenir.
- Dış sıcaklık kaydını kapatırsanız anlık öneriler çalışır, ama tasarruf tahmini için kayıt birikmez.
- Panelin **İstatistik** sekmesinden seçili dönemi CSV olarak indirebilir ya da bu cihazın bütün istatistiklerini silebilirsiniz. Silmek petek suyu öğrenmesini değiştirmez.
- Kaydı Home Assistant'tan silerseniz istatistikler de silinir.

## Kimler kullanabilir

Panel yalnız Home Assistant yöneticilerine açıktır. Diğer kullanıcılar, kendileriyle paylaşılan panolardaki Cosa varlıklarını Home Assistant izinleri kapsamında kullanabilir.
