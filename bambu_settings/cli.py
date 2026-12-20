"""Command line interface: ``bambu-settings <command>`` or ``python -m bambu_settings <command>``."""

from __future__ import annotations

import argparse
import os
import re
import sys
import textwrap
import webbrowser
from datetime import date
from pathlib import Path

from . import export as exp
from . import profiles as prof
from . import site
import shutil

from .catalog import ID_RE, REPO_ROOT, SETTINGS_DIR, SUGGESTIONS_DIR, format_setting, load_catalog, search

# --------------------------------------------------------------------------- output helpers

if os.name == "nt":  # enable ANSI colours in the Windows console
    os.system("")

_COLOR = sys.stdout.isatty() and not os.environ.get("NO_COLOR")


def _c(code: str, text: str) -> str:
    return f"\033[{code}m{text}\033[0m" if _COLOR else text


def bold(t: str) -> str:
    return _c("1", t)


def dim(t: str) -> str:
    return _c("2", t)


def green(t: str) -> str:
    return _c("32", t)


def yellow(t: str) -> str:
    return _c("33", t)


def red(t: str) -> str:
    return _c("31", t)


def cyan(t: str) -> str:
    return _c("36", t)


def _configure_stdout() -> None:
    # Windows consoles may default to a legacy code page; settings text is UTF-8.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        except (AttributeError, ValueError):
            pass


def print_row(s: dict) -> None:
    tags = " ".join(f"#{t}" for t in s.get("tags", []))
    print(f"{bold(s['id'])}  {dim('[' + s.get('category', '') + ']')}")
    print(f"  {s.get('title')}: {green(s.get('recommended', ''))}")
    print(f"  {s.get('summary', '')}")
    print(f"  {cyan(tags)}")


def print_detail(s: dict) -> None:
    width = 88
    print(bold(s["title"]) + dim(f"   ({s['id']})"))
    print(f"{dim('Empfohlen:')} {green(s['recommended'])}")
    if s.get("bambu_default"):
        print(f"{dim('Bambu-Standard:')} {s['bambu_default']}")
    print(f"{dim('Wo:')} {s['location']}")
    print(f"{dim('Drucker:')} {s['printer']}")
    if s.get("materials"):
        print(f"{dim('Materialien:')} {', '.join(s['materials'])}")
    print(f"{dim('Tags:')} {cyan(' '.join('#' + t for t in s.get('tags', [])))}")
    print()
    print(textwrap.fill(s["summary"], width, break_on_hyphens=False))
    print()
    print(bold("Warum es hilft"))
    for para in s["explanation"].strip().split("\n\n"):
        print(textwrap.fill(" ".join(para.split()), width, break_on_hyphens=False))
        print()
    if s.get("tradeoffs"):
        print(bold("Nachteile"))
        print(textwrap.fill(" ".join(s["tradeoffs"].split()), width, break_on_hyphens=False))
        print()
    preset = s.get("preset") or {}
    if preset.get("values"):
        print(bold(f"Bambu-Studio-Keys ({preset.get('type')}-Preset)"))
        for k, v in preset["values"].items():
            print(f"  {k} = {exp.to_bambu_value(v)}")
        print()
    for src in s.get("sources") or []:
        print(dim(f"Quelle: {src.get('title', '')} {src['url']}"))


# --------------------------------------------------------------------------- commands


def cmd_list(args) -> int:
    cat = load_catalog()
    items = [s for s in cat.settings if not args.category or s.get("category") == args.category]
    for s in items:
        print_row(s)
        print()
    print(dim(f"{len(items)} Setting(s)"))
    return 0


def cmd_search(args) -> int:
    cat = load_catalog()
    results = search(cat, " ".join(args.query), args.tag, args.category, args.material)
    if not results:
        print(yellow("Keine Settings gefunden."))
        return 1
    for s in results:
        print_row(s)
        print()
    print(dim(f"{len(results)} Treffer"))
    return 0


def cmd_show(args) -> int:
    cat = load_catalog()
    s = cat.by_id(args.id)
    if not s:
        matches = search(cat, args.id)
        if len(matches) == 1:
            s = matches[0]
        else:
            print(red(f"Kein Setting mit der ID '{args.id}'."), file=sys.stderr)
            if matches:
                print("Meintest du: " + ", ".join(m["id"] for m in matches), file=sys.stderr)
            return 1
    print_detail(s)
    return 0


