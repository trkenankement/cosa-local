# Verim ve tasarruf tahmini

> **Kısaca**
> - Panelin **İstatistik** sekmesindeki **Verim ve tasarruf (tahmini)** kartı dört tahmin gösterir: petek suyunu öneriye göre ayarlamanın kazancı, odayı 1 °C düşürmenin kazancı, haftalık programın kazancı ve aç/kapa kaybı.
> - Hepsi bu evin ölçümlerinden ve kaynaklı formüllerden hesaplanır; sayaçtan okunmuş gaz değildir.
> - Tahmin için en az 12 saatlik dış sıcaklık kaydı gerekir. 72 saatten azsa panel "ön tahmin" olarak işaretler; 3 günden sonra daha güvenilirdir.

Panelin **İstatistik** sekmesindeki "Verim ve tasarruf (tahmini)" kartı dört sayı gösterir. Hepsi fizik modeli ile bu evin kendi ölçümlerinden hesaplanır; **sayaçtan okunmuş gaz değildir**. Kod: `custom_components/cosa_local/efficiency.py`, `combustion.py` ve `flow.py`.

Kullanılan ölçümler (seçilen dönem, saatlik): oda sıcaklığı, hedef, kombinin ısı talebi süresi, termostat çevrimleri ve **dış sıcaklık**. Tahmin en az 12 saatlik dış sıcaklık kaydı ister. 72 saatten az kayıt varsa sonuç ön tahmin olarak işaretlenir. Isı talebi kayıtlı sürenin %1'inden azsa tahmin gösterilmez; dönemin içindeki böyle günler de hesaba katılmaz.

Simgeler: `Ti` oda, `To` dış sıcaklık, `g` bedava ısı (güneş, insan, cihaz; kelvin cinsinden), `Δt` süre.

## 1. Isı ihtiyacı: derece-saat

Kararlı durumda evin ısı kaybı iç-dış sıcaklık farkıyla orantılıdır; bedava ısı bu farkın bir kısmını karşılar (Rabl, Norford & Spadaro 1986; ASHRAE Fundamentals, enerji tahmini bölümü):

```text
Q = H × Σ max(0, Ti − g − To) × Δt          (derece-saat, K·sa)
```

`H` (evin ısı kaybı katsayısı) bilinmez ama oranlarda sadeleşir, bu yüzden tasarruf oranları `H`'siz hesaplanır.

### Bedava ısı `g`: enerji imzası (PRISM)

Günlük veride ısı talebi oranı `d` ile ortalama `(Ti − To)` arasına en küçük kareler doğrusu çekilir (Fels 1986, PRISM; Rabl vd. 1986):

```text
d = eğim × ((Ti − To) − g)          →   g = −kesişim / eğim
```

Yalnız ısıtma olan günler (`%2 < d < %98`) ve en az 20 saatlik kaydı olan günler kullanılır. En az 7 gün, en az ~2 K'lik sıcaklık farkı yayılımı ve R² ≥ 0,5 gerekir, `g` −2…10 K aralığında olmalıdır. Bu sağlanmazsa `g = 2,8 K` varsayılır (ASHRAE: tipik ev iç kazancı ≈ 5 °F). Kart hangisinin kullanıldığını gösterir ("bu evden ölçüldü" / "varsayılan").

Sınır: PRISM'de parametreler tek tek yaklaşık %5-10 belirsizdir ve birbirleriyle ilişkilidir (Rabl vd. 1986). Röleli kombide ısı talebi süresi gazla tam orantılı değildir (kombi yanarken kendi içinde modüle eder), bu yüzden `d` gaz değil, ısı ihtiyacının bir göstergesidir.

### Isıtma süresinin sınırları

Cosa Local termostatın ısı talebini izler. Bu süre brülörün gerçek yanma süresinden farklı olabilir. 1.3.3 ile aynı değer art arda gelse bile her geçerli gözlem aralığı saatlik toplama bellekte hemen eklenir. Diske yazma sıklığı değişmez. Kapanışta son geçerli gözleme kadar olan bölüm saklanır. Yeniden başlatma, geçersiz örnek ve 90 saniyeyi aşan örnek aralıkları üzerinden süre taşınmaz. Ani güç kaybında diske henüz yazılmamış bölüm kaybolabilir.

