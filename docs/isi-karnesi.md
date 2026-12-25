# Isı karnesi, gaz ve faturalar

> **Kısaca**
> - Panelin **İstatistik** sekmesindeki iki kart, evinizin ısıyı nasıl tuttuğunu ve gazın nereye gittiğini gösterir.
> - Gaz miktarı ve tutarı Home Assistant'ın **Enerji** sayfasından okunur. Orada hiçbir şey değiştirilmez.
> - Hepsi tahmindir. Yeterli kayıt yoksa sayı yerine neyin eksik olduğu yazar.
> - Bu kartlar termostata komut göndermez.

Kod: `home_report.py` (hesap), `gas.py` (faturalar), `gas_ha.py` (Home Assistant'tan okuma).

## Gaz kaynağı

Faturanızı ya da sayacınızı Home Assistant'ta **Ayarlar → Panolar → Enerji → Gaz tüketimi** bölümüne eklediyseniz başka bir şey yapmanız gerekmez. Birden fazla gaz kaynağı varsa **Yapılandır → Gaz ve faturalar** bölümünde birini seçin.

| Ayar | Ne yapar? |
| --- | --- |
| Gaz verisini kullan | Kapalıysa kartlar yalnız Cosa'nın kayıtlarını kullanır |
| Gaz kaynağı | Boşsa ve tek kaynak varsa o kullanılır |
| Fatura kaydının tarihi neyi gösterir? | Dönemin sonunu ya da başını; yalnız elle girilen faturalar için |
| 1 m³ gazın enerjisi | m³ ile kWh arasında çevirmek için, başlangıçta 10,64 kWh |

**Birimler:** Gaz, Enerji sayfasına hangi birimle girildiyse o birimle gösterilir ve kendi geçmişiyle karşılaştırılır. m³, L, ft³ gibi hacimler ile kWh, MWh gibi enerjiler birbirine de çevrilir. Çevrilemeyen bir birimde yalnız kendi içinde karşılaştırma yapılır; yüzdeler birime bağlı değildir. 10,64 kWh/m³, doğal gaz faturalarında esas alınan 9155 kcal/m³ üst ısıl değerdir (EPDK 4416 sayılı karar). Faturanızda başka bir değer yazıyorsa onu girin.

**Dönemler:** Kayıtların arası genellikle 5 günden uzunsa bunlar fatura sayılır:

- Her fatura, bir önceki faturanın tarihinden kendi tarihine kadar olan günleri kapsar.
- Bütün faturalar ayın 1'inde kayıtlıysa her biri o takvim ayının faturası sayılır.
- İki kayıt arasında 130 günden fazla varsa arada eksik fatura olduğu kabul edilir ve dönem bir ay alınır.
- Sayaçta tüketim ve bedel yalnız tamamlanmış günlerden toplanır.
- Tutar başka bir güne yazılmışsa en çok 10 gün uzaktaki faturaya eklenir.

Her gün artan bir sayaçta dönemler takvim aylarıdır.

## Isıyı tutma

Isıtmanın kapalı olduğu tam saatlerde odanın saatte kaç derece soğuduğu. Isıtma kapandıktan sonraki ilk saat, petekler hâlâ sıcak olduğu için sayılmaz. En az 12 saat gerekir; son 90 gün kullanılır. Güneşli saatler ve komşu daireler soğumayı yavaşlatır, bu yüzden değer yalnız binanın değil, evin yaşanan hâlidir.

## Isınma hızı

Hedefin en az 1 °C altındayken başlayan her ısınma, oda hedefe 0,2 °C yaklaşana kadar ölçülür. Hedef değişirse, pencere açılırsa ya da kayıt kesilirse o ölçüm atılır. En az 3 ölçüm gerekir. Ölçümler 1.3.0 ile başlar; önceki kayıtlar saatlik ortalama olduğu için kullanılamaz.

Kartın altındaki "ev yaklaşık 17:40 saatinde 22 °C olur" cümlesi bu ölçümlerden, odanın şimdiki sıcaklığından ve programdaki sıradaki ısıtmadan hesaplanır. En az 8 ölçüm farklı havalarda yapılmışsa dış sıcaklık da hesaba katılır. Tahmini bitişe kadar program hedefi değişirse saat gösterilmez. Ev çok erken ısınıyorsa programdaki saati geç, ısınmıyorsa erkene alabilirsiniz; Cosa Local bunu kendisi yapmaz.

## Soğuğun bedeli

```text
bedel = (gaz − sıcak su payı) / Σ max(0, Ti − 2,8 − To) × 24          (1 °C ve gün başına)
```

Isıtma yapılmayan günlerin (ısı talebi sürenin %1'inden az) ihtiyacı sıfır sayılır. Yalnız en az %80'inde dış sıcaklık kaydı olan ve ısıtma gerektiren dönemler sayılır. 2,8 K, güneş, insan ve cihazların ısısıdır ([kaynağı](verim-ve-tasarruf.md#bedava-ısı-g-enerji-imzası-prism)).

**Sıcak su ve ocak payı** sırayla şuradan bulunur:

1. Haziran-Eylül faturalarının ortancası (güney yarım kürede Aralık-Mart).
2. En az 4 kayıtlı dönem varsa gaz ile soğuk arasındaki doğrunun, soğuk sıfırken gösterdiği değer.
3. İkisi de yoksa sıcak su payı bilinmez. Soğuğun bedeli ve hava etkisi hesaplanmaz, yalnız toplam günlük tüketim farkı gösterilir.

## Önceki döneme göre karşılaştırma

Son dönem, bir yıl önceki aynı dönemle, o yoksa ondan önceki dönemle gün başına karşılaştırılır:

```text
havanın etkisi = ısıtma_önce × (soğuk_şimdi / soğuk_önce − 1) / gaz_önce
kalan fark     = toplam değişim − havanın etkisi
```

`soğuk`, iki dönemde de aynı oda sıcaklığıyla (ısıtma yapılan günlerin ortalaması) hesaplanan derece-saattir. Böylece odayı daha serin tutmak ya da programı değiştirmek "Kalan fark" bölümünde görünür. Bu bölüme misafir, tatil, rüzgâr ve güneş gibi hesaba girmeyen her şey de dâhildir. Cosa kaydı olmayan eski faturalarda yalnız toplam fark yazar.

Gaz kaynağı yoksa iki takvim ayının ısıtma süreleri aynı yöntemle karşılaştırılır; her iki ayda da en az 7 gün kayıt gerekir. Isıtma süresi gaz değildir: petek suyu sıcaklığı değişirse aynı sürede farklı gaz yanar.

## Kaynaklar

- Enerji Piyasası Düzenleme Kurulu, 4416 sayılı karar (23.05.2013). https://www.lexpera.com.tr/mevzuat/kurul-kararlari/enerji-piyasasi-duzenleme-kurulunun-23-5-2013-tarihli-ve-4416-sayili-karari-4416
- Derece-gün ve enerji imzası yöntemi: [verim ve tasarruf tahmini](verim-ve-tasarruf.md#kaynaklar).
- *Application of simple 2R2C model on large-scale smart thermostat data*. https://experts.illinois.edu/en/publications/application-of-simple-2r2c-model-on-large-scale-smart-thermostat-/ (evin zaman sabitini termostat verisinden çıkaran benzer bir çalışma; buradaki hesap daha basittir)