def cmd_tags(args) -> int:
    cat = load_catalog()
    used = cat.all_tags()
    for tag, n in used.items():
        desc = cat.tags.get(tag, yellow("(nicht in tags.yaml)"))
        print(f"{cyan('#' + tag):<30} {n:>3}  {dim(desc)}")
    unused = [t for t in cat.tags if t not in used]
    if unused:
        print(dim("\nUnbenutzte Tags: " + ", ".join(unused)))
    return 0


def cmd_validate(args) -> int:
    cat = load_catalog()
    if SUGGESTIONS_DIR.exists():
        cat.problems.extend(load_catalog(SUGGESTIONS_DIR).problems)
    profiles, profile_problems = prof.load_profiles(cat)
    cat.problems.extend(profile_problems)
    for p in cat.problems:
        print(red(str(p)) if p.level == "error" else yellow(str(p)))
    n_err, n_warn = len(cat.errors), len(cat.warnings)
    failed = n_err > 0 or (args.strict and n_warn > 0)
    summary = f"{len(cat.settings)} Settings, {len(profiles)} Profil(e), {n_err} Fehler, {n_warn} Warnung(en)"
    print(red(summary) if failed else green(summary))
    return 1 if failed else 0


def cmd_build(args) -> int:
    cat = load_catalog()
    cat.problems.extend(prof.load_profiles(cat)[1])
    if cat.errors:
        for p in cat.errors:
            print(red(str(p)), file=sys.stderr)
        print(red("Bitte erst die Fehler oben beheben."), file=sys.stderr)
        return 1
    if args.check:
        if site.is_up_to_date(cat):
            print(green("docs/index.html ist aktuell."))
            return 0
        print(red("docs/index.html ist veraltet. Bitte ausführen: bambu-settings build"), file=sys.stderr)
        return 1
    for path in site.build(cat):
        print(green("geschrieben: ") + path.relative_to(REPO_ROOT).as_posix())
    return 0


def cmd_open(args) -> int:
    index = site.DOCS_DIR / "index.html"
    if cmd_build(argparse.Namespace(check=False)) != 0 and not index.exists():
        return 1
    webbrowser.open(index.resolve().as_uri())
    print(f"Geöffnet: {index.resolve()}")
    return 0


def cmd_export(args) -> int:
    cat = load_catalog()
    chosen: list[dict] = []
    if args.all:
        chosen = list(cat.settings)
    for sid in args.ids:
        s = cat.by_id(sid)
        if not s:
            print(red(f"Unbekannte Setting-ID '{sid}'"), file=sys.stderr)
            return 1
        chosen.append(s)
    if args.tag:
        chosen += search(cat, "", args.tag)
    # de-duplicate, keep order
    seen: set[str] = set()
    chosen = [s for s in chosen if not (s["id"] in seen or seen.add(s["id"]))]
    if not chosen:
        print(red("Nichts ausgewählt. Gib Setting-IDs, --tag TAG oder --all an."), file=sys.stderr)
        return 1
    try:
        preset, skipped = exp.build_process_preset(chosen, args.name, args.base)
    except exp.ExportConflict as exc:
        print(red(f"Konflikt: {exc}"), file=sys.stderr)
        return 1

    out = Path(args.output) if args.output else REPO_ROOT / "exports" / (_slug(args.name) + ".json")
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(exp.dumps(preset))
    n_keys = len(preset) - 6
    print(green(f"Gespeichert: {out} ({n_keys} geänderte Keys, Basis '{args.base}')"))
    if skipped:
        print(yellow("\nNicht im Preset (bitte von Hand in Bambu Studio einstellen):"))
        for s in skipped:
            print(f"  - {s['title']}: {s['recommended']}  {dim('(' + s['location'] + ')')}")
    print(dim("\nIn Bambu Studio importieren: File > Import > Import Configs..."))
    return 0


