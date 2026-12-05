# Nexus Launcher

A desktop launcher and addon manager for **WildStar** (client build 16042) on the
[Bezgelor](https://bezgelor.com) community server. Interface in German, English and French.

> Derived from **[Octo Updater](https://github.com/rebasedkon/octo-updater) by rebasedkon**
> (inskon@proton.me · Discord: rebazed). Support the original author:
> [Ko-fi](https://ko-fi.com/rebased) · [Buy Me a Coffee](https://buymeacoffee.com/rebased).
> All World of Warcraft features were removed. See [LICENSE](LICENSE).

Not affiliated with NCSOFT, Carbine Studios or the Bezgelor project.

![News](docs/screenshots/news.png)

| Addons | Account |
| --- | --- |
| ![Addons](docs/screenshots/addons.png) | ![Account](docs/screenshots/account.png) |

![Settings](docs/screenshots/settings.png)

## Features

- **Play**: starts `Client64\WildStar64.exe` with the same arguments as the server's own
  launcher (`/auth bezgelor.com /authNc bezgelor.com /lang … /patcher bezgelor.com
  /SettingsKey WildStar /realmDataCenterId 9`), via `CreateProcess` with the command line
  holding only the arguments. The game folder or `WildStar64.exe` can be chosen in
  Settings or straight from the button; game language en/de/fr.
- **Server status**: online players and the current release, from the website's home page,
  refreshed every minute.
- **News** and **Release notes**: read from `bezgelor.com/news` and
  `bezgelor.com/community/release-notes`, with clickable links.
- **Addons** in `%APPDATA%\NCSOFT\WildStar\Addons`:
  - from **Git** (GitHub, GitLab, Codeberg, Gitea): repo archive pinned to the latest commit,
    no Git client needed;
  - from **CurseForge** by project URL, without an API key (metadata via
    [CFWidget](https://www.cfwidget.com/), files from the forgecdn CDN);
  - recommended: the server's **Bezgelor Field Kit** (from the website) and **BezLFG**;
  - update check, update all, remove, manually installed addons are listed too;
  - archives can hold several addons (every folder with a `toc.xml` is installed).
- **Account**: sign in once in the launcher (optionally saved, encrypted with Windows DPAPI
  for the current Windows user). Dashboard, characters, bug reports and account settings
  then open in their own window (pywebview / WebView2) already signed in: the window fills
  in the site's sign-in form itself and goes on to the chosen page. Two-factor codes are
  entered in that window. Without pywebview the default browser opens (no auto sign-in).
- HTTPS only, host allowlists, path-traversal-safe extraction, atomic config writes
  (from Octo Updater).

## Linux

The launcher runs on Linux (and the Steam Deck in desktop mode). The game itself is started
through Bezgelor's official Linux setup, which brings Proton-GE (via umu-launcher) and a Wine
prefix:

1. Run Bezgelor's Linux installer from the [download page](https://bezgelor.com/download)
   (`bezgelor-linux.sh install`). It creates `~/.local/bin/bezgelor-launcher`.
2. Start Nexus Launcher. It reads the client folder and prefix from
   `~/.config/bezgelor/linux.conf`, puts addons into the prefix
   (`drive_c/users/steamuser/AppData/Roaming/NCSOFT/WildStar/Addons`) and starts the game with
   `bezgelor-launcher play --server … --client-dir …`. Settings shows whether
   `bezgelor-launcher` was found.

Wine always puts the program name in front of the arguments, and WildStar64.exe then starts the
32-bit patcher instead of the game; Bezgelor's starter avoids that, so the launcher does not call
Wine itself. A game language other than English is passed as an extra `/lang` after the
installer's own `/lang en` (untested whether the client takes the last one).

System packages:

| | Tkinter | Portal window (pywebview, GTK) |
| --- | --- | --- |
| Debian / Ubuntu | `python3-tk` | `python3-gi gir1.2-webkit2-4.1` |
| Fedora | `python3-tkinter` | `python3-gobject webkit2gtk4.1` |
| Arch / CachyOS | `tk` | `python-gobject webkit2gtk-4.1` |

Without a working pywebview backend the portal opens in the default browser. Saved credentials
use the system keyring (GNOME Keyring / KWallet) through `keyring`; without one, they last for
the session only.

## Run from source

```
python -m pip install -r requirements.txt   # optional: certifi, pywebview
python nexus_launcher.py
```

Python 3.10+ with Tkinter. Data lives in `%LOCALAPPDATA%\NexusLauncher` (Windows) or
`~/.local/share/NexusLauncher` (Linux).

## Build

Windows: `build.bat` → `dist\NexusLauncher.exe`. Linux: `bash build.sh` → `dist/NexusLauncher`.

or by hand:

```
python -m pip install pyinstaller certifi "pywebview>=5"
python -m PyInstaller --onefile --windowed --name NexusLauncher --icon nexus.ico --collect-all webview nexus_launcher.py
```

## Security

- The account password goes to the website the same way as a manual sign-in: the portal
  window fills in the site's sign-in form, which sends it over its TLS WebSocket. The
  launcher only submits once the page is connected and blocks a plain browser submit, so
  the password never ends up in a URL.
- From launcher to portal window the credentials travel DPAPI-encrypted in the child's
  environment, never on the command line or on disk in plain text. Saved credentials are
  DPAPI-encrypted for the current Windows user (any program running as that user can
  decrypt them, as with any DPAPI secret).
- On Linux, saved credentials go to the system keyring; between launcher and portal window
  they pass base64-encoded in the child's environment (readable only by the same user).
- Diagnostics of the automatic sign-in: `%LOCALAPPDATA%\NexusLauncher\portal.log` (no
  credentials are written to it).

## Notes

- The website has no JSON API; news, release notes and the player count are read from its
  HTML. If the site's markup changes, those parsers (`parse_status`, `_SiteParser`) need
  an update.
- The automatic sign-in fills in the site's LiveView sign-in form. If the form changes
  (field names `login[email]` / `login[password]`), `_LOGIN_JS` needs an update.
