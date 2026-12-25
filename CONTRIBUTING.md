# Katkı

Katkılar memnuniyetle karşılanır; özellikle **farklı cihaz ve yazılım sürümleri için doğrulama raporları** değerlidir ([doğrulama kaydı](docs/dogrulama.md)).

## Hata ve cihaz raporu

[Issue](https://github.com/trkenankement/cosa-local/issues) şablonunda cihaz modeli, sürümler ve gözlenen davranışla başlayın. Yalnız gerekli tanılama alanlarını ve günlük satırlarını ekleyin. Paylaşmadan önce adresleri, kimlikleri, parolaları ve ev bilgilerini çıkarın. Güvenlik açıklarını [özel kanaldan bildirin](SECURITY.md).

## Testler

Testler gerçek cihaza ya da buluta bağlanmaz. Linux/macOS içindir (FIFO, dosya izinleri, saat dilimi veritabanı); Windows'ta WSL kullanın.

```sh
# Birim testleri ve lint (Python 3.13 veya üstü)
python3 -m pip install -r requirements_test.txt
ruff check . && ruff format --check .
python3 -m pytest -q tests --ignore=tests/ha --ignore=tests/browser

# Home Assistant Core içinde (Python 3.14.2 veya üstü, ayrı bir ortam)
python3 -m pip install --no-deps -r requirements_test_ha_harness.txt
python3 -m pip install -r requirements_test_ha.txt
python3 -m pytest -q tests/ha

# Panelin tarayıcı testleri
python3 -m pip install -r requirements_test_browser.txt
python3 -m playwright install chromium
python3 -m pytest -q tests/browser
```

- Tarayıcı testleri kurulu başka bir Chromium ile de çalışır: `COSA_TEST_CHROMIUM=/yol/chrome`.
- Gerçek bir Home Assistant, sentetik bir Cosa ve tarayıcı ile çalışan uçtan uca testler: [tests/e2e](tests/e2e/README.md). Yalnız `COSA_E2E=1` ile çalışır.
- GitHub Actions, Home Assistant testlerini hem en düşük desteklenen `2026.12.0` hem de `requirements_test_ha.txt` içindeki güncel sürümle çalıştırır.

## Kod

- **Okunur yazın.** Kısa işlevler, satırda tek ifade, anlamı belli adlar. Yorum yalnız nedeni açıklar. Biçimi `ruff format` belirler.
- Davranışı değiştiren her istek, düzeltmeden önce başarısız olan bir test ve gerekiyorsa [sürüm senaryosu](docs/surum-senaryolari.md) satırı ekler.
- Cihaza yazan değişiklikler "doğrulanmadan yazma yok" ilkesine uymalı: komut yalnız cihazdan geri okunarak doğrulanır, doğrulanamazsa kendiliğinden tekrarlanmaz.
- Kullanıcının gördüğü her metin Türkçe ve İngilizce eklenir (`strings.json`, `translations/`). Türkçe metin "siz" der ve teknik sözcük kullanmaz. Eksik metin testte hata verir.
- Panelin kaynağı `custom_components/cosa_local/frontend/` içindedir ve derleme adımı yoktur. `panel.js` sayfayı ve okumaları yönetir; her sekmenin bir `tab-*.js` dosyası vardır.
- Panelin her metni `texts.js` içinde `[Türkçe, İngilizce]` çifti olarak, görünümü `styles*.js` içinde durur. `commands.js` cihaza komutları tek tek gönderir ve sonucu bildirir.
- Gerçek cihazda denenmemiş bir şeyi belgelerde denenmiş gibi yazmayın. Gerçek denemeler [doğrulama kaydına](docs/dogrulama.md) girer.

## Sürüm

Gönderimler ve çekme istekleri yalnız testleri çalıştırır. Yayın için:

1. `manifest.json` sürümü ile `CHANGELOG.md` içindeki ilk sürüm başlığını aynı yapın ve `main` dalına alın.
2. GitHub Actions'ta **Tests → Run workflow** ile `main` dalını seçin, sürümü `v` öneki olmadan girin.

Beş zorunlu kontrol (birim/lint, panel, iki Home Assistant sürümü ve Marketplace) geçmeden, ana dal bu arada ilerlediyse ya da etiket zaten varsa yayın durur.
