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
from . import site
import shutil

from .catalog import ID_RE, REPO_ROOT, SETTINGS_DIR, SUGGESTIONS_DIR, load_catalog, search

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
    print(f"{dim('Recommended:')} {green(s['recommended'])}")
    if s.get("bambu_default"):
        print(f"{dim('Bambu default:')} {s['bambu_default']}")
    print(f"{dim('Where:')} {s['location']}")
    print(f"{dim('Printer:')} {s['printer']}")
    if s.get("materials"):
        print(f"{dim('Materials:')} {', '.join(s['materials'])}")
    print(f"{dim('Tags:')} {cyan(' '.join('#' + t for t in s.get('tags', [])))}")
    print()
    print(textwrap.fill(s["summary"], width))
    print()
    print(bold("Why"))
    for para in s["explanation"].strip().split("\n\n"):
        print(textwrap.fill(" ".join(para.split()), width))
        print()
    if s.get("tradeoffs"):
        print(bold("Trade-offs"))
        print(textwrap.fill(" ".join(s["tradeoffs"].split()), width))
        print()
    preset = s.get("preset") or {}
    if preset.get("values"):
        print(bold(f"Bambu Studio keys ({preset.get('type')} preset)"))
        for k, v in preset["values"].items():
            print(f"  {k} = {exp.to_bambu_value(v)}")
        print()
    for src in s.get("sources") or []:
        print(dim(f"Source: {src.get('title', '')} {src['url']}"))


# --------------------------------------------------------------------------- commands


def cmd_list(args) -> int:
    cat = load_catalog()
    items = [s for s in cat.settings if not args.category or s.get("category") == args.category]
    for s in items:
        print_row(s)
        print()
    print(dim(f"{len(items)} setting(s)"))
    return 0


def cmd_search(args) -> int:
    cat = load_catalog()
    results = search(cat, " ".join(args.query), args.tag, args.category, args.material)
    if not results:
        print(yellow("No settings found."))
        return 1
    for s in results:
        print_row(s)
        print()
    print(dim(f"{len(results)} result(s)"))
    return 0


def cmd_show(args) -> int:
    cat = load_catalog()
    s = cat.by_id(args.id)
    if not s:
        matches = search(cat, args.id)
        if len(matches) == 1:
            s = matches[0]
        else:
            print(red(f"No setting with id '{args.id}'."), file=sys.stderr)
            if matches:
                print("Did you mean: " + ", ".join(m["id"] for m in matches), file=sys.stderr)
            return 1
    print_detail(s)
    return 0


def cmd_tags(args) -> int:
    cat = load_catalog()
    used = cat.all_tags()
    for tag, n in used.items():
        desc = cat.tags.get(tag, yellow("(not in tags.yaml)"))
        print(f"{cyan('#' + tag):<30} {n:>3}  {dim(desc)}")
    unused = [t for t in cat.tags if t not in used]
    if unused:
        print(dim("\nUnused known tags: " + ", ".join(unused)))
    return 0


def cmd_validate(args) -> int:
    cat = load_catalog()
    if SUGGESTIONS_DIR.exists():
        cat.problems.extend(load_catalog(SUGGESTIONS_DIR).problems)
    for p in cat.problems:
        print(red(str(p)) if p.level == "error" else yellow(str(p)))
    n_err, n_warn = len(cat.errors), len(cat.warnings)
    failed = n_err > 0 or (args.strict and n_warn > 0)
    summary = f"{len(cat.settings)} settings, {n_err} error(s), {n_warn} warning(s)"
    print(red(summary) if failed else green(summary))
    return 1 if failed else 0


def cmd_build(args) -> int:
    cat = load_catalog()
    if cat.errors:
        for p in cat.errors:
            print(red(str(p)), file=sys.stderr)
        print(red("Fix the errors above before building."), file=sys.stderr)
        return 1
    if args.check:
        if site.is_up_to_date(cat):
            print(green("docs/index.html is up to date."))
            return 0
        print(red("docs/index.html is out of date. Run: bambu-settings build"), file=sys.stderr)
        return 1
    for path in site.build(cat):
        print(green("wrote ") + path.relative_to(REPO_ROOT).as_posix())
    return 0


def cmd_open(args) -> int:
    index = site.DOCS_DIR / "index.html"
    if not index.exists():
        cmd_build(argparse.Namespace(check=False))
    webbrowser.open(index.resolve().as_uri())
    print(f"Opened {index.resolve()}")
    return 0


def cmd_export(args) -> int:
    cat = load_catalog()
    chosen: list[dict] = []
    if args.all:
        chosen = list(cat.settings)
    for sid in args.ids:
        s = cat.by_id(sid)
        if not s:
            print(red(f"Unknown setting id '{sid}'"), file=sys.stderr)
            return 1
        chosen.append(s)
    if args.tag:
        chosen += search(cat, "", args.tag)
    # de-duplicate, keep order
    seen: set[str] = set()
    chosen = [s for s in chosen if not (s["id"] in seen or seen.add(s["id"]))]
    if not chosen:
        print(red("Nothing selected. Give setting ids, --tag TAG or --all."), file=sys.stderr)
        return 1
    try:
        preset, skipped = exp.build_process_preset(chosen, args.name, args.base)
    except exp.ExportConflict as exc:
        print(red(f"Conflict: {exc}"), file=sys.stderr)
        return 1

    out = Path(args.output) if args.output else REPO_ROOT / "exports" / (_slug(args.name) + ".json")
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(exp.dumps(preset))
    n_keys = len(preset) - 6
    print(green(f"Wrote {out} ({n_keys} overridden key(s), based on '{args.base}')"))
    if skipped:
        print(yellow("\nNot in the preset (set these by hand in Bambu Studio):"))
        for s in skipped:
            print(f"  - {s['title']}: {s['recommended']}  {dim('(' + s['location'] + ')')}")
    print(dim("\nImport in Bambu Studio: File > Import > Import Configs..."))
    return 0


