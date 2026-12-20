# Bambu H2D Settings-Katalog

Dein persönlicher, durchsuchbarer Katalog für **Bambu-Studio-Einstellungen**
am **Bambu Lab H2D**, damit deine Drucke sauberer werden. **Du entscheidest,
was hineinkommt.**

- **Englisch** bleibt alles, was du im Slicer siehst: Name des Settings, Wert und
  Menüpfad (z. B. `Process > Quality > Seam > Seam position`). So findest du es in
  Bambu Studio sofort wieder.
- **Deutsch** sind die Erklärungen: Kurzbeschreibung, warum es hilft, Nachteile.
  Die Erklärungen sind bewusst technisch und detailliert: Wirkmechanismus, konkrete
  Werte und Keys, Wechselwirkungen mit anderen Settings und Tuning-Hinweise.

Daraus entstehen:

- 🌐 **Eine interaktive Web-App** (`docs/index.html`): Suche, Kategorien,
  Schlagworte, Materialfilter, Dark Mode und ein Preset-Baukasten. Läuft auf
  GitHub Pages und auch offline, wenn du die Datei einfach doppelklickst.
- 🧩 **Bambu-Studio-Presets** (`.json`): Settings auswählen, Datei herunterladen,
  in Bambu Studio über *File → Import → Import Configs…* importieren.
- 🖥️ **Ein Kommandozeilen-Tool** zum Anlegen, Suchen, Prüfen und Exportieren,
  für Mac und Windows.

## Ordner

| Ordner | Inhalt |
| --- | --- |
| `settings/` | **Dein Katalog.** Nur Settings, die du ausgewählt hast. |
| `profiles/` | **Deine Profilbibliothek**: fertige Presets für bestimmte Drucke (z. B. Vase). Startet mit einem Beispiel. |
| `suggestions/` | Optionale, recherchierte Vorschläge. **Nicht** in deinem Katalog und nicht in der Web-App, bis du sie übernimmst. |
| `docs/` | Die erzeugte Web-App. Nicht von Hand bearbeiten. |
| `bambu_settings/` | Das Python-Tool. |

## Einrichtung (einmalig, Mac und Windows)

1. **Python** installieren (3.9 oder neuer): <https://www.python.org/downloads/>.
   Unter Windows beim Installieren „Add python.exe to PATH“ anhaken.
2. **GitHub Desktop** installieren: <https://desktop.github.com/>. Damit holst du
   das Repo auf deinen Rechner und lädst Änderungen hoch, ganz ohne Git-Befehle.
3. In GitHub Desktop: *File → Clone repository* → `bambu-settings` auswählen.
4. Im Repo-Ordner ein Terminal öffnen (GitHub Desktop: *Repository → Open in
   Terminal* bzw. *Open in Command Prompt*) und einmal ausführen:

   ```bash
   python -m pip install -e .
   ```

   Unter Windows ggf. `py` statt `python`. Danach gibt es den Befehl `bambu-settings`.
   Ohne Installation geht immer auch `python -m bambu_settings <befehl>`.

## Ein Setting hinzufügen

### Am einfachsten: das Formular in der Web-App

1. In der Web-App oben rechts auf **„Neues Setting“** klicken.
2. Felder ausfüllen: Name, Wert und Menüpfad englisch wie in Bambu Studio,
   Kurzbeschreibung und Erklärung auf Deutsch. Unten siehst du eine Vorschau der Datei.
3. **„Auf GitHub speichern“** klicken. GitHub öffnet sich mit der fertigen Datei
   (du musst dort eingeloggt sein). Auf **„Commit changes…“** und dann nochmal
   **„Commit changes“** klicken.
4. Fertig. Nach 1–2 Minuten baut sich die Web-App automatisch neu und zeigt das Setting.

Bestehende Settings änderst du genauso: Setting öffnen, ganz unten **„Auf GitHub
bearbeiten“**, Text ändern, **„Commit changes“**.

Im Hintergrund läuft dafür der Workflow `.github/workflows/update-site.yml`: Er
prüft die Dateien, baut `docs/` neu und veröffentlicht die Seite. Ob alles
geklappt hat, siehst du im Repo unter **Actions** (grüner Haken).

### Über die Kommandozeile

```bash
bambu-settings add
```

Das Tool fragt nacheinander: Name (englisch, wie im Slicer), empfohlener Wert,
Menüpfad, Kurzbeschreibung und Erklärung (deutsch), Tags. Dann:

```bash
bambu-settings build
```

Anschließend in GitHub Desktop eine kurze Beschreibung eintippen, **Commit to
main** und **Push origin** klicken. Die Web-App aktualisiert sich danach von selbst.

Einen Vorschlag übernehmen statt selbst schreiben:

```bash
bambu-settings suggestions          # Vorschläge ansehen
bambu-settings adopt scarf-joint-seam
bambu-settings build
```

## Profilbibliothek (z. B. ein Vasen-Preset)

Ein Profil ist ein gespeichertes Prozess-Preset für eine bestimmte Art von Druck.
Du findest alle Profile in der Web-App unter **Profile** und kannst sie dort mit
**JSON herunterladen** holen. Die Datei importierst du in Bambu Studio über
*File → Import → Import Configs…*, dann sind alle Werte sofort gesetzt.

Ein Profil besteht aus zwei Teilen, die du beliebig kombinierst:

- `settings`: IDs von Settings aus deinem Katalog. Deren Werte kommen ins Preset.
- `overrides`: beliebige eigene Bambu-Studio-Werte (`key: wert`). Sie haben
  Vorrang vor den Katalog-Werten.

