[English](README.md) / [简体中文](docs/i18n/README.zh-CN.md) / [日本語](docs/i18n/README.ja.md) / [한국어](docs/i18n/README.ko.md)

# 球场推演 — Football AI Analysis Engine

![球场推演 hero cover](docs/assets/pitchmind-hero.png)

**球场推演 turns football match research into a local-first desktop workflow: collect match context, generate AI-assisted analysis, review evidence, and export reports without sending your private tokens or local run data to a hosted product.**

[Download public Beta 4](https://github.com/0801ljw/football-ai-analysis-engine/releases/tag/desktop-beta-4) · [Product tour](#product-tour) · [Developer docs](docs/DEVELOPMENT.md)

> Renamed 2026-12-24: formerly PitchMind (same-name conflict, see `docs/TRADEMARK_CHECK.md`). Internal identifiers (package name, bundle id) and historical Beta asset filenames still carry the old name.
>
> Compliance boundary: 球场推演 is for research, learning, and entertainment. It is not betting advice, financial advice, or a promise of match outcomes.

## Available desktop Beta

**Latest public prerelease:** [`desktop-beta-4`](https://github.com/0801ljw/football-ai-analysis-engine/releases/tag/desktop-beta-4)

**Latest automated CI draft:** `desktop-beta-8` proves the draft-release automation path, but is not the normal public download entry.

| Platform | Status | Public Beta 4 asset |
| --- | --- | --- |
| Windows x64 | Available | `PitchMind-Setup-x64.exe` |
| macOS Apple Silicon | Available | `PitchMind-macOS-AppleSilicon.dmg` |
| macOS Intel | Available | `PitchMind-macOS-Intel.dmg` |

The Beta is unsigned. Your operating system may show a security warning during installation. Only download from the official GitHub Release above, verify the asset name and checksum when available, and do not install files from mirrors or reuploads.

## Product tour

![球场推演 product tour](docs/assets/pitchmind-product-tour.png)

## Start in 3 steps

1. Open the [`desktop-beta-4` release page](https://github.com/0801ljw/football-ai-analysis-engine/releases/tag/desktop-beta-4) and download the installer for your platform.
2. Install and launch 球场推演. Because this is an unsigned Beta, approve the operating-system warning only if the file came from the official release page.
3. Create a local run, review the data-quality notes, inspect the report, and export artifacts if you need to share your research.

## Core capabilities

| Area | What 球场推演 helps with |
| --- | --- |
| Match research | Organize football match numbers, data-source status, and analysis runs in one local workspace. |
| AI-assisted reports | Generate structured football analysis reports with evidence notes, prediction JSON when available, and compliance reminders. |
| Run history and export | Review previous runs, statuses, report artifacts, and exportable outputs. |
| Local-first privacy | Keep configuration, tokens, local databases, and generated run files on your own machine. |
| Safety boundaries | Make unsigned-Beta status and research-only usage clear in the product workflow. |

## Historical evaluation note

Historical evaluation figures previously shown here were project-reported statistics; the raw ledger is not published with this repository and the figures have not been independently verified. They are not used as an effectiveness claim. Sample selection, leakage controls, and market-baseline comparison must be published before any accuracy figure is presented again.

## Release quality evidence

| Evidence | Status |
| --- | --- |
| Automated test suite | 146 tests passing for the release-quality gate. |
| Native desktop CI | Windows x64, macOS Apple Silicon, and macOS Intel release jobs produce platform installers. |
| Release artifacts | Public Beta 4 provides the three installers, `SHA256SUMS.txt`, install notes, and the allowlisted `worldcup-ai-content-engine-source.tar.gz` source package. |
| Local-first boundary | No claim of cloud sync, remote telemetry, or automatic signed updates in this unsigned Beta stage. |

## Privacy and unsigned-Beta safety

- 球场推演 is intended to run locally on your computer.
- Do not send API tokens, account tokens, `.env` files, local databases, or run artifacts when asking for support.
- Browser or desktop token inputs are for your local workflow. Treat tokens as secrets.
- The current desktop Beta is not code-signed and does not claim automatic updates. If you are uncomfortable with unsigned preview software, wait for a signed release.

## Feedback

Please report bugs, installation problems, and usability feedback in [GitHub Issues](https://github.com/0801ljw/football-ai-analysis-engine/issues). Include your operating system, the downloaded asset name, and a description of what happened. Do not include tokens or private local data.

## Technology and developers

| Layer | Stack |
| --- | --- |
| Desktop shell | Tauri |
| Local web app | FastAPI, Jinja2 |
| Frontend assets | HTML, CSS, JavaScript |
| Runtime and tooling | Python, SQLite, PyInstaller sidecar, release packaging scripts |
| Release target | GitHub Releases, manual unsigned Beta distribution |

Developer entry points:

- [Developer documentation](docs/DEVELOPMENT.md)
- [Desktop Beta install notes](desktop/INSTALL_BETA.md)
- [Release checklist](RELEASE_CHECKLIST.md)
- [Desktop source README](desktop/README.md)

## License

球场推演 is proprietary software; all rights reserved. See [LICENSE](LICENSE). Third-party data remains subject to its owners' terms.

## Legal and compliance reminder

球场推演 provides football data research, probability-style exploration, and content-production assistance for entertainment and study. It does not provide betting advice, guaranteed predictions, or instructions to place wagers. Always follow your local laws and platform rules.
