# Changelog

## 1.0.0 — 2026-12-05

First release, derived from Octo Updater by rebasedkon (all WoW features removed).

- Start WildStar (build 16042) on Bezgelor with the server launcher's arguments; game
  folder or `WildStar64.exe` selectable; game language en/de/fr.
- Server status (players online, current release) from the website.
- News and release notes from bezgelor.com.
- Addon manager: Git (GitHub, GitLab, Codeberg, Gitea) and CurseForge (by project URL, no
  API key); update check, update all, remove; recommended: Bezgelor Field Kit, BezLFG.
- Account portal (dashboard, characters, bug reports, settings) in its own window with
  automatic sign-in from the launcher; optional DPAPI-encrypted saved credentials.
- Interface in German, English and French.
- Linux: game start through Bezgelor's official Linux setup (`bezgelor-launcher play`), client
  folder, prefix and addon folder from its configuration, keyring for saved credentials,
  native fonts; `build.sh`.
