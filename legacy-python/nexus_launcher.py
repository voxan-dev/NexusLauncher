#!/usr/bin/env python3
"""
Nexus Launcher — a desktop launcher and addon manager for WildStar (client
build 16042) on the Bezgelor community server.

Derived from Octo Updater by rebasedkon
(https://github.com/rebasedkon/octo-updater) — see LICENSE. All World of
Warcraft features were removed; WildStar launching, CurseForge/Git addons,
the website's news, release notes, player count and account portal were added.

Runs on the Python standard library. Optional: `certifi` (fresher CA roots)
and `pywebview` (the account portal in its own window instead of the browser).
"""

import io
import json
import os
import queue
import re
import shutil
import ssl
import stat
import subprocess
import sys
import tempfile
import threading
import time
import hashlib
import urllib.error
import urllib.request
import webbrowser
import xml.etree.ElementTree as ET
import zipfile
from html import unescape
from html.parser import HTMLParser
from urllib.parse import quote, urljoin, urlsplit

# ──────────────────────────────────────────────────────────────────────────────
#  Constants
# ──────────────────────────────────────────────────────────────────────────────

APP_NAME         = "Nexus Launcher"
APP_VERSION      = "1.0.0"
UA               = f"NexusLauncher/{APP_VERSION}"
DEFAULT_SERVER   = "https://bezgelor.com"
STATUS_INTERVAL  = 60_000      # ms between player-count refreshes
NET_TIMEOUT      = 10
SHA_CACHE_TTL    = 15 * 60

# Attribution required by the Octo Updater license — keep unchanged and visible.
ORIGINAL_AUTHOR   = "rebasedkon"
ORIGINAL_PROJECT  = "https://github.com/rebasedkon/octo-updater"
ORIGINAL_CONTACT  = "inskon@proton.me · Discord: rebazed"
ORIGINAL_KOFI     = "https://ko-fi.com/rebased"
ORIGINAL_BMAC     = "https://buymeacoffee.com/rebased"

if getattr(sys, "frozen", False):
    APP_DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))


def _app_data_dir() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.join(
        os.path.expanduser("~"), ".local", "share")
    path = os.path.join(base, "NexusLauncher")
    try:
        os.makedirs(path, exist_ok=True)
        return path
    except OSError:
        return APP_DIR


APP_DATA_DIR = _app_data_dir()
CONFIG_FILE  = os.path.join(APP_DATA_DIR, "config.json")
WEBVIEW_DIR  = os.path.join(APP_DATA_DIR, "webview")

GAME_DIR_CANDIDATES = [
    r"C:\Program Files (x86)\NCSOFT\WildStar",
    r"C:\Program Files\NCSOFT\WildStar",
    r"C:\Program Files (x86)\Steam\steamapps\common\WildStar",
    r"C:\Games\WildStar",
    r"D:\Games\WildStar",
]

CLIENT_LANGS = [("en", "English"), ("de", "Deutsch"), ("fr", "Français")]
UI_LANGS     = [("de", "Deutsch"), ("en", "English"), ("fr", "Français")]

# ── palette (WildStar-ish: deep navy, cyan, orange, magenta) ────────────────
WIN_W, WIN_H = 1040, 700
C_BG        = "#0b1220"
C_HDR       = "#070c16"
C_PANEL     = "#101a2c"
C_PANEL2    = "#14213a"
C_BORDER    = "#1f3050"
C_CYAN      = "#3fd0e0"
C_ORANGE    = "#f29c38"
C_MAGENTA   = "#d84ccf"
C_TEXT      = "#d6e2f0"
C_DIM       = "#7d8ea8"
C_OK        = "#4fd18b"
C_ERR       = "#e0606a"
C_PLAY      = "#2f9e5c"
C_PLAY_HOV  = "#38b86b"
C_BTN       = "#1b2a46"
C_BTN_HOV   = "#26395e"

FONT        = "Segoe UI"          # replaced at startup on Linux/macOS (pick_fonts)
FONT_MONO   = "Consolas"
IS_WINDOWS  = os.name == "nt"

# Window icon (64 px PNG, base64); the .exe icon comes from nexus.ico at build time.
ICON_PNG_B64 = (
    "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"
    "GiKbjTw+/38BcF9VZt8gde4AAAAASUVORK5CYII="
)


# ──────────────────────────────────────────────────────────────────────────────
#  Translations
# ──────────────────────────────────────────────────────────────────────────────

STRINGS = {
    "de": {
        "tab_news": "News", "tab_notes": "Release Notes", "tab_addons": "Addons",
        "tab_account": "Konto",
        "status_online": "Server online · {n} Spieler",
        "status_online1": "Server online · 1 Spieler",
        "status_off": "Serverstatus nicht verfügbar",
        "status_loading": "Status wird geladen…",
        "play": "SPIELEN", "choose_game": "SPIELORDNER",
        "ready": "Bereit.", "game_missing": "WildStar64.exe nicht gefunden — Spielordner in den Einstellungen wählen.",
        "launching": "WildStar wird gestartet…", "launched": "WildStar gestartet.",
        "launch_failed": "Start fehlgeschlagen: {e}",
        "loading": "Wird geladen…", "load_failed": "Konnte nicht geladen werden: {e}",
        "reload": "Neu laden", "open_site": "Auf der Webseite öffnen",
        "news_more": "Alle News", "discord": "Discord",
        "no_posts": "Keine Beiträge gefunden.",
        "release": "Release {v}", "update": "Update",
        "earlier": "Ältere Releases",
        "sec_new": "Neu", "sec_improved": "Verbessert", "sec_fixed": "Behoben",
        "addons_installed": "Installiert", "addons_recommended": "Empfohlen",
        "add_git": "+ Git-Addon", "add_cf": "+ CurseForge-Addon",
        "check_updates": "Nach Updates suchen", "update_all": "Alle aktualisieren",
        "open_folder": "Ordner öffnen",
        "btn_install": "Installieren", "btn_update": "Aktualisieren",
        "btn_remove": "Entfernen", "btn_reinstall": "Neu installieren",
        "src_git": "Git", "src_cf": "CurseForge", "src_url": "Webseite",
        "src_manual": "manuell",
        "up_to_date": "aktuell", "update_avail": "Update verfügbar",
        "no_addons": "Keine Addons installiert.",
        "addons_dir_missing": "Addon-Ordner existiert noch nicht — wird beim ersten Installieren angelegt.",
        "dlg_git_title": "Git-Addon hinzufügen",
        "dlg_git_hint": "Repository-URL (GitHub, GitLab, Codeberg, Gitea), z. B.\nhttps://github.com/voxan-dev/BezLFG",
        "dlg_cf_title": "CurseForge-Addon hinzufügen",
        "dlg_cf_hint": "Projekt-URL von CurseForge, z. B.\nhttps://www.curseforge.com/wildstar/ws-addons/medicate",
        "ok": "OK", "cancel": "Abbrechen", "close": "Schließen",
        "bad_git_url": "Keine gültige HTTPS-Repository-URL eines unterstützten Hosts.",
        "bad_cf_url": "Keine gültige CurseForge-WildStar-Projekt-URL.",
        "installing": "Installiere {name}…", "installed_ok": "{name} installiert ({folders}).",
        "install_failed": "{name}: Installation fehlgeschlagen — {e}",
        "no_toc": "Im Archiv wurde kein Addon (toc.xml) gefunden.",
        "removing": "Entferne {name}…", "removed": "{name} entfernt.",
        "confirm_remove": "{name} wirklich entfernen?\nDer Ordner wird gelöscht.",
        "checking": "Suche nach Updates…", "check_done": "{n} Update(s) verfügbar.",
        "account_title": "Bezgelor-Konto",
        "account_text": "Dashboard, Charaktere und Bugreports der Webseite öffnen sich in einem eigenen Fenster.",
        "account_browser": "pywebview nicht verfügbar — das Portal öffnet sich im Standardbrowser.",
        "acc_dashboard": "Dashboard", "acc_chars": "Meine Charaktere",
        "acc_bugs": "Meine Bugreports", "acc_settings": "Kontoeinstellungen",
        "acc_register": "Konto erstellen", "acc_logout": "Abmelden",
        "acc_bug_hint": "Bugs meldest du im Spiel mit /c bug oder über das Field-Kit-Addon.",
        "settings": "Einstellungen", "set_game": "Spielordner",
        "set_addons": "Addon-Ordner", "set_client_lang": "Spielsprache (/lang)",
        "set_ui_lang": "Sprache der Oberfläche", "set_server": "Server-URL",
        "set_minimize": "Launcher beim Spielstart minimieren",
        "set_browse": "Durchsuchen…", "set_default": "Standard",
        "set_found": "✓ WildStar64.exe gefunden", "set_notfound": "✗ WildStar64.exe nicht gefunden",
        "set_logs": "Protokoll anzeigen", "set_about": "Über",
        "about_text": "{app} {ver}\nBasiert auf Octo Updater von {author}\n{project}\nKontakt: {contact}",
        "support_author": "Original-Autor unterstützen:",
        "save": "Speichern", "logs": "Protokoll",
        "linux_no_launcher": "Bezgelor-Linux-Launcher nicht gefunden — bitte zuerst den offiziellen Linux-Installer ausführen (Download-Seite).",
        "set_linux": "Linux-Start", "set_linux_found": "✓ bezgelor-launcher gefunden: {path}",
        "set_linux_missing": "✗ bezgelor-launcher fehlt (offizieller Linux-Installer)",
        "set_linux_guide": "Anleitung",
        "portal_failed": "Portalfenster konnte nicht starten — Seite im Browser geöffnet. Details: {log}",
        "remember_keyring": "Zugangsdaten im Schlüsselbund speichern",
        "login_title": "Anmelden", "email": "E-Mail", "password": "Passwort",
        "remember": "Zugangsdaten speichern (mit Windows-Konto verschlüsselt)",
        "login_btn": "Anmelden", "logged_in_as": "Konto: {email}",
        "login_saved": "gespeichert", "login_session": "nur diese Sitzung",
        "login_ok": "Portal: angemeldet als {email}.",
        "login_fail": "Portal: Anmeldung fehlgeschlagen — {msg}",
        "login_totp": "Portal: Zwei-Faktor-Code im Portalfenster eingeben.",
        "login_need": "E-Mail und Passwort eingeben.",
        "login_browser_note": "Ohne pywebview ist keine automatische Anmeldung möglich.",
        "account_text2": "Melde dich einmal hier an — die Portalfenster öffnen dann ohne erneute Anmeldung direkt die gewählte Seite.",
        "rec_fieldkit": "Bezgelor Field Kit",
        "rec_fieldkit_desc": "Offizielles Addon des Servers: Bugreports und Server-News im Spiel.",
        "rec_bezlfg": "BezLFG",
        "rec_bezlfg_desc": "Gruppensuche für Dungeons und Abenteuer.",
        "based_on": "Basiert auf Octo Updater von rebasedkon",
    },
    "en": {
        "tab_news": "News", "tab_notes": "Release notes", "tab_addons": "Addons",
        "tab_account": "Account",
        "status_online": "Server online · {n} players",
        "status_online1": "Server online · 1 player",
        "status_off": "Server status unavailable",
        "status_loading": "Loading status…",
        "play": "PLAY", "choose_game": "GAME FOLDER",
        "ready": "Ready.", "game_missing": "WildStar64.exe not found — choose the game folder in Settings.",
        "launching": "Starting WildStar…", "launched": "WildStar started.",
        "launch_failed": "Launch failed: {e}",
        "loading": "Loading…", "load_failed": "Could not load: {e}",
        "reload": "Reload", "open_site": "Open on the website",
        "news_more": "All news", "discord": "Discord",
        "no_posts": "No posts found.",
        "release": "Release {v}", "update": "Update",
        "earlier": "Earlier releases",
        "sec_new": "New", "sec_improved": "Improved", "sec_fixed": "Fixed",
        "addons_installed": "Installed", "addons_recommended": "Recommended",
        "add_git": "+ Git addon", "add_cf": "+ CurseForge addon",
        "check_updates": "Check for updates", "update_all": "Update all",
        "open_folder": "Open folder",
        "btn_install": "Install", "btn_update": "Update",
        "btn_remove": "Remove", "btn_reinstall": "Reinstall",
        "src_git": "Git", "src_cf": "CurseForge", "src_url": "Website",
        "src_manual": "manual",
        "up_to_date": "up to date", "update_avail": "update available",
        "no_addons": "No addons installed.",
        "addons_dir_missing": "The addon folder does not exist yet — it is created on the first install.",
        "dlg_git_title": "Add Git addon",
        "dlg_git_hint": "Repository URL (GitHub, GitLab, Codeberg, Gitea), e.g.\nhttps://github.com/voxan-dev/BezLFG",
        "dlg_cf_title": "Add CurseForge addon",
        "dlg_cf_hint": "CurseForge project URL, e.g.\nhttps://www.curseforge.com/wildstar/ws-addons/medicate",
        "ok": "OK", "cancel": "Cancel", "close": "Close",
        "bad_git_url": "Not a valid HTTPS repository URL on a supported host.",
        "bad_cf_url": "Not a valid CurseForge WildStar project URL.",
        "installing": "Installing {name}…", "installed_ok": "{name} installed ({folders}).",
        "install_failed": "{name}: install failed — {e}",
        "no_toc": "No addon (toc.xml) found in the archive.",
        "removing": "Removing {name}…", "removed": "{name} removed.",
        "confirm_remove": "Really remove {name}?\nIts folder will be deleted.",
        "checking": "Checking for updates…", "check_done": "{n} update(s) available.",
        "account_title": "Bezgelor account",
        "account_text": "The website's dashboard, characters and bug reports open in their own window.",
        "account_browser": "pywebview not available — the portal opens in your default browser.",
        "acc_dashboard": "Dashboard", "acc_chars": "My characters",
        "acc_bugs": "My bug reports", "acc_settings": "Account settings",
        "acc_register": "Create account", "acc_logout": "Sign out",
        "acc_bug_hint": "Report bugs in the game with /c bug or the Field Kit addon.",
        "settings": "Settings", "set_game": "Game folder",
        "set_addons": "Addon folder", "set_client_lang": "Game language (/lang)",
        "set_ui_lang": "Interface language", "set_server": "Server URL",
        "set_minimize": "Minimize the launcher when the game starts",
        "set_browse": "Browse…", "set_default": "Default",
        "set_found": "✓ WildStar64.exe found", "set_notfound": "✗ WildStar64.exe not found",
        "set_logs": "Show log", "set_about": "About",
        "about_text": "{app} {ver}\nBased on Octo Updater by {author}\n{project}\nContact: {contact}",
        "support_author": "Support the original author:",
        "save": "Save", "logs": "Log",
        "linux_no_launcher": "Bezgelor Linux launcher not found — run the official Linux installer first (download page).",
        "set_linux": "Linux start", "set_linux_found": "✓ bezgelor-launcher found: {path}",
        "set_linux_missing": "✗ bezgelor-launcher missing (official Linux installer)",
        "set_linux_guide": "Guide",
        "portal_failed": "The portal window could not start — opened the page in the browser. Details: {log}",
        "remember_keyring": "Save credentials in the system keyring",
        "login_title": "Sign in", "email": "Email", "password": "Password",
        "remember": "Save credentials (encrypted with your Windows account)",
        "login_btn": "Sign in", "logged_in_as": "Account: {email}",
        "login_saved": "saved", "login_session": "this session only",
        "login_ok": "Portal: signed in as {email}.",
        "login_fail": "Portal: sign-in failed — {msg}",
        "login_totp": "Portal: enter your two-factor code in the portal window.",
        "login_need": "Enter email and password.",
        "login_browser_note": "Automatic sign-in needs pywebview.",
        "account_text2": "Sign in here once — the portal windows then open the chosen page directly, without signing in again.",
        "rec_fieldkit": "Bezgelor Field Kit",
        "rec_fieldkit_desc": "The server's official addon: bug reports and server news in the game.",
        "rec_bezlfg": "BezLFG",
        "rec_bezlfg_desc": "Group finder for dungeons and adventures.",
        "based_on": "Based on Octo Updater by rebasedkon",
    },
    "fr": {
        "tab_news": "Actualités", "tab_notes": "Notes de version", "tab_addons": "Addons",
        "tab_account": "Compte",
        "status_online": "Serveur en ligne · {n} joueurs",
        "status_online1": "Serveur en ligne · 1 joueur",
        "status_off": "État du serveur indisponible",
        "status_loading": "Chargement de l'état…",
        "play": "JOUER", "choose_game": "DOSSIER DU JEU",
        "ready": "Prêt.", "game_missing": "WildStar64.exe introuvable — choisissez le dossier du jeu dans les paramètres.",
        "launching": "Lancement de WildStar…", "launched": "WildStar lancé.",
        "launch_failed": "Échec du lancement : {e}",
        "loading": "Chargement…", "load_failed": "Chargement impossible : {e}",
        "reload": "Recharger", "open_site": "Ouvrir sur le site",
        "news_more": "Toutes les actualités", "discord": "Discord",
        "no_posts": "Aucun article trouvé.",
        "release": "Version {v}", "update": "Mise à jour",
        "earlier": "Versions précédentes",
        "sec_new": "Nouveau", "sec_improved": "Amélioré", "sec_fixed": "Corrigé",
        "addons_installed": "Installés", "addons_recommended": "Recommandés",
        "add_git": "+ Addon Git", "add_cf": "+ Addon CurseForge",
        "check_updates": "Rechercher des mises à jour", "update_all": "Tout mettre à jour",
        "open_folder": "Ouvrir le dossier",
        "btn_install": "Installer", "btn_update": "Mettre à jour",
        "btn_remove": "Supprimer", "btn_reinstall": "Réinstaller",
        "src_git": "Git", "src_cf": "CurseForge", "src_url": "Site web",
        "src_manual": "manuel",
        "up_to_date": "à jour", "update_avail": "mise à jour disponible",
        "no_addons": "Aucun addon installé.",
        "addons_dir_missing": "Le dossier des addons n'existe pas encore — il sera créé à la première installation.",
        "dlg_git_title": "Ajouter un addon Git",
        "dlg_git_hint": "URL du dépôt (GitHub, GitLab, Codeberg, Gitea), p. ex.\nhttps://github.com/voxan-dev/BezLFG",
        "dlg_cf_title": "Ajouter un addon CurseForge",
        "dlg_cf_hint": "URL du projet CurseForge, p. ex.\nhttps://www.curseforge.com/wildstar/ws-addons/medicate",
        "ok": "OK", "cancel": "Annuler", "close": "Fermer",
        "bad_git_url": "URL HTTPS de dépôt invalide ou hébergeur non pris en charge.",
        "bad_cf_url": "URL de projet CurseForge WildStar invalide.",
        "installing": "Installation de {name}…", "installed_ok": "{name} installé ({folders}).",
        "install_failed": "{name} : échec de l'installation — {e}",
        "no_toc": "Aucun addon (toc.xml) trouvé dans l'archive.",
        "removing": "Suppression de {name}…", "removed": "{name} supprimé.",
        "confirm_remove": "Vraiment supprimer {name} ?\nSon dossier sera effacé.",
        "checking": "Recherche de mises à jour…", "check_done": "{n} mise(s) à jour disponible(s).",
        "account_title": "Compte Bezgelor",
        "account_text": "Le tableau de bord, les personnages et les rapports de bugs du site s'ouvrent dans leur propre fenêtre.",
        "account_browser": "pywebview indisponible — le portail s'ouvre dans le navigateur par défaut.",
        "acc_dashboard": "Tableau de bord", "acc_chars": "Mes personnages",
        "acc_bugs": "Mes rapports de bugs", "acc_settings": "Paramètres du compte",
        "acc_register": "Créer un compte", "acc_logout": "Se déconnecter",
        "acc_bug_hint": "Signalez les bugs en jeu avec /c bug ou l'addon Field Kit.",
        "settings": "Paramètres", "set_game": "Dossier du jeu",
        "set_addons": "Dossier des addons", "set_client_lang": "Langue du jeu (/lang)",
        "set_ui_lang": "Langue de l'interface", "set_server": "URL du serveur",
        "set_minimize": "Réduire le lanceur au démarrage du jeu",
        "set_browse": "Parcourir…", "set_default": "Par défaut",
        "set_found": "✓ WildStar64.exe trouvé", "set_notfound": "✗ WildStar64.exe introuvable",
        "set_logs": "Afficher le journal", "set_about": "À propos",
        "about_text": "{app} {ver}\nBasé sur Octo Updater de {author}\n{project}\nContact : {contact}",
        "support_author": "Soutenir l'auteur original :",
        "save": "Enregistrer", "logs": "Journal",
        "linux_no_launcher": "Lanceur Linux de Bezgelor introuvable — exécutez d'abord l'installateur Linux officiel (page de téléchargement).",
        "set_linux": "Lancement Linux", "set_linux_found": "✓ bezgelor-launcher trouvé : {path}",
        "set_linux_missing": "✗ bezgelor-launcher manquant (installateur Linux officiel)",
        "set_linux_guide": "Guide",
        "portal_failed": "La fenêtre du portail n'a pas pu démarrer — page ouverte dans le navigateur. Détails : {log}",
        "remember_keyring": "Enregistrer les identifiants dans le trousseau du système",
        "login_title": "Connexion", "email": "E-mail", "password": "Mot de passe",
        "remember": "Enregistrer les identifiants (chiffrés avec votre compte Windows)",
        "login_btn": "Se connecter", "logged_in_as": "Compte : {email}",
        "login_saved": "enregistré", "login_session": "cette session uniquement",
        "login_ok": "Portail : connecté en tant que {email}.",
        "login_fail": "Portail : échec de la connexion — {msg}",
        "login_totp": "Portail : saisissez le code à deux facteurs dans la fenêtre du portail.",
        "login_need": "Saisissez l'e-mail et le mot de passe.",
        "login_browser_note": "La connexion automatique nécessite pywebview.",
        "account_text2": "Connectez-vous une fois ici — les fenêtres du portail ouvrent ensuite directement la page choisie, sans nouvelle connexion.",
        "rec_fieldkit": "Bezgelor Field Kit",
        "rec_fieldkit_desc": "L'addon officiel du serveur : rapports de bugs et actualités en jeu.",
        "rec_bezlfg": "BezLFG",
        "rec_bezlfg_desc": "Recherche de groupe pour donjons et aventures.",
        "based_on": "Basé sur Octo Updater de rebasedkon",
    },
}