def cmd_suggestions(args) -> int:
    sug = load_catalog(SUGGESTIONS_DIR)
    mine = {s["id"] for s in load_catalog().settings}
    items = search(sug, " ".join(args.query), args.tag) if (args.query or args.tag) else sug.settings
    print(dim("Optional, researched suggestions. They are NOT in your catalog until you adopt them.\n"))
    for s in items:
        mark = green(" (already in your catalog)") if s["id"] in mine else ""
        print(f"{bold(s['id'])}{mark}  {dim('[' + s.get('category', '') + ']')}")
        print(f"  {s.get('title')}: {green(s.get('recommended', ''))}")
        print(f"  {s.get('summary', '')}")
        print()
    print(dim("Read one:   bambu-settings suggestions --show <id>" if not args.show else ""))
    print(dim("Adopt one:  bambu-settings adopt <id>"))
    if args.show:
        s = sug.by_id(args.show)
        if not s:
            print(red(f"No suggestion '{args.show}'."), file=sys.stderr)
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
            print(red(f"No suggestion '{sid}'. See: bambu-settings suggestions"), file=sys.stderr)
            return 1
        if mine.by_id(sid):
            print(yellow(f"'{sid}' is already in your catalog, skipped."))
            continue
        src = REPO_ROOT / s["_path"]
        dst = SETTINGS_DIR / s["category"] / src.name
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        print(green("added ") + dst.relative_to(REPO_ROOT).as_posix() + dim("  (edit it to make it yours)"))
    print(dim("Then run: bambu-settings build"))
    return 0


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "preset"


def _ask(prompt: str, default: str = "", required: bool = True) -> str:
    while True:
        suffix = f" [{default}]" if default else ""
        val = input(f"{prompt}{suffix}: ").strip() or default
        if val or not required:
            return val
        print(yellow("  This field is required."))


def _block(text: str) -> str:
    lines = textwrap.wrap(" ".join(text.split()), 80) or [""]
    return "|\n" + "\n".join("  " + ln for ln in lines) + "\n"


def _q(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def cmd_add(args) -> int:
    cat = load_catalog()
    cat_ids = [c["id"] for c in cat.categories]
    print(bold("Add a new setting") + dim("  (write everything in English)"))
    print(dim("Categories: " + ", ".join(cat_ids)))
    title = args.title or _ask("Title (e.g. 'Scarf joint seam')")
    sid = args.id or _ask("Id", _slug(title))
    if not ID_RE.match(sid):
        print(red("Id must be lower-case words joined by '-'."), file=sys.stderr)
        return 1
    if cat.by_id(sid):
        print(red(f"A setting with id '{sid}' already exists."), file=sys.stderr)
        return 1
    category = args.category or _ask("Category", cat_ids[0])
    if category not in cat_ids:
        print(red(f"Unknown category '{category}'."), file=sys.stderr)
        return 1
    summary = _ask("One-line summary")
    recommended = _ask("Recommended value (e.g. 'Aligned', '0.15 mm')")
    default = _ask("Bambu Studio default (optional)", required=False)
    location = _ask("Where in Bambu Studio", "Process > Quality > ")
    materials = _ask("Materials, comma separated (optional)", required=False)
    print(dim("Known tags: " + ", ".join(cat.tags)))
    tags = _ask("Tags, comma separated", "surface-quality")
    explanation = _ask("Explanation (why it helps)")
    tradeoffs = _ask("Trade-offs (optional)", required=False)
    key = _ask("Bambu Studio preset key for export (optional, e.g. seam_position)", required=False)
    value = _ask("Preset value", required=True) if key else ""

    lines = [
        f"id: {sid}",
        f"title: {_q(title)}",
        f"category: {category}",
        f"summary: {_q(summary)}",
        f"recommended: {_q(recommended)}",
    ]
    if default:
        lines.append(f"bambu_default: {_q(default)}")
    lines += [f"location: {_q(location)}", 'printer: "Bambu Lab H2D"']
    if materials:
        lines.append("materials: [" + ", ".join(m.strip() for m in materials.split(",") if m.strip()) + "]")
    lines.append("tags: [" + ", ".join(t.strip() for t in tags.split(",") if t.strip()) + "]")
    text = "\n".join(lines) + "\n"
    text += "explanation: " + _block(explanation)
    if tradeoffs:
        text += "tradeoffs: " + _block(tradeoffs)
    if key:
        text += f"preset:\n  type: process\n  values:\n    {key}: {_q(value)}\n"
    else:
        text += "preset:\n  type: manual\n"
    text += "sources: []\n"
    text += f"updated: \"{date.today().isoformat()}\"\n"

    path = SETTINGS_DIR / category / f"{sid}.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    print(green(f"\nCreated {path.relative_to(REPO_ROOT).as_posix()}"))
    print(dim("Edit the file to polish it, then run: bambu-settings validate && bambu-settings build"))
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
