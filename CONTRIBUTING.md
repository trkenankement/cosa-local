# Katkı

Katkılar memnuniyetle karşılanır; özellikle **farklı cihaz ve yazılım sürümleri için doğrulama raporları** değerlidir ([doğrulama kaydı](docs/dogrulama.md)).

## Hata ve cihaz raporu

[Issue](https://github.com/trkenankement/cosa-local/issues) şablonunu kullanın ve tanılama dosyasını ekleyin. Paylaşmadan önce seri numarası, MAC adresi, kimlikler ve Wi-Fi bilgisini silin.

## Kod

```sh
python3 -m pip install -r requirements_test.txt
ruff check .
python3 -m pytest -q tests --ignore=tests/ha --ignore=tests/browser
```

- Testler Linux/macOS içindir (FIFO, dosya izinleri, saat dilimi veritabanı). Windows'ta WSL kullanın.
- Home Assistant Core testleri (`tests/ha`) Python 3.14.2 ve [README](README.md#geliştirme) içindeki kurulumu ister.
- Kodun tek satırlık sıkışık stili kasıtlıdır (`pyproject.toml`); yalnız doğruluk kuralları zorunludur. Davranışı değiştirmeyen biçimlendirme PR'ları kabul edilmez.
- Davranışı değiştiren her PR bir test ve gerekiyorsa [sürüm senaryosu](docs/surum-senaryolari.md) satırı ekler. Gerçek cihaza ya da buluta bağlanan test yazmayın.
- Cihaza yazan değişiklikler "doğrulanmadan yazma yok" ilkesine uymalı: komut yalnız cihazdan geri okunarak doğrulanır, doğrulanamazsa tekrar denenmez.

## Sürüm

Sürüm, `manifest.json`, `CHANGELOG.md` ilk başlığı ve etiket aynı olmalıdır. Yayın yalnız GitHub Actions'ta **Tests → Run workflow** ile yapılır.