_LANG = "de"


def tr(key: str, **kw) -> str:
    s = STRINGS.get(_LANG, {}).get(key) or STRINGS["en"].get(key) or key
    return s.format(**kw) if kw else s


# ──────────────────────────────────────────────────────────────────────────────
#  Secure networking (from Octo Updater)
# ──────────────────────────────────────────────────────────────────────────────

SSL_CTX = ssl.create_default_context()
SSL_CTX.check_hostname = True
SSL_CTX.verify_mode = ssl.CERT_REQUIRED
try:
    import certifi
    SSL_CTX.load_verify_locations(certifi.where())
except Exception:
    pass
try:
    SSL_CTX.minimum_version = ssl.TLSVersion.TLSv1_2
except (AttributeError, ValueError):
    pass

GITHUB_API = "https://api.github.com"
GIT_HOSTS  = ("github.com", "gitlab.com", "gitea.com", "codeberg.org")
ZIP_HOSTS  = {"github.com", "codeload.github.com", "gitlab.com", "gitea.com",
              "codeberg.org", "edge.forgecdn.net", "mediafilez.forgecdn.net",
              "www.curseforge.com"}
API_HOSTS  = {"api.github.com", "gitlab.com", "gitea.com", "codeberg.org",
              "api.cfwidget.com"}


def _check_url(url: str, allowed_hosts):
    parts = urlsplit(url)
    if parts.scheme != "https":
        raise RuntimeError(f"Refusing non-HTTPS URL: {url}")
    if allowed_hosts is not None:
        host = (parts.hostname or "").lower()
        if host not in allowed_hosts:
            raise RuntimeError(f"Refusing unexpected host: {host}")


class _HttpsOnlyRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _check_url(newurl, None)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(
    urllib.request.HTTPSHandler(context=SSL_CTX), _HttpsOnlyRedirectHandler())


def secure_urlopen(req, timeout=NET_TIMEOUT, allowed_hosts=None):
    url = req.full_url if isinstance(req, urllib.request.Request) else req
    _check_url(url, allowed_hosts)
    return _OPENER.open(req, timeout=timeout)


def http_get(url, allowed_hosts=None, timeout=NET_TIMEOUT, method="GET"):
    """→ (bytes, headers)."""
    req = urllib.request.Request(url, method=method, headers={
        "User-Agent": UA, "Accept-Language": "en"})
    with secure_urlopen(req, timeout=timeout, allowed_hosts=allowed_hosts) as r:
        return (r.read() if method != "HEAD" else b""), r.headers


def describe_error(e: Exception) -> str:
    if isinstance(e, urllib.error.HTTPError):
        if e.code == 403:
            return "HTTP 403 (rate limit? try again later)"
        return f"HTTP {e.code}"
    if isinstance(e, urllib.error.URLError):
        return f"network error ({e.reason})"
    if isinstance(e, zipfile.BadZipFile):
        return "corrupt archive"
    return str(e)


# ──────────────────────────────────────────────────────────────────────────────
#  Config + log
# ──────────────────────────────────────────────────────────────────────────────

_CONFIG_LOCK = threading.RLock()


def load_config() -> dict:
    try:
        with open(CONFIG_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _atomic_write(path: str, text: str):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def update_config(mutator) -> dict:
    with _CONFIG_LOCK:
        cfg = load_config()
        mutator(cfg)
        try:
            _atomic_write(CONFIG_FILE, json.dumps(cfg, indent=2))
        except Exception:
            pass
        return cfg


def cfg_get(key, default=None):
    return load_config().get(key, default)


def cfg_set(key, value):
    update_config(lambda c: c.__setitem__(key, value))


_LOG_Q: queue.Queue = queue.Queue()
_LOG_LINES: list = []


def log(msg: str, tag: str = ""):
    stamp = time.strftime("%H:%M:%S")
    _LOG_LINES.append(f"[{stamp}] {msg}")
    _LOG_Q.put((msg, tag))


# ──────────────────────────────────────────────────────────────────────────────
#  Server / paths
# ──────────────────────────────────────────────────────────────────────────────

def server_url() -> str:
    url = (cfg_get("server") or DEFAULT_SERVER).strip().rstrip("/")
    return url if url.startswith("https://") else DEFAULT_SERVER


def server_host() -> str:
    return (urlsplit(server_url()).hostname or "bezgelor.com").lower()


def site_hosts() -> set:
    return {server_host()}


def find_game_exe(game_dir: str) -> str | None:
    if not game_dir:
        return None
    for rel in (("Client64", "WildStar64.exe"), ("WildStar64.exe",)):
        p = os.path.join(game_dir, *rel)
        if os.path.isfile(p):
            return p
    return None


def game_dir_from_pick(path: str) -> str:
    """A picked WildStar64.exe or folder → the folder to store."""
    if not path:
        return ""
    if os.path.isfile(path):
        return os.path.dirname(path)
    return path


# ── Linux: Bezgelor's own installer (tools/linux/bezgelor-linux.sh) sets up
#    Proton-GE through umu-launcher, a Wine prefix and `bezgelor-launcher`. The
#    launcher hands the start to it: Wine always puts the program name in front
#    of the arguments, and WildStar64.exe then starts the 32-bit patcher instead.

def _xdg(var: str, default: str) -> str:
    return os.environ.get(var) or os.path.join(os.path.expanduser("~"), default)


def bezgelor_linux_conf() -> dict:
    """SERVER / CLIENT_DIR / PREFIX from ~/.config/bezgelor/linux.conf, with the
    installer's defaults (read, never sourced)."""
    data_home = _xdg("XDG_DATA_HOME", ".local/share")
    conf = {"SERVER": "", "CLIENT_DIR": "", "PREFIX": ""}
    path = os.path.join(_xdg("XDG_CONFIG_HOME", ".config"), "bezgelor", "linux.conf")
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                m = re.match(r'^(SERVER|CLIENT_DIR|PREFIX)="(.*)"\s*$', line)
                if m:
                    conf[m.group(1)] = m.group(2)
    except OSError:
        pass
    conf["PREFIX"] = conf["PREFIX"] or os.path.join(data_home, "bezgelor", "prefix")
    conf["CLIENT_DIR"] = conf["CLIENT_DIR"] or os.path.join(data_home, "bezgelor", "client")
    return conf


def find_bezgelor_launcher() -> str | None:
    if IS_WINDOWS:
        return None
    for p in (os.path.join(os.path.expanduser("~"), ".local", "bin", "bezgelor-launcher"),
              shutil.which("bezgelor-launcher")):
        if p and os.path.isfile(p) and os.access(p, os.X_OK):
            return p
    return None


def client_dir_of(exe: str) -> str:
    """The folder holding Client64 (what bezgelor-launcher calls the client folder)."""
    d = os.path.dirname(exe)
    return os.path.dirname(d) if os.path.basename(d).lower() == "client64" else d


def detect_game_dir() -> str:
    cfg_dir = cfg_get("game_dir")
    if cfg_dir:
        return cfg_dir
    candidates = list(GAME_DIR_CANDIDATES) if IS_WINDOWS else []
    if not IS_WINDOWS:
        conf = bezgelor_linux_conf()
        candidates += [conf["CLIENT_DIR"],
                       os.path.join(conf["PREFIX"], "drive_c", "Program Files (x86)",
                                    "NCSOFT", "WildStar"),
                       os.path.join(os.path.expanduser("~"), "Games", "WildStar")]
    for d in candidates:
        if find_game_exe(d):
            return d
    return ""


def default_addons_dir() -> str:
    if IS_WINDOWS:
        base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"),
                                                         "AppData", "Roaming")
        return os.path.join(base, "NCSOFT", "WildStar", "Addons")
    # Proton runs the game as Windows user "steamuser" inside the prefix.
    return os.path.join(bezgelor_linux_conf()["PREFIX"], "drive_c", "users",
                        "steamuser", "AppData", "Roaming", "NCSOFT", "WildStar",
                        "Addons")


