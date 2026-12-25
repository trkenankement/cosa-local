# Ekranlar

Cosa Local'in üç ekranı var. Üçü de aynı termostatı yönetir; birinde yaptığınız değişiklik ötekilerde de görünür.

| Ekran | Nerede? | Kim görür? |
| --- | --- | --- |
| [Panel](#panel) | Sol menüde **Cosa Local** | Yalnız Home Assistant yöneticileri |
| [Termostat penceresi](#termostat-penceresi) | Home Assistant'ta Cosa termostatına dokununca | Varlığa erişebilen kullanıcılar. Program şeridi, bugünkü ısıtma süresi ve panel bağlantısı yalnız yöneticilerde |
| [Ana ekran kartı](#ana-ekran-kartı) | Panonuza siz eklerseniz | Panoya ve ilgili varlığa erişebilen kullanıcılar. Program şeridi ve bugünkü ısıtma süresi yalnız yöneticilerde |

Program evde olmadığınız saatleri ele verdiği için yönetici olmayanlara gösterilmez.

## Panel

| Sekme | Ne var? |
| --- | --- |
| Genel | Kadran, haftalık program ya da profil seçimi, havalandırma |
| Program | Haftalık program ve şablonlar |
| İstatistik | Isıtma süresi, konfor, tasarruf tahmini; altta **Evinizin ısı karnesi** ve **Gaz ve faturalar** |
| Cihaz | Termostat ayarları, bağlantı ve teknik bilgiler |

İstatistik sekmesinin altındaki iki kutu yalnız bilgi verir, termostata komut göndermez.

![Isı karnesi, gaz ve faturalar](img/isi-karnesi.webp)

- **Isıyı tutma**: 12 saat ısıtmasız kayıt birikince görünür.
- **Isınma hızı** ve **ev kaçta ısınır**: ölçülebilen ilk 3 ısınmanın ardından görünür.
- **Soğuğun bedeli** ve fatura karşılaştırması: Enerji sayfasında gaz kaynağı gerekir. Gaz hangi birimle girildiyse o birimle gösterilir.

Hesapların ayrıntısı: [ısı karnesi](isi-karnesi.md).

## Termostat penceresi

![Termostat penceresi](img/pencere.webp)

Home Assistant'ın kendi termostat penceresinin yerine açılır. Üstteki kapatma, geçmiş, ayar ve menü düğmeleri Home Assistant'ındır.

| Ne yaparsanız? | Ne olur? |
| --- | --- |
| Kadranı sürükleme | Bırakınca tek komut gider |
| − ve + | 0,5 °C; son basıştan yaklaşık 1 saniye sonra tek komut gider |
| Program | Haftalık programa döner |
| Evde, Uyku, Dışarıda, Özel | O profil elle seçilir |
| Havalandır | Isıtmayı ayarlı süre kadar durdurur; düğme "bitir" olur |
| Program şeridi ya da "paneli aç" | Pencere kapanır, panel açılır |

- Sıcaklık değişikliğinin etkisi Özel profilin haftalık programda kullanılıp kullanılmadığına bağlıdır. [Hedef sıcaklık davranışı](kullanim.md#hedef-sıcaklık) iki durumu açıklar.
- Soluk sayı, termostatın henüz onaylamadığı hedeftir. 15 saniyede onay gelmezse eski değer geri gelir; komut yeniden gönderilmez.
- Havalandırma sırasında sıcaklık ve profil düğmeleri kilitlidir. Home Assistant'tan başlatıldıysa tahmini bitiş yazar.
- Termostata ulaşılamıyorsa Home Assistant'ın kendi penceresi açılır.

## Ana ekran kartı

![Büyük ve küçük kart](img/kart.webp)

Kendiliğinden eklenmez ve mevcut kartlarınızı değiştirmez. Panonuzda **Düzenle → Kart ekle → Cosa Local** ile ekleyin; boyunu **Büyük** ya da **Küçük** seçin. Düğmeler penceredekiyle aynı çalışır. Sıcaklığa ya da program şeridine dokununca panel açılır.

## Güncellemeden sonra

Home Assistant'ı yeniden başlatın, sonra tarayıcıda sayfayı yenileyin; mobil uygulamada uygulamayı kapatıp açın. Eski sayfa açık kalırsa termostat penceresi boş görünebilir ve kart listede çıkmaz.

Yukarıdaki resimler [simülasyondan](kurulum.md) alındı; sayılar uydurmadır.