Home Assistant geçmiş sensörü, kayıtlı açık durumunu bir sonraki durum değişikliğine kadar sayabilir. Home Assistant açık ısı talebi sırasında kapatılırsa yeni durum ancak açılışta kayda girebilir. Bu arada kombinin gerçekten çalışıp çalışmadığı bilinmez. Önceki sürümlerde eksik kalan süreler geriye dönük doldurulmaz.

## 2. Odayı 1 °C düşürmek

Örneğin oda 22 °C yerine 21 °C kalsaydı aynı havada ne kadar daha az ısı gerekirdi? Model her kayıtlı saatte ölçülen oda sıcaklığını 1 °C azaltarak ihtiyacı yeniden hesaplar. Kombi suyu ayarı değişmez. Sıcak su, ocak ve sabit ücretler bu hesapta yoktur. Termostat hedefini düşürmek de odanın her saatte tam 1 °C soğumasını garanti etmez.

Aynı saatlerde odanın 1 K daha serin olduğu varsayılır:

```text
tasarruf = 1 − Σ max(0, Ti − 1 − g − To) / Σ max(0, Ti − g − To)
```

Isıtma süren her saatte bu ≈ `1 / ortalama(Ti − g − To)` olur. Örnek: dışarısı ortalama 5 °C, oda 21 °C, `g` 2,8 K ise ≈ 1/13,2 ≈ **%7,6**. Ilık iklimde oran büyür. Kaynaklardaki ölçümler aynı mertebededir: tado verisinde 1 °C ≈ %6, İsveç tahmininde ≈ %7.

## 3. Programın kazancı

Haftalık programın (gece, yokken düşürme) sürekli konfor sıcaklığına göre kazancı:

```text
kazanç = 1 − Σ max(0, min(Ti_ölçülen, T_konfor) − g − To) / Σ max(0, T_konfor − g − To)
```

`T_konfor` "Evde" profilinin sıcaklığıdır. Oda bundan sıcaksa fark programa yazılmaz. **Ayar değeri değil, ölçülen oda sıcaklığı** kullanılır: ağır (yüksek ısıl kütleli) bir ev gece yavaş soğur ve sabah yeniden ısınır; ölçülen oda bunu kendiliğinden içerir, ayar değeri kazancı abartırdı (Rabl vd. 1986; Burch vd. 1984). Karşılaştırma için ölçülmüş değerler: CCHT test evinde 22 °C'ye göre gece 18 °C ≈ %6,5, gece ve gündüz 18 °C ≈ %10, 16 °C ≈ %13 gaz tasarrufu (CMHC 2005). Programlanabilir termostat saha çalışmalarında ortalama tasarruf ≈ %6, bazılarında anlamlı fark yok (Peffer vd. 2011).

## 4. Petek suyu: yoğuşma verimi

### Yanma ve çiy noktası

Metan, hava fazlalığı `λ` ile yanar: `CH4 + 2λ(O2 + 3,76 N2) → CO2 + 2 H2O + 2(λ−1) O2 + 7,52λ N2`.

```text
kuru baca gazı  n_k = 1 + 2(λ − 1) + 7,52λ          (mol / mol CH4)
buhar basıncı   p_v = P × 2 / (n_k + 2)
çiy noktası     Magnus ters çözümü, p_s(T) = 0,61094 × e^(17,625 T / (T + 243,04)) kPa
```

`λ = 1,27` (BRE test gazında ≈ %9 kuru CO2) için çiy noktası ≈ **54,6 °C**; `λ = 1` için 59 °C. Literatür: ≈ 54,4 °C (Satyavada & Baldi 2016).

### Verim

Baca gazı dönüş suyundan `5 K` sıcak çıkar (BRE test noktaları: 60 °C dönüşte ≈ 65 °C, 30 °C dönüşte ≈ 35 °C baca). Çiy noktasının altında doymuşluğu aşan buhar yoğuşur:

```text
T_baca      = T_dönüş + 5
kalan buhar n_v = min(2, n_k × p_s(T_baca) / (P − p_s(T_baca)))
yoğuşan     2 − n_v
duyulur kayıp = (Σ n_i × cp_i) × (T_baca − 20)              (CO2, O2, N2, yoğuşmadan önceki 2 mol su buharı)
η_alt  = [ALT − duyulur kayıp + (2 − n_v) × h_fg(T_baca) − %0,3 × ALT] / ALT
η_üst  = η_alt × ALT / ÜST            (ALT 802,3, ÜST 890,3 kJ/mol CH4)
```

`h_fg(T) = (2501 − 2,37 T) × 0,018015 kJ/mol`, `%0,3` gövde kaybı (BRE: %0,2-0,45). Kart verimi **üst ısıl değere göre** gösterir (İngiltere'deki gibi; alt ısıl değere göre verim %11 daha yüksek görünür).

| Dönüş suyu | Bu model | BRE teorik eğrisi |
| ---: | ---: | ---: |
| 30 °C | %95,8 | %97,3 |
| 40 °C | %92,8 | |
| 50 °C | %88,3 | |
| 60 °C | %87,8 | %88,3 |

Model bu iki noktada BRE değerlerinin yaklaşık 1,5 ve 0,5 puan altında kalır. Bu farklar tasarruf tahmininin hata sınırını belirlemez. Eğri en dik 40-50 °C dönüş aralığındadır (≈ −0,4 puan/K), çiy noktasının üstünde neredeyse düzdür (≈ −0,05 puan/K).

**Saha doğrulaması:** Salford/Nesta 2022 deneyinde (röleli termostat, kombi) petek suyu 80 °C'den 50 °C'ye inince dönüş 55 → 38,4 °C, ölçülen verim %83 → %89 oldu. Bu modelin aynı dönüş suyu değişimi için öngördüğü artış 4-8 puan aralığındadır (testlerde denetlenir). Aynı deneyde gazın %23 azalmasının kalanı odanın 0,4-1,2 K daha serin kalmasından geliyordu; bu kart o kısmı yoğuşmaya saymaz.

### Dönüş suyu ve tasarruf

Pompa sabit debide çalıştığı için gidiş-dönüş farkı peteklerin verdiği ısıyla orantılıdır (`petek-suyu-sicakligi.md` ile aynı model). Termostat kombiyi açıp kapattığında kombi, evin o anki ihtiyacından daha sıcak suyla yanar; bu sırada petekler evin ihtiyacını değil, **o su sıcaklığının karşılığı olan ısıyı** verir. Fark bu ısıdan (`L`) bulunur:

```text
fazla_tasarım × L^(1/n) + fark_tasarım × L / 2 = T_gidiş − Ti          (L yarılama ile çözülür)
T_dönüş = T_gidiş − fark_tasarım × L
        fark_tasarım = gidiş_tasarım − dönüş_tasarım
        fazla_tasarım = (gidiş_tasarım + dönüş_tasarım) / 2 − 20
        n = 1,3 (petek), 1,1 (yerden ısıtma)
gaz     = Σ ısı_saat / η(T_dönüş)
tasarruf = 1 − gaz_öneri / gaz_kombideki_değer
```

1.3.2 ile dönüş tahmini için yalnızca peteklerin verebildiği ısı kullanılır. Oda daha fazla ısı istese de dönüş sıcaklığı bu nedenle daha aşağı çekilmez. Tasarruf hesabı iki ayarda da aynı ısının sağlanabildiğini varsayar. Düşük ayar yetersiz kalırsa bu tahmin geçerli olmaz.

1.2.0 ve öncesi `L` yerine evin ihtiyacını kullanıyordu; ılık havada dönüş suyunu olduğundan sıcak gösteriyordu. Denetim: Salford/Nesta 2022'de 80 °C gidişte dönüş 55 °C iken, 50 °C gidiş için bu yasa 39,3 °C verir; ölçülen 38,4 °C'dir. Örnek ev (60/45, oda 21 °C, `g` 2,8 K) için 60 → 50 °C'nin kazancı:

| Dışarısı | 1.2.0 | 1.3.0 | 1.3.2 |
| ---: | ---: | ---: | ---: |
| 0 °C | %4,3 | %3,8 | %2,5 |
| 5 °C | %4,9 | %2,5 | %2,5 |
| 10 °C | %3,5 | %2,5 | %2,5 |
| 14 °C | %2,1 | %2,5 | %2,5 |

Her kayıtlı saat için hem Cihaz sekmesinde önerilen petek suyuyla hem kombide elle ayarlı değerle hesaplanır, ısı ihtiyacıyla ağırlıklanır. Kombiye bir varlık üzerinden yazılıyorsa (elle ayar yoksa) karşılaştırma yapılmaz, yalnız öneriyle beklenen mevsim verimi gösterilir.

## 5. Aç/kapa (çevrim) kaybı

Her brülör çalışmasında ön ve son süpürme (≈ 30-45 sn) ısı kaybettirir. Laboratuvar tablosu (Orr vd. 2009, Bennett vd. 2018 içinde): çalışma süresine göre verim kaybı

| Brülör çalışma süresi | 10 sn | 30 sn | 1 dk | 2 dk | 3 dk |
| --- | ---: | ---: | ---: | ---: | ---: |
| Verim kaybı (puan) | 11,8 | 6,8 | 4,1 | 2,3 | 1,5 |

Arası doğrusal, 3 dakikadan uzunu `1,5 × 180 / t` ile hesaplanır. Cosa yalnız termostatın açık kaldığı süreyi bilir; kombi bu süre içinde kendi kendine de açıp kapanabilir. Çevrim kaybı yüzde puan cinsinden bir tahmindir. Çalışma süresi ortalamasından hesaplanır, ölçülen brülör kaybı değildir. Kart, en az üç tamamlanmış talep çevrimi varsa ve bunların toplamı ısıtma süresinin en az %80’ini karşılıyorsa ortalama ve kayıp gösterir. Dönem öncesinden taşan süre nedeniyle toplam, kayıtlı ısıtma süresini %25'ten fazla aşarsa sonuç gizlenir. Bu eşikler veri kalitesi için seçildi, istatistiksel güven sınırı belirtmez. İngiltere'deki 221 kombide günde ortanca 53 çalışma vardı ve %70'inde ortalama çalışma 10 dakikanın altındaydı (Bennett vd. 2018).

## Bilinen sınırlar

- Gaz sayacı yoktur; tüm oranlar modeldir. Bir saha deneyinde PRISM eğimi sayaçla ölçülen ısıtmadan ≈ %15 yüksek çıktı (doğrulanmamış özet bilgisi).
- Kombinin gerçek hava fazlalığı ve baca yaklaşım farkı ölçülmez; BRE test değerleri kullanılır. Kombi modüle oldukça yaklaşım farkının nasıl değiştiğine dair konut verisi bulunamadı.
- EN 15316-4-1'in dönüş suyu düzeltme katsayılarına (ücretli standart) erişilemedi; doğrulama BRE ve DESNZ HEM belgeleriyle yapıldı.
- Türkiye'ye özgü ölçülmüş bir gece düşürme çalışması bulunamadı.
- **Düşük petek suyuyla gece düşürme ters tepebilir:** Salford/Nesta 2022'de 55 °C petek suyuyla yapılan gece düşürmesi gazı %14 artırdı; sabah yeniden ısınma uzadı. "Programın kazancı" yalnız ölçülen oda sıcaklığına bakar, ısınma sırasındaki verim düşüşünü görmez. Petek suyu düşükse derin gece düşürmesi yerine 1-2 K'lik düşürme daha güvenlidir.
- **Petek suyunu düşürmenin bir tabanı var:** aynı deneyde verim 55 °C'nin altında %89'da durdu; ihtiyaç kombinin en düşük gücünün altına inince kısa çevrim başladı. Bu yüzden önerinin alt sınırı 38 °C'dir (`petek-suyu-sicakligi.md`) ve kart çevrim kaybını ayrıca gösterir.
- BEAMA/Salford 2021'de röleli oransal kontrol mevsimde ≈ %10, düzgün boyutlu kombide hava kompanzasyonu ≈ %5 kazandırdı; kombi uygun boyutta ve dengeliyse kazanç küçülür (%2-8).

## Kaynaklar

- Hayton J. (BRE), 2009. *Energy Balance Validation*, STP09/B02. https://files.bregroup.com/bre-co-uk-file-library-copy/filelibrary/SAP/2012/STP09-B02_Energy_balance_validation.pdf
- BRE, 2023. *Seasonal efficiency of condensing boilers*, S10TP-12. https://bregroup.com/documents/d/bre-group/s10tp-12-seasonal-efficiency-of-condensing-boilers-v1-2
- DESNZ, 2025. *Home Energy Model: boiler methodology*, HEM-TP-14. https://assets.publishing.service.gov.uk/media/690236256d9e8bf43eaf70a8/hem-tp-14-boiler-methodology.pdf
- Satyavada H., Baldi S., 2016. *A Novel Modelling Approach for Condensing Boilers Based on Hybrid Dynamical Systems*, Machines 4(2):10. https://repository.tudelft.nl/file/File_d4e60071-c19b-4f26-bb22-94d1f1d9428c
- University of Salford / Nesta, 2022. *Energy House initial report* (petek suyu düşürme). https://media.nesta.org.uk/documents/UoS_Nesta_Energy_House_Initial_Report_-_FINAL_2022-10-08.pdf
- University of Salford / BEAMA, 2021. *Tests on load and weather compensation*. https://www.beama.org.uk/static/7f5ebe31-04e1-470e-9befd249359959d9/Salford-tests-on-load-and-weather-compensation.pdf
- BRE (BEIS için), 2017. *Heating controls: compensation and TPI*. https://assets.publishing.service.gov.uk/media/5a81f66ced915d74e62350ca/heating-controls-compensation-tpi-bre.pdf
- Bennett G. vd., 2018. *Start/stop cycling of domestic gas boilers* (Orr vd. 2009 tablosunu içerir). https://discovery.ucl.ac.uk/10054754/1/StartStop_BG_Paper_BSERT_v4_final_main_updated_figures_references.pdf
- Kershaw H. vd. (GASTEC, Energy Saving Trust için), 2010. *In-situ monitoring of efficiencies of condensing boilers – TPI control project extension*. https://assets.publishing.service.gov.uk/media/5a78c2b0ed915d042206520a/1149-condensing-boilers.pdf
- Rabl A., Norford L., Spadaro J., 1986. *Steady State Models for Analysis of Commercial Building Energy Data*, ACEEE Summer Study. https://www.aceee.org/files/proceedings/1986/data/papers/SS86_Panel9_Paper_23.pdf
- Fels M., 1986. *PRISM: An Introduction*, Energy and Buildings 9:5-18 (özgün metne erişilemedi; Rabl vd. 1986 üzerinden).
- Belzer D., Cort K. (PNNL). *Statistical analysis of historical state-level residential energy consumption trends*. https://www.energy.gov/sites/default/files/2015/06/f24/belzer_cort_article.pdf
- Peffer T. vd., 2011. *How people use thermostats in homes: A review*, Building and Environment 46:2529-2541. https://escholarship.org/uc/item/9p95z5m6
- CMHC, 2005. *Effects of thermostat setting on energy consumption* (CCHT test evleri). https://assets.cmhc-schl.gc.ca/sf/project/archive/publications/rhse-penrse/63816.pdf
- US DOE Building America, 2014. *Hydronic system setback* (vaka çalışması). https://www.energy.gov/sites/default/files/2014/07/f17/ba_case_study_hydronic_setback_0.pdf
- ASHRAE, 2017. *Handbook — Fundamentals*, Ch. 19 Energy Estimating. https://handbook.ashrae.org/Handbooks/F17/IP/F17_Ch19/f17_ch19_ip.aspx
- Alduchov O., Eskridge R., 1996. *Improved Magnus form approximation of saturation vapor pressure*, J. Appl. Meteorol. 35:601-609.
