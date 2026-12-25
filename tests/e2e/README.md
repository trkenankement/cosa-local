# Uçtan uca testler

Test düzeneği geçici bir Home Assistant açar, bu entegrasyonu yükler ve TLS/MQTT üzerinden sentetik bir Cosa bağlayıp paneli Chromium ile sınar. Evde çalışan Home Assistant örneğine, gerçek cihaza veya üretici bulutuna bağlanmaz.

| Dosya | İçerik |
| --- | --- |
| `harness.py` | Örneği başlatır ve durdurur: `start_instance()` |
| `device.py` | Sentetik cihaz: gecikme, yanıtsızlık, kopma, dışarıdan değişiklik |
| `browser.py` | Oturumu açık tarayıcı; panel komutlarını, hataları ve onay sorularını kaydeder |
| `wifi.py` | Wi-Fi kurulum modundaki sentetik cihaz |
| `history.py` | 75 günlük sentetik istatistik |
| `test_smoke.py` | Düzenin çalıştığını gösteren kısa testler |
| `test_several_calls.py` | Aynı anda gelen Home Assistant çağrıları: sahne, otomasyonlar, art arda + |

## Çalıştırma

Testler yalnız `COSA_E2E=1` ile çalışır; yoksa ya da bir gereksinim eksikse atlanır. Python 3.14.2+ ile tek ortam yeter:

```sh
python3.14 -m venv .venv
.venv/bin/pip install homeassistant==2026.12.3 home-assistant-frontend==20261125.7 playwright==1.66.1 pytest==9.2.0
.venv/bin/playwright install chromium   # /opt/pw-browsers/chromium varsa gerekmez
COSA_E2E=1 .venv/bin/python -m pytest tests/e2e -q
```

- Home Assistant ilk açılışta kendi ek paketlerini kurar. Yeni bir ortamda önce tek örnek açın, sonra birkaçını birlikte.
- Home Assistant başka bir ortamdaysa: `COSA_E2E_HASS_PYTHON=/yol/bin/python`. Başka bir Chromium için: `COSA_TEST_CHROMIUM=/yol/chrome`.
- `pytest-homeassistant-custom-component` kurulu ortamda çalışmaz; o paket ağ bağlantılarını kapatır.

## Ağ adresi

Eklenti yalnız yerel ağ adresinde ve hep 8883 portunda dinler. Bu yüzden her örnek `10.77.0.11`-`10.77.0.99` arasından ayrı bir adres alır; cihazı 100 fazlasından bağlanır. Bu ağ `lo` arayüzünde yoksa ve testler root ile çalışıyorsa kendiliğinden eklenir (yeniden başlatınca silinir). Root değilseniz bir kez şunu çalıştırın:

```sh
sudo ip address add 10.77.0.1/24 dev lo
```

Örnekler birbirinden bağımsızdır: ayrı ayar klasörü, HTTP portu, adres ve cihaz. Aynı anda birkaçı çalışabilir.

## Senaryo ekleme

`test_*.py` içinde `ha` (modül boyunca tek örnek) ve `browser` (her testte yeni sayfa) kullanılır:

```python
def test_sleep_profile(ha, browser):
    ha.device.reply_delay = 2
    calls = browser.click('#profile-sleep')
    assert calls[0].result == {'result': 'confirmed'}
```

Farklı başlangıç gerekiyorsa testte `start_instance(...)` açın. Test dosyasında `browser.py` içe aktarılmaz; yoksa Playwright olmayan ortamda birim testleri açılmaz.

| İstek | Kod |
| --- | --- |
| Geç yanıt | `ha.device.reply_delay = 3` |
| Komut kaybolsun / yalnız onayı kaybolsun | `ha.device.drop_commands = True` / `ha.device.drop_replies = True` |
| Yalnız seçilen komut kaybolsun | `ha.device.on_command = lambda updates: 'schedule' not in updates` |
| Bağlantı kopsun, dönsün | `ha.device.disconnect()`, `ha.device.reconnect()` |
| Termostattan değişiklik | `set_mode`, `set_profile`, `set_temperature`, `set_program`, `set_child_lock` |
| Isıtma, oda, açık pencere | `set_heating(True)`, `set_room(18.5, 60)`, `set_window_open(True)` |
| Başlangıç modu | `start_instance(thermostat=Thermostat(mode='station'))` |
| Simülasyon, geçmiş, dil | `start_instance(simulation=True, history=True, language='en')` |
| Telefon, koyu tema | `ha.open_browser(viewport='phone', dark=True)` |
| Dış sıcaklık | `ha.set_outdoor_temperature(-3)` |

Kopukken yapılan değişiklik, cihaz geri bağlanınca bildirilir. Elektrik kesintisi böyle denenir: `disconnect()`, `set_mode('station')`, `reconnect()`.

## Elle deneme

Testsiz, tek dosyalık örnek (depo klasöründen çalıştırın: `PYTHONPATH=. .venv/bin/python deneme.py`):

```python
from tests.e2e.device import Thermostat
from tests.e2e.harness import start_instance

with start_instance(history=True, thermostat=Thermostat(mode='manual')) as ha:
    browser = ha.open_browser(viewport='desktop', dark=False)
    browser.open_tab('general')
    for call in browser.click('#profile-away'):
        print(call.message['operation'], call.result, call.seconds, 'sn')
    print(ha.device.commands[-1].updates)

    ha.device.set_profile('home')  # termostattan değiştirildi
    browser.wait_text('22,0°')
    browser.page.screenshot(path='panel.png')  # browser.page: Playwright sayfası
    print(browser.text())
    print(browser.panel_errors, browser.dialogs)
```

`with` bloğu bitince yalnız bu örneğin süreçleri durur ve klasörü silinir. Klasörü ve `hass.out` günlüğünü saklamak için `keep_files=True` verin.

## Sınırlar

Sentetik cihaz [protokol belgesindeki](../../docs/protokol.md) mesajları gönderir, ama gerçek cihazın her davranışını bilmez. Örneğin bağlanınca gelen `config` içindeki ayarları uygulamaz, kendi ayarlarını korur. Buradaki başarı, gerçek cihazdaki denemenin yerine geçmez.
