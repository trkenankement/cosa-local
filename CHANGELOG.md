# Sürüm notları

## 2.0.1

Güncelledikten sonra bir şey yapmanız gerekmez. Termostat kendiliğinden bağlanır; program, ayarlar ve istatistikler aynen kalır.

- **Daha güçlü saklama**: Termostatın giriş parolası hiçbir zaman saklanmaz, yalnız ondan üretilen bir doğrulama kaydı tutulur. Bu kayıt artık kırılması çok daha zor bir yöntemle (rastgele tuz, 600.000 yinelemeli PBKDF2) üretilir. Var olan kayıt, termostat ilk bağlandığında yenilenir.
- **Kullanım kılavuzu**: Panelin, pencerenin ve kartın bütün işleri adım adım [tek sayfada](https://github.com/trkenankement/cosa-local/blob/main/docs/kullanim.md).
- **Geri dönüş**: Önceki sürüme dönerseniz termostat orada yeniden eşleşir. Cosa'nın IP adresi kayıtlıysa bu kendiliğinden olur; değilse **Yapılandır → Cosa'nın bağlanmasına izin ver** adımını bir kez yapın.