def addons_dir() -> str:
    return cfg_get("addons_dir") or default_addons_dir()


def launch_args(lang: str) -> str:
    host = server_host()
    return (f"/auth {host} /authNc {host} /lang {lang} /patcher {host} "
            f"/SettingsKey WildStar /realmDataCenterId 9")


def launch_game(exe: str, lang: str):
    """Start the client the way the server's own launcher does: the command line
    holds only the arguments (CreateProcess with a separate application name)."""
    args = launch_args(lang)
    cwd = os.path.dirname(exe)
    if IS_WINDOWS:
        # With `executable` set, Popen passes it as lpApplicationName and the
        # string unchanged as lpCommandLine — exactly like the .bat's CreateProcess.
        return subprocess.Popen(args, executable=exe, cwd=cwd)
    launcher = find_bezgelor_launcher()
    if not launcher:
        raise RuntimeError(tr("linux_no_launcher"))
    cmd = [launcher, "play", "--server", server_host(), "--client-dir", client_dir_of(exe)]
    if lang != "en":
        # bezgelor-launcher always passes /lang en; arguments after -- are appended
        cmd += ["--", "/lang", lang]
    return subprocess.Popen(cmd, start_new_session=True,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


# ──────────────────────────────────────────────────────────────────────────────
#  Website scraping: status, news, release notes
# ──────────────────────────────────────────────────────────────────────────────

def _strip_tags(s: str) -> str:
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def parse_status(html: str) -> dict:
    """The status line of the home page (#server-status)."""
    out = {"online": None, "players": None, "release": None, "discord": None}
    m = re.search(r'<p[^>]*id="server-status"[^>]*>(.*?)</p>', html, re.S)
    if m:
        block = m.group(1)
        if "Server online" in block:
            out["online"] = True
            n = re.search(r'class="num"[^>]*>\s*(\d+)\s*<', block)
            out["players"] = int(n.group(1)) if n else None
        else:
            out["online"] = False
        r = re.search(r'id="current-release"[^>]*>(.*?)</a>', block, re.S)
        if r:
            out["release"] = _strip_tags(r.group(1))
    d = re.search(r'https://discord\.gg/[A-Za-z0-9]+', html)
    if d:
        out["discord"] = d.group(0)
    return out


class _SiteParser(HTMLParser):
    """Collects <article> blocks of the news and release-notes pages as a
    list of dicts. Inside an article it records text per tag of interest."""

    def __init__(self, base: str):
        super().__init__(convert_charrefs=True)
        self.base = base
        self.items = []
        self.cur = None
        self.depth = 0          # nesting depth inside the current article
        self.stack = []         # open tags inside the article
        self.capture = None     # (kind, buffer list)
        self.links = []
        self.section = None

    # helpers
    def _start_capture(self, kind):
        self.capture = (kind, [], len(self.stack))

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "article" and self.cur is None:
            self.cur = {"id": a.get("id", ""), "class": a.get("class", ""),
                        "badge": "", "date": "", "date_label": "",
                        "version": "", "title": "", "paragraphs": [],
                        "sections": [], "link": None}
            self.stack = []
            return
        if self.cur is None:
            return
        if tag not in ("br", "img", "input", "meta", "hr"):
            self.stack.append(tag)
        cls = a.get("class", "") or ""
        if tag == "time":
            self.cur["date"] = a.get("datetime", "")
            self._start_capture("date_label")
        elif tag == "span" and "rel-ver" in cls:
            self._start_capture("version")
        elif tag == "span" and "rounded" in cls and not self.cur["badge"]:
            self._start_capture("badge")
        elif tag == "h2":
            self._start_capture("title")
        elif tag == "h3":
            self._start_capture("sec_label")
            key = "new" if "rel-new" in (self.section or "") else \
                  "improved" if "rel-improved" in (self.section or "") else \
                  "fixed" if "rel-fixed" in (self.section or "") else ""
            self.cur["sections"].append({"key": key, "label": "", "items": []})
        elif tag == "section":
            self.section = cls
        elif tag == "p" and self.capture is None:
            self._start_capture("para")
        elif tag == "li" and self.capture is None:
            self._start_capture("item")
        elif tag == "a" and a.get("href"):
            href = urljoin(self.base, a["href"])
            if self.capture is not None:
                self.capture[1].append(("link_start", href))
            elif self.cur["title"]:
                self.cur["link"] = [href, ""]
                self._start_capture("trail_link")
        if tag == "span" and self.capture is not None and \
                self.capture[0] == "item" and ("kit" in cls.split() or
                                               "credit" in cls.split()):
            self.capture[1].append(("tag_start", "kit" if "kit" in cls else "credit"))

    def handle_endtag(self, tag):
        if self.cur is None:
            return
        if tag == "article":
            self.items.append(self.cur)
            self.cur, self.stack, self.capture = None, [], None
            return
        if tag == "a" and self.capture is not None:
            self.capture[1].append(("link_end", None))
        if tag == "span" and self.capture is not None and self.capture[0] == "item":
            self.capture[1].append(("tag_end", None))
        if self.stack and self.stack[-1] == tag:
            self.stack.pop()
        elif tag in self.stack:
            while self.stack and self.stack.pop() != tag:
                pass
        if tag == "section":
            self.section = None
        if self.capture is not None and len(self.stack) < self.capture[2]:
            self._finish_capture()

    def handle_data(self, data):
        if self.cur is not None and self.capture is not None:
            self.capture[1].append(("text", data))

    def _finish_capture(self):
        kind, buf, _ = self.capture
        self.capture = None
        text = re.sub(r"\s+", " ", "".join(v for k, v in buf if k == "text")).strip()
        c = self.cur
        if kind == "date_label":
            c["date_label"] = text
        elif kind == "version":
            c["version"] = text
        elif kind == "badge":
            c["badge"] = text
        elif kind == "title":
            c["title"] = text
        elif kind == "sec_label" and c["sections"]:
            c["sections"][-1]["label"] = text
        elif kind == "trail_link" and c["link"]:
            c["link"][1] = text
        elif kind in ("para", "item"):
            runs, href, tagkind = [], None, None
            for k, v in buf:
                if k == "link_start":
                    href = v
                elif k == "link_end":
                    href = None
                elif k == "tag_start":
                    tagkind = v
                elif k == "tag_end":
                    tagkind = None
                elif k == "text" and v:
                    runs.append((re.sub(r"\s+", " ", v), href, tagkind))
            runs = _trim_runs(runs)
            if not runs:
                return
            if kind == "para":
                c["paragraphs"].append(runs)
            elif c["sections"]:
                c["sections"][-1]["items"].append(runs)


def _trim_runs(runs):
    if not runs:
        return runs
    t, h, k = runs[0]
    runs[0] = (t.lstrip(), h, k)
    t, h, k = runs[-1]
    runs[-1] = (t.rstrip(), h, k)
    return [r for r in runs if r[0]]


def parse_news(html: str, base: str) -> list:
    p = _SiteParser(base)
    p.feed(html)
    return [a for a in p.items if a["id"].startswith("post-")]


def parse_release_notes(html: str, base: str) -> list:
    p = _SiteParser(base)
    p.feed(html)
    return [a for a in p.items if a["id"].startswith("release-")]


def fetch_page(path: str) -> str:
    data, _ = http_get(server_url() + path, allowed_hosts=site_hosts())
    return data.decode("utf-8", "replace")


# ──────────────────────────────────────────────────────────────────────────────
#  Addons: toc.xml, sources (git / curseforge / url), install
# ──────────────────────────────────────────────────────────────────────────────

def read_toc(folder: str) -> dict:
    for name in os.listdir(folder) if os.path.isdir(folder) else []:
        if name.lower() == "toc.xml":
            try:
                root = ET.parse(os.path.join(folder, name)).getroot()
                return {k: v for k, v in root.attrib.items()}
            except Exception:
                return {}
    return {}


def has_toc(folder: str) -> bool:
    try:
        return any(n.lower() == "toc.xml" for n in os.listdir(folder))
    except OSError:
        return False


def scan_installed() -> list:
    d = addons_dir()
    out = []
    if not os.path.isdir(d):
        return out
    for name in sorted(os.listdir(d), key=str.lower):
        p = os.path.join(d, name)
        if os.path.isdir(p) and not name.endswith(".tmp_install"):
            toc = read_toc(p)
            out.append({"folder": name, "toc": toc,
                        "title": toc.get("Name") or name})
    return out


def is_allowed_git_url(url: str) -> bool:
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return False
    host = (parts.hostname or "").lower()
    segs = [s for s in parts.path.split("/") if s]
    return parts.scheme == "https" and len(segs) >= 2 and any(
        host == h or host.endswith("." + h) for h in GIT_HOSTS)


def _git_parts(git_url: str):
    parts = urlsplit(git_url.strip())
    host = (parts.hostname or "").lower()
    segs = [s for s in parts.path.split("/") if s]
    owner, repo = segs[0], segs[1]
    if repo.endswith(".git"):
        repo = repo[:-4]
    origin = f"https://{parts.netloc}"
    repo_url = f"{origin}/{owner}/{repo}"
    if host.endswith("github.com"):
        return "github", repo_url, owner, repo, GITHUB_API
    if host.endswith("gitlab.com"):
        return "gitlab", repo_url, owner, repo, f"{origin}/api/v4"
    return "gitea", repo_url, owner, repo, f"{origin}/api/v1"


def _api_json(url: str):
    data, _ = http_get(url, allowed_hosts=API_HOSTS | site_hosts())
    return json.loads(data.decode("utf-8"))


def git_remote_sha(git_url: str, force=False) -> str:
    key = git_url.lower().rstrip("/")
    now = time.time()
    if not force:
        e = cfg_get("sha_cache", {}).get(key)
        if e and now - e.get("t", 0) < SHA_CACHE_TTL:
            return e["sha"]
    kind, _u, owner, repo, api = _git_parts(git_url)
    if kind == "github":
        lst = _api_json(f"{api}/repos/{owner}/{repo}/commits?per_page=1")
        sha = lst[0]["sha"]
    elif kind == "gitlab":
        proj = quote(f"{owner}/{repo}", safe="")
        sha = _api_json(f"{api}/projects/{proj}/repository/commits?per_page=1")[0]["id"]
    else:
        sha = _api_json(f"{api}/repos/{owner}/{repo}/commits?limit=1")[0]["sha"]
    update_config(lambda c: c.setdefault("sha_cache", {}).__setitem__(
        key, {"t": now, "sha": sha}))
    return sha


def git_zip_url(git_url: str, sha: str) -> str:
    kind, repo_url, _o, repo, _a = _git_parts(git_url)
    if kind == "gitlab":
        return f"{repo_url}/-/archive/{sha}/{repo}-{sha}.zip"
    return f"{repo_url}/archive/{sha}.zip"


CF_URL_RE = re.compile(
    r"^https://(?:www\.)?curseforge\.com/wildstar/ws-addons/([A-Za-z0-9_\-]+)")


def cf_slug(url: str) -> str | None:
    m = CF_URL_RE.match(url.strip())
    return m.group(1) if m else None


def cf_info(slug: str) -> dict:
    """Project metadata from the CFWidget API (no CurseForge API key needed)."""
    return _api_json(f"https://api.cfwidget.com/wildstar/ws-addons/{slug}")


def cf_download_urls(mod_id: int, file_id: int, name: str) -> list:
    a, b = divmod(int(file_id), 1000)
    fname = quote(name)
    return [f"https://edge.forgecdn.net/files/{a}/{b}/{fname}",
            f"https://mediafilez.forgecdn.net/files/{a}/{b}/{fname}",
            f"https://www.curseforge.com/api/v1/mods/{mod_id}/files/{file_id}/download"]


def url_remote_ref(url: str) -> str:
    """Version marker of a plain zip download: the server's checksum header,
    else ETag/Last-Modified, else the SHA-256 of the file."""
    try:
        _b, h = http_get(url, allowed_hosts=site_hosts() | ZIP_HOSTS, method="HEAD")
        for k in ("x-checksum-sha256", "etag", "last-modified"):
            if h.get(k):
                return h.get(k).strip('"')
    except Exception:
        pass
    data, h = http_get(url, allowed_hosts=site_hosts() | ZIP_HOSTS, timeout=60)
    return h.get("x-checksum-sha256") or hashlib.sha256(data).hexdigest()


def source_key(kind: str, url: str) -> str:
    u = url.strip().rstrip("/").lower()
    if u.endswith(".git"):
        u = u[:-4]
    return f"{kind}:{u}"


def recommended_sources() -> list:
    return [
        {"kind": "url", "url": server_url() + "/downloads/field-kit.zip",
         "title": tr("rec_fieldkit"), "desc": tr("rec_fieldkit_desc"),
         "default_name": "BezgelorFieldKit"},
        {"kind": "git", "url": "https://github.com/voxan-dev/BezLFG",
         "title": tr("rec_bezlfg"), "desc": tr("rec_bezlfg_desc")},
    ]


def _rmtree_force(path):
    def handler(func, p, _exc):
        os.chmod(p, stat.S_IWRITE)
        func(p)
    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=handler)
    else:
        shutil.rmtree(path, onerror=handler)


