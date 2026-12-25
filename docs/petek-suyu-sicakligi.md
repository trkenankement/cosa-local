# Petek suyu sıcaklığı

> **Kısaca**
> - Petek suyu sıcaklığı (kalorifer suyu), kombiden peteklere giden suyun sıcaklığıdır. Dışarısı ılıkken onu düşük tutmak yoğuşmalı kombide gaz kazandırır.
> - Cosa Local dış sıcaklığa göre bir ısıtma eğrisi hesaplar, oda hedefin altında ya da üstünde kaldıkça düzeltir. Sonuç **Önerilen petek suyu sıcaklığı** sensöründe ve panelin **Cihaz** sekmesinde görünür.
> - Cosa röleyle bağlıysa öneriyi kombinin panelinden elle girersiniz. Kombiniz Home Assistant'a başka bir yoldan (OpenTherm vb.) bağlıysa değer otomatik yazılabilir.
> - Ayarlar: **Cosa Local → Yapılandır → Petek suyu sıcaklığı**.

Cosa Local üç terimi toplayıp sınırlar arasında tutar:

```text
gidiş suyu = ısıtma eğrisi + oda düzeltmesi + öğrenilen kaydırma
```

Sonuç **Önerilen petek suyu sıcaklığı** sensöründe ve panelin Cihaz sekmesinde görünür. Elle ayar için, modelin son haftanın ölçülen ihtiyacına göre yuvarladığı değerdir. Otomatik yazma seçilmişse hesap o anki ihtiyaca göre yapılır. Bir hesap raporu varsa anlık model değeri sensörün `calculated` özniteliğindedir. Kullanım (musluk) suyu bu hesaba dahil değildir.

## Isıtma eğrileri

Aşağıda `Ti` oda hedefi, `To` dış sıcaklığın yaklaşık üç saatlik üstel ortalamasıdır.

### Radyatör yasası (varsayılan)

Radyatörün verdiği ısı `Q = K × ΔTⁿ` bağıntısıyla ifade edilir (EN 442). Binanın ısı ihtiyacı iç ve dış sıcaklık farkıyla orantılı kabul edilip bu bağıntı su sıcaklığı için çözülür:

```text
yük   = (Ti − To) / (20 − To_tasarım)
gidiş = Ti + (ortalama_tasarım − 20) × yük^(1/n) + (gidiş_tasarım − dönüş_tasarım) × yük / 2
```

Kombi pompası sabit debide çalıştığı için gidiş-dönüş farkı yükle orantılı alınır. Logaritmik ortalama sıcaklık farkıyla yapılan tam çözüm (`gidiş = Ti + s / (1 − e^(−s/ΔT_lm))`) varsayılan ayarlarda bu formülden en fazla 0,1 K ayrılır, bu yüzden basit biçim korunur.

Yük oranı 1,5'te kesilir. Tasarım sıcaklığından soğuk havada eğri yükselmeye devam eder, üst sınır sonucu tutar.

**İç ısı kazancı** (varsayılan 0 K): güneş, insanlar ve cihazların verdiği bedava ısı, iç-dış sıcaklık farkı cinsinden. Isıtma `oda hedefi − kazanç` dış sıcaklığında durur, tasarım noktası değişmez:

```text
yük = (Ti − kazanç − To) / (20 − kazanç − To_tasarım)
```

Yaygın değerler 2-4 K'dır. Ilık havada önerinin fazla çıktığını görürseniz artırın. Yalnız radyatör yasasını etkiler.