def cmd_suggestions(args) -> int:
    sug = load_catalog(SUGGESTIONS_DIR)
    mine = {s["id"] for s in load_catalog().settings}
    items = search(sug, " ".join(args.query), args.tag) if (args.query or args.tag) else sug.settings
    print(dim("Optionale, recherchierte Vorschläge. Sie sind NICHT in deinem Katalog, bis du sie übernimmst.\n"))
    for s in items:
        mark = green(" (schon in deinem Katalog)") if s["id"] in mine else ""
        print(f"{bold(s['id'])}{mark}  {dim('[' + s.get('category', '') + ']')}")
        print(f"  {s.get('title')}: {green(s.get('recommended', ''))}")
        print(f"  {s.get('summary', '')}")
        print()
    print(dim("Ansehen:    bambu-settings suggestions --show <id>" if not args.show else ""))
    print(dim("Übernehmen: bambu-settings adopt <id>"))
    if args.show:
        s = sug.by_id(args.show)
        if not s:
            print(red(f"Kein Vorschlag '{args.show}'."), file=sys.stderr)
            return 1
        print()
        print_detail(s)
    return 0


def cmd_adopt(args) -> int:
    sug = load_catalog(SUGGESTIONS_DIR)
    mine = load_catalog()
    for sid in args.ids:
        s = sug.by_id(sid)
        if not s:
            print(red(f"Kein Vorschlag '{sid}'. Siehe: bambu-settings suggestions"), file=sys.stderr)
            return 1
        if mine.by_id(sid):
            print(yellow(f"'{sid}' ist schon in deinem Katalog, übersprungen."))
            continue
        src = REPO_ROOT / s["_path"]
        dst = SETTINGS_DIR / s["category"] / src.name
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        print(green("hinzugefügt: ") + dst.relative_to(REPO_ROOT).as_posix() + dim("  (anpassen nach Wunsch)"))
    print(dim("Danach ausführen: bambu-settings build"))
    return 0


# --------------------------------------------------------------------------- profiles


def _load_profile(cat, pid: str):
    profiles, _ = prof.load_profiles(cat)
    for p in profiles:
        if p["id"] == pid:
            return p
    print(red(f"Kein Profil mit der ID '{pid}'. Siehe: bambu-settings profile list"), file=sys.stderr)
    return None


def cmd_profile_list(args) -> int:
    cat = load_catalog()
    profiles, _ = prof.load_profiles(cat)
    if not profiles:
        print(yellow("Noch keine Profile. Anlegen mit: bambu-settings profile new  oder  profile import <datei>"))
        return 0
    for p in profiles:
        values, _ = prof.resolved_values(p, cat)
        tags = " ".join("#" + t for t in p.get("tags") or [])
        print(f"{bold(p['name'])}  {dim('(' + p['id'] + ')')}")
        print(f"  {' '.join(p['description'].split())[:110]}")
        print(f"  {len(p.get('settings') or [])} Katalog-Settings, {len(values)} Keys gesamt  {cyan(tags)}")
        print()
    return 0


def cmd_profile_show(args) -> int:
    cat = load_catalog()
    p = _load_profile(cat, args.id)
    if not p:
        return 1
    values, origin = prof.resolved_values(p, cat)
    print(bold(p["name"]) + dim(f"   ({p['id']})"))
    print(f"{dim('Basis-Preset:')} {p.get('base_preset') or exp.DEFAULT_BASE_PRESET}")
    if p.get("tags"):
        print(f"{dim('Tags:')} {cyan(' '.join('#' + t for t in p['tags']))}")
    print()
    print(textwrap.fill(" ".join(p["description"].split()), 88, break_on_hyphens=False))
    print()
    if p.get("settings"):
        print(bold("Settings aus dem Katalog"))
        for sid in p["settings"]:
            s = cat.by_id(sid)
            print(f"  - {s['title']}: {green(s['recommended'])}" if s else red(f"  - {sid} (fehlt im Katalog)"))
        print()
    print(bold("Bambu-Studio-Keys im Preset"))
    for k in sorted(values):
        v = values[k]
        shown = v if not isinstance(v, list) else "[" + ", ".join(v) + "]"
        print(f"  {k} = {shown}  {dim('(' + origin.get(k, '') + ')')}")
    if p.get("notes"):
        print()
        print(bold("Notizen"))
        print(textwrap.fill(" ".join(p["notes"].split()), 88, break_on_hyphens=False))
    return 0


