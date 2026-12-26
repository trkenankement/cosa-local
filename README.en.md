# Cosa Local

[![Tests](https://github.com/trkenankement/cosa-local/actions/workflows/tests.yml/badge.svg?branch=main&event=push)](https://github.com/trkenankement/cosa-local/actions/workflows/tests.yml)
[![Release](https://img.shields.io/github/v/release/trkenankement/cosa-local?label=release)](https://github.com/trkenankement/cosa-local/releases/latest)
[![Marketplace](https://img.shields.io/badge/Marketplace-Custom%20repository-41BDF5.svg)](https://www.home-assistant.io/integrations/marketplace/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Connects the Cosa smart thermostat to Home Assistant. It needs no cloud; everything stays in your home.

[Türkçe](README.md) · Panel, dialogs and card are in Turkish and English. The pages under `docs/` are in Turkish.

<p align="center">
  <img src="docs/img/panel-genel.png" width="300" alt="Overview tab: target temperature, weekly program and profiles">
  <img src="docs/img/panel-program.png" width="300" alt="Program tab: the weekly program editor">
</p>

## Features

- **Temperature and profiles:** set the target temperature; switch between Home, Sleep, Away and Custom.
- **Weekly program:** edit the heating hours on a phone or a computer. Start from ready-made programs and keep your own as templates.
- **Ventilation and open windows:** heating rests while a window is open and then carries on.
- **Statistics:** heating time, comfort and a comparison with last year.
- **[Heat report and bills](docs/isi-karnesi.md):** how well your home holds heat, and how much of the difference between two gas bills came from the weather.
- **[Radiator water recommendation](docs/petek-suyu-sicakligi.md):** a boiler setting that fits the weather and your home. If your boiler is connected to Home Assistant, it can be [written by itself](docs/otomatik-yazma.md).
- **Dashboard card and thermostat dialog:** the same controls from anywhere in Home Assistant.
- **[Automations](docs/ornekler.md):** the thermostat is an ordinary `climate` entity.

## How it works

The boiler control unit normally connects to the manufacturer's server. Cosa Local moves that connection to Home Assistant's local address (MQTT over TLS, port 8883).

- **The device keeps deciding about the heating.** Home Assistant sends the target and the program; the control unit still runs the boiler. While Home Assistant is off, the thermostat follows its own program.
- **The device's firmware is not changed.** Only the address it connects to is. You can [go back to the official app](docs/kurulum.md#resmî-uygulamaya-dönmek) at any time.
- **The official app shows the device as offline.** Remote access goes through Home Assistant.

## Requirements

- A Cosa v5 control unit and thermostat in heating mode
- Home Assistant 2026.12.0 or newer with a fixed IP address
- 2.4 GHz Wi-Fi for the device
- A weather integration or an outdoor temperature sensor for the water recommendation and the savings estimate

## Install

1. In Home Assistant open **Settings → Marketplace → Add from link** and enter `https://github.com/trkenankement/cosa-local`.
2. Install **Cosa Local** and restart Home Assistant if asked.
3. Open **Settings → Devices & services → Add integration → Cosa Local** and choose **Set up a new or reset Cosa (no file needed)**.
4. In the same dialog choose **Send the Wi-Fi details to the Cosa**. The dialog tells you when the Cosa has connected.

To look around without a device, choose **Try the simulation first (no device needed)** in step 3.

Detailed steps and troubleshooting: [setup guide](docs/kurulum.md). To keep the device off the internet: [fully local use](docs/tamamen-yerel.md).

## Good to know

- Works with Cosa v5 (`KKU1_230V`, firmware 3.4.0). Other models and firmware have not been tried.
- The child lock can only be changed in the thermostat's own menu (P04); Cosa Local shows its state.
- The statistics show how long the thermostat asked for heat. That is neither the time the burner was on nor the gas used.
- Savings and efficiency figures are estimates.

## Contributing

Reports, tries with another Cosa model, better translations and code are all welcome. The [contributing guide](CONTRIBUTING.md) (Turkish) says where to start; feel free to write in English. [Open an issue](https://github.com/trkenankement/cosa-local/issues/new/choose) for bugs and ideas, and use the [private way](SECURITY.md) for security problems.

## Disclaimer

Cosa Local is an independent project. It is not an official product of Cosa or Nuvia and has no connection with them. "Cosa" and "Nuvia" are trademarks of their owners and are used only to name the device. The repository contains no software, certificate, key or logo of the manufacturer.

You are responsible for the changes you make to your heating system, and they may affect the manufacturer's warranty. The safety devices of the boiler and the control unit are not switched off.

## Support the project

Cosa Local is free and will stay free. If you like it, you can support it with **USDT (Tether)** from any exchange or wallet.

| | |
| --- | --- |
| Coin | USDT (Tether) |
| Network | **BNB Smart Chain (BSC / BEP-20)** |
| Address | `0x315f79cb95f784c18387c3009798d1a617dac8b2` |

<img src="docs/img/usdt-bsc.svg" alt="QR code of the USDT (BSC) address" width="180">

> ⚠ Send only USDT, and only over the **BSC (BEP-20)** network. Amounts sent over another network or in another coin cannot be recovered.

## License

[MIT](LICENSE)