**Weg 1: Ein Preset aus Bambu Studio übernehmen (empfohlen).** Du hast eine Vase
gedruckt und die Einstellungen in Bambu Studio als eigenes Preset gespeichert
(Disketten-Symbol neben dem Prozess-Preset):

1. In Bambu Studio *File → Export → Export process presets* wählen und deinen
   Drucker auswählen. Das ergibt eine `Process presets.zip` mit all deinen eigenen
   Prozess-Presets.
2. Im Repo-Ordner ausführen:

   ```bash
   bambu-settings profile import "Process presets.zip"
   ```

   Das Tool zeigt eine nummerierte Liste, du wählst dein Vasen-Preset. Es
   übernimmt das Basis-Preset und alle Werte, die du geändert hast.
3. `profiles/<id>.yaml` öffnen, Beschreibung und Tags ergänzen (z. B. was sich bewährt hat).
4. `bambu-settings build`, dann in GitHub Desktop Commit und Push.

Alternativ liegt jedes eigene Preset auch als einzelne `.json` auf der Festplatte:
macOS `~/Library/Application Support/BambuStudio/user/<nummer>/process/`,
Windows `%APPDATA%\BambuStudio\user\<nummer>\process\`. Diese Datei kannst du
genauso mit `profile import` einlesen.

**Weg 2: Von Hand.** `bambu-settings profile new` fragt Name, Beschreibung,
Basis-Preset, Settings aus dem Katalog und eigene Werte (`key=wert`) ab.

| Befehl | Was er macht |
| --- | --- |
| `bambu-settings profile list` | Alle Profile auflisten |
| `bambu-settings profile show vase` | Ein Profil mit allen Werten anzeigen |
| `bambu-settings profile new` | Profil anlegen (fragt nach) |
| `bambu-settings profile import <datei>` | Profil aus `.json` oder `.zip` von Bambu Studio |
| `bambu-settings profile export vase` | Profil als `.json` speichern (wie der Download in der Web-App) |

Profile enthalten nur Prozess-Einstellungen (Qualität, Wände, Geschwindigkeit,
Stützen usw.). Filament- und Druckereinstellungen bleiben in Bambu Studio.

## Alle Befehle

| Befehl | Was er macht |
| --- | --- |
| `bambu-settings open` | Web-App im Browser öffnen |
| `bambu-settings list` | Alle Settings auflisten |
| `bambu-settings search naht` | Volltextsuche |
| `bambu-settings search -t stringing -m PETG` | Nach Tags und Material filtern |
| `bambu-settings show avoid-crossing-walls` | Ein Setting im Detail |
| `bambu-settings tags` | Alle Tags und wie oft sie vorkommen |
| `bambu-settings add` | Neues Setting anlegen (Fragen, schreibt die YAML-Datei) |
| `bambu-settings suggestions` | Vorschläge durchsehen |
| `bambu-settings adopt <id>` | Vorschlag in den Katalog übernehmen |
| `bambu-settings validate` | Alle Dateien prüfen |
| `bambu-settings build` | Web-App in `docs/` neu erzeugen |
| `bambu-settings export <id> <id>` | Preset aus Settings bauen |
| `bambu-settings export -t surface-quality -n "Show piece @H2D"` | Preset aus einem Tag bauen |

## So sieht eine Setting-Datei aus

```yaml
id: avoid-crossing-walls              # = Dateiname, klein-mit-bindestrichen
title: "Avoid crossing wall"          # Englisch, wie in Bambu Studio
category: stringing                   # aus settings/categories.yaml
summary: "Ein Satz auf Deutsch für die Karte."
recommended: "On"                     # Wert wie im Slicer
bambu_default: "Off"                  # optional
location: "Process > Quality > Advanced > Avoid crossing wall"
printer: "Bambu Lab H2D"
materials: [PLA, PETG]                # optional
tags: [stringing, surface-quality]    # siehe settings/tags.yaml
explanation: |
  Warum es hilft, auf Deutsch. Eine Leerzeile beginnt einen neuen Absatz.
tradeoffs: |                          # optional
  Was es kostet.
preset:                               # optional, für den Export
  type: process                       # process | manual
  values:
    reduce_crossing_wall: true        # Bambu-Studio-Key: Wert
sources:
  - title: "Bambu Lab Wiki"
    url: "https://wiki.bambulab.com/..."
updated: "2026-12-20"
```

`type: manual` ist für Einstellungen, die von deinem Setup abhängen (z. B.
Filament-Slots) und nicht in ein Preset passen.

## Zum Preset-Export

Die exportierte Datei ist ein *User Process Preset*, das von einem H2D-System-Preset
erbt (Standard `0.20mm Standard @BBL H2D`, änderbar mit `--base` oder in der
Web-App) und nur die ausgewählten Keys überschreibt. Die Keys wurden mit dem
Quellcode von Bambu Studio 2.x abgeglichen. Beim H2D gibt es viele
Geschwindigkeits-Keys einmal pro Düse/Variante; der Export schreibt den Wert für
alle Varianten.

Nach dem Import das Preset einmal in Bambu Studio öffnen und die Werte prüfen.
Benennt eine künftige Bambu-Studio-Version einen Key um, wird er beim Import
einfach ignoriert.

## GitHub Pages

Repo-Seite → *Settings* → *Pages* → *Source*: **Deploy from a branch**, Branch
**main**, Ordner **/docs** → *Save*. Danach ist die Seite unter
`https://laasehaack32-dev.github.io/Bambu-Settings/` erreichbar.
Hinweis: Für private Repos braucht Pages einen bezahlten GitHub-Plan. Mit einem
kostenlosen Konto muss das Repo öffentlich sein.