def _safe_extract(data: bytes, dest: str):
    dest_abs = os.path.abspath(dest)
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            parts = [p for p in info.filename.replace("\\", "/").split("/")
                     if p not in ("", ".")]
            if not parts or ".." in parts or ":" in parts[0]:
                continue
            target = os.path.join(dest, *parts)
            if not os.path.abspath(target).startswith(dest_abs + os.sep):
                continue
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with zf.open(info) as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst)


def _find_addon_roots(root: str) -> list:
    """Directories holding a toc.xml; does not descend into a found addon."""
    found = []
    for dirpath, dirnames, _files in os.walk(root):
        if has_toc(dirpath):
            found.append(dirpath)
            dirnames[:] = []
        else:
            dirnames.sort()
    return found


def _sanitize(name: str) -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name).strip(" .")
    return name or "Addon"


def install_archive(data: bytes, kind: str, default_name: str,
                    old_folders=()) -> list:
    """Unpack an addon archive into the addon folder. Returns installed folders."""
    target_root = addons_dir()
    os.makedirs(target_root, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="nexus_") as tmp:
        _safe_extract(data, tmp)
        roots = _find_addon_roots(tmp)
        if not roots:
            raise RuntimeError(tr("no_toc"))
        top = [n for n in os.listdir(tmp)]
        names = []
        for r in roots:
            rel = os.path.relpath(r, tmp)
            if rel == "." or (kind == "git" and len(top) == 1 and rel == top[0]):
                name = default_name           # archive root / "<repo>-<sha>"
            else:
                name = os.path.basename(r)
            names.append((_sanitize(name), r))
        installed = []
        for name, src in names:
            dest = os.path.join(target_root, name)
            stage = dest + ".tmp_install"
            if os.path.isdir(stage):
                _rmtree_force(stage)
            shutil.copytree(src, stage)
            if os.path.isdir(dest):
                _rmtree_force(dest)
            os.replace(stage, dest)
            installed.append(name)
    for old in old_folders:
        if old not in installed:
            p = os.path.join(target_root, old)
            if os.path.isdir(p):
                _rmtree_force(p)
    return installed


def resolve_source(src: dict) -> dict:
    """Latest remote version of a source → {'ref', 'download': callable}."""
    kind, url = src["kind"], src["url"]
    if kind == "git":
        sha = git_remote_sha(url, force=True)
        return {"ref": sha, "label": sha[:8],
                "fetch": lambda: http_get(git_zip_url(url, sha), ZIP_HOSTS, 120)[0]}
    if kind == "curseforge":
        info = cf_info(cf_slug(url))
        f = info.get("download") or (info.get("files") or [None])[0]
        if not f:
            raise RuntimeError("no files on CurseForge")

        def fetch():
            err = None
            for u in cf_download_urls(info["id"], f["id"], f["name"]):
                try:
                    return http_get(u, ZIP_HOSTS, 120)[0]
                except Exception as e:
                    err = e
            raise err
        return {"ref": str(f["id"]), "label": f.get("display") or f["name"],
                "title": info.get("title"), "fetch": fetch}
    if kind == "url":
        ref = url_remote_ref(url)
        return {"ref": ref, "label": ref[:8],
                "fetch": lambda: http_get(url, site_hosts() | ZIP_HOSTS, 120)[0]}
    raise ValueError(kind)


def install_source(src: dict) -> list:
    """Install or update a source; records it in the config."""
    key = source_key(src["kind"], src["url"])
    state = cfg_get("sources", {}).get(key, {})
    remote = resolve_source(src)
    data = remote["fetch"]()
    if src["kind"] == "git":
        default = _git_parts(src["url"])[3]
    elif src["kind"] == "curseforge":
        default = remote.get("title") or cf_slug(src["url"])
    else:
        default = src.get("default_name") or "Addon"
    folders = install_archive(data, "git" if src["kind"] == "git" else "zip",
                              default, state.get("folders", []))
    entry = {"kind": src["kind"], "url": src["url"],
             "title": src.get("title") or remote.get("title") or default,
             "ref": remote["ref"], "label": remote["label"],
             "folders": folders, "latest": remote["ref"],
             "installed_at": int(time.time())}
    if src.get("default_name"):
        entry["default_name"] = src["default_name"]
    update_config(lambda c: c.setdefault("sources", {}).__setitem__(key, entry))
    return folders


def remove_source(key: str):
    state = cfg_get("sources", {}).get(key)
    if state:
        for f in state.get("folders", []):
            p = os.path.join(addons_dir(), f)
            if os.path.isdir(p):
                _rmtree_force(p)
    update_config(lambda c: c.setdefault("sources", {}).pop(key, None))


def remove_folder(folder: str):
    p = os.path.join(addons_dir(), folder)
    if os.path.isdir(p):
        _rmtree_force(p)


# ──────────────────────────────────────────────────────────────────────────────
#  Account portal window (separate process, pywebview)
# ──────────────────────────────────────────────────────────────────────────────

def webview_available() -> bool:
    if getattr(sys, "frozen", False):
        return True
    try:
        import importlib.util
        return importlib.util.find_spec("webview") is not None
    except Exception:
        return False


# ── credentials: Windows DPAPI (bound to the Windows user), never plain text ──

def _dpapi(data: bytes, protect: bool) -> bytes:
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD),
                    ("pbData", ctypes.POINTER(ctypes.c_char))]
    buf = ctypes.create_string_buffer(data, len(data))
    src = BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    out = BLOB()
    entropy_raw = b"NexusLauncher-portal"
    ebuf = ctypes.create_string_buffer(entropy_raw, len(entropy_raw))
    ent = BLOB(len(entropy_raw), ctypes.cast(ebuf, ctypes.POINTER(ctypes.c_char)))
    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32
    fn = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    # CRYPTPROTECT_UI_FORBIDDEN = 0x1; same signature for protect and unprotect
    ok = fn(ctypes.byref(src), None, ctypes.byref(ent), None, None, 0x1,
            ctypes.byref(out))
    if not ok:
        raise OSError("DPAPI failed")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel32.LocalFree(out.pbData)


KEYRING_SERVICE = "NexusLauncher"


def _keyring():
    """The system keyring (Secret Service / KWallet / macOS Keychain) through the
    optional `keyring` package, or None when there is no usable backend."""
    try:
        import keyring
        from keyring.backends import fail
        kr = keyring.get_keyring()
        if isinstance(kr, fail.Keyring) or "fail" in type(kr).__module__ \
                or "null" in type(kr).__module__:
            return None
        return keyring
    except Exception:
        return None


def can_store_credentials() -> bool:
    return IS_WINDOWS or _keyring() is not None


def save_credentials(email: str, password: str):
    import base64
    if IS_WINDOWS:
        blob = _dpapi(json.dumps({"email": email, "password": password}).encode(), True)
        entry = {"email": email, "blob": base64.b64encode(blob).decode()}
    else:
        kr = _keyring()
        if kr is None:
            raise RuntimeError("no system keyring")
        kr.set_password(KEYRING_SERVICE, email, password)
        entry = {"email": email, "store": "keyring"}
    update_config(lambda c: c.__setitem__("portal_login", entry))


def load_credentials() -> dict | None:
    import base64
    entry = cfg_get("portal_login")
    if not entry:
        return None
    try:
        if entry.get("store") == "keyring":
            kr = _keyring()
            pw = kr.get_password(KEYRING_SERVICE, entry["email"]) if kr else None
            return {"email": entry["email"], "password": pw} if pw else None
        if IS_WINDOWS and entry.get("blob"):
            return json.loads(_dpapi(base64.b64decode(entry["blob"]), False).decode())
    except Exception:
        return None
    return None


def clear_credentials():
    entry = cfg_get("portal_login") or {}
    if entry.get("store") == "keyring":
        kr = _keyring()
        try:
            if kr:
                kr.delete_password(KEYRING_SERVICE, entry["email"])
        except Exception:
            pass
    update_config(lambda c: c.pop("portal_login", None))


# The sign-in page is a Phoenix LiveView: wait until it is connected, fill the
# form, submit it; its own callback form then sets the session cookie.
_LOGIN_JS = r"""
(function(email, pw){
  if (window.__nxLogin) { return; }
  window.__nxLogin = 'wait';
  var started = Date.now();
  // Joined = LiveView put phx-connected on the view container. liveSocket.isConnected()
  // is true earlier (socket open, view not joined yet): a submit then is not handled
  // by LiveView and the browser would send the form itself, as a GET with the password
  // in the URL. So wait for the join, and block any native submit of this form.
  function joined(){
    var main = document.querySelector('[data-phx-main]');
    return !!(main && main.classList.contains('phx-connected'));
  }
  function guard(f){
    if (f.__nxGuard) return;
    f.__nxGuard = true;
    window.addEventListener('submit', function(e){
      if (e.target === f) { e.preventDefault(); }
    });
  }
  function go(){
    var f = document.querySelector('form[phx-submit="login"]');
    if (f) guard(f);
    if (!f || !joined()) {
      if (Date.now() - started > 20000) { window.__nxLogin = 'error:page did not connect'; return; }
      return setTimeout(go, 150);
    }
    var em = f.querySelector('input[name="login[email]"]');
    var pw_ = f.querySelector('input[name="login[password]"]');
    if (!em || !pw_) { window.__nxLogin = 'error:form not found'; return; }
    em.value = email; pw_.value = pw;
    em.dispatchEvent(new Event('input', {bubbles: true}));
    pw_.dispatchEvent(new Event('input', {bubbles: true}));
    window.__nxLogin = 'sent';
    var btn = f.querySelector('button[type="submit"], button:not([type])');
    if (f.requestSubmit) { f.requestSubmit(btn || undefined); } else if (btn) { btn.click(); }
    var n = 0;
    (function watch(){
      var e = document.getElementById('login-error');
      if (e) { window.__nxLogin = 'error:' + e.innerText.trim(); return; }
      if (++n < 150) setTimeout(watch, 100);
    })();
  }
  go();
})(%s, %s);
"""


PORTAL_STATUS = os.path.join(APP_DATA_DIR, "portal_status.txt")
PORTAL_LOG    = os.path.join(APP_DATA_DIR, "portal.log")
PORTAL_ENV    = "NEXUS_PORTAL_CREDS"


def encode_portal_creds(creds: dict) -> str:
    """Credentials for the portal process, passed in its environment (stdin
    does not survive PyInstaller's onefile bootloader): DPAPI-encrypted on
    Windows, so only the same Windows user can read them."""
    import base64
    raw = json.dumps(creds).encode()
    if os.name == "nt":
        return "d:" + base64.b64encode(_dpapi(raw, True)).decode()
    return "p:" + base64.b64encode(raw).decode()


def decode_portal_creds(value: str) -> dict | None:
    import base64
    try:
        kind, data = value.split(":", 1)
        raw = base64.b64decode(data)
        if kind == "d":
            raw = _dpapi(raw, False)
        return json.loads(raw.decode())
    except Exception:
        return None