def cmd_profile_export(args) -> int:
    cat = load_catalog()
    p = _load_profile(cat, args.id)
    if not p:
        return 1
    try:
        preset = prof.build_profile_preset(p, cat)
    except exp.ExportConflict as exc:
        print(red(f"Konflikt: {exc}"), file=sys.stderr)
        return 1
    out = Path(args.output) if args.output else REPO_ROOT / "exports" / (_slug(p["name"]) + ".json")
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(exp.dumps(preset))
    print(green(f"Gespeichert: {out}"))
    print(dim("In Bambu Studio importieren: File > Import > Import Configs..."))
    return 0


def _write_profile(p: dict) -> Path:
    path = prof.PROFILES_DIR / f"{p['id']}.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(prof.format_profile(p))
    return path


def cmd_profile_new(args) -> int:
    cat = load_catalog()
    existing = {p["id"] for p in prof.load_profiles(cat)[0]}
    print(bold("Neues Profil anlegen") + dim("  (z. B. 'Vase', 'Figur', 'Funktionsteil PETG')"))
    name = _ask("Name des Presets in Bambu Studio", "Vase @H2D")
    pid = _ask("ID", _slug(name.split("@")[0]))
    if not ID_RE.match(pid) or pid in existing:
        print(red(f"Ungültige oder schon vergebene ID '{pid}'."), file=sys.stderr)
        return 1
    description = _ask("Beschreibung: wofür ist das Profil, was hat sich bewährt? (Deutsch)")
    base = _ask("Basis-Preset", exp.DEFAULT_BASE_PRESET)
    tags = _ask("Tags, mit Komma getrennt (optional)", required=False)
    print()
    for s in cat.settings:
        print(f"  {cyan(s['id'])}: {s['title']} = {s['recommended']}")
    chosen = _ask("Settings aus dem Katalog übernehmen (IDs mit Komma, optional)", required=False)
    ids = [x.strip() for x in chosen.split(",") if x.strip()]
    unknown = [i for i in ids if not cat.by_id(i)]
    if unknown:
        print(red("Nicht im Katalog: " + ", ".join(unknown)), file=sys.stderr)
        return 1
    overrides: dict = {}
    print(dim("Eigene Werte: Bambu-Studio-Key und Wert, z. B. 'spiral_mode=1'. Leer lassen zum Beenden."))
    while True:
        kv = _ask("Key=Wert", required=False)
        if not kv:
            break
        if "=" not in kv:
            print(yellow("  Format: key=wert"))
            continue
        k, v = (x.strip() for x in kv.split("=", 1))
        overrides[k] = v
    p = {
        "id": pid, "name": name, "description": description, "base_preset": base,
        "tags": [x.strip() for x in tags.split(",") if x.strip()], "settings": ids,
        "overrides": overrides, "updated": date.today().isoformat(),
    }
    path = _write_profile(p)
    print(green(f"\nAngelegt: {path.relative_to(REPO_ROOT).as_posix()}"))
    print(dim("Danach ausführen: bambu-settings build"))
    return 0


def cmd_profile_import(args) -> int:
    cat = load_catalog()
    src = Path(args.file).expanduser()
    if not src.exists():
        print(red(f"Datei nicht gefunden: {src}"), file=sys.stderr)
        return 1
    try:
        presets = prof.read_bambu_presets(src)
    except (ValueError, OSError) as exc:
        print(red(f"Konnte die Datei nicht lesen: {exc}"), file=sys.stderr)
        return 1
    if not presets:
        print(red("In der Datei wurde kein Prozess-Preset gefunden."), file=sys.stderr)
        return 1
    if len(presets) > 1 and not args.pick:
        print(bold("Die Datei enthält mehrere Prozess-Presets:"))
        for i, (fname, data) in enumerate(presets, 1):
            print(f"  {i:>2}. {data.get('name') or fname}")
        if not sys.stdin.isatty():
            print(yellow("Wähle eins mit --pick NAME."), file=sys.stderr)
            return 1
        choice = _ask("Nummer des Presets, das du als Profil speichern willst")
        if not choice.isdigit() or not 1 <= int(choice) <= len(presets):
            print(red("Ungültige Auswahl."), file=sys.stderr)
            return 1
        presets = [presets[int(choice) - 1]]
    if args.pick:
        presets = [x for x in presets if (x[1].get("name") or x[0]) == args.pick]
        if not presets:
            print(red(f"Kein Preset namens '{args.pick}' in der Datei."), file=sys.stderr)
            return 1
    _, data = presets[0]
    name = args.name or str(data.get("name") or src.stem)
    pid = args.id or _slug(name.split("@")[0])
    existing = {p["id"] for p in prof.load_profiles(cat)[0]}
    if pid in existing and not args.force:
        print(red(f"Profil '{pid}' gibt es schon. Andere ID mit --id oder überschreiben mit --force."), file=sys.stderr)
        return 1
    p = prof.profile_from_bambu_preset(data, pid, name, args.description or "")
    p["updated"] = date.today().isoformat()
    path = _write_profile(p)
    print(green(f"Importiert: {path.relative_to(REPO_ROOT).as_posix()} ({len(p['overrides'])} geänderte Keys, Basis '{p['base_preset']}')"))
    print(dim("Tipp: Beschreibung und Tags in der Datei ergänzen, dann: bambu-settings build"))
    return 0


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "preset"


