# ModemDiag

ModemDiag is an open-source desktop tool for testing cellular modems over a serial AT port on Linux
and Windows.

[Download v1.3.1](https://github.com/yassineflag/ModemDiag/releases/tag/v1.3.1) · [User guide](docs/GUIDE.md) · [Changelog](docs/CHANGELOG.md) · [Report an issue](https://github.com/yassineflag/ModemDiag/issues)

![ModemDiag v1.3.1 Dashboard with a serving and neighbour cell diagram, signal history and registration status](docs/dashboard.png)

[Light theme](docs/dashboard-light.png) · [More interface screenshots](docs/GUIDE.md#interface)

## Get started

1. Download and extract the ZIP for your platform. Run `ModemDiag` on Linux or `ModemDiag.exe` on Windows. Keep the extracted app folder together.
2. Connect your modem, choose the **AT** port, and click **Connect**. Use **Serial…** to match your modem’s settings.
3. On the **Dashboard**, click **Refresh** to read network status, signal and cell details.

## Features

- **Dashboard** shows signal history, serving and neighbour cells where reported, available operators, registration and data sessions. Select **Auto**, a supported vendor profile, or **3GPP only**.
- **AT Commands** pairs a serial terminal with searchable 3GPP and manufacturer command libraries.
- **Automation** runs AT sequences with per-step results and session logs.
- **Events** records AT notifications and changes observed by the dashboard.
- **AI Diag ★ Beta** supports diagnostic chat and reviewed or bounded read-only command plans.

## Build

See the [source setup](docs/GUIDE.md#quick-start-run-from-source) and [build instructions](docs/GUIDE.md#build-a-standalone-executable).

## License

ModemDiag source is [MIT-licensed](LICENSE). The combined PyQt6 executable is distributed under
GPLv3 terms. See the [third-party notices](docs/THIRD_PARTY_NOTICES.md) and
[dependency source instructions](docs/GUIDE.md#license).

## Acknowledgements

Thanks to **David Palma** and the **Fibocom** team for their contributions and testing.