Radyatörde `n = 1,3`, yerden ısıtmada `n = 1,1` alınır. Üs radyatöre göre değişir. [DTU'nun bir vaka çalışmasında](https://backend.orbit.dtu.dk/ws/files/138125386/Case_study_of_low_temperature_heating.pdf) ölçülen değer 1,15'e yakın çıkmıştır. Logaritmik sıcaklık farkı yerine aritmetik ortalama kullanılır. Düşük debide [bu yaklaşımın hatası büyüyebilir](https://www.rehva.eu/rehva-journal/chapter/can-we-still-trust-in-en-442-new-operating-definitions-for-radiators-part-1-measurements-and-simulations-1).

### Viessmann eğrisi

```text
D     = To − Ti
gidiş = Ti + kaydırma − eğim × D × (1,4347 + 0,021 × D + 247,9·10⁻⁶ × D²)
```

Formül Viessmann'ın resmi bir belgesinden değil, [topluluk kaynaklarından](https://github.com/Flost42600/vitocal-card) alınmıştır. Viessmann kılavuzları fabrika eğimini 1,4 verir.

### Doğrusal (reset oranı)

```text
gidiş = Ti + eğim × (Ti − To) + kaydırma
```

[Tekmar'ın dış hava kompanzasyonu belgelerindeki](https://www.watts.com/dfsmedia/0533dbba17714b1ab581ab07a4cbb521/81466-source/638944542760000000/365-d-06.pdf) reset oranı yaklaşımıdır.

### SAT eğrisi

```text
şekil = 4 × (Ti − 20) + 0,03 × (To − 20)² − 0,4 × (To − 20)
gidiş = taban + eğim / 4 × şekil + kaydırma        (taban: radyatör 27,2, yerden ısıtma 20)
```

[Smart Autotune Thermostat](https://github.com/Alexwijn/SAT) projesinin eğrisidir. Formül burada bağımsız olarak yazılmıştır.

### Karşılaştırma

Oda hedefi 21 °C, diğer ayarlar varsayılan (tasarım −3 °C'de 60/45, eğim 1,4). Değerler eğrinin kendi sonucudur; en düşük (varsayılan 38 °C) ve en yüksek (varsayılan 65 °C) su sıcaklığı sonra uygulanır. Örneğin 15 °C'de dört eğri de 38 °C önerir.

| Dış sıcaklık | Radyatör yasası | Viessmann | Doğrusal | SAT |
| ---: | ---: | ---: | ---: | ---: |
| 15 °C | 35 | 32 | 29 | 30 |
| 10 °C | 43 | 40 | 36 | 31 |
| 5 °C | 51 | 47 | 43 | 33 |
| 0 °C | 58 | 53 | 50 | 36 |
| −3 °C | 62 | 57 | 55 | 37 |
| −10 °C | 72 | 65 | 64 | 42 |

Aynı eğim sayısı her eğride aynı anlama gelmez. SAT eğrisi, kendi PID düzeltmesiyle birlikte kullanılmak üzere tasarlandığı için burada belirgin biçimde düşük kalır. Yöntem değiştirirken eğimi de yeniden ayarlayın.

## Oda düzeltmesi

```text
düzeltme = kazanç × (Ti − oda)      (±8 K ile sınırlı, varsayılan kazanç 2)
```

Hava eğrisi güneşi, misafiri, açık kapıyı görmez. Oda geri beslemesi bunu kapatır. [Salford Üniversitesi'nin BEAMA için yaptığı test evinde](https://www.beama.org.uk/static/7f5ebe31-04e1-470e-9befd249359959d9/15d07ed2-35d0-4c9f-90f958f81e9425f6/Salford-tests-on-load-and-weather-compensation.pdf) (2021), OpenTherm ile modülasyon yapan oda geri beslemeli kontrol, aç/kapa termostata göre kışlık testte %15, ilkbahar testinde %9 daha az gaz kullandı. İyi ayarlanmış bir sistemde fark %7-8'e indi. Bu rakamlar Cosa Local'in tasarrufu değildir. Testteki kontrol cihazları kombiyi doğrudan modüle ediyordu.

## Öğrenilen kaydırma

Altı saatlik kesintisiz bir pencerede hedef değişmediyse eğri en fazla bir adım (2 K) oynar. Toplam ±10 K ile sınırlıdır.

| Gözlem | Karar |
| --- | --- |
| Oda ortalama 0,5 °C'den fazla soğuk ve ısı talebi sürenin %85'inden fazla | +2 K |
| Oda hedefte ve ısı talebi sürenin yarısından az | −2 K |
| Kombi modülasyonu ortalama %90 ve üstü | Yükseltilmez |

Açık pencere, havalandırma ve bağlantı boşluğu pencereyi sıfırlar. Kaydırma yalnız **Kombinin su sıcaklığı varlığı** seçiliyken uygulanır ve yalnız o varlık son yazılan değeri tutarken öğrenir: değer kombiye gitmiyorsa ya da elle değiştirildiyse odanın tepkisi kaydırmayla ilgili değildir. Sonuç pencerenin en az yarısında Cosa Local'in ya da kombi varlığının üst sınırındaysa kaydırma yükseltilmez, alt sınırındaysa düşürülmez (birikme önlenir). Sensörün `limit` özniteliği o anki sınırı (`high`/`low`) gösterir. Eşikler ürünün temkinli başlangıç kurallarıdır, bir standarttan gelmez.

## Elle ayarlı kombi (röle ile çalışan)

Cosa kombiyi yalnız röleyle açıp kapatır; petek suyunu kombinin panelinden siz ayarlarsınız. Bu durumda:

1. **Kombide ayarlı petek suyu sıcaklığı** varlığına (ya da panelin Cihaz sekmesindeki kutuya) kombinin panelindeki **ayar değerini** girin. Ekranda o an görünen sıcaklık değil. Kombide değiştirdiğinizde burayı da güncelleyin.
2. **Önerilen (kombiye girilecek)** değeri şöyle hesaplanır: son 7 günün en soğuk saatindeki (3 saatlik ortalama) dış sıcaklıkta ve haftanın konfor hedefinde eğri + öğrenilen kaydırma. Bir hedef, en az yarım saat korunduysa haftanın hedefine katılır. Kombi her gün ayarlanmadığı için öneri haftalıktır; saatlik hava geçmişi diske kaydedilir. Elle yapılan bir iş olduğu için amaç en az değişiklikle en çok fayda: kombideki değer haftanın ihtiyacını karşılıyorsa ve ondan en fazla 5 K yüksekse öneri aynı değerdir; değişiklik gerekiyorsa 5 K'lik yuvarlak basamağa (40, 45, 50…) çıkılır ya da inilir. Fazla sıcak su rölede kesilir, yoğuşma kaybı yaklaşık %1'dir; buna karşılık değişiklik sayısı sezonda birkaç taneye düşer. Oda düzeltmesi katılmaz; oda kontrolünü zaten termostat yapar ve onun ±0,15 K'lik aç/kapa salınımı öneriyi oynatırdı. Değer tam sayıdır ve ancak 0,75 K'lik bir değişimde güncellenir.
3. Fark 2 K'yi geçerse panel uyarır: yükseltme hemen (konfor); düşürme en az 1 gün sürdükten ve son 7 günde en az 72 ayrı tamamlanmış saatte ölçüm alındıktan sonra önerilir. Kombiyi bilerek sabit tutuyorsanız aşağıdaki "Sabit tut" bölümüne bakın. Röle fazlayı keser; az kalmak ise konfor kaybettirir.

### Öğrenme: sınır kestirimi

Röleyle çalışan sistemde termostat odayı hedefte tuttuğu sürece oda hatası ≈ 0'dır; bilgi ısı talebi oranındadır (d, rölenin açık kaldığı süre payı). d kombideki değer A arttıkça azalır, ama radyatörün depoladığı ısı yüzünden d'den nokta tahmini sapmalıdır. Bu yüzden her altı saatlik kararlı pencere yalnızca bir **sınır** verir (c = pencere boyunca ortalama eğri değeri):

| Pencere | Sonuç |
| --- | --- |
| d ≥ %95 ve oda ortalama > 0,2 K soğuk (modülasyon < %90) | kaydırma ≥ A + 1 − c |
| d ≤ %50 | kaydırma ≤ A − 1 − c |
| arada | bilgi yok |

Kaydırma her pencerede izin verilen aralığa en fazla 1 K yaklaşır; sınırlar her pencerede 0,25 K gevşer (ev değişirse yeniden öğrenilir), çelişen sınırlar sıfırlanır. A önerinin altındayken soğuk kalan oda eğri hakkında bilgi taşımaz ve otomatik olarak yok sayılır. A ya da hedef değişince pencere baştan başlar; hedef yükseldiyse ilk 3 saat (ısınma) sayılmaz. Açık pencere ve havalandırma pencereyi sıfırlar. İki uzman incelemesi ve bir iki düğümlü ev simülasyonuyla denetlendi: eski kural, kombi 38 ya da 45 °C'de bırakıldığında kaydırmayı +10 K'ye şişirirken bu kural 0'da kalır; %20 küçük peteklerde +3…+6 K öğrenir.

Kısa çevrim: düşük petek suyu brülörün sık yanıp sönmesine yol açar. Dönüş suyu 50 °C'nin altında kaldığı sürece (gidiş ≲ 58 °C) biraz daha yüksek su yoğuşmayı bozmaz, çevrimi azaltır. Bu yüzden en düşük petek suyu varsayılanı 38 °C'dir. Kombinin kendi bekleme süresi (anti-cycle) varsa 5–10 dakikaya çıkarmak da yardımcı olur. Sıcak su kullanımı sırasında petekler ısınmaz; altı saatlik pencerede birkaç dakika etkisizdir.

## Yoğuşma

Verim ve gaz tasarrufunun formülleri ve kaynakları: [verim-ve-tasarruf.md](verim-ve-tasarruf.md).

Yoğuşmalı kombiler, [dönüş suyu yaklaşık 54 °C'nin altındayken](https://www.cibsejournal.com/cpd/modules/2019-07-gas/) yoğuşmaya başlar. Cosa Local dönüş sıcaklığını odadan, sınırlandırılmış gidişten ve petek modelinden tahmin eder. Paneldeki yoğuşma tahmini için baca gazı sıcaklığı (dönüş + 5 K) modelin çiy noktasıyla (yaklaşık 54,6 °C) karşılaştırılır. Bu varsayımlarla dönüş eşiği yaklaşık 49,6 °C olur.

Öğrenme ve yeterlilik hesabında her örnek bir sonraki ölçüme kadar geçen süreyle ağırlıklandırılır. Kayıt boşluğu öğrenme penceresini sıfırlasa da ilk üç saatlik ısınma beklemesini kısaltmaz.

## Ayarlar

**Cosa Local → Yapılandır → Petek suyu sıcaklığı**

| Ayar | Varsayılan | Not |
| --- | --- | --- |
| Evinizdeki ısıtma | Petek (radyatör) | Yerden ısıtmada üst sınır 45 °C'yi geçmez |
| En düşük / en yüksek su sıcaklığı | 38 / 65 °C | Röleli kombide kısa çevrimi azaltmak için alt sınır 38 °C; kombi kılavuzundaki sınırlar önceliklidir |
| Öneri zamanla evinize göre ayarlansın | Açık | [Öğrenilen kaydırma](#öğrenilen-kaydırma) |
| Kombinin su sıcaklığı varlığı | Boş | Boşken kombiye hiçbir şey yazılmaz |

**İleri ayarlar** kapalı durur; çoğu evde değiştirmeniz gerekmez:

| Ayar | Varsayılan | Not |
| --- | --- | --- |
| Hesaplama yöntemi | Radyatör hesabı | Yukarıdaki dört eğriden biri |
| En soğuk gündeki dış sıcaklık | −3 °C | İlinizin kış tasarım değeri |
| O gün gereken / kombiye dönen su sıcaklığı | 60 / 45 °C | Petekleriniz küçükse yükseltin |
| Eğrinin dikliği | 1,4 | Radyatör hesabında kullanılmaz |
| Öneriyi kaydır | 0 °C | Bütün öneriler bu kadar artar ya da azalır |
| Oda sıcaklığına tepki | 2 | [Oda düzeltmesi](#oda-düzeltmesi) |
| Güneş, insan ve cihazların ısısı | 0 °C | İç ısı kazancı; yalnız radyatör hesabı |
| Kombinin çalışma gücü varlığı | Boş | `%` veren bir sensör |

Dış sıcaklığın nereden alınacağını **Yapılandır → Dış sıcaklık kaynağı** sayfasında seçersiniz. Boşsa ve tek bir hava durumu varsa o kullanılır.

Entegrasyon yüklendikten sonra otomatik sıcaklık çıkışı 10 dakika bekler. Kayıtlı mod doğrulanamazsa çıkış durur. Depolamayı kontrol edip **Cihaz** sekmesinde modu yeniden seçin.

Yazılacak bir `number` varlığı seçerseniz değer en az 1 °C değiştiğinde ve en sık 10 dakikada bir yazılır, hem yapılandırılan sınırlar hem varlığın kendi alt ve üst sınırları uygulanır. Yerden ısıtmada üst sınır 45 °C’dir. Çıkışın birimi °C olmalı ve iki sınırı da belirtilmelidir. Aralıklar kesişmiyorsa veya varlık Cosa Local tarafından sağlanıyorsa komut gönderilmez. Çıkışı başka bir entegrasyonun kombi suyu sıcaklık ayarından seçin.

Dış hava güncelliği için sınır hava durumu varlığında üç, sıcaklık sensöründe on iki saattir. Geçersiz ölçüm ya da cihaz bağlantısı kesintisinde yeni değer yazılmaz. Önceki öneri varsa bir süre eski veri olarak gösterilebilir. [Otomatik yazma koşulları](otomatik-yazma.md)

## Cosa'nın kendi alanları

Cihaz yapılandırmasında `hcSlope`, `controlSetpointHC`, `controlSetpointMin`, `controlSetpointMax` ve `OTCCompensationActive` adlı alanlar var. Resmi uygulama bunları göstermiyor, yalnız kullanım suyu ayarlarını yazıyor. Denenen cihaz röleyle bağlı olduğundan (`OTConnectionStatus: false`) alanların etkisi sınanamadı. Cosa Local bu alanlara yazmaz. Kombisi Cosa'ya OpenTherm ile bağlı olanların gözlemi işe yarar.

## Doğrulama (2026-12-08)

Basit bir ev modeli (sabit debi, EN 442 üssü 1,3, logaritmik ortalama sıcaklık farkı) ile karşılaştırıldı:

| Ev | Yalnız kaydırma ile kalan hata (−3…+15 °C) | İç kazanç ayarı + kaydırma |
| --- | ---: | ---: |
| Tasarıma uygun | 0,1 K | 0,1 K |
| İç kazanç %12 | 0,9 K | 0,1 K |
| Petekler %30 büyük | 2,1 K | 2,1 K |
| Petekler %20 küçük | 2,2 K | 0,1 K |

Kalan hatayı oda düzeltmesi kapatır. SAT ve Viessmann formülleri kaynak kodlarıyla birebir karşılaştırıldı.

## Kombiyi sabit tutmak

Kombiyi bilerek tek bir değerde (ör. 45 °C) tutmak isterseniz kartın üstünden **Sabit tut** seçin. Röleli kombide fazla ısıyı termostat zaten keser; bu yüzden sabit modda "düşürün" uyarısı yoktur ve eğri önerisi yalnız bilgi olarak görünür. Uyarı yalnız ölçülürse gelir: son 3 saatte kombi neredeyse sürekli çalışmış (≥ %95) ve oda hedefin en az 0,5 K altında kalmışsa değer o hava için yetmiyordur.

Not: varsayılan 60/45 petek varsayımıyla 45 °C, 22 °C oda için yaklaşık +10 °C dış sıcaklığa kadar yeter. Ev 45 °C ile soğukta da ısınıyorsa petekler hesaptan büyüktür; ölçüme dayalı uyarı bu yüzden eğriden daha güvenilirdir. Yoğuşma açısından 45 °C ile eğriyi izlemek arasında mevsim boyunca yaklaşık ±%1 fark vardır.