def _ask(prompt: str, default: str = "", required: bool = True) -> str:
    while True:
        suffix = f" [{default}]" if default else ""
        val = input(f"{prompt}{suffix}: ").strip() or default
        if val or not required:
            return val
        print(yellow("  Dieses Feld ist Pflicht."))


def cmd_add(args) -> int:
    cat = load_catalog()
    cat_ids = [c["id"] for c in cat.categories]
    print(bold("Neues Setting anlegen") + dim("  (Name, Wert und Ort englisch wie im Slicer, Erklärung auf Deutsch)"))
    print(dim("Kategorien: " + ", ".join(cat_ids)))
    title = args.title or _ask("Name wie in Bambu Studio (z. B. 'Scarf joint seam')")
    sid = args.id or _ask("ID", _slug(title))
    if not ID_RE.match(sid):
        print(red("Die ID besteht aus kleinen Wörtern mit '-' dazwischen."), file=sys.stderr)
        return 1
    if cat.by_id(sid):
        print(red(f"Ein Setting mit der ID '{sid}' gibt es schon."), file=sys.stderr)
        return 1
    category = args.category or _ask("Kategorie", cat_ids[0])
    if category not in cat_ids:
        print(red(f"Unbekannte Kategorie '{category}'."), file=sys.stderr)
        return 1
    summary = _ask("Kurzbeschreibung (ein Satz, Deutsch)")
    recommended = _ask("Empfohlener Wert (z. B. 'Aligned', '0.15 mm')")
    default = _ask("Bambu-Standardwert (optional)", required=False)
    location = _ask("Wo in Bambu Studio (englischer Menüpfad)", "Process > Quality > ")
    materials = _ask("Materialien, mit Komma getrennt (optional)", required=False)
    print(dim("Bekannte Tags: " + ", ".join(cat.tags)))
    tags = _ask("Tags, mit Komma getrennt", "surface-quality")
    explanation = _ask("Erklärung (Deutsch, technisch: Mechanismus, Werte, Wechselwirkungen)")
    tradeoffs = _ask("Nachteile (optional)", required=False)
    key = _ask("Bambu-Studio-Key für den Export (optional, z. B. seam_position)", required=False)
    value = _ask("Wert für das Preset", required=True) if key else ""

    data = {
        "id": sid,
        "title": title,
        "category": category,
        "summary": summary,
        "recommended": recommended,
        "bambu_default": default or None,
        "location": location,
        "printer": "Bambu Lab H2D",
        "materials": [m.strip() for m in materials.split(",") if m.strip()] or None,
        "tags": [x.strip() for x in tags.split(",") if x.strip()],
        "explanation": explanation,
        "tradeoffs": tradeoffs or None,
        "preset": {"type": "process", "values": {key: value}} if key else {"type": "manual"},
        "sources": [],
        "updated": date.today().isoformat(),
    }
    text = format_setting(data)

    path = SETTINGS_DIR / category / f"{sid}.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    print(green(f"\nAngelegt: {path.relative_to(REPO_ROOT).as_posix()}"))
    print(dim("Datei nach Wunsch anpassen, dann ausführen: bambu-settings validate und bambu-settings build"))
    return 0


