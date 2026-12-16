# AppImage Manager

**AppImages installieren wie normale Programme. Ganz ohne Terminal.**

[English](README.md) · [Download](https://github.com/Vik033/AppImage-Manager/releases/latest) · [Problem melden](https://github.com/Vik033/AppImage-Manager/issues/new/choose)

## Worum geht es?

Ein **AppImage** ist ein Programm in einer einzigen Datei, ähnlich einer `.exe`, die keine Installation braucht.
Der Haken: Linux trägt sie nicht in dein Anwendungsmenü ein, und oft musst du die Datei erst ausführbar machen.
**Das übernimmt der AppImage Manager.** Datei auswählen, auf *Installieren* klicken, und das Programm erscheint mit
Namen und Symbol im Menü, auch wenn du es noch nie gestartet hast.

## AppImage Manager installieren (ohne Terminal)

### Ubuntu, Linux Mint, Debian und ähnliche

1. Lade von der [Download-Seite](https://github.com/Vik033/AppImage-Manager/releases/latest) die Datei mit der Endung **`.deb`** herunter.
2. Öffne den Ordner *Downloads* und mache einen **Doppelklick** auf die Datei. Die Software-Verwaltung öffnet
   sich, klicke auf **Installieren**. Öffnet sich ein anderes Programm: Rechtsklick auf die Datei →
   *Öffnen mit → Software-Installation*.
3. Drücke die **Super-Taste** (Windows-Taste), tippe **AppImage Manager** und starte es.

Fertig. Das Paket trägt die App in **alle** Menüs deines Desktops ein und installiert alles, was sie braucht.
Zum Entfernen deinstallierst du sie wie jedes andere Programm in der Software-Verwaltung.

### Fedora, Arch, openSUSE und andere Systeme

Lade das Projekt herunter (grüner Knopf **Code** → *Download ZIP*, dann entpacken), öffne in dem Ordner ein
Terminal und führe aus:

```bash
bash scripts/install-user.sh
```

Es braucht kein Passwort, installiert nur für dich und trägt die App in dein Menü ein. Fehlt etwas, sagt es dir,
welchen Befehl du ausführen musst. Entfernen: `bash scripts/install-user.sh --uninstall`.

## So benutzt du es

1. **Hole dir ein AppImage** von der Webseite des Programms (meist unter *Download → AppImage*).
2. **Öffne den AppImage Manager** und klicke **AppImage auswählen…** (oder ziehe die Datei ins Fenster).
3. Prüfe den Namen, wähle ein Symbol und klicke **Installieren**. Das Programm steht jetzt in deinem Menü.

Alles Weitere findest du im Reiter **Installiert**: starten, Namen oder Symbol ändern, in einen anderen Ordner
verschieben, nach Updates suchen oder deinstallieren (entfernt Datei, Menüeintrag und Symbol).

Praktisch: Im Menü ☰ schaltest du **AppImages mit dieser App öffnen** ein, dann genügt ein Doppelklick auf eine
AppImage-Datei im Dateimanager. Mit **Einmal ausführen, ohne zu installieren** probierst du ein Programm erst aus.

**Updates für den AppImage Manager selbst:** *Nach Updates suchen* fragt auch, ob es eine neuere Version von ihm gibt. Dann
erscheint oben ein Balken; bei der `.deb`-Version lädt ein Klick das Paket herunter, prüft die SHA-256-Prüfsumme und
öffnet es in der Software-Verwaltung, wo du die Installation bestätigst.

Die Sprache stellst du im Menü ☰ → *Sprache* um (Englisch ist voreingestellt), dort wählst du auch hell, dunkel
oder Systemstandard.

## Ein Programm startet nicht?

- Starte es im AppImage Manager mit dem ▶-Knopf. Bei Electron-Programmen erklärt eine Meldung das Problem und
  bietet **Sandbox deaktivieren und starten** an.
- Ein **⚠** neben dem Eintrag im Reiter *Installiert* zeigt, dass es wahrscheinlich nicht startet.
- Ältere AppImages brauchen die FUSE-2-Bibliothek. Der AppImage Manager warnt davor im Installationsfenster und nach
  einem Fehlstart und nennt den passenden Befehl (Ubuntu 24.04 und neuer: `sudo apt install libfuse2t64`).

## Lizenz

[GPL-3.0-or-later](LICENSE). © 2026 Vik033.
