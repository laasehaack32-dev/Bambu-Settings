# Bambu H2D Settings Catalog

A personal, searchable catalog of **Bambu Studio slicer settings** for the
**Bambu Lab H2D**, focused on cleaner, better-looking prints. **You decide what
goes in:** every setting you document is a small English YAML file with your
value, where to find it in Bambu Studio, an explanation, trade-offs, tags and
sources.

- `settings/` is **your catalog**. It starts with a single example file
  (`settings/stringing/avoid-crossing-walls.yaml`) that you can edit or delete.
- `suggestions/` holds optional, researched settings. They are **not** part of
  your catalog or the web app. Browse them with `bambu-settings suggestions`
  and copy the ones you want with `bambu-settings adopt <id>`.

From those files the tooling builds:

- 🌐 **An interactive web app** (`docs/index.html`): search, category and tag
  filters, material filter, dark/light mode, detail panels, and a preset
  builder. Hosted on GitHub Pages, and it also works offline by simply opening
  the file.
- 🧩 **Bambu Studio process presets** (`.json`): pick settings and import them
  via *File → Import → Import Configs…*
- 🖥️ **A command line tool** to add, search, validate and export settings, on
  macOS, Windows and Linux.

## Quick start

Requires Python 3.9+.

```bash
git clone https://github.com/laasehaack32-dev/bambu-settings.git
cd bambu-settings
python -m pip install -e .        # Windows: py -m pip install -e .
```

That installs the `bambu-settings` command. Without installing you can always
use `python -m bambu_settings <command>` instead (`py -m bambu_settings` on Windows).

| Command | What it does |
| --- | --- |
| `bambu-settings open` | Open the web app in your browser |
| `bambu-settings list` | List all settings |
| `bambu-settings search seam` | Full-text search |
| `bambu-settings search -t stringing -m PETG` | Filter by tag(s) and material |
| `bambu-settings show scarf-joint-seam` | Show one setting in detail |
| `bambu-settings tags` | List tags and how often they are used |
| `bambu-settings add` | Add a new setting (asks questions, writes the YAML) |
| `bambu-settings suggestions` | Browse optional researched settings |
| `bambu-settings adopt scarf-joint-seam` | Copy a suggestion into your catalog |
| `bambu-settings validate` | Check every file |
| `bambu-settings build` | Regenerate the web app in `docs/` |
| `bambu-settings export scarf-joint-seam avoid-crossing-walls` | Build a preset from settings |
| `bambu-settings export -t surface-quality -n "Show piece @H2D"` | Build a preset from a tag |

## Adding a setting

1. Run `bambu-settings add` (or copy the example file, or `adopt` a suggestion).
2. Write everything **in English**. The validator flags German umlauts.
3. Run `bambu-settings validate` and `bambu-settings build`.
4. Commit and push. GitHub Pages updates automatically.

A setting file looks like this:

```yaml
id: avoid-crossing-walls              # = file name, lower-case-with-dashes
title: Avoid crossing wall
category: stringing                   # one of settings/categories.yaml
summary: One sentence shown on the card.
recommended: "On"
bambu_default: "Off"                  # optional
location: "Process > Quality > Advanced > Avoid crossing wall"
printer: "Bambu Lab H2D"
materials: [PLA, PETG, ABS, ASA, TPU] # optional
tags: [stringing, surface-quality]    # see settings/tags.yaml
explanation: |
  Why it helps, in plain words. Blank lines start new paragraphs.
tradeoffs: |                          # optional
  What it costs.
preset:                               # optional, enables export
  type: process                       # process | manual
  values:
    reduce_crossing_wall: true        # Bambu Studio config key: value
sources:
  - title: "Bambu Lab Wiki"
    url: "https://wiki.bambulab.com/..."
updated: "2026-12-20"
```

Use `type: manual` for settings that depend on your setup (for example filament
slots) and cannot be put into a preset.

## About the preset export

The exported file is a *user process preset* that inherits from an H2D system
preset (default `0.20mm Standard @BBL H2D`, change with `--base` or in the web
app) and only overrides the keys you selected. Keys were checked against the
Bambu Studio source (`PrintConfig.cpp`, H2D profiles, v2.x). On the H2D, speed
and acceleration keys hold one value per nozzle/flow variant; the exporter
writes the same value for all of them.

After importing, open the preset once in Bambu Studio and check the values. If
a future Bambu Studio version renames a key, it is simply ignored on import.

## Project layout

```
settings/                 your catalog (one YAML file per setting)
  categories.yaml         categories and their order
  tags.yaml               known tags
suggestions/              optional researched settings, not published
bambu_settings/           Python tooling (CLI, validator, site builder, exporter)
  templates/index.html    web app template
docs/                     generated web app (served by GitHub Pages)
tests/                    unit tests (python -m unittest)
```

## GitHub Pages

Settings → Pages → *Build and deployment*: Source **Deploy from a branch**,
Branch **main**, folder **/docs**. The site is then available at
`https://laasehaack32-dev.github.io/bambu-settings/`.
Note: Pages for private repositories requires a paid GitHub plan; for a free
account the repository must be public.