# --------------------------------------------------------------------------- parser


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="bambu-settings",
        description="Catalog of Bambu Studio settings for the Bambu Lab H2D.",
    )
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("list", help="list all settings")
    s.add_argument("-c", "--category")
    s.set_defaults(func=cmd_list)

    s = sub.add_parser("search", help="search by text, tags, category or material")
    s.add_argument("query", nargs="*", help="words that must all appear")
    s.add_argument("-t", "--tag", action="append", help="required tag (repeatable)")
    s.add_argument("-c", "--category")
    s.add_argument("-m", "--material", help="e.g. PLA, PETG")
    s.set_defaults(func=cmd_search)

    s = sub.add_parser("show", help="show one setting in detail")
    s.add_argument("id")
    s.set_defaults(func=cmd_show)

    s = sub.add_parser("tags", help="list tags and how often they are used")
    s.set_defaults(func=cmd_tags)

    s = sub.add_parser("add", help="add a new setting interactively")
    s.add_argument("--id")
    s.add_argument("--title")
    s.add_argument("--category")
    s.set_defaults(func=cmd_add)

    s = sub.add_parser("suggestions", help="browse optional researched settings you can adopt")
    s.add_argument("query", nargs="*")
    s.add_argument("-t", "--tag", action="append")
    s.add_argument("--show", metavar="ID", help="show one suggestion in detail")
    s.set_defaults(func=cmd_suggestions)

    s = sub.add_parser("adopt", help="copy suggestions into your catalog")
    s.add_argument("ids", nargs="+")
    s.set_defaults(func=cmd_adopt)

    s = sub.add_parser("profile", help="Profilbibliothek: Profile anlegen, importieren, exportieren")
    psub = s.add_subparsers(dest="profile_command", required=True)
    ps = psub.add_parser("list", help="alle Profile auflisten")
    ps.set_defaults(func=cmd_profile_list)
    ps = psub.add_parser("show", help="ein Profil im Detail")
    ps.add_argument("id")
    ps.set_defaults(func=cmd_profile_show)
    ps = psub.add_parser("new", help="neues Profil anlegen (fragt nach)")
    ps.set_defaults(func=cmd_profile_new)
    ps = psub.add_parser("import", help="Profil aus einem Bambu-Studio-Preset (.json oder .zip) anlegen")
    ps.add_argument("file")
    ps.add_argument("--id")
    ps.add_argument("--name", help="Preset-Name (Standard: Name aus der Datei)")
    ps.add_argument("--description")
    ps.add_argument("--pick", help="welches Preset, wenn die Datei mehrere enthält")
    ps.add_argument("--force", action="store_true", help="vorhandenes Profil überschreiben")
    ps.set_defaults(func=cmd_profile_import)
    ps = psub.add_parser("export", help="Profil als Bambu-Studio-Preset (.json) speichern")
    ps.add_argument("id")
    ps.add_argument("-o", "--output")
    ps.set_defaults(func=cmd_profile_export)

    s = sub.add_parser("validate", help="check all setting files")
    s.add_argument("--strict", action="store_true", help="treat warnings as errors")
    s.set_defaults(func=cmd_validate)

    s = sub.add_parser("build", help="generate the web app in docs/")
    s.add_argument("--check", action="store_true", help="only check that docs/ is up to date")
    s.set_defaults(func=cmd_build)

    s = sub.add_parser("open", help="open the web app in your browser")
    s.set_defaults(func=cmd_open)

    s = sub.add_parser("export", help="export settings to a Bambu Studio process preset")
    s.add_argument("ids", nargs="*", help="setting ids to include")
    s.add_argument("-t", "--tag", action="append", help="include all settings with this tag")
    s.add_argument("--all", action="store_true", help="include every exportable setting")
    s.add_argument("-n", "--name", default="Clean Prints @H2D", help="preset name in Bambu Studio")
    s.add_argument("-b", "--base", default=exp.DEFAULT_BASE_PRESET, help="system preset to inherit from")
    s.add_argument("-o", "--output", help="output file (default: exports/<name>.json)")
    s.set_defaults(func=cmd_export)
    return p


def main(argv: list[str] | None = None) -> int:
    _configure_stdout()
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (KeyboardInterrupt, EOFError):
        print()
        return 130
    except BrokenPipeError:  # output piped into e.g. `head`
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
