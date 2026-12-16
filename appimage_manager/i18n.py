# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Vik033
"""Tiny translation helper: English source strings, German translation.

English is the default; the language is chosen in the app menu (see settings.py)."""

from __future__ import annotations

DE = {
    # navigation
    "Install": "Installieren",
    "Installed": "Installiert",
    # drop page
    "Install an AppImage": "AppImage installieren",
    "Drop an AppImage file here or choose one from your computer.":
        "Ziehe eine AppImage-Datei hierher oder wähle eine auf deinem Computer aus.",
    "Choose AppImage…": "AppImage auswählen…",
    "Select an AppImage": "AppImage auswählen",
    "AppImages": "AppImages",
    "All files": "Alle Dateien",
    "Reading AppImage…": "AppImage wird gelesen…",
    "This does not look like an AppImage": "Das sieht nicht wie ein AppImage aus",
    "“{name}” is not an AppImage and cannot be installed.":
        "„{name}“ ist kein AppImage und kann nicht installiert werden.",
    # form
    "Name": "Name",
    "Icon": "Symbol",
    "From the AppImage": "Aus dem AppImage",
    "Default icon": "Standardsymbol",
    "Custom image…": "Eigenes Bild…",
    "Choose icon image": "Symbolbild auswählen",
    "Images": "Bilder",
    "Choose…": "Auswählen…",
    "Install to": "Installieren nach",
    "Choose folder": "Ordner wählen",
    "Move file": "Datei verschieben",
    "Remove the original from its current folder after installing":
        "Das Original nach der Installation aus dem bisherigen Ordner entfernen",
    "Cancel": "Abbrechen",
    "Name and icon could not be read from this AppImage. Please check the name below.":
        "Name und Symbol konnten aus diesem AppImage nicht gelesen werden. Bitte prüfe den Namen unten.",
    # progress / done
    "Installing…": "Wird installiert…",
    "{name} was installed": "{name} wurde installiert",
    "You can find it in your application menu.":
        "Du findest es jetzt im Anwendungsmenü.",
    "Open": "Öffnen",
    "Install another": "Weitere installieren",
    "Installation failed": "Installation fehlgeschlagen",
    "OK": "OK",
    "Already installed": "Bereits installiert",
    "“{name}” is already installed. Replace it with this file?":
        "„{name}“ ist bereits installiert. Durch diese Datei ersetzen?",
    "Replace": "Ersetzen",
    "Please enter a name.": "Bitte gib einen Namen ein.",
    "The AppImage file no longer exists.": "Die AppImage-Datei existiert nicht mehr.",
    "The chosen icon is not a valid PNG, SVG or XPM image.":
        "Das gewählte Symbol ist kein gültiges PNG-, SVG- oder XPM-Bild.",
    "The original file could not be removed.": "Die Originaldatei konnte nicht entfernt werden.",
    "The icon could not be saved.": "Das Symbol konnte nicht gespeichert werden.",
    "Could not find a free menu entry name.": "Es wurde kein freier Name für den Menüeintrag gefunden.",
    # updates (core messages)
    "The downloaded file is not a valid AppImage.": "Die heruntergeladene Datei ist kein gültiges AppImage.",
    "No update information found in this AppImage.": "Dieses AppImage enthält keine Update-Informationen.",
    "The update server could not be reached.": "Der Update-Server ist nicht erreichbar.",
    "The update server sent an unexpected answer.": "Der Update-Server hat eine unerwartete Antwort geschickt.",
    "The download is not complete or damaged.": "Der Download ist unvollständig oder beschädigt.",
    "Only secure (https) connections are used.": "Es werden nur sichere Verbindungen (https) verwendet.",
    "The download was cancelled.": "Der Download wurde abgebrochen.",
    "No matching release was found.": "Es wurde keine passende Version gefunden.",
    # update check
    "Check for updates": "Nach Updates suchen",
    "Check for updates?": "Nach Updates suchen?",
    "AppImage Manager will contact the update servers named inside your AppImages (for example github.com), and GitHub to see whether a newer AppImage Manager exists, and compare file fingerprints. Nothing else is sent. Updates are only downloaded when you choose to.": "Der AppImage Manager verbindet sich mit den Update-Servern, die in deinen AppImages stehen (z. B. github.com), sowie mit GitHub, um zu sehen, ob es einen neueren AppImage Manager gibt, und vergleicht Datei-Fingerabdrücke. Sonst wird nichts gesendet. Updates werden nur heruntergeladen, wenn du es willst.",
    "Check now": "Jetzt prüfen",
    "Checking for updates…": "Suche nach Updates…",
    "1 update available": "1 Update verfügbar",
    "{n} updates available": "{n} Updates verfügbar",
    "Everything is up to date": "Alles ist auf dem neuesten Stand",
    "Could not check for updates": "Die Suche nach Updates war nicht möglich",
    "{n} could not be checked.": "{n} konnten nicht geprüft werden.",
    "None of your AppImages carries update information.": "Keines deiner AppImages enthält Update-Informationen.",
    "Update available": "Update verfügbar",
    "Update “{name}”?": "„{name}“ aktualisieren?",
    "A newer version is available from {host} ({size}). It is checked against the fingerprint (SHA-1) the server publishes. AppImages are usually not signed, so only update from sources you trust.": "Bei {host} gibt es eine neuere Version ({size}). Sie wird mit dem Fingerabdruck (SHA-1) geprüft, den der Server veröffentlicht. AppImages sind meist nicht signiert, aktualisiere daher nur aus Quellen, denen du vertraust.",
    "Update": "Aktualisieren",
    "Updating {name}…": "{name} wird aktualisiert…",
    "Cancelling…": "Wird abgebrochen…",
    "Update failed": "Aktualisierung fehlgeschlagen",
    "{name} was updated": "{name} wurde aktualisiert",
    # run once / FUSE / default program
    "Copy command": "Befehl kopieren",
    "This AppImage needs a component called FUSE 2 that is not installed on this computer, so it would not start.": "Dieses AppImage braucht eine Komponente namens FUSE 2, die auf diesem Computer nicht installiert ist, und würde deshalb nicht starten.",
    "Install it with this command, then try again:": "Installiere sie mit diesem Befehl und versuche es dann erneut:",
    "Install the package that provides “libfuse.so.2” for your system, then try again.": "Installiere das Paket, das „libfuse.so.2“ für dein System bereitstellt, und versuche es dann erneut.",
    "This app needs FUSE 2": "Diese App braucht FUSE 2",
    "“{name}” needs a component called FUSE 2 that is not installed on this computer. Open a terminal and run this command, then start it again:\n\n{command}": "„{name}“ braucht eine Komponente namens FUSE 2, die auf diesem Computer nicht installiert ist. Öffne ein Terminal, führe diesen Befehl aus und starte die App danach erneut:\n\n{command}",
    "“{name}” needs a component called FUSE 2 that is not installed on this computer. Install the package that provides “libfuse.so.2” for your system, then start it again.": "„{name}“ braucht eine Komponente namens FUSE 2, die auf diesem Computer nicht installiert ist. Installiere das Paket, das „libfuse.so.2“ für dein System bereitstellt, und starte die App danach erneut.",
    "Run once without installing": "Einmal ausführen, ohne zu installieren",
    "The file is made executable and started. Nothing is installed.": "Die Datei wird ausführbar gemacht und gestartet. Es wird nichts installiert.",
    "Started {name}": "{name} wurde gestartet",
    "“{name}” is already installed": "„{name}“ ist bereits installiert",
    "This file belongs to an app you installed. You can start it from here.": "Diese Datei gehört zu einer App, die du installiert hast. Du kannst sie von hier aus starten.",
    "Start": "Starten",
    "Open AppImages with this app": "AppImages mit dieser App öffnen",
    "AppImages now open in AppImage Manager.": "AppImages werden jetzt mit dem AppImage Manager geöffnet.",
    "AppImages open as before.": "AppImages werden wieder wie zuvor geöffnet.",
    "Could not change the setting.": "Die Einstellung konnte nicht geändert werden.",
    # updating AppImage Manager itself
    "AppImage Manager {version} is available": "AppImage Manager {version} ist verfügbar",
    "Download": "Herunterladen",
    "Open download page": "Download-Seite öffnen",
    "Downloading AppImage Manager {version}…": "AppImage Manager {version} wird heruntergeladen…",
    "Downloaded. Confirm the installation in the window that opens.": "Heruntergeladen. Bestätige die Installation im Fenster, das sich öffnet.",
    "Could not open the file": "Die Datei konnte nicht geöffnet werden",
    "The new version was saved as {path}. Open it with your software center to install it.": "Die neue Version wurde als {path} gespeichert. Öffne sie mit deiner Software-Verwaltung, um sie zu installieren.",
    "Download failed": "Download fehlgeschlagen",
    # appearance
    "Appearance": "Erscheinungsbild",
    "System default": "Systemstandard",
    "Light": "Hell",
    "Dark": "Dunkel",
    # menu / about / row actions
    "About AppImage Manager": "Über AppImage Manager",
    "Quit": "Beenden",
    "Install and manage AppImages": "AppImages installieren und verwalten",
    "Show in Files": "Im Dateimanager zeigen",
    "More actions": "Weitere Aktionen",
    "Could not open the folder": "Der Ordner konnte nicht geöffnet werden",
    # menu / language
    "Language": "Sprache",
    "Main menu": "Hauptmenü",
    "Please wait until the installation is finished.": "Bitte warte, bis die Installation abgeschlossen ist.",
    # DwarFS / reading details
    "Read details from the app…": "Details aus der App lesen…",
    "Read details from the AppImage?": "Details aus dem AppImage lesen?",
    "To read the name and icon, the AppImage's built-in extractor is started. This runs code from the file, but not the app itself. Only continue if you trust the file.":
        "Um Name und Symbol zu lesen, wird der eingebaute Entpacker des AppImage gestartet. Dabei wird Code aus der Datei ausgeführt, aber nicht die App selbst. Fahre nur fort, wenn du der Datei vertraust.",
    "Read details": "Details lesen",
    "Could not read details from this AppImage.": "Aus diesem AppImage konnten keine Details gelesen werden.",
    # sandbox
    "Ubuntu blocks the start of this app": "Ubuntu verhindert den Start dieser App",
    "“{name}” is based on Electron. Ubuntu prevents such apps from starting their sandbox, so they close immediately. Disabling the sandbox (--no-sandbox) fixes this but lowers protection against untrusted content.":
        "„{name}“ basiert auf Electron. Ubuntu verhindert, dass solche Apps ihre Sandbox starten, daher beenden sie sich sofort. Mit deaktivierter Sandbox (--no-sandbox) startet sie, der Schutz vor nicht vertrauenswürdigen Inhalten sinkt aber.",
    "Disable sandbox and start": "Sandbox deaktivieren und starten",
    "May not start: Ubuntu blocks the sandbox": "Startet evtl. nicht: Ubuntu blockiert die Sandbox",
    "“{name}” closed right after starting": "„{name}“ wurde direkt nach dem Start beendet",
    "It may need different launch options or something is missing. Start it from a terminal to see the error message.":
        "Möglicherweise braucht sie andere Startoptionen, oder etwas fehlt. Starte sie in einem Terminal, um die Fehlermeldung zu sehen.",
    "Disable sandbox": "Sandbox deaktivieren",
    "Based on Electron. Ubuntu blocks its sandbox, so the app may not start without --no-sandbox. This lowers protection against untrusted content.":
        "Basiert auf Electron. Ubuntu blockiert dessen Sandbox, daher startet die App ohne --no-sandbox evtl. nicht. Das senkt den Schutz vor nicht vertrauenswürdigen Inhalten.",
    # edit / manage
    "Edit": "Bearbeiten",
    "Save": "Speichern",
    "Saving failed": "Speichern fehlgeschlagen",
    "{name} was saved": "{name} wurde gespeichert",
    "Keep current": "Beibehalten",
    "Launch options": "Startoptionen",
    "Location": "Speicherort",
    "External": "Extern",
    "Add to menu": "Zum Menü hinzufügen",
    "Not in the menu": "Nicht im Menü",
    "AppImages in your folders that have no menu entry yet.":
        "AppImages in deinen Ordnern, die noch keinen Menüeintrag haben.",
    "This entry was not created by AppImage Manager. Saving adopts it; everything else in it stays unchanged.":
        "Dieser Eintrag wurde nicht vom AppImage Manager angelegt. Beim Speichern wird er übernommen; alles andere darin bleibt unverändert.",
    "The AppImage file is missing, so it cannot be moved.":
        "Die AppImage-Datei fehlt und kann daher nicht verschoben werden.",
    "The AppImage file and its menu entry will be removed.":
        "Die AppImage-Datei und der Menüeintrag werden entfernt.",
    "A file with this name already exists in that folder.":
        "In diesem Ordner existiert bereits eine Datei mit diesem Namen.",
    "This menu entry cannot be edited.": "Dieser Menüeintrag kann nicht bearbeitet werden.",
    # installed page
    "Nothing installed yet": "Noch nichts installiert",
    "AppImages you install here will show up in this list.":
        "Hier installierte AppImages erscheinen in dieser Liste.",
    "File missing": "Datei fehlt",
    "Uninstall": "Deinstallieren",
    "Uninstall “{name}”?": "„{name}“ deinstallieren?",
    "The AppImage file, its menu entry and its icon will be removed.":
        "Die AppImage-Datei, der Menüeintrag und das Symbol werden entfernt.",
    "{name} was uninstalled": "{name} wurde deinstalliert",
    "Uninstalling failed": "Deinstallation fehlgeschlagen",
    "Could not start the application": "Die Anwendung konnte nicht gestartet werden",
}


_lang = "en"


def set_language(lang: str) -> None:
    """Switch the language used by :func:`_` (``"en"`` or ``"de"``)."""
    global _lang
    _lang = lang if lang in ("en", "de") else "en"


def get_language() -> str:
    return _lang


def _(text: str) -> str:
    return DE.get(text, text) if _lang == "de" else text