def _plog(msg: str):
    try:
        with open(PORTAL_LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%H:%M:%S ") + msg + "\n")
    except Exception:
        pass


def _portal_say(msg: str):
    """Report to the launcher through a status file (stdout of a windowed
    onefile exe does not reach the parent reliably)."""
    _plog("status " + msg)
    try:
        with open(PORTAL_STATUS, "a", encoding="utf-8") as f:
            f.write(msg + "\n")
    except Exception:
        pass


def run_portal(url: str):
    """Entry point of the portal process: one WebView2 window. Credentials, if
    any, arrive DPAPI-encrypted in the environment; whenever the site shows its
    sign-in page the form is filled in, then the requested page is opened."""
    try:
        open(PORTAL_LOG, "w").close()
    except Exception:
        pass
    env = os.environ.pop(PORTAL_ENV, "")
    creds = decode_portal_creds(env) if env else None
    _plog(f"start url={url} creds={'yes' if creds else 'no'}")
    try:
        import webview
    except Exception as e:
        _plog(f"pywebview missing: {e}")
        webbrowser.open(url)
        return
    os.makedirs(WEBVIEW_DIR, exist_ok=True)
    window = webview.create_window(f"{APP_NAME} — {urlsplit(url).hostname}", url,
                                   width=1180, height=820, min_size=(800, 560))

    def path_of(u):
        return urlsplit(u or "").path

    def current():
        try:
            u = window.get_current_url() or ""
        except Exception:
            u = ""
        if not u:
            try:
                u = window.evaluate_js("location.href") or ""
            except Exception:
                u = ""
        return u if isinstance(u, str) else ""

    def state_js():
        try:
            v = window.evaluate_js("window.__nxLogin || ''")
            return v if isinstance(v, str) else ""
        except Exception:
            return ""

    def driver():
        """Runs beside the GUI loop: watches the page and signs in on /login."""
        if not creds:
            return
        attempts, last_path, deadline = 0, None, time.time() + 90
        last_inject = 0.0
        last_state = None
        while time.time() < deadline:
            time.sleep(0.3)
            cur = current()
            path = path_of(cur)
            if path != last_path:
                _plog(f"url {cur}")
                last_path = path
            if not path:
                continue
            if path.startswith("/auth/totp-verify"):
                _portal_say("LOGIN_TOTP")
                return
            if path.startswith("/login") and "password" in urlsplit(cur).query:
                _portal_say("LOGIN_FAIL form was sent without LiveView")
                return
            if path.startswith("/login"):
                st = state_js()
                if st != last_state:
                    _plog(f"page state {st!r}")
                    last_state = st
                if st.startswith("error:"):
                    _portal_say("LOGIN_FAIL " + st[6:])
                    return
                if st == "" and attempts < 3 and time.time() - last_inject > 4:
                    # no script on this document yet: first visit or a reload
                    attempts += 1
                    last_inject = time.time()
                    _plog(f"inject #{attempts}")
                    try:
                        window.evaluate_js(_LOGIN_JS % (
                            json.dumps(creds.get("email", "")),
                            json.dumps(creds.get("password", ""))))
                    except Exception as e:
                        _plog(f"inject failed: {e}")
                continue
            if path.startswith("/auth"):
                continue
            # a signed-in page
            _portal_say("LOGIN_OK")
            target = urlsplit(url)
            if path != target.path or target.fragment:
                if attempts:                    # only after our own sign-in
                    _plog(f"go to {url}")
                    window.load_url(url)
            return
        _portal_say("LOGIN_FAIL timeout")

    try:
        webview.start(driver, private_mode=False, storage_path=WEBVIEW_DIR)
    except Exception as e:
        # Linux without GTK/WebKit or Qt WebEngine: pywebview cannot open a window
        _plog(f"webview failed: {e!r}")
        _portal_say("PORTAL_FAIL")
        webbrowser.open(url)


# ──────────────────────────────────────────────────────────────────────────────
#  GUI
# ──────────────────────────────────────────────────────────────────────────────

import tkinter as tk                      # noqa: E402
from tkinter import filedialog, messagebox  # noqa: E402


class SlimScrollbar(tk.Canvas):
    """Flat themable scrollbar (from Octo Updater)."""

    def __init__(self, parent, command=None, width=10, bg=C_PANEL,
                 thumb="#2a3d63", thumb_hover=C_CYAN, **kw):
        super().__init__(parent, width=width, bg=bg, highlightthickness=0,
                         bd=0, **kw)
        self.command, self._thumb, self._thumb_hover = command, thumb, thumb_hover
        self._first, self._last, self._drag_off, self._hover = 0.0, 1.0, None, False
        self.bind("<Configure>", lambda e: self._redraw())
        self.bind("<Button-1>", self._click)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: self._set_hover(False))

    def set(self, first, last):
        self._first, self._last = float(first), float(last)
        self._redraw()

    def _set_hover(self, on):
        self._hover = on
        self._redraw()

    def _redraw(self):
        self.delete("all")
        if self._last - self._first >= 1.0:
            return
        h, w = self.winfo_height(), self.winfo_width()
        y0 = int(self._first * h)
        y1 = max(int(self._last * h), y0 + 24)
        self.create_rectangle(2, y0, w - 2, y1, outline="",
                              fill=self._thumb_hover if self._hover else self._thumb)

    def _click(self, e):
        h = self.winfo_height() or 1
        y0, y1 = self._first * h, self._last * h
        self._drag_off = (e.y - y0) if y0 <= e.y <= y1 else (y1 - y0) / 2
        self._drag(e)

    def _drag(self, e):
        h = self.winfo_height() or 1
        span = self._last - self._first
        first = max(0.0, min((e.y - (self._drag_off or 0)) / h, 1.0 - span))
        if self.command:
            self.command("moveto", first)


