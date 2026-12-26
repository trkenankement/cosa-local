# Verim ve tasarruf tahmini

> **Kısaca**
> - Panelin **İstatistik** sekmesindeki **Verim ve tasarruf (tahmini)** kartı dört tahmin gösterir: petek suyunu öneriye göre ayarlamanın kazancı, odayı 1 °C düşürmenin kazancı, haftalık programın kazancı ve aç/kapa kaybı.
> - Hepsi evinizin ölçümlerinden ve bilinen formüllerden hesaplanır; sayaçtan okunmuş gaz değildir.
> - Tahmin için en az 12 saatlik dış sıcaklık kaydı gerekir. 72 saatten azsa panel sonucu "ön tahmin" olarak işaretler.

Bu sayfa hesabın nasıl yapıldığını merak edenler içindir; kartı kullanmak için okumanız gerekmez.

Kullanılan ölçümler (seçilen dönem, saatlik): oda sıcaklığı, hedef, termostatın ısı istediği süre, termostat çevrimleri ve dış sıcaklık. Isı isteği kayıtlı sürenin %1'inden azsa tahmin gösterilmez; dönemin içindeki böyle günler de hesaba katılmaz.

Simgeler: `Ti` oda, `To` dış sıcaklık, `g` bedava ısı (güneş, insan ve cihazlar; kelvin cinsinden), `Δt` süre.

## Isı ihtiyacı

Evin ısı kaybı iç-dış sıcaklık farkıyla orantılıdır; bedava ısı bu farkın bir kısmını karşılar:

```text
Q = H × Σ max(0, Ti − g − To) × Δt          (derece-saat, K·sa)
```

`H` (evin ısı kaybı katsayısı) bilinmez ama oranlarda sadeleşir. Bu yüzden tasarruf oranları `H` olmadan hesaplanır.

### Bedava ısı

Günlük veride ısı isteği oranı `d` ile ortalama `(Ti − To)` arasına en küçük kareler doğrusu çekilir (enerji imzası, PRISM):

```text
d = eğim × ((Ti − To) − g)          →   g = −kesişim / eğim
```

Yalnız ısıtma olan (`%2 < d < %98`) ve en az 20 saatlik kaydı olan günler kullanılır. En az 7 gün, en az yaklaşık 2 K'lik sıcaklık farkı yayılımı ve R² ≥ 0,5 gerekir; `g` −2…10 K aralığında olmalıdır. Bunlar sağlanmazsa `g = 2,8 K` alınır (ASHRAE'nin tipik ev değeri). Kart hangisinin kullanıldığını yazar: "bu evden ölçüldü" ya da "varsayılan".

### Isıtma süresi

Cosa Local termostatın ısı istediği süreyi ölçer; brülörün yandığı süre bundan farklı olabilir. Kopukluklarda, yeniden başlatmalarda ve 90 saniyeyi aşan ölçüm boşluklarında süre eklenmez. Ani elektrik kesintisinde henüz diske yazılmamış son bölüm kaybolabilir.

Home Assistant'ın kendi geçmiş sensörü bir durumu sonraki değişikliğe kadar sürdürür. Bu yüzden ısıtma sırasında yapılan bir yeniden başlatmada iki sayı arasında küçük bir fark görebilirsiniz.

## Odayı 1 °C düşürmek

Aynı havada oda her saat 1 °C daha serin olsaydı ne kadar daha az ısı gerekirdi?

```text
tasarruf = 1 − Σ max(0, Ti − 1 − g − To) / Σ max(0, Ti − g − To)
```

Örnek: dışarısı ortalama 5 °C, oda 21 °C, `g` 2,8 K ise yaklaşık 1/13,2, yani **%7,6**. Ilık iklimde oran büyür. Sıcak su, ocak ve sabit ücretler bu hesapta yoktur.

## Programın kazancı

Haftalık programın (gece ve evde yokken düşürmenin) sürekli konfor sıcaklığına göre kazancı:

```text
kazanç = 1 − Σ max(0, min(Ti_ölçülen, T_konfor) − g − To) / Σ max(0, T_konfor − g − To)
```

`T_konfor` Evde profilinin sıcaklığıdır. Ayar değeri değil, **ölçülen oda sıcaklığı** kullanılır: ağır bir ev gece yavaş soğur, ayar değeri kazancı olduğundan büyük gösterirdi. Oda konfor sıcaklığından sıcaksa fark programa yazılmaz.

## Petek suyu ve yoğuşma verimi

### Çiy noktası

Metan, hava fazlalığı `λ` ile yanar: `CH4 + 2λ(O2 + 3,76 N2) → CO2 + 2 H2O + 2(λ−1) O2 + 7,52λ N2`.

```text
kuru baca gazı  n_k = 1 + 2(λ − 1) + 7,52λ          (mol / mol CH4)
buhar basıncı   p_v = P × 2 / (n_k + 2)
çiy noktası     Magnus ters çözümü, p_s(T) = 0,61094 × e^(17,625 T / (T + 243,04)) kPa
```

`λ = 1,27` için çiy noktası yaklaşık **54,6 °C**'dir.

### Verim

Baca gazı dönüş suyundan 5 K sıcak çıkar. Çiy noktasının altında doymuşluğu aşan buhar yoğuşur:

```text
T_baca      = T_dönüş + 5
kalan buhar n_v = min(2, n_k × p_s(T_baca) / (P − p_s(T_baca)))
yoğuşan     2 − n_v
duyulur kayıp = (Σ n_i × cp_i) × (T_baca − 20)              (CO2, O2, N2, yoğuşmadan önceki 2 mol su buharı)
η_alt  = [ALT − duyulur kayıp + (2 − n_v) × h_fg(T_baca) − %0,3 × ALT] / ALT
η_üst  = η_alt × ALT / ÜST            (ALT 802,3, ÜST 890,3 kJ/mol CH4)
```

`h_fg(T) = (2501 − 2,37 T) × 0,018015 kJ/mol`; `%0,3` gövde kaybıdır. Kart verimi **üst ısıl değere göre** gösterir. Alt ısıl değere göre yazılan verimler yaklaşık %11 daha yüksek görünür.

| Dönüş suyu | Verim |
| ---: | ---: |
| 30 °C | %95,8 |
| 40 °C | %92,8 |
| 50 °C | %88,3 |
| 60 °C | %87,8 |

### Dönüş suyu ve tasarruf

Pompa sabit debide çalıştığı için gidiş-dönüş farkı peteklerin verdiği ısıyla orantılıdır ([petek suyu sıcaklığı](petek-suyu-sicakligi.md) ile aynı model). Termostat kombiyi açıp kapattığında petekler evin o anki ihtiyacını değil, **o su sıcaklığının karşılığı olan ısıyı** (`L`) verir:

```text
fazla_tasarım × L^(1/n) + fark_tasarım × L / 2 = T_gidiş − Ti          (L yarılama ile çözülür)
T_dönüş = T_gidiş − fark_tasarım × L
        fark_tasarım = gidiş_tasarım − dönüş_tasarım
        fazla_tasarım = (gidiş_tasarım + dönüş_tasarım) / 2 − 20
        n = 1,3 (petek), 1,1 (yerden ısıtma)
gaz     = Σ ısı_saat / η(T_dönüş)
tasarruf = 1 − gaz_öneri / gaz_kombideki_değer
```

Her kayıtlı saat hem önerilen petek suyuyla hem kombide elle ayarlı değerle hesaplanır ve ısı ihtiyacıyla ağırlıklanır. Örnek evde (60/45, oda 21 °C, `g` 2,8 K) 60 yerine 50 °C, dışarısı 0 ile 14 °C arasındayken %2,5 kazandırır.

- Hesap, iki ayarda da evin aynı ölçüde ısındığını varsayar. Düşük ayar yetmezse tahmin geçerli olmaz.
- Kombiye değer bir varlık üzerinden yazılıyorsa karşılaştırma yapılmaz; yalnız öneriyle beklenen verim gösterilir.

## Aç/kapa kaybı

Brülör her yanışında baca süpürmesiyle biraz ısı kaybeder. Çalışma süresine göre verim kaybı (Orr vd. 2009):

| Çalışma süresi | 10 sn | 30 sn | 1 dk | 2 dk | 3 dk |
| --- | ---: | ---: | ---: | ---: | ---: |
| Verim kaybı (puan) | 11,8 | 6,8 | 4,1 | 2,3 | 1,5 |

Arası doğrusal, 3 dakikadan uzunu `1,5 × 180 / t` ile hesaplanır. Kart, en az üç tamamlanmış çevrim varsa ve bunlar ısıtma süresinin en az %80'ini karşılıyorsa sonuç gösterir. Cosa yalnız termostatın açık kaldığı süreyi bilir; kombi bu süre içinde kendi kendine de açılıp kapanabilir.

## Sınırlar

- Bütün oranlar modeldir. Kombinizin gerçek hava ayarı ve baca sıcaklığı ölçülmez.
- **Düşük petek suyuyla derin gece düşürmesi ters tepebilir:** sabah yeniden ısınma uzar ve kart bunu görmez. Petek suyu düşükse 1-2 °C'lik düşürme daha güvenlidir.
- **Petek suyunu düşürmenin bir tabanı vardır:** ihtiyaç kombinin en düşük gücünün altına inince brülör sık yanıp söner. Bu yüzden önerinin alt sınırı 38 °C'dir.

## Kaynaklar

- Hayton J. (BRE), 2009. *Energy Balance Validation*, STP09/B02. https://files.bregroup.com/bre-co-uk-file-library-copy/filelibrary/SAP/2012/STP09-B02_Energy_balance_validation.pdf
- BRE, 2023. *Seasonal efficiency of condensing boilers*, S10TP-12. https://bregroup.com/documents/d/bre-group/s10tp-12-seasonal-efficiency-of-condensing-boilers-v1-2
- DESNZ, 2025. *Home Energy Model: boiler methodology*, HEM-TP-14. https://assets.publishing.service.gov.uk/media/690236256d9e8bf43eaf70a8/hem-tp-14-boiler-methodology.pdf
- Bennett G. vd., 2018. *Start/stop cycling of domestic gas boilers* (Orr vd. 2009 tablosunu içerir). https://discovery.ucl.ac.uk/10054754/1/StartStop_BG_Paper_BSERT_v4_final_main_updated_figures_references.pdf
- Rabl A., Norford L., Spadaro J., 1986. *Steady State Models for Analysis of Commercial Building Energy Data*. https://www.aceee.org/files/proceedings/1986/data/papers/SS86_Panel9_Paper_23.pdf
- ASHRAE, 2017. *Handbook — Fundamentals*, Ch. 19 Energy Estimating. https://handbook.ashrae.org/Handbooks/F17/IP/F17_Ch19/f17_ch19_ip.aspx
- Alduchov O., Eskridge R., 1996. *Improved Magnus form approximation of saturation vapor pressure*, J. Appl. Meteorol. 35:601-609.
