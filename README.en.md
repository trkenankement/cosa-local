# Cosa Local

A custom Home Assistant integration that connects the Cosa smart thermostat to Home Assistant without the manufacturer's cloud. (Türkçe: [README.md](README.md))

> [!NOTE]
> **Unofficial project.** Cosa Local is not affiliated with, endorsed by or supported by the manufacturer of Cosa. "Cosa" and related names belong to their owners. You change where your device connects; you do so at your own risk and no warranty is given. Heating safety always stays in the control unit and the boiler. The device can be returned to the official app ([steps](docs/kurulum.md#resmi-uygulamaya-dönmek), Turkish).
>
> **Verified device:** Cosa v5, `KKU1_230V`, firmware 3.4.0, Home Assistant 2026.12. Other models and versions are not verified; see the [validation record](docs/dogrulama.md) (Turkish).

The boiler control unit normally connects to `kiwi-iot.cosa.com.tr`. Cosa Local redirects that connection to Home Assistant's local address. To prevent the Cosa unit from sending other requests to the manufacturer, [block its internet access at the router](docs/tamamen-yerel.md). Home Assistant's Marketplace, remote access, and weather connections depend on its own settings.

## What it does

- Adds the thermostat as a `climate` entity. Target temperature from 5 to 32 °C in 0.1 °C steps.
- Manages the Home, Sleep, Away and Custom profiles and the weekly program.
- Has its own panel: weekly program editor, ready-made templates, heating statistics.
- Recommends a [radiator water temperature](docs/petek-suyu-sicakligi.md) from the weather and the room temperature. If your boiler is also connected to Home Assistant, it can [write the value to the boiler](docs/otomatik-yazma.md).
- Reports how your home [holds heat](docs/isi-karnesi.md) and compares the gas bills of the Energy page with the weather taken out.
- Brings its own dashboard [card](docs/kullanim.md#ana-ekran-kartı).
- Estimates [efficiency and savings](docs/verim-ve-tasarruf.md) from the same outdoor temperature.
- Watches the device clock and raises a Repairs issue if it is lost or drifts.
- Shows the child-lock state. The lock can only be changed on the thermostat itself (menu P04); it cannot be written remotely.

## Requirements

- A Cosa v5 boiler control unit and thermostat in heating mode
- Home Assistant 2026.12.0 or newer with a fixed IP
- 2.4 GHz Wi-Fi for the device
- A router that lets you cut the device's internet access (for fully local use)
- For the outdoor temperature: a weather integration (such as Met.no) or your own sensor. Only needed for the water temperature recommendation and the savings estimate

No Cosa account and no startup file is needed; Home Assistant generates the device identity itself.

## Install

1. Go to **Settings → Marketplace**, select **Add from link** in the upper-right corner and enter `https://github.com/trkenankement/cosa-local`. If asked for the type, choose *Integration*. The Marketplace asks you to connect GitHub for this.
2. Install **Cosa Local** and complete a restart if the Marketplace asks for one.
3. Go to **Settings → Devices & services → Add integration → Cosa Local** and choose **Set up a new or reset Cosa (no file needed)**. To look around without a device, choose **Try the simulation first (no device needed)**.
4. In the same dialog, choose **Send the Wi-Fi details to the Cosa**. The dialog tells you when Cosa has connected.

Detailed steps, troubleshooting and the way back: [setup guide](docs/kurulum.md) (Turkish). New versions appear under **Settings → Updates**.

The **Cosa Local** sidebar panel is available only to Home Assistant administrators. Saving the program, target temperature and statistics settings are described in [daily use](docs/kullanim.md) (Turkish).

## Fully local use

Connecting the device to Home Assistant is not enough; also cut its internet access at the router.

Without internet the question of the time remains. The device normally gets it from `time.nuvia.com.tr`. There are three ways:

| Way | What it needs | Its limit |
| --- | --- | --- |
| The thermostat's clock | Nothing | Does not come back if the unit and the thermostat lose the time together |
| Time from Home Assistant | DNS redirection and free TCP port 80. New Home Assistant OS installations since 2026.8 also use this port for the web interface | Not yet verified on a real device with the current version |
| Home Assistant runs the program | One option | The program does not advance while Home Assistant is off |

For most users **the thermostat's clock** is enough. If you have trouble with the time, turn on **Let Home Assistant run the weekly program** under **Configure → Weekly program and manual mode**. Details: [fully local use](docs/tamamen-yerel.md) (Turkish).

## Tested on a real thermostat

**2.0.0 upgrade:** On 26 December 2026, Home Assistant 2026.12.3 was upgraded from Cosa Local 1.3.3 to 2.0.0. After a restart, we checked the connection, room and target temperature readings, the weekly program view, and historical heating charts. This check made no device settings changes. [Validation record](docs/dogrulama.md#v200) (Turkish).

Earlier tests on the same device model with Cosa Local 1.2.0–1.3.3 on 25 December 2026:

- **Upgrade:** the thermostat reconnected by itself after the restart; the seven-day program and all four profile temperatures were kept.
- **Heating:** raising the target from 17 °C to 23 °C made the thermostat ask for heat; returning to the weekly program ended it.
- **Program:** changes of one, two, five and seven days were each saved with one command; all 672 time slots were read back.
- **Ventilation:** the 15-minute setting ended by itself after 14 minutes 59.4 seconds.
- **Heating time:** with a restart while heating, the 35.48 seconds that could be observed were recorded as 35 seconds.

Measurements and their limits: [validation record](docs/dogrulama.md) (Turkish).

## Known limits

- All real-device tests were done with one device: Cosa v5, `KKU1_230V`, firmware 3.4.0. Other hardware and firmware is not verified.
- The child lock cannot be changed remotely; the official app has no such option either.
- The local clock service (DNS + port 80) and long outages remain unverified on a real device.
- Automatic ventilation expiry was tested only on the 15-minute setting.
- Water temperature fields on OpenTherm-connected Cosa units were not tested.
- The panel shows how long the thermostat asks for heat; it does not measure burner time or gas use.

Simulation and automatic tests do not replace a test with the real device. Details: [validation record](docs/dogrulama.md) (Turkish).

If you have another device, you can report your experience in an [issue](https://github.com/trkenankement/cosa-local/issues). Review and remove private information before attaching diagnostics or logs. [Report security issues privately](SECURITY.md).

## Documentation

Most pages are in Turkish: [install](docs/kurulum.md), [daily use](docs/kullanim.md), [examples and automations](docs/ornekler.md), [fully local use](docs/tamamen-yerel.md), [water temperature](docs/petek-suyu-sicakligi.md), [efficiency](docs/verim-ve-tasarruf.md), [heat report and gas](docs/isi-karnesi.md), [boiler write rule](docs/otomatik-yazma.md), [validation record](docs/dogrulama.md), [protocol](docs/protokol.md), [changelog](CHANGELOG.md). [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md)

## Development

Tests, code rules and releasing: [CONTRIBUTING.md](CONTRIBUTING.md) (Turkish).

## Disclaimer

This project is not connected to or supported by Cosa or Nuvia. You are responsible for the changes you make to your heating system. The boiler's own safety devices are not switched off.

- Cosa has stated in writing that it does not support local operation and does not share its protocol. This project is based on interoperability work with our own device, not on the manufacturer's documents.
- "Cosa" and "Nuvia" are trademarks of their owners and are used only to name the device.
- The repository contains no manufacturer software, firmware dump, certificate, key or logo, and none may be added.
- It may affect the manufacturer's warranty. The software is provided "as is", without any warranty (see the license).

## License

[MIT](LICENSE)