class ScrollFrame(tk.Frame):
    """A vertically scrolling frame: put children into .inner."""

    def __init__(self, parent, bg=C_PANEL):
        super().__init__(parent, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.sb = SlimScrollbar(self, command=self.canvas.yview, bg=bg)
        self.canvas.configure(yscrollcommand=self.sb.set)
        self.sb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = tk.Frame(self.canvas, bg=bg)
        self._win = self.canvas.create_window(0, 0, window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(
            scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(
            self._win, width=e.width))

    def wheel(self, delta_units):
        self.canvas.yview_scroll(delta_units, "units")


def flat_button(parent, text, command, bg=C_BTN, hover=C_BTN_HOV, fg=C_TEXT,
                font=None, padx=12, pady=5):
    b = tk.Label(parent, text=text, bg=bg, fg=fg, cursor="hand2",
                 font=font or (FONT, 9), padx=padx, pady=pady)
    b.bind("<Button-1>", lambda e: command())
    b.bind("<Enter>", lambda e: b.configure(bg=hover))
    b.bind("<Leave>", lambda e: b.configure(bg=bg))
    return b


def link_label(parent, text, url_or_cmd, bg, fg=C_CYAN, font=None):
    l = tk.Label(parent, text=text, bg=bg, fg=fg, cursor="hand2",
                 font=font or (FONT, 9, "underline"))
    cmd = url_or_cmd if callable(url_or_cmd) else (lambda: webbrowser.open(url_or_cmd))
    l.bind("<Button-1>", lambda e: cmd())
    return l


class RichText(tk.Text):
    """Read-only text with clickable link runs."""

    def __init__(self, parent, bg=C_PANEL, **kw):
        super().__init__(parent, bg=bg, fg=C_TEXT, bd=0, highlightthickness=0,
                         wrap="word", font=(FONT, 10), padx=18, pady=14,
                         cursor="arrow", spacing1=2, spacing3=4, height=1, width=1, **kw)
        self.tag_configure("h1", font=(FONT, 16, "bold"), foreground="#ffffff",
                           spacing3=6)
        self.tag_configure("h2", font=(FONT, 13, "bold"), foreground="#ffffff",
                           spacing1=10, spacing3=4)
        self.tag_configure("meta", font=(FONT, 9), foreground=C_DIM, spacing3=8)
        self.tag_configure("badge", font=(FONT, 9, "bold"), foreground=C_CYAN)
        self.tag_configure("sec_new", font=(FONT, 10, "bold"), foreground=C_CYAN,
                           spacing1=8)
        self.tag_configure("sec_improved", font=(FONT, 10, "bold"),
                           foreground=C_ORANGE, spacing1=8)
        self.tag_configure("sec_fixed", font=(FONT, 10, "bold"),
                           foreground=C_MAGENTA, spacing1=8)
        self.tag_configure("kit", font=(FONT, 8, "bold"), foreground=C_ORANGE)
        self.tag_configure("credit", font=(FONT, 8, "italic"), foreground=C_DIM)
        self.tag_configure("bullet", lmargin1=14, lmargin2=28)
        self.tag_configure("para", spacing3=8)
        self.tag_configure("sep", font=(FONT, 4), foreground=C_BORDER)
        self._links = 0
        self.configure(state="disabled")

    def clear(self):
        self.configure(state="normal")
        self.delete("1.0", "end")
        self._links = 0

    def done(self):
        self.configure(state="disabled")
        self.yview_moveto(0)

    def put(self, text, *tags):
        self.insert("end", text, tags)

    def put_link(self, text, url, *tags):
        self._links += 1
        t = f"link{self._links}"
        self.tag_configure(t, foreground=C_CYAN, underline=True)
        self.tag_bind(t, "<Button-1>", lambda e: webbrowser.open(url))
        self.tag_bind(t, "<Enter>", lambda e: self.configure(cursor="hand2"))
        self.tag_bind(t, "<Leave>", lambda e: self.configure(cursor="arrow"))
        self.insert("end", text, tags + (t,))

    def put_runs(self, runs, *tags):
        for text, href, kind in runs:
            if kind == "kit":
                self.put(f" {text} ", "kit", *tags)
            elif kind == "credit":
                self.put(f"  {text}", "credit", *tags)
            elif href:
                self.put_link(text, href, *tags)
            else:
                self.put(text, *tags)


class NexusLauncher(tk.Tk):
    def __init__(self):
        super().__init__()
        global _LANG
        _LANG = cfg_get("ui_lang") or _guess_lang()
        pick_fonts(self)
        self._sc = max(1.0, self.winfo_fpixels("1i") / 96.0)
        self.tk.call("tk", "scaling", self._sc * 96.0 / 72.0)
        self.withdraw()
        self.title(APP_NAME)
        self.configure(bg=C_BG)
        try:
            self._icon = tk.PhotoImage(data=ICON_PNG_B64)
            self.iconphoto(True, self._icon)
        except tk.TclError:
            pass
        w, h = self._px(WIN_W), self._px(WIN_H)
        self.geometry(f"{w}x{h}+{(self.winfo_screenwidth() - w) // 2}"
                      f"+{max(0, (self.winfo_screenheight() - h) // 3)}")
        self.minsize(self._px(900), self._px(600))
        self._ui_q: queue.Queue = queue.Queue()
        self._portal_proc = None
        self._session_creds = None
        self._busy = False
        self._status = None
        self._news = None
        self._notes = None
        self._remote = {}            # source key → latest ref
        self._tab = "news"
        self._build()
        self.bind_all("<MouseWheel>", self._on_wheel)
        self.bind_all("<Button-4>", lambda e: self._wheel_units(-3))
        self.bind_all("<Button-5>", lambda e: self._wheel_units(3))
        self.after(100, self._poll)
        self.after(200, self._refresh_status)
        self.after(300, self._load_news)
        self.deiconify()
        log(f"{APP_NAME} {APP_VERSION} — {server_url()}")

    def _px(self, v):
        return int(round(v * self._sc))

    # ── threading helpers ───────────────────────────────────────────────────
    def _bg(self, work, done=None, fail=None):
        def run():
            try:
                res = work()
            except Exception as e:      # noqa: BLE001
                if fail:
                    self._ui_q.put(lambda err=e: fail(err))
                else:
                    log(describe_error(e), "err")
                return
            if done:
                self._ui_q.put(lambda: done(res))
        threading.Thread(target=run, daemon=True).start()

    def _poll(self):
        try:
            while True:
                self._ui_q.get_nowait()()
        except queue.Empty:
            pass
        last = None
        try:
            while True:
                last = _LOG_Q.get_nowait()
        except queue.Empty:
            pass
        if last:
            msg, tag = last
            self.status_lbl.configure(text=msg, fg={"err": C_ERR, "ok": C_OK}.get(tag, C_DIM))
        self.after(100, self._poll)

    # ── layout ──────────────────────────────────────────────────────────────
    def _build(self):
        for c in self.winfo_children():
            c.destroy()
        self._build_header()
        self._build_footer()
        self.body = tk.Frame(self, bg=C_BG)
        self.body.pack(fill="both", expand=True, padx=self._px(14),
                       pady=(self._px(10), self._px(10)))
        self.panels = {
            "news": self._build_news_panel(),
            "notes": self._build_notes_panel(),
            "addons": self._build_addons_panel(),
            "account": self._build_account_panel(),
        }
        self._switch(self._tab)
        self._render_status()
        if self._news is not None:
            self._render_news()
        if self._notes is not None:
            self._render_notes()

    def _build_header(self):
        hdr = tk.Frame(self, bg=C_HDR, height=self._px(58))
        hdr.pack(fill="x")
        hdr.pack_propagate(False)
        logo = tk.Frame(hdr, bg=C_HDR)
        logo.pack(side="left", padx=self._px(16))
        tk.Label(logo, text="NEXUS", bg=C_HDR, fg=C_CYAN,
                 font=(FONT, 17, "bold")).pack(side="left")
        tk.Label(logo, text=" LAUNCHER", bg=C_HDR, fg=C_ORANGE,
                 font=(FONT, 17, "bold")).pack(side="left")
        tabs = tk.Frame(hdr, bg=C_HDR)
        tabs.pack(side="left", padx=self._px(24), fill="y")
        self.tab_lbls = {}
        for key, label in (("news", tr("tab_news")), ("notes", tr("tab_notes")),
                           ("addons", tr("tab_addons")), ("account", tr("tab_account"))):
            f = tk.Frame(tabs, bg=C_HDR)
            f.pack(side="left", fill="y", padx=self._px(4))
            l = tk.Label(f, text=label, bg=C_HDR, fg=C_DIM, cursor="hand2",
                         font=(FONT, 10, "bold"), padx=self._px(8))
            l.pack(side="top", fill="both", expand=True)
            bar = tk.Frame(f, bg=C_HDR, height=self._px(3))
            bar.pack(side="bottom", fill="x")
            l.bind("<Button-1>", lambda e, k=key: self._switch(k))
            self.tab_lbls[key] = (l, bar)
        gear = tk.Label(hdr, text="⚙", bg=C_HDR, fg=C_DIM, cursor="hand2",
                        font=(FONT, 16))
        gear.pack(side="right", padx=self._px(14))
        gear.bind("<Button-1>", lambda e: self._open_settings())
        gear.bind("<Enter>", lambda e: gear.configure(fg=C_CYAN))
        gear.bind("<Leave>", lambda e: gear.configure(fg=C_DIM))
        st = tk.Frame(hdr, bg=C_HDR)
        st.pack(side="right", padx=self._px(6))
        self.status_dot = tk.Label(st, text="●", bg=C_HDR, fg=C_DIM, font=(FONT, 11))
        self.status_dot.pack(side="left")
        self.status_txt = tk.Label(st, text=tr("status_loading"), bg=C_HDR,
                                   fg=C_TEXT, font=(FONT, 9, "bold"))
        self.status_txt.pack(side="left", padx=(self._px(4), 0))
        self.release_txt = tk.Label(st, text="", bg=C_HDR, fg=C_DIM, font=(FONT, 8),
                                    cursor="hand2")
        self.release_txt.pack(side="left", padx=(self._px(10), 0))
        self.release_txt.bind("<Button-1>", lambda e: self._switch("notes"))

    def _build_footer(self):
        foot = tk.Frame(self, bg=C_HDR, height=self._px(92))
        foot.pack(fill="x", side="bottom")
        foot.pack_propagate(False)
        left = tk.Frame(foot, bg=C_HDR)
        left.pack(side="left", fill="both", expand=True, padx=self._px(16),
                  pady=self._px(12))
        self.status_lbl = tk.Label(left, text=tr("ready"), bg=C_HDR, fg=C_DIM,
                                   font=(FONT, 9), anchor="w")
        self.status_lbl.pack(fill="x")
        self.prog = tk.Canvas(left, height=self._px(8), bg=C_PANEL,
                              highlightthickness=0, bd=0)
        self.prog.pack(fill="x", pady=(self._px(8), self._px(6)))
        cred = tk.Frame(left, bg=C_HDR)
        cred.pack(fill="x")
        link_label(cred, tr("based_on"), ORIGINAL_PROJECT, C_HDR, fg=C_DIM,
                   font=(FONT, 8)).pack(side="left")
        tk.Label(cred, text="  ·  ", bg=C_HDR, fg=C_DIM, font=(FONT, 8)).pack(side="left")
        link_label(cred, "Ko-fi", ORIGINAL_KOFI, C_HDR, fg=C_DIM,
                   font=(FONT, 8, "underline")).pack(side="left")
        tk.Label(cred, text="  ·  ", bg=C_HDR, fg=C_DIM, font=(FONT, 8)).pack(side="left")
        link_label(cred, "Buy Me a Coffee", ORIGINAL_BMAC, C_HDR, fg=C_DIM,
                   font=(FONT, 8, "underline")).pack(side="left")
        self.play_btn = tk.Label(foot, text="", bg=C_PLAY, fg="#ffffff",
                                 font=(FONT, 16, "bold"), cursor="hand2",
                                 width=15)
        self.play_btn.pack(side="right", padx=self._px(16), pady=self._px(16),
                           fill="y")
        self.play_btn.bind("<Button-1>", lambda e: self._play())
        self.play_btn.bind("<Enter>", lambda e: self._play_hover(True))
        self.play_btn.bind("<Leave>", lambda e: self._play_hover(False))
        self._refresh_play()

    def _set_progress(self, frac: float | None):
        self.prog.delete("all")
        if frac is None:
            return
        w = self.prog.winfo_width() or 1
        self.prog.create_rectangle(0, 0, int(w * max(0, min(1, frac))),
                                   self.prog.winfo_height(), fill=C_CYAN, outline="")

    def _switch(self, key):
        self._tab = key
        for k, panel in self.panels.items():
            panel.pack_forget()
        self.panels[key].pack(fill="both", expand=True)
        for k, (l, bar) in self.tab_lbls.items():
            on = k == key
            l.configure(fg="#ffffff" if on else C_DIM)
            bar.configure(bg=C_CYAN if on else C_HDR)
        if key == "notes" and self._notes is None:
            self._load_notes()
        if key == "addons":
            self._render_addons()

    def _on_wheel(self, e):
        self._wheel_units(int(-e.delta / 40) or (-1 if e.delta > 0 else 1))

    def _wheel_units(self, n):
        w = self.winfo_containing(*self.winfo_pointerxy())
        while w is not None:
            if isinstance(w, tk.Text):
                return              # Text scrolls itself
            if isinstance(w, ScrollFrame):
                w.wheel(n)
                return
            w = getattr(w, "master", None)

    # ── server status ───────────────────────────────────────────────────────
    def _refresh_status(self):
        def done(st):
            self._status = st
            self._render_status()

        def fail(e):
            self._status = {"online": None}
            self._render_status()
        self._bg(lambda: parse_status(fetch_page("/")), done, fail)
        self.after(STATUS_INTERVAL, self._refresh_status)

    def _render_status(self):
        st = self._status
        if st is None:
            return
        if st.get("online") and st.get("players") is not None:
            n = st["players"]
            self.status_dot.configure(fg=C_OK)
            self.status_txt.configure(text=tr("status_online1") if n == 1
                                      else tr("status_online", n=n))
        else:
            self.status_dot.configure(fg=C_ERR if st.get("online") is False else C_DIM)
            self.status_txt.configure(text=tr("status_off"))
        self.release_txt.configure(text=st.get("release") or "")

    # ── news ────────────────────────────────────────────────────────────────
    def _panel_toolbar(self, parent, title, reload_cmd, site_path):
        bar = tk.Frame(parent, bg=C_BG)
        bar.pack(fill="x", pady=(0, self._px(8)))
        tk.Label(bar, text=title, bg=C_BG, fg="#ffffff",
                 font=(FONT, 13, "bold")).pack(side="left")
        flat_button(bar, tr("open_site"),
                    lambda: webbrowser.open(server_url() + site_path)).pack(
            side="right", padx=(self._px(6), 0))
        flat_button(bar, tr("reload"), reload_cmd).pack(side="right")
        return bar

    def _build_news_panel(self):
        p = tk.Frame(self.body, bg=C_BG)
        bar = self._panel_toolbar(p, tr("tab_news"), lambda: self._load_news(True),
                                  "/news")
        self.discord_lbl = link_label(bar, tr("discord"), lambda: webbrowser.open(
            (self._status or {}).get("discord") or server_url() + "/community"), C_BG)
        self.discord_lbl.pack(side="right", padx=self._px(12))
        wrap = tk.Frame(p, bg=C_BG)
        wrap.pack(fill="both", expand=True)
        right = tk.Frame(wrap, bg=C_PANEL, width=self._px(290),
                         highlightbackground=C_BORDER, highlightthickness=1)
        right.pack(side="right", fill="y", padx=(self._px(10), 0))
        right.pack_propagate(False)
        self.news_list = ScrollFrame(right)
        self.news_list.pack(fill="both", expand=True, padx=self._px(4), pady=self._px(4))
        left = tk.Frame(wrap, bg=C_PANEL, highlightbackground=C_BORDER,
                        highlightthickness=1)
        left.pack(side="left", fill="both", expand=True)
        sb = SlimScrollbar(left)
        sb.pack(side="right", fill="y")
        self.news_text = RichText(left, yscrollcommand=sb.set)
        sb.command = self.news_text.yview
        self.news_text.pack(fill="both", expand=True)
        self._text_message(self.news_text, tr("loading"))
        return p

    def _text_message(self, widget, msg):
        widget.clear()
        widget.put(msg, "meta")
        widget.done()

    def _load_news(self, force=False):
        self._text_message(self.news_text, tr("loading"))

        def done(posts):
            self._news = posts
            self._render_news()

        def fail(e):
            self._text_message(self.news_text, tr("load_failed", e=describe_error(e)))
        self._bg(lambda: parse_news(fetch_page("/news"), server_url() + "/news"),
                 done, fail)

    def _render_news(self, idx=0):
        for c in self.news_list.inner.winfo_children():
            c.destroy()
        posts = self._news or []
        if not posts:
            self._text_message(self.news_text, tr("no_posts"))
            return
        for i, post in enumerate(posts):
            on = i == idx
            row = tk.Frame(self.news_list.inner, bg=C_PANEL2 if on else C_PANEL,
                           cursor="hand2")
            row.pack(fill="x", pady=1)
            t = tk.Label(row, text=post["title"], bg=row["bg"],
                         fg="#ffffff" if on else C_TEXT, font=(FONT, 9, "bold"),
                         anchor="w", justify="left", wraplength=self._px(250))
            t.pack(fill="x", padx=self._px(10), pady=(self._px(6), 0))
            m = tk.Label(row, text=f'{post["badge"]}  ·  {post["date_label"]}',
                         bg=row["bg"], fg=C_DIM, font=(FONT, 8), anchor="w")
            m.pack(fill="x", padx=self._px(10), pady=(0, self._px(6)))
            for w in (row, t, m):
                w.bind("<Button-1>", lambda e, j=i: self._render_news(j))
        post = posts[idx]
        tx = self.news_text
        tx.clear()
        tx.put(post["badge"].upper(), "badge")
        tx.put(f'   {post["date_label"]}\n', "meta")
        tx.put(post["title"] + "\n", "h1")
        for runs in post["paragraphs"]:
            tx.put_runs(runs, "para")
            tx.put("\n", "para")
        if post.get("link") and post["link"][1]:
            tx.put_link(post["link"][1], post["link"][0])
            tx.put("\n")
        tx.done()

    # ── release notes ───────────────────────────────────────────────────────
    def _build_notes_panel(self):
        p = tk.Frame(self.body, bg=C_BG)
        self._panel_toolbar(p, tr("tab_notes"), self._load_notes,
                            "/community/release-notes")
        box = tk.Frame(p, bg=C_PANEL, highlightbackground=C_BORDER,
                       highlightthickness=1)
        box.pack(fill="both", expand=True)
        sb = SlimScrollbar(box)
        sb.pack(side="right", fill="y")
        self.notes_text = RichText(box, yscrollcommand=sb.set)
        sb.command = self.notes_text.yview
        self.notes_text.pack(fill="both", expand=True)
        self._text_message(self.notes_text, tr("loading"))
        return p

    def _load_notes(self):
        self._text_message(self.notes_text, tr("loading"))

        def done(entries):
            self._notes = entries
            self._render_notes()

        def fail(e):
            self._text_message(self.notes_text, tr("load_failed", e=describe_error(e)))
        base = server_url() + "/community/release-notes"
        self._bg(lambda: parse_release_notes(fetch_page("/community/release-notes"),
                                             base), done, fail)

    def _render_notes(self):
        tx = self.notes_text
        tx.clear()
        if not self._notes:
            tx.put(tr("no_posts"), "meta")
            tx.done()
            return
        for i, e in enumerate(self._notes):
            if i:
                tx.put("\n" + "─" * 60 + "\n", "sep")
            head = tr("release", v=e["version"]) if e["version"] and \
                e["version"].lower() != "update" else tr("update")
            tx.put(head.upper(), "badge")
            tx.put(f'   {e["date_label"] or e["date"]}\n', "meta")
            tx.put(e["title"] + "\n", "h2")
            for sec in e["sections"]:
                label = tr("sec_" + sec["key"]) if sec["key"] else sec["label"]
                tx.put(label + "\n", "sec_" + (sec["key"] or "new"))
                for runs in sec["items"]:
                    tx.put("•  ", "bullet")
                    tx.put_runs(runs, "bullet")
                    tx.put("\n", "bullet")
        tx.done()

    # ── addons ──────────────────────────────────────────────────────────────
    def _build_addons_panel(self):
        p = tk.Frame(self.body, bg=C_BG)
        bar = tk.Frame(p, bg=C_BG)
        bar.pack(fill="x", pady=(0, self._px(8)))
        tk.Label(bar, text=tr("tab_addons"), bg=C_BG, fg="#ffffff",
                 font=(FONT, 13, "bold")).pack(side="left")
        for txt, cmd in ((tr("open_folder"), self._open_addons_folder),
                         (tr("update_all"), self._update_all),
                         (tr("check_updates"), self._check_updates),
                         (tr("add_cf"), self._add_cf),
                         (tr("add_git"), self._add_git)):
            flat_button(bar, txt, cmd).pack(side="right", padx=(self._px(6), 0))
        box = tk.Frame(p, bg=C_PANEL, highlightbackground=C_BORDER,
                       highlightthickness=1)
        box.pack(fill="both", expand=True)
        self.addon_list = ScrollFrame(box)
        self.addon_list.pack(fill="both", expand=True, padx=self._px(4), pady=self._px(4))
        return p

    def _section(self, title):
        f = tk.Frame(self.addon_list.inner, bg=C_PANEL)
        f.pack(fill="x", pady=(self._px(10), self._px(2)))
        tk.Label(f, text=title.upper(), bg=C_PANEL, fg=C_ORANGE,
                 font=(FONT, 9, "bold")).pack(side="left", padx=self._px(10))
        tk.Frame(f, bg=C_BORDER, height=1).pack(side="left", fill="x",
                                                 expand=True, padx=self._px(8))

    def _addon_row(self, title, sub, tag, tag_fg, actions):
        row = tk.Frame(self.addon_list.inner, bg=C_PANEL2)
        row.pack(fill="x", padx=self._px(6), pady=self._px(2))
        txt = tk.Frame(row, bg=C_PANEL2)
        txt.pack(side="left", fill="x", expand=True, padx=self._px(10), pady=self._px(6))
        top = tk.Frame(txt, bg=C_PANEL2)
        top.pack(fill="x")
        tk.Label(top, text=title, bg=C_PANEL2, fg="#ffffff",
                 font=(FONT, 10, "bold")).pack(side="left")
        if tag:
            tk.Label(top, text=tag, bg=C_PANEL2, fg=tag_fg,
                     font=(FONT, 8, "bold")).pack(side="left", padx=self._px(8))
        if sub:
            tk.Label(txt, text=sub, bg=C_PANEL2, fg=C_DIM, font=(FONT, 8),
                     anchor="w", justify="left").pack(fill="x")
        for label, cmd, accent in reversed(actions):
            flat_button(row, label, cmd,
                        bg=C_PLAY if accent else C_BTN,
                        hover=C_PLAY_HOV if accent else C_BTN_HOV,
                        font=(FONT, 8)).pack(side="right", padx=(0, self._px(6)))

    def _render_addons(self):
        for c in self.addon_list.inner.winfo_children():
            c.destroy()
        sources = cfg_get("sources", {})
        installed = {a["folder"]: a for a in scan_installed()}
        owned = {}
        for key, s in sources.items():
            for f in s.get("folders", []):
                owned[f] = key
        self._section(tr("addons_installed"))
        if not os.path.isdir(addons_dir()):
            tk.Label(self.addon_list.inner, text=tr("addons_dir_missing"),
                     bg=C_PANEL, fg=C_DIM, font=(FONT, 9)).pack(anchor="w",
                                                                 padx=self._px(16))
        shown = 0
        for key, s in sorted(sources.items(), key=lambda kv: kv[1]["title"].lower()):
            present = [f for f in s.get("folders", []) if f in installed]
            if not present:
                continue
            shown += 1
            toc = installed[present[0]]["toc"]
            kind_lbl = {"git": tr("src_git"), "curseforge": tr("src_cf"),
                        "url": tr("src_url")}[s["kind"]]
            sub = f'{kind_lbl} · {s.get("label", "")} · ' + ", ".join(present)
            if toc.get("Author"):
                sub += f' · {toc["Author"]}'
            latest = self._remote.get(key)
            has_up = latest is not None and latest != s.get("ref")
            actions = []
            if has_up:
                actions.append((tr("btn_update"), lambda k=key: self._install(
                    sources[k]), True))
            else:
                actions.append((tr("btn_reinstall"), lambda k=key: self._install(
                    sources[k]), False))
            actions.append((tr("btn_remove"), lambda k=key: self._remove_source(k), False))
            self._addon_row(s["title"], sub,
                            tr("update_avail") if has_up else
                            (tr("up_to_date") if latest else ""),
                            C_ORANGE if has_up else C_OK, actions)
        for folder, a in installed.items():
            if folder in owned:
                continue
            shown += 1
            toc = a["toc"]
            sub = f'{tr("src_manual")} · {folder}'
            if toc.get("Author"):
                sub += f' · {toc["Author"]}'
            self._addon_row(a["title"], sub, "", C_DIM,
                            [(tr("btn_remove"), lambda f=folder: self._remove_folder(f),
                              False)])
        if not shown and os.path.isdir(addons_dir()):
            tk.Label(self.addon_list.inner, text=tr("no_addons"), bg=C_PANEL,
                     fg=C_DIM, font=(FONT, 9)).pack(anchor="w", padx=self._px(16))
        self._section(tr("addons_recommended"))
        for rec in recommended_sources():
            key = source_key(rec["kind"], rec["url"])
            if key in sources and any(f in installed for f in sources[key]["folders"]):
                continue
            self._addon_row(rec["title"], rec["desc"],
                            {"git": tr("src_git"), "url": tr("src_url")}[rec["kind"]],
                            C_CYAN, [(tr("btn_install"),
                                      lambda r=rec: self._install(r), True)])

    def _set_busy(self, on):
        self._busy = on
        self._set_progress(0.05 if on else None)

    def _install(self, src):
        if self._busy:
            return
        name = src.get("title") or src["url"]
        self._set_busy(True)
        log(tr("installing", name=name))

        def done(folders):
            self._set_busy(False)
            key = source_key(src["kind"], src["url"])
            self._remote[key] = cfg_get("sources", {}).get(key, {}).get("ref")
            log(tr("installed_ok", name=name, folders=", ".join(folders)), "ok")
            self._render_addons()

        def fail(e):
            self._set_busy(False)
            log(tr("install_failed", name=name, e=describe_error(e)), "err")
            self._render_addons()
        self._bg(lambda: install_source(src), done, fail)

    def _remove_source(self, key):
        s = cfg_get("sources", {}).get(key, {})
        if not messagebox.askyesno(APP_NAME, tr("confirm_remove", name=s.get("title", key)),
                                   parent=self):
            return
        remove_source(key)
        self._remote.pop(key, None)
        log(tr("removed", name=s.get("title", key)), "ok")
        self._render_addons()

    def _remove_folder(self, folder):
        if not messagebox.askyesno(APP_NAME, tr("confirm_remove", name=folder),
                                   parent=self):
            return
        remove_folder(folder)
        log(tr("removed", name=folder), "ok")
        self._render_addons()

    def _check_updates(self, then=None):
        if self._busy:
            return
        sources = cfg_get("sources", {})
        if not sources:
            return
        self._set_busy(True)
        log(tr("checking"))

        def work():
            out, items = {}, list(sources.items())
            for i, (key, s) in enumerate(items):
                try:
                    out[key] = resolve_source(s)["ref"]
                except Exception as e:      # noqa: BLE001
                    log(f'{s["title"]}: {describe_error(e)}', "err")
                self._ui_q.put(lambda f=(i + 1) / len(items): self._set_progress(f))
            return out

        def done(res):
            self._set_busy(False)
            self._remote.update(res)
            n = sum(1 for k, r in res.items() if r != sources[k].get("ref"))
            log(tr("check_done", n=n), "ok")
            self._render_addons()
            if then:
                then()
        self._bg(work, done)

    def _update_all(self):
        def go():
            sources = cfg_get("sources", {})
            todo = [s for k, s in sources.items()
                    if self._remote.get(k) and self._remote[k] != s.get("ref")]
            self._install_chain(todo)
        self._check_updates(then=go)

    def _install_chain(self, todo):
        if not todo:
            return
        src = todo[0]
        name = src["title"]
        self._set_busy(True)
        log(tr("installing", name=name))

        def next_(ok, info):
            self._set_busy(False)
            if ok:
                key = source_key(src["kind"], src["url"])
                self._remote[key] = cfg_get("sources", {}).get(key, {}).get("ref")
                log(tr("installed_ok", name=name, folders=", ".join(info)), "ok")
            else:
                log(tr("install_failed", name=name, e=describe_error(info)), "err")
            self._render_addons()
            self._install_chain(todo[1:])
        self._bg(lambda: install_source(src), lambda r: next_(True, r),
                 lambda e: next_(False, e))

    def _ask_url(self, title, hint, validate, error):
        dlg = tk.Toplevel(self, bg=C_PANEL)
        dlg.title(title)
        dlg.transient(self)
        dlg.resizable(False, False)
        res = {"url": None}
        tk.Label(dlg, text=hint, bg=C_PANEL, fg=C_TEXT, font=(FONT, 9),
                 justify="left").pack(anchor="w", padx=self._px(16), pady=(self._px(14), 6))
        var = tk.StringVar()
        ent = tk.Entry(dlg, textvariable=var, width=60, bg=C_BG, fg=C_TEXT,
                       insertbackground=C_TEXT, relief="flat", font=(FONT, 10))
        ent.pack(padx=self._px(16), ipady=4, fill="x")
        err = tk.Label(dlg, text="", bg=C_PANEL, fg=C_ERR, font=(FONT, 8))
        err.pack(anchor="w", padx=self._px(16))
        btns = tk.Frame(dlg, bg=C_PANEL)
        btns.pack(fill="x", padx=self._px(16), pady=(4, self._px(14)))

        def ok():
            u = var.get().strip()
            if not validate(u):
                err.configure(text=error)
                return
            res["url"] = u
            dlg.destroy()
        flat_button(btns, tr("ok"), ok, bg=C_PLAY, hover=C_PLAY_HOV).pack(side="right")
        flat_button(btns, tr("cancel"), dlg.destroy).pack(side="right", padx=6)
        ent.bind("<Return>", lambda e: ok())
        ent.bind("<Escape>", lambda e: dlg.destroy())
        ent.focus_set()
        dlg.grab_set()
        self.wait_window(dlg)
        return res["url"]

    def _add_git(self):
        u = self._ask_url(tr("dlg_git_title"), tr("dlg_git_hint"),
                          is_allowed_git_url, tr("bad_git_url"))
        if u:
            _k, repo_url, _o, repo, _a = _git_parts(u)
            self._install({"kind": "git", "url": repo_url, "title": repo})

    def _add_cf(self):
        u = self._ask_url(tr("dlg_cf_title"), tr("dlg_cf_hint"),
                          lambda s: cf_slug(s) is not None, tr("bad_cf_url"))
        if u:
            slug = cf_slug(u)
            self._install({"kind": "curseforge",
                           "url": f"https://www.curseforge.com/wildstar/ws-addons/{slug}",
                           "title": None})

    def _open_addons_folder(self):
        d = addons_dir()
        os.makedirs(d, exist_ok=True)
        _open_path(d)

    # ── account ─────────────────────────────────────────────────────────────
    def _build_account_panel(self):
        p = tk.Frame(self.body, bg=C_BG)
        card = tk.Frame(p, bg=C_PANEL, highlightbackground=C_BORDER,
                        highlightthickness=1)
        card.pack(fill="both", expand=True)
        inner = tk.Frame(card, bg=C_PANEL)
        inner.place(relx=0.5, rely=0.42, anchor="center")
        tk.Label(inner, text=tr("account_title"), bg=C_PANEL, fg="#ffffff",
                 font=(FONT, 16, "bold")).pack(pady=(0, self._px(8)))
        tk.Label(inner, text=tr("account_text") + "\n" + tr("account_text2"),
                 bg=C_PANEL, fg=C_TEXT, font=(FONT, 10),
                 wraplength=self._px(600), justify="center").pack()
        if not webview_available():
            tk.Label(inner, text=tr("account_browser") + " " +
                     tr("login_browser_note"), bg=C_PANEL, fg=C_ORANGE,
                     font=(FONT, 9)).pack(pady=(self._px(6), 0))
        self.login_box = tk.Frame(inner, bg=C_PANEL2)
        self.login_box.pack(pady=(self._px(14), 0), ipadx=self._px(10),
                            ipady=self._px(6))
        self._render_login_box()
        grid = tk.Frame(inner, bg=C_PANEL)
        grid.pack(pady=self._px(14))
        items = [(tr("acc_dashboard"), "/dashboard", True),
                 (tr("acc_chars"), "/characters", True),
                 (tr("acc_bugs"), "/dashboard#my-bug-reports", True),
                 (tr("acc_settings"), "/settings", False),
                 (tr("acc_register"), "/register", False)]
        for i, (label, path, accent) in enumerate(items):
            b = flat_button(grid, label, lambda pth=path: self._open_portal(pth),
                            bg=C_PANEL2 if not accent else "#1d3b5a",
                            hover=C_BTN_HOV, font=(FONT, 10, "bold" if accent else ""),
                            padx=self._px(18), pady=self._px(10))
            b.configure(width=20)
            b.grid(row=i // 3, column=i % 3, padx=self._px(6), pady=self._px(6))
        tk.Label(inner, text=tr("acc_bug_hint"), bg=C_PANEL, fg=C_DIM,
                 font=(FONT, 9)).pack()
        return p

    def _current_creds(self):
        return self._session_creds or load_credentials()

    def _render_login_box(self):
        box = self.login_box
        for c in box.winfo_children():
            c.destroy()
        creds = self._current_creds()
        if creds:
            saved = cfg_get("portal_login") is not None
            tk.Label(box, text=tr("logged_in_as", email=creds["email"]), bg=C_PANEL2,
                     fg=C_OK, font=(FONT, 10, "bold")).pack(side="left",
                                                            padx=self._px(10))
            tk.Label(box, text=f'({tr("login_saved") if saved else tr("login_session")})',
                     bg=C_PANEL2, fg=C_DIM, font=(FONT, 8)).pack(side="left")
            flat_button(box, tr("acc_logout"), self._logout,
                        font=(FONT, 9)).pack(side="left", padx=self._px(10))
            return
        tk.Label(box, text=tr("login_title"), bg=C_PANEL2, fg=C_ORANGE,
                 font=(FONT, 9, "bold")).grid(row=0, column=0, columnspan=3,
                                              sticky="w", padx=8, pady=(4, 2))
        ev, pv = tk.StringVar(value=(cfg_get("portal_login") or {}).get("email", "")), tk.StringVar()
        for r, (lbl, var, show) in enumerate(((tr("email"), ev, ""),
                                              (tr("password"), pv, "•")), start=1):
            tk.Label(box, text=lbl, bg=C_PANEL2, fg=C_TEXT, font=(FONT, 9)).grid(
                row=r, column=0, sticky="w", padx=8, pady=2)
            e = tk.Entry(box, textvariable=var, show=show, width=34, bg=C_BG,
                         fg=C_TEXT, insertbackground=C_TEXT, relief="flat",
                         font=(FONT, 10))
            e.grid(row=r, column=1, sticky="we", pady=2, ipady=2)
            e.bind("<Return>", lambda _e: do_login())
        rv = tk.BooleanVar(value=can_store_credentials())
        if can_store_credentials():
            tk.Checkbutton(box, text=tr("remember") if IS_WINDOWS else tr("remember_keyring"),
                           variable=rv, bg=C_PANEL2,
                           fg=C_TEXT, selectcolor=C_BG, activebackground=C_PANEL2,
                           activeforeground=C_TEXT, font=(FONT, 8)).grid(
                row=3, column=1, sticky="w")
        err = tk.Label(box, text="", bg=C_PANEL2, fg=C_ERR, font=(FONT, 8))
        err.grid(row=4, column=1, sticky="w")

        def do_login():
            email, pw = ev.get().strip(), pv.get()
            if not email or not pw:
                err.configure(text=tr("login_need"))
                return
            self._session_creds = {"email": email, "password": pw}
            if rv.get() and can_store_credentials():
                try:
                    save_credentials(email, pw)
                except Exception as e:      # noqa: BLE001
                    log(describe_error(e), "err")
            else:
                clear_credentials()
            self._render_login_box()
            self._open_portal("/dashboard")
        flat_button(box, tr("login_btn"), do_login, bg=C_PLAY, hover=C_PLAY_HOV,
                    font=(FONT, 9, "bold")).grid(row=1, column=2, rowspan=2,
                                                 padx=8, sticky="ns")

    def _logout(self):
        self._session_creds = None
        clear_credentials()
        if self._portal_proc and self._portal_proc.poll() is None:
            self._portal_proc.terminate()
        # Ends the site session stored in the portal profile as well.
        if webview_available():
            self._open_portal("/logout", with_creds=False)
        self._render_login_box()

    def _open_portal(self, path, with_creds=True):
        url = server_url() + path
        if not webview_available():
            webbrowser.open(url)
            return
        if self._portal_proc and self._portal_proc.poll() is None:
            self._portal_proc.terminate()
        if getattr(sys, "frozen", False):
            cmd = [sys.executable, "--portal", url]
        else:
            cmd = [sys.executable, os.path.abspath(__file__), "--portal", url]
        creds = self._current_creds() if with_creds else None
        env = dict(os.environ)
        env.pop(PORTAL_ENV, None)
        try:
            if creds:
                env[PORTAL_ENV] = encode_portal_creds(creds)
            try:
                os.remove(PORTAL_STATUS)
            except OSError:
                pass
            proc = subprocess.Popen(cmd, env=env)
        except Exception as e:          # noqa: BLE001
            log(describe_error(e), "err")
            webbrowser.open(url)
            return
        self._portal_proc = proc
        email = (creds or {}).get("email", "")

        def reader():
            seen, deadline = 0, time.time() + 120
            while time.time() < deadline:
                time.sleep(0.4)
                try:
                    with open(PORTAL_STATUS, encoding="utf-8") as f:
                        lines = [l.strip() for l in f if l.strip()]
                except OSError:
                    lines = []
                for line in lines[seen:]:
                    if line == "LOGIN_OK":
                        log(tr("login_ok", email=email), "ok")
                    elif line == "LOGIN_TOTP":
                        log(tr("login_totp"))
                    elif line == "PORTAL_FAIL":
                        log(tr("portal_failed", log=PORTAL_LOG), "err")
                    elif line.startswith("LOGIN_FAIL"):
                        log(tr("login_fail", msg=line[10:].strip() or "?")
                            + f"  ({PORTAL_LOG})", "err")
                seen = len(lines)
                if seen or proc.poll() is not None:
                    return
        threading.Thread(target=reader, daemon=True).start()

    # ── play ────────────────────────────────────────────────────────────────
    def _refresh_play(self):
        exe = find_game_exe(detect_game_dir())
        self.play_btn.configure(text=tr("play") if exe else tr("choose_game"),
                                bg=C_PLAY if exe else C_BTN,
                                font=(FONT, 16 if exe else 11, "bold"))
        if not exe:
            log(tr("game_missing"))

    def _play_hover(self, on):
        exe = find_game_exe(detect_game_dir())
        if exe:
            self.play_btn.configure(bg=C_PLAY_HOV if on else C_PLAY)
        else:
            self.play_btn.configure(bg=C_BTN_HOV if on else C_BTN)

    def _play(self):
        exe = find_game_exe(detect_game_dir())
        if not exe:
            picked = self._pick_exe(self)
            if picked and find_game_exe(picked):
                cfg_set("game_dir", picked)
                self._refresh_play()
                log(tr("set_found") + f" — {find_game_exe(picked)}", "ok")
            elif picked:
                log(tr("set_notfound"), "err")
            return
        if not IS_WINDOWS and not find_bezgelor_launcher():
            log(tr("linux_no_launcher"), "err")
            webbrowser.open(server_url() + "/download")
            return
        log(tr("launching"))
        try:
            launch_game(exe, cfg_get("client_lang") or "en")
            log(tr("launched"), "ok")
            if cfg_get("minimize_on_launch", True):
                self.iconify()
        except Exception as e:          # noqa: BLE001
            log(tr("launch_failed", e=e), "err")

    def _pick_exe(self, parent, initial=""):
        f = filedialog.askopenfilename(
            parent=parent, title="WildStar64.exe",
            initialdir=initial or detect_game_dir() or None,
            filetypes=[("WildStar64.exe", "WildStar64.exe"), ("*.exe", "*.exe")])
        return game_dir_from_pick(f)

    # ── settings ────────────────────────────────────────────────────────────
    def _open_settings(self):
        dlg = tk.Toplevel(self, bg=C_PANEL)
        dlg.title(tr("settings"))
        dlg.transient(self)
        dlg.resizable(False, False)
        pad = self._px(16)
        frm = tk.Frame(dlg, bg=C_PANEL)
        frm.pack(fill="both", padx=pad, pady=pad)
        frm.columnconfigure(1, weight=1)

        def label(r, text):
            tk.Label(frm, text=text, bg=C_PANEL, fg=C_TEXT, font=(FONT, 9, "bold"),
                     anchor="w").grid(row=r, column=0, sticky="w", pady=4,
                                      padx=(0, 12))

        def entry(r, var):
            e = tk.Entry(frm, textvariable=var, width=52, bg=C_BG, fg=C_TEXT,
                         insertbackground=C_TEXT, relief="flat", font=(FONT, 9))
            e.grid(row=r, column=1, sticky="we", ipady=3)
            return e

        game_v = tk.StringVar(value=detect_game_dir())
        label(0, tr("set_game"))
        entry(0, game_v)
        found = tk.Label(frm, text="", bg=C_PANEL, font=(FONT, 8))
        found.grid(row=1, column=1, sticky="w")

        def upd_found(*_):
            ok = find_game_exe(game_v.get()) is not None
            found.configure(text=tr("set_found") if ok else tr("set_notfound"),
                            fg=C_OK if ok else C_ERR)
        game_v.trace_add("write", upd_found)
        upd_found()
        gb = tk.Frame(frm, bg=C_PANEL)
        gb.grid(row=0, column=2, padx=(6, 0))
        flat_button(gb, tr("set_browse"), lambda: game_v.set(
            filedialog.askdirectory(parent=dlg, initialdir=game_v.get() or None)
            or game_v.get()), font=(FONT, 8)).pack(side="left")
        flat_button(gb, "WildStar64.exe…", lambda: game_v.set(
            self._pick_exe(dlg, game_v.get()) or game_v.get()),
            font=(FONT, 8)).pack(side="left", padx=(4, 0))

        add_v = tk.StringVar(value=addons_dir())
        label(2, tr("set_addons"))
        entry(2, add_v)
        bb = tk.Frame(frm, bg=C_PANEL)
        bb.grid(row=2, column=2, padx=(6, 0))
        flat_button(bb, tr("set_browse"), lambda: add_v.set(
            filedialog.askdirectory(parent=dlg, initialdir=add_v.get() or None)
            or add_v.get()), font=(FONT, 8)).pack(side="left")
        flat_button(bb, tr("set_default"), lambda: add_v.set(default_addons_dir()),
                    font=(FONT, 8)).pack(side="left", padx=(4, 0))

        def option_row(r, text, choices, current):
            label(r, text)
            var = tk.StringVar(value=dict(choices).get(current, choices[0][1]))
            m = tk.OptionMenu(frm, var, *[c[1] for c in choices])
            m.configure(bg=C_BTN, fg=C_TEXT, activebackground=C_BTN_HOV,
                        activeforeground=C_TEXT, relief="flat", highlightthickness=0,
                        font=(FONT, 9))
            m["menu"].configure(bg=C_BTN, fg=C_TEXT)
            m.grid(row=r, column=1, sticky="w")
            return var

        cl_v = option_row(3, tr("set_client_lang"), CLIENT_LANGS,
                          cfg_get("client_lang") or "en")
        ui_v = option_row(4, tr("set_ui_lang"), UI_LANGS, _LANG)
        srv_v = tk.StringVar(value=server_url())
        label(5, tr("set_server"))
        entry(5, srv_v)
        min_v = tk.BooleanVar(value=cfg_get("minimize_on_launch", True))
        tk.Checkbutton(frm, text=tr("set_minimize"), variable=min_v, bg=C_PANEL,
                       fg=C_TEXT, selectcolor=C_BG, activebackground=C_PANEL,
                       activeforeground=C_TEXT, font=(FONT, 9)).grid(
            row=6, column=1, sticky="w", pady=6)
        if not IS_WINDOWS:
            label(7, tr("set_linux"))
            bl = find_bezgelor_launcher()
            tk.Label(frm, text=tr("set_linux_found", path=bl) if bl
                     else tr("set_linux_missing"), bg=C_PANEL,
                     fg=C_OK if bl else C_ERR, font=(FONT, 8)).grid(
                row=7, column=1, sticky="w")
            flat_button(frm, tr("set_linux_guide"),
                        lambda: webbrowser.open(server_url() + "/download"),
                        font=(FONT, 8)).grid(row=7, column=2, padx=(6, 0), sticky="w")

        about = tk.Frame(dlg, bg=C_PANEL2)
        about.pack(fill="x", padx=pad, pady=(0, pad))
        tk.Label(about, text=tr("set_about"), bg=C_PANEL2, fg=C_ORANGE,
                 font=(FONT, 9, "bold")).pack(anchor="w", padx=10, pady=(8, 2))
        tk.Label(about, text=tr("about_text", app=APP_NAME, ver=APP_VERSION,
                                author=ORIGINAL_AUTHOR, project=ORIGINAL_PROJECT,
                                contact=ORIGINAL_CONTACT),
                 bg=C_PANEL2, fg=C_TEXT, font=(FONT, 8), justify="left").pack(
            anchor="w", padx=10)
        sup = tk.Frame(about, bg=C_PANEL2)
        sup.pack(anchor="w", padx=10, pady=(4, 8))
        tk.Label(sup, text=tr("support_author"), bg=C_PANEL2, fg=C_TEXT,
                 font=(FONT, 8)).pack(side="left")
        link_label(sup, "Ko-fi", ORIGINAL_KOFI, C_PANEL2, font=(FONT, 8, "underline")
                   ).pack(side="left", padx=6)
        link_label(sup, "Buy Me a Coffee", ORIGINAL_BMAC, C_PANEL2,
                   font=(FONT, 8, "underline")).pack(side="left")

        btns = tk.Frame(dlg, bg=C_PANEL)
        btns.pack(fill="x", padx=pad, pady=(0, pad))
        flat_button(btns, tr("set_logs"), lambda: self._show_logs(dlg)).pack(side="left")

        def save():
            global _LANG
            inv_cl = {v: k for k, v in CLIENT_LANGS}
            inv_ui = {v: k for k, v in UI_LANGS}
            srv = srv_v.get().strip().rstrip("/")
            new_ui = inv_ui.get(ui_v.get(), _LANG)

            def mut(c):
                c["game_dir"] = game_v.get().strip()
                c["addons_dir"] = add_v.get().strip() if add_v.get().strip() != \
                    default_addons_dir() else ""
                c["client_lang"] = inv_cl.get(cl_v.get(), "en")
                c["ui_lang"] = new_ui
                c["server"] = srv if srv.startswith("https://") else DEFAULT_SERVER
                c["minimize_on_launch"] = bool(min_v.get())
            update_config(mut)
            dlg.destroy()
            if new_ui != _LANG:
                _LANG = new_ui
                self._build()
            else:
                self._refresh_play()
                self._render_addons()
            self._refresh_status_once()
        flat_button(btns, tr("save"), save, bg=C_PLAY, hover=C_PLAY_HOV).pack(side="right")
        flat_button(btns, tr("cancel"), dlg.destroy).pack(side="right", padx=6)
        dlg.grab_set()

    def _refresh_status_once(self):
        self._bg(lambda: parse_status(fetch_page("/")),
                 lambda st: (setattr(self, "_status", st), self._render_status()))

    def _show_logs(self, parent=None):
        """Log window. A modal parent (the settings dialog) holds the input grab,
        so the log window takes it over while open and hands it back on close."""
        parent = parent or self
        win = tk.Toplevel(parent, bg=C_PANEL)
        win.title(tr("logs"))
        win.geometry(f"{self._px(720)}x{self._px(420)}")
        win.transient(parent)
        bar = tk.Frame(win, bg=C_PANEL)
        bar.pack(side="bottom", fill="x")
        t = tk.Text(win, bg=C_BG, fg=C_TEXT, font=(FONT_MONO, 9), bd=0,
                    highlightthickness=0, padx=10, pady=8)
        t.pack(fill="both", expand=True)
        t.insert("end", "\n".join(_LOG_LINES))
        t.configure(state="disabled")
        t.see("end")

        def close():
            try:
                win.grab_release()
            except tk.TclError:
                pass
            win.destroy()
            if parent is not self and parent.winfo_exists():
                parent.grab_set()
        flat_button(bar, tr("close"), close).pack(side="right", padx=10, pady=8)
        win.protocol("WM_DELETE_WINDOW", close)
        win.bind("<Escape>", lambda e: close())
        win.grab_set()
        win.focus_set()


def pick_fonts(root):
    """Segoe UI / Consolas exist only on Windows; elsewhere use the first
    installed family from a list of common desktop fonts."""
    global FONT, FONT_MONO
    if IS_WINDOWS:
        return
    try:
        from tkinter import font as tkfont
        fams = set(tkfont.families(root))
    except Exception:
        return
    for name in ("Noto Sans", "Cantarell", "Ubuntu", "Inter", "DejaVu Sans",
                 "Liberation Sans", "Helvetica"):
        if name in fams:
            FONT = name
            break
    else:
        FONT = "TkDefaultFont"
    for name in ("Noto Sans Mono", "DejaVu Sans Mono", "Liberation Mono",
                 "Ubuntu Mono", "Courier"):
        if name in fams:
            FONT_MONO = name
            break


def _guess_lang() -> str:
    import locale
    try:
        loc = (locale.getlocale()[0] or os.environ.get("LANG") or "").lower()
    except Exception:
        loc = ""
    for code in ("de", "fr"):
        if loc.startswith(code) or loc.startswith({"de": "german", "fr": "french"}[code]):
            return code
    return "en"


def _open_path(path: str):
    try:
        if os.name == "nt":
            os.startfile(path)                       # noqa: S606
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
    except Exception as e:                           # noqa: BLE001
        log(describe_error(e), "err")


def _enable_dpi_awareness():
    try:
        import ctypes
        user32 = ctypes.windll.user32
    except Exception:
        return
    for ctx in (-4, -3):
        try:
            if user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(ctx)):
                return
        except Exception:
            pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass


def main():
    if "--portal" in sys.argv:
        i = sys.argv.index("--portal")
        url = sys.argv[i + 1] if len(sys.argv) > i + 1 else server_url() + "/dashboard"
        if urlsplit(url).scheme != "https":
            url = server_url() + "/dashboard"
        run_portal(url)
        return
    _enable_dpi_awareness()
    NexusLauncher().mainloop()


if __name__ == "__main__":
    main()
