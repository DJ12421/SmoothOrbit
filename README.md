# SmoothOrbit

SmoothOrbit pairs Smooth's taskbar and Start experience with WinOrbit's desktop island, Control Centre, and widgets. One installer sets up both components, and one shortcut opens them. A shared calendar works locally and can also sync with Google Calendar.

## What you get

- **Taskbar and navigation.** A configurable bar, app and file search, a live window switcher, and quick settings for volume, brightness, and connectivity.
- **Desktop controls and widgets.** An interactive island for media and reminders, a Control Centre, a launcher, a dashboard, and desktop widgets with glass themes.
- **Everyday tools.** Searchable clipboard history, screenshot capture, media controls, and focus timers.
- **A shared calendar.** Create or edit events from either component and see changes in the other.

## Screenshots and demos

### SmoothOrbit in use

![SmoothOrbit desktop with the floating taskbar and the collapsed WinOrbit island](docs/screenshots/smoothorbit-desktop.png)

![SmoothOrbit with WinOrbit’s Now Playing panel expanded above the Smooth taskbar](docs/screenshots/smoothorbit-now-playing.png)

The previews below are from the upstream projects.

### Smooth taskbar and Start

![Smooth in dark mode with its taskbar, Start menu, and quick settings](https://raw.githubusercontent.com/fursonek/smooth/0b93af734ee2cc3ff02f89d10e24eb874bd22107/docs/images/dark.jpg)

| Light theme and home panel | Clipboard and screenshot preview |
| --- | --- |
| ![Smooth light theme with weather and Start](https://raw.githubusercontent.com/fursonek/smooth/0b93af734ee2cc3ff02f89d10e24eb874bd22107/docs/images/light.jpg) | ![Smooth clipboard history and a screenshot in the pill](https://raw.githubusercontent.com/fursonek/smooth/0b93af734ee2cc3ff02f89d10e24eb874bd22107/docs/images/clipboard.jpg) |

### WinOrbit desktop and island

![WinOrbit desktop with its island, dock, and widgets](https://raw.githubusercontent.com/Mahadi-Siraj/WinOrbit/27409cda4dd80a06c7a3734b25a411a7a4d52ee8/docs/assets/desktop-3.jpg)

| Island in motion | Control Centre |
| --- | --- |
| ![Animated WinOrbit island expanding into its panels](https://raw.githubusercontent.com/Mahadi-Siraj/WinOrbit/27409cda4dd80a06c7a3734b25a411a7a4d52ee8/docs/assets/island.gif) | ![WinOrbit Control Centre with system toggles and sliders](https://raw.githubusercontent.com/Mahadi-Siraj/WinOrbit/27409cda4dd80a06c7a3734b25a411a7a4d52ee8/docs/assets/shot-controls.png) |

| Widget themes in motion | Dashboard |
| --- | --- |
| ![Animated preview of WinOrbit widget themes](https://raw.githubusercontent.com/Mahadi-Siraj/WinOrbit/27409cda4dd80a06c7a3734b25a411a7a4d52ee8/docs/assets/widget-themes.gif) | ![WinOrbit dashboard with calendar, countdowns, and trackers](https://raw.githubusercontent.com/Mahadi-Siraj/WinOrbit/27409cda4dd80a06c7a3734b25a411a7a4d52ee8/docs/assets/dashboard.jpg) |

[![Watch the upstream WinOrbit walkthrough on YouTube](https://raw.githubusercontent.com/Mahadi-Siraj/WinOrbit/27409cda4dd80a06c7a3734b25a411a7a4d52ee8/docs/assets/demo-3.jpg)](https://youtube.com/shorts/y_mH75sHQvM)

[Watch the WinOrbit walkthrough](https://youtube.com/shorts/y_mH75sHQvM)

## Install

Download `SmoothOrbit-Setup-<version>-x64.exe` from [Releases](https://github.com/DJ12421/SmoothOrbit/releases) and click **Install**. Open **SmoothOrbit** from the desktop or Start menu to start both components and the tray app. Use x64 Windows 11 for the full bundle, since Smooth requires Windows 11. Setup installs for the current user and includes the app runtimes.

If you're switching from a development checkout or already run Smooth or WinOrbit separately, exit those copies before opening SmoothOrbit so the bundle starts its own binaries.

On the first launch after upgrading from an early SmoothOrbit build, the app copies existing calendar data and credentials into `%LOCALAPPDATA%\SmoothOrbit` if that folder does not yet exist. The original data stays available as a backup.

## Build from source

Run `.\Start.ps1` from PowerShell. The first launch builds both clients. To rebuild, quit both custom applications first and run `.\Start.ps1 -Build`. Building requires Python 3.11 with Tk, Git, the .NET 10 SDK, Rust stable MSVC, Visual Studio C++ tools, and the Windows SDK.

To build the installer, use x64 Python and install Inno Setup 6. Run `.\Start.ps1 -InstallerVersion 0.1.0` from PowerShell. Setup is written to `build/`. Pass `-InnoCompiler` if Inno Setup is installed in a custom location.

For a source checkout that already has the old patches applied, build from a fresh SmoothOrbit clone so the updated patches start from clean upstream revisions.

When publishing an installer, make the matching source and build inputs available alongside it and include the required notices for bundled dependencies.

### GitHub installer builds

Use [Actions → SmoothOrbit installer](https://github.com/DJ12421/SmoothOrbit/actions/workflows/installer.yml) to build an installer on demand. A manual build uploads the installer and its SHA-256 checksum to the workflow run.

Pushing a version tag such as `v0.1.0` builds and checks the installer, then attaches it and the checksum to a **draft** GitHub Release for review. To verify a downloaded installer with the GitHub CLI, run:

```powershell
gh attestation verify .\SmoothOrbit-Setup-0.1.0-x64.exe --repo DJ12421/SmoothOrbit --signer-workflow DJ12421/SmoothOrbit/.github/workflows/installer.yml
```

## Repository layout

| Path | Purpose |
| --- | --- |
| `Start.ps1` | Builds and launches SmoothOrbit |
| `smoothorbit/` | Tray app, local event ledger, and Python dependencies |
| `installer/` | Windows setup and shortcut definitions |
| `upstream/sources.json` | Pinned Smooth and WinOrbit revisions |
| `upstream/patches/` | Changes to the upstream clients and the WinOrbit adapter |
| `scripts/prepare.py` | Checks out the pinned clients and applies the patches |
| `tests/` | Calendar Sync tests |
| `bridge.py` | Calendar Sync entry point for existing Windows shortcuts |

The Smooth and WinOrbit checkouts are prepared locally at the revisions listed in `upstream/sources.json`.

## Google Calendar setup

1. Select a project in https://console.cloud.google.com/apis/library/calendar-json.googleapis.com and enable Google Calendar API.
2. In Google Auth Platform > Branding, complete Get started with an app name and contact emails. Use External for a personal account.
3. In Audience > Test users, add the account whose primary calendar you want to sync.
4. In Clients, create a Desktop app OAuth client. Download its JSON to `%LOCALAPPDATA%\SmoothOrbit\client.json`.
5. From the SmoothOrbit tray menu, choose Sync now. Sign in and grant access in the browser. The bridge requests permission to edit events in owned calendars and read calendar metadata to bind local state to the selected primary calendar. Temporary loss of Google connectivity leaves local editing available.

## Using the calendars

Create events from WinOrbit's calendar, dashboard or launcher, or from Smooth's agenda. Click a synced event in WinOrbit's island calendar or Smooth's agenda to open its editor. Edit the title, start and end, then choose Save. For timed events use YYYY-MM-DD HH:MM in IST. For all-day events use YYYY-MM-DD with an exclusive end date. A quick-add timed event initially lasts an hour.
The local ledger keeps durable IDs, edit revisions and deletion records, and exchanges changes with both apps every few seconds. Google polls about every 30 seconds and when local edits arrive. Replaying a request reuses its ID. When edits to the same revision diverge, the current accepted event stays and the competing edit becomes a separate event with the suffix (conflict copy). A stale delete leaves the newer edit in place.
Single Google events sync across dates. Recurring occurrences are expanded for 60 days back and 366 days ahead. Editing a recurring event in the desktop apps edits that occurrence. The Google Calendar series editor controls recurrence rules. Linked ICS feeds remain separate. Legacy Smooth events are imported once and its original events.json stays on disk.
The tray displays cloud connection status and has **Sync now** and **Quit bridge** commands. `%LOCALAPPDATA%\SmoothOrbit` contains the SQLite ledger and private local event data. Windows user DPAPI protects the stored OAuth tokens. Keep the ledger, account binding, and token together when backing up. Reauthorize the same account if Google revokes the grant. Keep `client.json` and `token.dpapi` private.

## Existing development shortcuts

If you previously created a startup shortcut for a development checkout, the root `bridge.py` remains its entry point. Use the installed **SmoothOrbit** shortcut for the bundled app.

## Tests

From the project root, run `.venv\Scripts\python -m unittest discover -s tests -v`. The Google API tests use simulated responses.

## Credits and license

SmoothOrbit builds on [Smooth by fursonek](https://github.com/fursonek/smooth) and [WinOrbit by Mahadi Siraj](https://github.com/Mahadi-Siraj/WinOrbit). Their documentation covers the original desktop features in more detail. SmoothOrbit adds a shared launcher and installer, calendar integration, and the client changes in `upstream/patches/`.

SmoothOrbit's integration code is available under the [GNU General Public License v3.0](LICENSE). The upstream projects retain their own copyright and license notices.
