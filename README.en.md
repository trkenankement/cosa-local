# Cosa Local

A custom Home Assistant integration that connects the Cosa smart thermostat to Home Assistant without the manufacturer's cloud. (Türkçe: [README.md](README.md))

> [!NOTE]
> **Unofficial project.** Cosa Local is not affiliated with, endorsed by or supported by the manufacturer of Cosa. "Cosa" and related names belong to their owners. You change where your device connects; you do so at your own risk and no warranty is given. Heating safety always stays in the control unit and the boiler. The device can be returned to the official app ([steps](docs/kurulum.md#resmi-uygulamaya-dönmek), Turkish).
>
> **Verified device:** Cosa v5, `KKU1_230V`, firmware 3.4.0, Home Assistant 2026.12. Other models and versions are not verified; see the [validation record](docs/dogrulama.md) (Turkish).

The boiler control unit normally connects to `kiwi-iot.cosa.com.tr`. Cosa Local takes that server's place inside Home Assistant. You give the device your Home Assistant's local IP as its server address; everything after that stays on your home network.

## What it does

- Adds the thermostat as a `climate` entity. Target temperature from 5 to 32 °C in 0.1 °C steps.
- Manages the Home, Sleep, Away and Custom profiles and the weekly program.
- Has its own panel: weekly program editor, ready-made templates, heating statistics.
- Computes a [radiator water temperature](docs/petek-suyu-sicakligi.md) from the outdoor and room temperature and, if you choose, writes it to your boiler ([rule](docs/otomatik-yazma.md)).
- Estimates efficiency and savings from the same outdoor temperature source ([method](docs/verim-ve-tasarruf.md)).
- Watches the device clock and raises a Repairs issue if it is lost or drifts.
- Shows the child-lock state. The lock can only be changed on the thermostat itself (menu P04); it cannot be written remotely.

## Requirements

- A Cosa v5 boiler control unit and thermostat in heating mode
- Home Assistant 2026.12 or newer with a fixed IP
- 2.4 GHz Wi-Fi for the device
- A router that lets you cut the device's internet access (for fully local use)
- No Cosa account and no startup file: for a new or factory-reset device Home Assistant generates the device identity itself. (An existing startup file still works, see the [setup guide](docs/kurulum.md#b-başlangıç-dosyasıyla-ileri-düzey), Turkish.)
- An outdoor temperature source: your own temperature sensor or a weather integration such as Met.no. You choose it during setup or later under **Configure → Outdoor temperature source**.

## Install

1. Go to **Settings → Marketplace**, select **Add from link** in the upper-right corner and enter `https://github.com/trkenankement/cosa-local`. If asked for the type, choose *Integration*. The Marketplace asks you to connect GitHub for this.
2. Install **Cosa Local** and complete a restart if the Marketplace asks for one.
3. **Settings → Devices & services → Add integration → Cosa Local → Set up a new or reset Cosa (no file needed)**. Confirm the Home Assistant IP and optionally the Cosa IP. Pick the outdoor temperature source here or later under **Configure → Outdoor temperature source**.
4. Point the device at Home Assistant: **Configure → Point the device to Home Assistant (Wi-Fi setup)**, following the [setup guide](docs/kurulum.md) (Turkish).

Installations and updates are managed through Home Assistant's built-in [Marketplace](https://www.home-assistant.io/integrations/marketplace/). New versions appear under **Settings → Updates**.

The **Cosa Local** sidebar panel is available only to Home Assistant administrators. Other users can use Cosa entities on dashboards shared with them, subject to Home Assistant permissions.

Home Assistant generates the device identity itself and learns the thermostat's MAC and serial number from the device on first connect; your location is not needed. An existing startup file still works, but is optional and private (it holds your device identity).

## Fully local use

Pointing the device at Home Assistant is not enough; also cut its internet access at the router. Without internet the device cannot get the time from `time.nuvia.com.tr`. Either rely on the thermostat's own clock (enough for most users), or let Home Assistant run the weekly program ("Run the weekly program in HA"). The local clock service (DNS + port 80) is not yet verified on a real device. Details: [fully local use](docs/tamamen-yerel.md) (Turkish).

## Known limits

- The child lock cannot be changed remotely; the official app has no such option either.
- The local clock service (DNS + port 80) is not verified on a real device.
- Long outages are not verified. Starting and stopping ventilation is verified; its automatic end when the time runs out was not tested.
- Water temperature fields on OpenTherm-connected Cosa units were not tested.
- Other hardware and firmware versions are not verified.
- New-device setup was tested on one unit (Cosa v5, `KKU1_230V`, firmware 3.4.0) by putting it in Wi-Fi setup mode with the Wi-Fi button. The unit had been reset by its owner before setup.

Report your experience with another device as an [issue](https://github.com/trkenankement/cosa-local/issues) and attach the diagnostics file. Remove serial numbers, MAC addresses, ids and Wi-Fi details before sharing.

## Documentation

Most pages are in Turkish: [install](docs/kurulum.md), [fully local use](docs/tamamen-yerel.md), [water temperature](docs/petek-suyu-sicakligi.md), [efficiency](docs/verim-ve-tasarruf.md), [boiler write rule](docs/otomatik-yazma.md), [validation record](docs/dogrulama.md), [protocol](docs/protokol.md), [changelog](CHANGELOG.md). [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md)

## Development

```sh
python3 -m pip install -r requirements_test.txt
ruff check .
python3 -m pytest -q tests --ignore=tests/ha --ignore=tests/browser
```

Home Assistant Core tests need Python 3.14.2 or newer; see [README.md](README.md#geliştirme). Tests use Linux/macOS features; on Windows use WSL. Tests never connect to a real device or the cloud.

CI tests both the minimum supported Home Assistant `2026.12.0` and the current version pinned in `requirements_test_ha.txt`. Physical-device validation is tracked separately in the [validation record](docs/dogrulama.md).
